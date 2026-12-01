import sys

from macos_local_mcp.permissions import permission_status


def test_permission_status_is_nonprompting_and_portable():
    status = permission_status()
    assert "accessibility" in status
    assert "screen_recording" in status
    assert status["ready_for_desktop_input"] == (status["accessibility"] and status["screen_recording"])
    if sys.platform != "darwin":
        assert status["accessibility"] is False
        assert status["screen_recording"] is False
