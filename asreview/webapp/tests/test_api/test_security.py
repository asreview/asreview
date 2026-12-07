import pytest

import asreview.webapp.tests.utils.api_utils as au
from asreview.webapp import DB
from asreview.webapp._api import auth as auth_api
from asreview.webapp._api import projects as projects_api
from asreview.webapp.app import create_app
from asreview.webapp.tests.utils import crud
from asreview.webapp.tests.utils.config_parser import get_user
from asreview.webapp.utils import get_project_path
from asreview.webapp.utils import get_projects

OTHER_ORIGIN = "https://other.example"

# ###################
# CORS and CSRF
# ###################


def test_cors_rejects_unknown_origin(setup_all_clients):
    r = setup_all_clients.get("/api/projects", headers={"Origin": OTHER_ORIGIN})
    assert "Access-Control-Allow-Origin" not in r.headers


def test_cors_disabled_without_configured_origins(asreview_path_fixture):
    app = create_app(authentication=False, testing=True)
    r = app.test_client().get("/api/projects", headers={"Origin": OTHER_ORIGIN})
    assert "Access-Control-Allow-Origin" not in r.headers


def test_cors_allows_configured_origin(asreview_path_fixture):
    origin = "https://frontend.example"
    app = create_app(authentication=False, testing=True, cors_origins=[origin])
    r = app.test_client().get("/api/projects", headers={"Origin": origin})
    assert r.headers["Access-Control-Allow-Origin"] == origin
    assert r.headers["Access-Control-Allow-Credentials"] == "true"


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_cross_site_post_blocked(client, site):
    r = client.post(
        "/api/projects/create",
        data={"mode": "oracle", "benchmark": "synergy:van_der_Valk_2021"},
        headers={"Sec-Fetch-Site": site, "Origin": OTHER_ORIGIN},
    )
    assert r.status_code == 403


def test_same_origin_post_allowed(client, user):
    r = client.post(
        "/api/projects/create",
        data={"mode": "oracle", "benchmark": "synergy:van_der_Valk_2021"},
        headers={"Sec-Fetch-Site": "same-origin"},
    )
    assert r.status_code == 201


def test_same_site_post_from_configured_origin_allowed(client_no_auth):
    # debug mode allows the development frontend on port 3000
    r = client_no_auth.post(
        "/api/projects/create",
        data={"mode": "oracle", "benchmark": "synergy:van_der_Valk_2021"},
        headers={"Sec-Fetch-Site": "same-site", "Origin": "http://localhost:3000"},
    )
    assert r.status_code == 201


