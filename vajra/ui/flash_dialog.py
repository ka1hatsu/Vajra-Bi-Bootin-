from pathlib import Path

from PySide6.QtCore import QElapsedTimer, Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMenuBar, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QStyle, QVBoxLayout, QWidget,
)

from vajra.boot.analyzer import analyze_image
from vajra.boot.backend import BackendUnavailable, check_backend_available
from vajra.boot.compatibility import evaluate
from vajra.boot.config import BootConfig, IMAGE_OPTIONS, PARTITION_SCHEMES, TARGET_SYSTEMS
from vajra.boot.planner import PreparationPlanError, build_plan
from vajra.boot.preflight_media import MediaPreflightError, run_media_preflight
from vajra.ui.dialog_theme import DIALOG_STYLE, SectionLabel
from vajra.workflow.end_to_end_guard import WorkflowGuardError, require_flash_ready
from vajra.writer.devices import DeviceDetectionError, eligible_usb_devices, format_size
from vajra.writer.helper_client import HelperClient
from vajra.writer.operation_log import FlashOperationLog
from vajra.writer.preflight import PreflightError, ensure_image_fits, revalidate_target
from vajra.writer.privilege import PrivilegeError
from vajra.writer.recovery import assess_interruption
from vajra.writer.session import TargetIdentity


def choice(items=()):
    combo = QComboBox()
    combo.addItems(items)
    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(5)
    return combo


def field(title, control, button=None):
    box = QVBoxLayout()
    box.setSpacing(3)
    label = QLabel(title)
    label.setBuddy(control)
    box.addWidget(label)
    row = QHBoxLayout()
    row.addWidget(control, 1)
    if button:
        button.setMinimumWidth(92)
        row.addWidget(button)
    box.addLayout(row)
    return box


