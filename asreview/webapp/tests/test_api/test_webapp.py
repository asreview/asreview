import pytest

import asreview.webapp.tests.utils.api_utils as au


def test_landing(client):
    if client.application.testing:
        pytest.skip("Skipping landing page test in testing mode.")

    r = au.call_root_url(client)
    assert r.status_code == 200
    assert (
        "<title>ASReview LAB - A tool for AI-assisted systematic reviews</title>"
        in r.text
    )


@pytest.mark.parametrize(
    "login_notice, expected",
    [
        (None, False),
        (False, False),
        (True, True),
        ("", False),
        ("  \n ", False),
        ("Do **not** upload patient data.\n", "Do **not** upload patient data."),
    ],
)
def test_login_notice(client_auth, monkeypatch, login_notice, expected):
    if login_notice is not None:
        client_auth.application.config["LOGIN_NOTICE"] = login_notice

    context = {}

    def render_template(template_name, **kwargs):
        context.update(kwargs)
        return ""

    monkeypatch.setattr("asreview.webapp.app.render_template", render_template)

    r = client_auth.get("/signin")
    assert r.status_code == 200
    assert context["login_notice"] == expected
