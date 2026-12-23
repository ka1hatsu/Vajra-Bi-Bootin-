from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QListWidget,
    QMessageBox, QPushButton, QVBoxLayout,
)

from vajra.catalog.loader import load_distros
from vajra.hardware.scanner import scan_hardware
from vajra.recommender.engine import recommend_distros
from vajra.ui.dialog_theme import SectionLabel
from vajra.ui.distro_browser import DistroBrowser
from vajra.ui.download_history_dialog import DownloadHistoryDialog
from vajra.ui.flash_dialog import FlashDialog
from vajra.ui.operation_report_dialog import OperationReportDialog
from vajra.ui.resolved_download_dialog import ResolvedDownloadDialog
from vajra.ui.usb_dialog import UsbDeviceDialog
from vajra.workflow.recommendation_download import RecommendationDownloadFlow


class ScanWorker(QThread):
    finished_scan = Signal(dict)
    failed = Signal(str)

    def run(self):
        try:
            self.finished_scan.emit(scan_hardware())
        except Exception as exc:
            self.failed.emit(str(exc))


class RecommendationDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Find a Linux distribution")
        self.resize(436, 550)
        self.hardware = {}
        self.results = []
        layout = QVBoxLayout(self)
        layout.addWidget(SectionLabel("System"))
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.purpose = QComboBox()
        for label, value in (("Daily use", "daily_use"), ("Coding", "coding"),
                             ("Older PC", "old_pc"), ("Stable workstation", "stable")):
            self.purpose.addItem(label, value)
        self.experience = QComboBox()
        self.experience.addItem("Beginner", "beginner")
        self.experience.addItem("Intermediate", "intermediate")
        prefs = QFormLayout()
        prefs.addRow("Main use", self.purpose)
        prefs.addRow("Linux experience", self.experience)
        layout.addLayout(prefs)
        layout.addWidget(SectionLabel("Recommended distributions"))
        self.matches = QListWidget()
        layout.addWidget(self.matches, 1)
        self.reasons = QLabel()
        self.reasons.setWordWrap(True)
        layout.addWidget(self.reasons)
        row = QHBoxLayout()
        self.rescan = QPushButton("Scan again")
        self.download = QPushButton("Download ISO")
        self.download.setObjectName("primaryAction")
        close = QPushButton("Close")
        row.addWidget(self.rescan)
        row.addStretch()
        row.addWidget(self.download)
        row.addWidget(close)
        layout.addLayout(row)
        self.rescan.clicked.connect(self.scan)
        self.download.clicked.connect(self.accept)
        close.clicked.connect(self.reject)
        self.purpose.currentIndexChanged.connect(self.rank)
        self.experience.currentIndexChanged.connect(self.rank)
        self.matches.currentRowChanged.connect(self.show_reasons)
        self.scan()

    def scan(self):
        self.hardware = {}
        self.rank()
        self.summary.setText("Scanning local hardware...")
        self.rescan.setEnabled(False)
        self.worker = ScanWorker(self)
        self.worker.finished_scan.connect(self.scan_complete)
        self.worker.failed.connect(self.summary.setText)
        self.worker.finished.connect(lambda: self.rescan.setEnabled(True))
        self.worker.start()

    def reject(self):
        if self.worker.isRunning():
            self.summary.setText("Finishing hardware scan...")
            self.worker.finished.connect(self.reject)
            return
        super().reject()

    def scan_complete(self, hardware):
        self.hardware = hardware
        self.summary.setText(
            f"{hardware['cpu']} ({hardware['architecture']})\n"
            f"{hardware['physical_cores']} cores, {hardware['ram_gb']} GB RAM, "
            f"{hardware['disk_free_gb']} GB free\n"
            f"{hardware['gpu']}\n{hardware['firmware']}   Secure Boot: {hardware['secure_boot']}"
        )
        self.rank()

    def rank(self):
        self.matches.clear()
        self.results = []
        self.reasons.clear()
        self.download.setEnabled(False)
        if not self.hardware:
            return
        preferences = {"purpose": self.purpose.currentData(),
                       "experience": self.experience.currentData()}
        self.results = recommend_distros(self.hardware, load_distros(), preferences)[:5]
        for result in self.results:
            self.matches.addItem(f"{result['score']}/100    {result['name']}")
        if self.results:
            self.matches.setCurrentRow(0)
        else:
            self.reasons.setText("No compatible distribution found.")

    def show_reasons(self, index):
        self.download.setEnabled(index >= 0)
        if index >= 0:
            self.reasons.setText("\n".join(self.results[index]["reasons"]))