class FlashDialog(QDialog):
    def __init__(self, parent=None, image_path="", verified_sha256=""):
        super().__init__(parent)
        self.setStyleSheet(DIALOG_STYLE)
        self.setWindowTitle("Write Image to USB")
        self.operation_log = FlashOperationLog()
        self.last_flash_stage = "ready"
        self.current_analysis = None
        self.verified_sha256 = ""
        self.busy = False
        self.worker = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.menu = QMenuBar()
        self.menu.setNativeMenuBar(False)
        outer.setMenuBar(self.menu)

        # Keep the commands accessible on small screens and at high display scales.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        self.settings = QWidget()
        scroll.setWidget(self.settings)
        outer.addWidget(scroll, 1)
        form = QGridLayout(self.settings)
        form.setContentsMargins(15, 8, 15, 0)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.setColumnStretch(0, 1)
        form.setColumnStretch(1, 1)
        form.addWidget(SectionLabel("Drive Properties"), 0, 0, 1, 2)

        self.combo = choice()
        refresh = QPushButton("Refresh")
        refresh.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        refresh.clicked.connect(self.refresh)
        form.addLayout(field("&Device", self.combo, refresh), 1, 0, 1, 2)

        self.image = QLineEdit()
        self.image.setReadOnly(True)
        self.image.setPlaceholderText("Select an ISO or IMG file")
        choose = QPushButton("SELECT")
        choose.setIcon(self.style().standardIcon(QStyle.SP_DirOpenIcon))
        choose.clicked.connect(self.choose_image)
        form.addLayout(field("&Boot selection", self.image, choose), 2, 0, 1, 2)

        self.image_option = choice(IMAGE_OPTIONS)
        form.addLayout(field("&Image option", self.image_option), 3, 0, 1, 2)
        self.partition_scheme = choice(PARTITION_SCHEMES)
        self.target_system = choice(TARGET_SYSTEMS)
        form.addLayout(field("&Partition scheme", self.partition_scheme), 4, 0)
        form.addLayout(field("&Target system", self.target_system), 4, 1)
        form.addWidget(SectionLabel("Format Options"), 5, 0, 1, 2)
        self.volume_label = QLineEdit()
        # Only the FAT32 preparation backend is implemented.
        self.file_system = choice(("Auto", "FAT32"))
        form.addLayout(field("&Volume label", self.volume_label), 6, 0)
        form.addLayout(field("File &system", self.file_system), 6, 1)
        self.compatibility_label = QLabel()
        self.compatibility_label.setObjectName("hint")
        self.compatibility_label.setWordWrap(True)
        form.addWidget(self.compatibility_label, 7, 0, 1, 2)
        form.setRowStretch(8, 1)
        commands = QVBoxLayout()
        commands.setContentsMargins(15, 4, 15, 12)
        commands.setSpacing(9)
        commands.addWidget(SectionLabel("Status"))
        status = QHBoxLayout()
        self.stage = QLabel()
        self.stage.setWordWrap(True)
        self.stage.setTextFormat(Qt.PlainText)
        status.addWidget(self.stage, 1)
        percentage = QLabel("0%")
        status.addWidget(percentage)
        commands.addLayout(status)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Write progress")
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.valueChanged.connect(lambda value: percentage.setText(f"{value}%"))
        commands.addWidget(self.progress)
        self.confirm = QLineEdit()
        self.confirm.setObjectName("eraseConfirmation")
        self.confirm.setPlaceholderText("Type ERASE")
        self.confirm.setFixedWidth(112)
        caution = QLabel("Writing erases all data on the selected USB.")
        caution.setWordWrap(True)
        caution.setBuddy(self.confirm)
        warning = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(self.style().standardIcon(QStyle.SP_MessageBoxWarning).pixmap(20, 20))
        warning.addWidget(icon)
        warning.addWidget(caution, 1)
        warning.addWidget(self.confirm)
        commands.addLayout(warning)
        actions = QHBoxLayout()
        self.reports = QPushButton("Log")
        self.reports.setIcon(self.style().standardIcon(QStyle.SP_FileDialogDetailedView))
        self.reports.setToolTip("Operation Reports")
        self.reports.hide()
        actions.addWidget(self.reports)
        actions.addStretch()
        self.write = QPushButton("START")
        self.write.setObjectName("primaryAction")
        self.write.setMinimumWidth(100)
        self.write.clicked.connect(self.start)
        actions.addWidget(self.write)
        self.cancel = QPushButton("CANCEL")
        self.cancel.setObjectName("dangerAction")
        self.cancel.clicked.connect(self.stop)
        self.cancel.hide()
        self.close_button = QPushButton("CLOSE")
        self.close_button.clicked.connect(self.close)
        for button in (self.cancel, self.close_button):
            button.setMinimumWidth(100)
            actions.addWidget(button)
        commands.addLayout(actions)
        outer.addLayout(commands)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

        footer = QHBoxLayout()
        footer.setSpacing(2)
        footer.setContentsMargins(3, 0, 3, 3)
        self.device_count = QLabel()
        self.image_info = QLabel()
        self.image_info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.elapsed = QLabel("00:00:00")
        for label in (self.device_count, self.image_info, self.elapsed):
            label.setObjectName("footer")
        footer.addWidget(self.device_count)
        footer.addWidget(self.image_info, 1)
        footer.addWidget(self.elapsed)
        outer.addLayout(footer)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_elapsed)

        self.confirm.textChanged.connect(self.update_ready)
        self.combo.currentIndexChanged.connect(self.selection_changed)
        self.image_option.currentTextChanged.connect(self.change_mode)
        for control in (self.partition_scheme, self.target_system, self.file_system):
            control.currentTextChanged.connect(self.selection_changed)
        self.volume_label.textChanged.connect(self.selection_changed)
        self.refresh()
        self.change_mode()
        if image_path:
            self.load_image(image_path, verified_sha256)
        self.setMinimumWidth(370)
        self.resize(436, min(613, self.screen().availableGeometry().height() - 50))

    def change_mode(self):
        prepared = self.image_option.currentText() == "Extract ISO to prepared USB"
        for combo in (self.partition_scheme, self.target_system, self.file_system):
            combo.setEnabled(prepared)
            if not prepared:
                combo.setCurrentIndex(0)
        self.volume_label.setEnabled(prepared)
        if not prepared:
            self.volume_label.clear()
        self.volume_label.setPlaceholderText("VAJRA_BOOT" if prepared else "From image")
        self.selection_changed()

    def load_image(self, path, verified_sha256=""):
        if not path:
            return
        self.image.setText(str(path))
        self.image.setToolTip(str(path))
        self.image.setCursorPosition(len(str(path)))
        self.verified_sha256 = verified_sha256.lower()
        self.current_analysis = None
        self.image_info.clear()
        self.image_info.setToolTip("")
        try:
            a = analyze_image(path)
            self.current_analysis = a
            info = [a.image_type, format_size(a.size_bytes)]
            if self.verified_sha256:
                info.append("SHA-256 verified")
            self.image_info.setText("  |  ".join(info))
            hints = [mode for mode, found in (("UEFI", a.uefi_hint), ("BIOS", a.bios_hint)) if found]
            self.image_info.setToolTip(", ".join(hints) or "No boot mode detected")
        except OSError as exc:
            QMessageBox.warning(self, "Cannot read image", str(exc))
        self.selection_changed()

    def validate_verified_handoff(self):
        if self.verified_sha256:
            return require_flash_ready(self.image.text(), self.verified_sha256)

    def choose_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose Disk Image", str(Path.home()),
            "Disk Images (*.iso *.img *.ISO *.IMG);;All Files (*)",
        )
        if path:
            self.load_image(path)

    def refresh(self):
        self.devices = []
        self.detection_error = ''
        self.combo.clear()
        self.combo.setToolTip("")
        try:
            self.devices = eligible_usb_devices()
        except DeviceDetectionError as exc:
            self.detection_error = (
                "USB writing requires Linux." if "Linux only" in str(exc)
                else "USB detection failed. See the device tooltip for details."
            )
            self.combo.setToolTip(str(exc))
            self.combo.addItem("USB detection unavailable")
        for device in self.devices:
            size = format_size(device["size_bytes"])
            self.combo.addItem(
                f'{device["path"]}  [{size}]  {device["vendor"]} {device["model"]}'
            )
        if not self.combo.count():
            self.combo.addItem("No eligible USB drive found")
        self.combo.setEnabled(bool(self.devices))
        count = len(self.devices)
        self.device_count.setText(f"{count} device{'' if count == 1 else 's'} found")
        self.selection_changed()

    def config(self):
        return BootConfig(
            self.partition_scheme.currentText(), self.target_system.currentText(),
            self.file_system.currentText(), self.image_option.currentText(),
            self.volume_label.text().strip(),
        )

    def selection_changed(self):
        self.confirm.clear()
        self.progress.setValue(0)
        self.elapsed.setText("00:00:00")
        self.update_ready()

    def update_ready(self):
        if self.busy:
            return
        config = self.config()
        prepared = self.volume_label.isEnabled()
        note = ("Extracts the ISO to a new FAT32 partition." if prepared
                else "The image supplies the partition layout and file system.")
        error = ""
        a = self.current_analysis
        if a:
            result = evaluate(a.image_type, config.partition_scheme, config.target_system,
                              config.file_system, a.uefi_hint, a.bios_hint)
            if not result.compatible:
                error = result.message
            elif result.severity == "warning":
                note = result.message
            else:
                try:
                    plan = build_plan(config, a)
                    if plan.requires_preparation:
                        note = plan.summary
                except PreparationPlanError as exc:
                    error = str(exc)
        self.compatibility_label.setText(note)
        if not error:
            if not self.devices or self.combo.currentIndex() < 0:
                error = self.detection_error or "Connect a USB drive and click Refresh."
            elif not a:
                error = "Select a boot image." if not self.image.text() else "Image unavailable."
            elif not a.size_bytes:
                error = "The selected image is empty."
            elif a.size_bytes > self.devices[self.combo.currentIndex()]["size_bytes"]:
                error = "The image is larger than the selected USB drive."
            elif self.confirm.text() != "ERASE":
                error = "Type ERASE to enable Start."
        self.stage.setText(error or "Ready to write.")
        self.write.setEnabled(not error)

    def start(self):
        if self.busy or not self.write.isEnabled():
            return
        p = self.image.text()
        config = self.config()
        try:
            config.validate()
            plan = build_plan(config, self.current_analysis)
            check_backend_available(plan)
        except (ValueError, BackendUnavailable) as exc:
            QMessageBox.warning(self, "Unsupported configuration", str(exc))
            return
        if plan.requires_preparation:
            answer = QMessageBox.warning(
                self,
                "Prepared-media operation",
                plan.summary
                + "\n\nThis operation will erase and repartition the selected USB. "
                "The ERASE confirmation and final identity checks still apply.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return

        if not Path(p).is_file():
            QMessageBox.warning(self, "Invalid image", "Choose an existing ISO or IMG file.")
            return
        if self.confirm.text() != "ERASE" or self.combo.currentIndex() < 0:
            return
        d = self.devices[self.combo.currentIndex()]

        if plan.requires_preparation:
            try:
                media_preflight = run_media_preflight(
                    p,
                    d["size_bytes"],
                    plan,
                )

            except (
                MediaPreflightError,
                BackendUnavailable,
            ) as e:
                QMessageBox.critical(
                    self,
                    "Prepared-media preflight failed",
                    str(e),
                )
                return

            answer = QMessageBox.warning(
                self,
                "Final prepared-media summary",
                plan.summary
                + "\n\n"
                + media_preflight.summary
                + "\n\nALL DATA ON THE SELECTED USB "
                  "WILL BE ERASED. Continue?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )

            if answer != QMessageBox.Yes:
                return

        target_identity = TargetIdentity.from_device(d)

        try:
            ensure_image_fits(p, d)
        except (PreflightError, DeviceDetectionError, OSError) as e:
            QMessageBox.critical(self, "Preflight failed", str(e))
            return
        ans = QMessageBox.warning(
            self, "Final confirmation",
            f'ALL DATA WILL BE ERASED on:\n\nPath: {d["path"]}\n'
            f'Model: {d["vendor"]} {d["model"]}\n'
            f'Size: {format_size(d["size_bytes"])}\n\nImage: {p}',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return

        try:
            self.validate_verified_handoff()
        except (WorkflowGuardError, OSError) as exc:
            QMessageBox.critical(self, "Verified image changed", str(exc))
            self.confirm.clear()
            return

        # Rediscover and verify the target immediately before writing.
        try:
            validated_device = revalidate_target(
                target_identity.path,
                expected_serial=target_identity.serial,
                expected_size=target_identity.size_bytes,
            )
            ensure_image_fits(p, validated_device)

        except (PreflightError, DeviceDetectionError, OSError) as e:
            QMessageBox.critical(
                self,
                "Safety check failed",
                "Writing was blocked because the target device changed "
                "or no longer passes safety checks.\n\n" + str(e),
            )
            self.refresh()
            return

        helper_path = str(Path(__file__).resolve().parents[1] / "writer" / "helper.py")
        try:
            self.worker = HelperClient(
                helper_path, p, target_identity,
                parent=self,
                plan=plan,
            )
        except PrivilegeError as e:
            QMessageBox.critical(self, "Privilege setup failed", str(e))
            return
        self.worker.progress.connect(self.progress.setValue)
        self.worker.stage.connect(self.on_flash_stage)
        self.worker.completed.connect(self.flash_complete)
        self.worker.failed.connect(self.failed)
        self.worker.cancelled.connect(self.flash_cancelled)
        self.operation_log.append("started", image=p, device=validated_device["path"])
        self.last_flash_stage = "ready"
        self.stage.setText("Waiting for authorization...")
        self.set_busy(True)
        self.worker.start()

    def set_busy(self, active):
        self.busy = active
        self.settings.setEnabled(not active)
        self.menu.setEnabled(not active)
        self.confirm.setEnabled(not active)
        self.reports.setEnabled(not active)
        self.write.setEnabled(False)
        self.close_button.setVisible(not active)
        self.cancel.setVisible(active)
        self.cancel.setEnabled(active)
        if active:
            self.progress.setValue(0)
            self.clock.start()
            self.timer.start(1000)
        else:
            self.timer.stop()
            self.update_elapsed()
            self.confirm.clear()

    def update_elapsed(self):
        seconds = self.clock.elapsed() // 1000
        self.elapsed.setText(f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}")

    def reject(self):
        if not self.busy:
            super().reject()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
        else:
            super().closeEvent(event)

    def on_flash_stage(self,message):
        self.last_flash_stage = str(message)
        self.stage.setText(self.last_flash_stage)
        self.operation_log.append("stage", stage=self.last_flash_stage)

    def refresh_device_state(self):
        self.refresh()

    def stop(self):
        if self.worker and self.worker.is_running():
            self.cancel.setEnabled(False)
            self.worker.cancel()
            self.stage.setText("Cancellation requested, waiting for helper shutdown...")

    def flash_complete(self):
        self.operation_log.append("completed")
        self.set_busy(False)
        self.progress.setValue(100)
        self.stage.setText("USB creation complete.")
        QMessageBox.information(self, "Complete", "Bootable USB created successfully.")

    def flash_cancelled(self):
        assessment = assess_interruption(self.last_flash_stage)
        self.operation_log.append("cancelled", recovery_state=assessment.state)
        self.operation_log.append("recovery_assessment", state=assessment.state, stage=self.last_flash_stage)
        self.set_busy(False)
        self.refresh_device_state()
        self.stage.setText("Write cancelled.")
        QMessageBox.information(self, "Operation cancelled", assessment.message)

    def failed(self, msg):
        assessment = assess_interruption(self.last_flash_stage)
        self.operation_log.append("failed", message=str(msg), stage=self.last_flash_stage,
                                  recovery_state=assessment.state)
        self.set_busy(False)
        self.refresh_device_state()
        self.stage.setText("Write failed.")
        QMessageBox.critical(self, "Write failed", f"{msg}\n\n{assessment.message}")