def test_cross_site_get_not_blocked(client_no_auth):
    r = client_no_auth.get("/api/projects", headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 200


def test_session_cookies_samesite_lax(client_auth):
    assert client_auth.application.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert client_auth.application.config["REMEMBER_COOKIE_SAMESITE"] == "Lax"

    user = get_user(1)
    au.signup_user(client_auth, user)
    r = au.signin_user(client_auth, user)
    cookies = r.headers.getlist("Set-Cookie")
    assert cookies
    assert all("SameSite=Lax" in c for c in cookies)


def test_security_headers(client_no_auth):
    r = client_no_auth.get("/api/projects")
    assert r.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert r.headers["Referrer-Policy"] == "same-origin"


# ###################
# Dataset sources
# ###################


@pytest.fixture
def local_file(tmp_path):
    fp = tmp_path / "data.csv"
    fp.write_text("title,abstract\ntitle,abstract\n")
    return fp


@pytest.mark.parametrize("field", ["plugin", "benchmark", "url"])
def test_create_project_rejects_paths_and_non_http_urls(
    client, user, local_file, field
):
    values = {
        "plugin": str(local_file),
        "benchmark": str(local_file),
        "url": f"file://localhost{local_file.as_posix()}",
    }
    r = au.create_project(client, **{field: values[field]})
    assert r.status_code == 400
    assert get_projects() == []


def test_create_project_plugin_url_not_allowed(client, user, local_file):
    r = au.create_project(client, plugin=f"file://localhost{local_file.as_posix()}")
    assert r.status_code == 400


def test_resolve_uri_rejects_non_http(client, user, local_file):
    r = client.get(
        "/api/resolve_uri", query_string={"uri": f"file://localhost{local_file}"}
    )
    assert r.status_code == 400


def test_get_project_path_rejects_invalid_ids():
    for folder_id in ["..", ".", "", "../other", "a/b", "a\\b"]:
        with pytest.raises(ValueError):
            get_project_path(folder_id)


def test_update_project_info_ignores_protected_fields(client, project):
    project_id = au.get_project_id(project)
    r = client.put(
        f"/api/projects/{project_id}/info",
        data={"name": "new name", "id": "other", "mode": "simulate"},
    )
    assert r.status_code == 200
    assert r.json["name"] == "new name"
    assert r.json["id"] == project_id
    assert r.json["mode"] == "oracle"


# ###################
# Collaboration
# ###################


def test_collaborator_cannot_remove_other_collaborator(setup_auth):
    client, _user1, user2, user3, project = setup_auth
    crud.create_collaboration(DB, project, user2)
    crud.create_collaboration(DB, project, user3)

    au.signin_user(client, user2)
    r = au.delete_collaboration(client, project, user3)
    assert r.status_code == 404
    assert user3 in crud.get_project_by_project_id(project.project_id).collaborators

    # but a collaborator can leave the project
    r = au.delete_collaboration(client, project, user2)
    assert r.status_code == 200
    assert user2 not in crud.get_project_by_project_id(project.project_id).collaborators


# ###################
# Token attempts
# ###################


@pytest.fixture
def clear_token_attempts():
    auth_api._failed_token_attempts.clear()
    yield
    auth_api._failed_token_attempts.clear()


def _wrong_token(token):
    return f"{(int(token) + 1) % 1_000_000:06d}"


def test_confirm_account_token_invalidated_after_failures(
    client_auth_verified, clear_token_attempts
):
    user = get_user(1)
    au.signup_user(client_auth_verified, user)
    user = crud.get_user_by_identifier(user.identifier)
    token = user.token

    for _ in range(auth_api.MAX_TOKEN_ATTEMPTS):
        r = client_auth_verified.post(
            "/auth/confirm_account",
            data={"user_id": user.id, "token": _wrong_token(token)},
        )
        assert r.status_code == 404

    r = client_auth_verified.post(
        "/auth/confirm_account", data={"user_id": user.id, "token": token}
    )
    assert r.status_code == 404
    assert not crud.get_user_by_identifier(user.identifier).confirmed


def test_confirm_account_works_after_few_failures(
    client_auth_verified, clear_token_attempts
):
    user = get_user(1)
    au.signup_user(client_auth_verified, user)
    user = crud.get_user_by_identifier(user.identifier)

    for _ in range(auth_api.MAX_TOKEN_ATTEMPTS - 1):
        client_auth_verified.post(
            "/auth/confirm_account",
            data={"user_id": user.id, "token": _wrong_token(user.token)},
        )

    r = au.confirm_user(client_auth_verified, user)
    assert r.status_code == 200


def test_reset_password_token_invalidated_after_failures(
    client_auth_verified, clear_token_attempts
):
    user = get_user(1)
    au.signup_user(client_auth_verified, user)
    au.forgot_password(client_auth_verified, user)
    user = crud.get_user_by_identifier(user.identifier)
    token = user.token

    for _ in range(auth_api.MAX_TOKEN_ATTEMPTS):
        r = client_auth_verified.post(
            "/auth/reset_password",
            data={
                "password": "NewPassword123!",
                "token": _wrong_token(token),
                "user_id": user.id,
            },
        )
        assert r.status_code == 404

    r = client_auth_verified.post(
        "/auth/reset_password",
        data={"password": "NewPassword123!", "token": token, "user_id": user.id},
    )
    assert r.status_code == 404


# ###################
# Account responses
# ###################


def test_signin_same_response_for_invalid_credentials(client_auth):
    user = get_user(1)
    au.signup_user(client_auth, user)
    au.signout_user(client_auth)

    oauth_user = crud.create_user(DB, 2)
    oauth_user.origin = "github"
    oauth_user.hashed_password = None
    DB.session.commit()

    responses = [
        client_auth.post(
            "/auth/signin", data={"email": email, "password": "Wrong-password1"}
        )
        for email in [user.email, "nobody@asreview.nl", oauth_user.email]
    ]
    assert {r.status_code for r in responses} == {401}
    assert {r.json["message"] for r in responses} == {"Incorrect email or password."}


def test_signin_unconfirmed_account_needs_password(client_auth_verified):
    user = get_user(1)
    au.signup_user(client_auth_verified, user)

    r = client_auth_verified.post(
        "/auth/signin", data={"email": user.email, "password": "Wrong-password1"}
    )
    assert r.status_code == 401
    assert r.json["message"] == "Incorrect email or password."


def test_signup_with_verification_same_response_for_existing_email(
    client_auth_verified,
):
    r_new = au.signup_user(client_auth_verified, get_user(1))
    r_existing = au.signup_user(client_auth_verified, get_user(1))

    assert r_new.status_code == r_existing.status_code == 201
    assert r_new.json == r_existing.json
    assert crud.count_users() == 1


def test_signup_validates_before_checking_existence(client_auth_verified):
    au.signup_user(client_auth_verified, get_user(1))
    user = get_user(1)
    user.password = "short"
    r = au.signup_user(client_auth_verified, user)
    assert r.status_code == 400
    assert "Password does not meet requirements" in r.json["message"]


def test_reset_password_by_email(client_auth_verified, clear_token_attempts):
    user = get_user(1)
    au.signup_user(client_auth_verified, user)
    au.forgot_password(client_auth_verified, user)
    user = crud.get_user_by_identifier(user.identifier)

    r = client_auth_verified.post(
        "/auth/reset_password",
        data={"email": user.email, "token": user.token, "password": "NewPass123!"},
    )
    assert r.status_code == 200
    assert crud.get_user_by_identifier(user.identifier).verify_password("NewPass123!")


def test_reset_password_unknown_email(client_auth_verified):
    r = client_auth_verified.post(
        "/auth/reset_password",
        data={"email": "x@asreview.nl", "token": "123456", "password": "NewPass123!"},
    )
    assert r.status_code == 404
    assert r.json["message"] == (
        "Token is invalid or too old, restart the forgot-password procedure."
    )


def test_confirm_account_by_email(client_auth_verified, clear_token_attempts):
    user = get_user(1)
    au.signup_user(client_auth_verified, user)
    user = crud.get_user_by_identifier(user.identifier)

    r = client_auth_verified.post(
        "/auth/confirm_account", data={"email": user.email, "token": user.token}
    )
    assert r.status_code == 200
    assert crud.get_user_by_identifier(user.identifier).confirmed


# ###################
# Error messages
# ###################


def test_unhandled_error_generic_message(client_no_auth, monkeypatch):
    def fail():
        raise RuntimeError("internal details")

    monkeypatch.setattr(projects_api, "get_all_model_components", fail)
    client_no_auth.application.config["PROPAGATE_EXCEPTIONS"] = False

    r = client_no_auth.get("/api/learners")
    assert r.status_code == 500
    assert "internal details" not in r.text


def test_project_not_found_message(client_no_auth):
    r = client_no_auth.get("/api/projects/does-not-exist/info")
    assert r.status_code == 404
    assert r.json["message"] == "Project not found."


def test_create_project_download_error_message(client, user):
    r = au.create_project(client, url="http://127.0.0.1:1/data.csv")
    assert r.status_code == 400
    assert r.json["message"] == "Failed to create project for this dataset."


def test_create_project_validation_error_returned(client, user):
    r = au.create_project(client, plugin="no-such-dataset")
    assert r.status_code == 400
    assert "no-such-dataset" in r.json["message"]