class MainWindow(FlashDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Vajra Bi-Bootin")
        assets = Path(__file__).resolve().parents[1] / "assets"
        icon = QIcon(str(assets / "vajra-classic.ico"))
        if not icon.availableSizes():
            icon = QIcon(str(assets / "vajra-classic.png"))
        self.setWindowIcon(icon)
        self.download_flow = RecommendationDownloadFlow(self, self.downloaded_image_ready)
        self.reports.clicked.connect(self.open_operation_reports)
        self.reports.show()

        file_menu = self.menu.addMenu("&File")
        file_menu.addAction("Select Image...", self.choose_image, "Ctrl+O")
        file_menu.addAction("Download ISO...", self.download_flow.open, "Ctrl+D")
        file_menu.addAction("Download History...", self.open_download_history, "Ctrl+H")
        file_menu.addSeparator()
        file_menu.addAction("Exit", self.close, "Ctrl+Q")
        linux = self.menu.addMenu("&Linux")
        linux.addAction("Choose Linux...", self.open_distro_browser)
        linux.addAction("Scan My PC...", self.start_scan)
        tools = self.menu.addMenu("&Tools")
        tools.addAction("Refresh Devices", self.refresh, "F5")
        tools.addAction("USB Devices...", self.open_usb_devices)
        tools.addAction("Operation Reports...", self.open_operation_reports, "Ctrl+L")
        help_menu = self.menu.addMenu("&Help")
        help_menu.addAction("About Vajra Bi-Bootin", self.about)

    def about(self):
        QMessageBox.about(
            self, "About Vajra Bi-Bootin",
            "Vajra Bi-Bootin\nBootable USB utility for Linux\n\n"
            "Select a local image or use File > Download ISO. "
            "Auto writes the image as-is. Choose Extract ISO to customize the USB layout. "
            "Check the device and back up its contents before starting.",
        )

    def start_scan(self):
        dialog = RecommendationDialog(self)
        if dialog.exec():
            result = dialog.results[dialog.matches.currentRow()]
            self.open_recommended_download(result["id"], dialog.hardware["architecture"])
        dialog.deleteLater()

    def open_operation_reports(self):
        OperationReportDialog(self).exec()

    def open_download_history(self):
        dialog = DownloadHistoryDialog(self)
        dialog.flash_requested.connect(self.open_verified_history_image)
        dialog.resume_requested.connect(self.resume_history_download)
        dialog.exec()

    def resume_history_download(self, distro_id, architecture, path):
        self.open_recommended_download(distro_id, architecture, path)

    def open_verified_history_image(self, path, digest):
        self.load_image(path, verified_sha256=digest)

    def open_usb_devices(self):
        UsbDeviceDialog(self).exec()

    def open_distro_browser(self):
        DistroBrowser(self).exec()

    def open_recommended_download(self, distro_id, architecture, destination=None):
        dialog = ResolvedDownloadDialog(distro_id, architecture, parent=self,
                                        resume_destination=destination)
        dialog.verified_image_ready.connect(self.open_verified_history_image)
        dialog.exec()

    def downloaded_image_ready(self, handoff):
        self.load_image(handoff.path, verified_sha256=handoff.verified_sha256)
