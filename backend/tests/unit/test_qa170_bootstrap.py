"""QA-170 operator checks. No real credentials or invitations are used."""
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.engine import make_url



BASE = "postgresql+psycopg://postgres@127.0.0.1:55138/qualitymind_test"
@pytest.fixture
def operator_modules(monkeypatch):
    # The unit-only CI job intentionally has no database configuration.
    import os
    if not os.environ.get("DATABASE_URL") and not os.environ.get("POSTGRES_PASSWORD"):
        monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://qm_runtime@127.0.0.1:1/qualitymind_test")
    from app import qa_bootstrap
    from scripts import qa170_bootstrap
    return qa_bootstrap, qa170_bootstrap


@pytest.fixture
def rc(operator_modules):
    return operator_modules[1]


@pytest.fixture
def qa_bootstrap(operator_modules):
    return operator_modules[0]


def expected_identity(rc):
    return ("qualitymind_test", "postgres", "postgres", "public",
            "127.0.0.1", 55138, rc.CLUSTER_FINGERPRINT)


@pytest.mark.parametrize("url", [
    BASE.replace("55138", "55136"), BASE.replace("127.0.0.1", "localhost"),
    BASE.replace("qualitymind_test", "other"), BASE.replace("postgres@", "qm_runtime@"),
    BASE + "?host=elsewhere", BASE.replace("+psycopg", "+psycopg2"),
])
def test_bad_urls(rc, monkeypatch, url):
    monkeypatch.setenv("APP_ENV", "qa")
    with pytest.raises(RuntimeError):
        rc.check_url(make_url(url))


def test_environment(rc, monkeypatch):
    monkeypatch.setenv("APP_ENV", "qa")
    rc.check_url(make_url(BASE))
    monkeypatch.setenv("APP_ENV", "development")
    with pytest.raises(RuntimeError):
        rc.check_url(make_url(BASE))


@pytest.mark.parametrize("index", range(7))
def test_server_identity(rc, index):
    wrong = list(expected_identity(rc))
    wrong[index] = "unexpected"
    with patch.object(rc, "sql") as query:
        query.return_value.one.return_value = wrong
        with pytest.raises(RuntimeError, match="identity"):
            rc.check_server(object())
        assert query.call_count == 1


@pytest.mark.parametrize("revisions,seconds,allowed", [
    (["changed"], -1, False), ([], -1, False), (["f136a0000002"], 0, False),
    (["f136a0000002"], 1, False), (["f136a0000002"], -1, True),
])
def test_revision_and_deadline(rc, revisions, seconds, allowed):
    with patch.object(rc, "sql") as query:
        query.return_value.one.return_value = expected_identity(rc)
        query.return_value.scalars.return_value.all.return_value = revisions
        query.return_value.scalar_one.return_value = rc.CUTOFF + timedelta(seconds=seconds)
        if allowed:
            rc.check_server(object())
        else:
            with pytest.raises(RuntimeError):
                rc.check_server(object())


def test_rc_url_still_rejected_by_legacy_cli(qa_bootstrap, monkeypatch):
    monkeypatch.setenv("APP_ENV", "qa")
    with patch.object(qa_bootstrap, "engine") as engine:
        engine.url = make_url(BASE)
        with pytest.raises(RuntimeError):
            qa_bootstrap.bootstrap("operator@example.invalid")
        engine.begin.assert_not_called()


def test_nonempty_unrelated_table_prevents_first_project(qa_bootstrap):
    connection = MagicMock()
    connection.dialect.identifier_preparer.quote.side_effect = lambda table: table
    with patch("sqlalchemy.inspect") as inspector, patch.object(qa_bootstrap, "sql") as query:
        inspector.return_value.get_table_names.return_value = ["alembic_version", "qm_limits"]
        query.return_value.first.return_value = (1,)
        with pytest.raises(RuntimeError, match="empty"):
            qa_bootstrap._initialize_empty_project(connection, "operator@example.invalid")
        assert [call.args[1] for call in query.call_args_list] == [
            "LOCK TABLE qm_projects IN EXCLUSIVE MODE", "SELECT 1 FROM qm_limits LIMIT 1",
        ]


def test_no_terminal_never_opens_database(rc, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    with patch.object(rc, "engine") as engine, pytest.raises(SystemExit):
        rc.main()
    engine.begin.assert_not_called()


@pytest.mark.parametrize("failure", ["wrong-target", "populated", "deadline", "commit"])
def test_no_output_on_failure(rc, monkeypatch, capsys, failure):
    monkeypatch.setenv("APP_ENV", "qa")
    with (
        patch.object(rc, "engine") as engine, patch.object(rc, "private_terminal"),
        patch.object(rc, "recipient", return_value="operator@example.invalid"),
        patch.object(rc, "sql"), patch.object(rc, "inspect"), patch.object(rc, "datetime") as clock,
        patch.object(rc, "check_server") as check, patch.object(rc, "check_window") as window,
        patch.object(rc, "_initialize_empty_project") as initialize,
    ):
        engine.url = make_url(BASE)
        clock.now.return_value = rc.CUTOFF - timedelta(minutes=1)
        if failure == "wrong-target":
            check.side_effect = RuntimeError("unexpected")
        elif failure == "populated":
            initialize.side_effect = RuntimeError("nonempty")
        elif failure == "deadline":
            window.side_effect = RuntimeError("closed")
        else:
            engine.begin.return_value.__exit__.side_effect = RuntimeError("commit failed")
        with pytest.raises(RuntimeError):
            rc.main()
        if failure == "wrong-target":
            initialize.assert_not_called()
    assert capsys.readouterr().out == ""


def test_no_prompt_after_local_deadline(rc, monkeypatch):
    monkeypatch.setenv("APP_ENV", "qa")
    with (patch.object(rc, "engine") as engine, patch.object(rc, "private_terminal"),
          patch.object(rc, "recipient") as recipient, patch.object(rc, "datetime") as clock):
        engine.url = make_url(BASE)
        clock.now.return_value = rc.CUTOFF
        with pytest.raises(RuntimeError, match="closed"):
            rc.main()
        recipient.assert_not_called()
        engine.begin.assert_not_called()
