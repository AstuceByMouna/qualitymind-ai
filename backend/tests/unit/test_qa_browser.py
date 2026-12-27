"""The offline browser launcher must leave the disposable scope on every stop path."""
from unittest.mock import patch

import pytest

from scripts import qa_browser


SERVICES = ("ui", "api", "db")


def test_owner_end():
    with patch.object(qa_browser.subprocess, "check_output") as inspect:
        qa_browser.wait_for_end(lambda: True, SERVICES)
        inspect.assert_not_called()


def test_ten_minute_limit():
    with (patch.object(qa_browser.time, "monotonic", side_effect=[0, 599, 600]),
          patch.object(qa_browser.time, "sleep"),
          patch.object(qa_browser.subprocess, "check_output", return_value="true\n" * 3) as inspect,
          pytest.raises(TimeoutError, match="expired")):
        qa_browser.wait_for_end(lambda: False, SERVICES)
    assert inspect.call_count == 1


@pytest.mark.parametrize("states", ["true\nfalse\ntrue", "true\ntrue"])
def test_service_loss(states):
    with (patch.object(qa_browser.subprocess, "check_output", return_value=states),
          pytest.raises(RuntimeError, match="stopped")):
        qa_browser.wait_for_end(lambda: False, SERVICES)


def test_no_desktop_without_tls():
    with pytest.raises(RuntimeError, match="trusted TLS"):
        with qa_browser.desktop(None):
            pytest.fail("Unexpected host binding")
