from pathlib import Path
from unittest.mock import Mock

from vajra.writer.helper_client import HelperClient


def test_helper_has_distinct_cancel_terminal_state():
    helper = Mock()
    helper.terminal_event = False
    HelperClient.cancel(helper)
    assert helper.cancel_requested
    HelperClient.finished(helper, 130, None)
    helper.cancelled.emit.assert_called_once_with()
    helper.failed.emit.assert_not_called()
    helper.completed.emit.assert_not_called()


def test_flash_dialog_logs_terminal_states():
    t=Path("vajra/ui/flash_dialog.py").read_text()
    for x in ('"started"','"completed"','"cancelled"','"failed"'): assert x in t
def test_cancel_button_disabled_during_shutdown():
    t=Path("vajra/ui/flash_dialog.py").read_text()
    assert "self.cancel.setEnabled(False)" in t
    assert "waiting for helper shutdown" in t
