import pytest

from asreview.webapp._entry_points import lab


@pytest.fixture
def mock_env_lab_testing(monkeypatch):
    monkeypatch.setenv("ASREVIEW_LAB_TESTING", "true")


def test_authentication_parameter(mock_env_lab_testing):
    app = lab.lab_entry_point(["--enable-auth"])
    assert app.config.get("AUTHENTICATION")


def test_without_authentication_parameter(mock_env_lab_testing):
    app = lab.lab_entry_point([])
    assert app.config.get("AUTHENTICATION") is False


def test_authentication_from_environment(mock_env_lab_testing, monkeypatch, tmp_path):
    monkeypatch.setenv("ASREVIEW_PATH", str(tmp_path))
    monkeypatch.setenv("ASREVIEW_LAB_AUTHENTICATION", "true")
    monkeypatch.setenv("ASREVIEW_LAB_SECRET_KEY", "env-secret")
    app = lab.lab_entry_point([])
    assert app.config.get("AUTHENTICATION") is True
    assert app.config.get("SECRET_KEY") == "env-secret"


def test_secret_key_parameter_overrides_environment(
    mock_env_lab_testing, monkeypatch, tmp_path
):
    monkeypatch.setenv("ASREVIEW_PATH", str(tmp_path))
    monkeypatch.setenv("ASREVIEW_LAB_SECRET_KEY", "env-secret")
    app = lab.lab_entry_point(["--enable-auth", "--secret-key", "cli-secret"])
    assert app.config.get("SECRET_KEY") == "cli-secret"
