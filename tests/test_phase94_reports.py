from pathlib import Path

def test_report_dialog_exists():
    t=Path("vajra/ui/operation_report_dialog.py").read_text()
    assert "class OperationReportDialog" in t
    assert "def build_operations(self):" in t
    assert "Recovery assessment:" in t

def test_main_window_wires_reports(window, monkeypatch):
    from vajra.ui.operation_report_dialog import OperationReportDialog

    opened = []
    monkeypatch.setattr(OperationReportDialog, "exec", lambda dialog: opened.append(dialog))
    window.reports.click()
    assert len(opened) == 1
    assert opened[0].parent() is window
