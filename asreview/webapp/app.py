# Copyright 2019-2025 The ASReview Authors. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import json
import logging
import os
import tomllib
from pathlib import Path

from flask import Flask
from flask import jsonify
from flask import redirect
from flask import request
from flask import send_from_directory
from flask.templating import render_template
from flask_cors import CORS
from flask_login import LoginManager
from flask_login import current_user
from werkzeug.exceptions import InternalServerError

from asreview import __version__ as asreview_version
from asreview.webapp import DB
from asreview.webapp._api import admin
from asreview.webapp._api import auth
from asreview.webapp._api import projects
from asreview.webapp._api import team
from asreview.webapp._authentication.decorators import login_remote_user
from asreview.webapp._authentication.models import User
from asreview.webapp._authentication.oauth_handler import OAuthHandler
from asreview.webapp._authentication.remote_user_handler import RemoteUserHandler
from asreview.webapp._entry_points.migrate import MigrationTool
from asreview.webapp.utils import asreview_path

logger = logging.getLogger(__name__)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _allowed_origins(app):
    origins = app.config.get("CORS_ORIGINS", None) or []
    if isinstance(origins, str):
        origins = [origins]
    return {str(origin).rstrip("/") for origin in origins}


def _add_request_protection(app):
    """Reject cross-site state-changing requests and set baseline headers."""

    @app.before_request
    def reject_cross_site_requests():
        # Browsers send Sec-Fetch-Site with every request. Clients that don't
        # (scripts, tests, old browsers) are not affected by this check.
        if request.method not in UNSAFE_METHODS or request.headers.get(
            "Sec-Fetch-Site", "same-origin"
        ) in ("same-origin", "none"):
            return None

        allowed = _allowed_origins(app)
        if "*" in allowed or request.headers.get("Origin", "").rstrip("/") in allowed:
            return None

        return jsonify({"message": "Cross-site request blocked."}), 403

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response


def create_app(**config_vars):
    """Create a new ASReview webapp.

    For use with WSGI servers, such as gunicorn:

        > gunicorn -w 4 -b "127.0.0.1:5006" "asreview.webapp.app:create_app()"

    Returns
    -------
    Flask:
        The ASReview webapp.
    """

    app = Flask(
        __name__,
        instance_relative_config=True,
        static_folder="build/static",
        template_folder="build",
    )

    app.config.from_prefixed_env("ASREVIEW_LAB")
    # Unset arguments (None) must not overwrite values from the environment.
    app.config.from_mapping(
        **{k.upper(): v for k, v in config_vars.items() if v is not None}
    )
    if config_fp := app.config.get("CONFIG_PATH", None):
        app.config.from_file(Path(config_fp).absolute(), load=tomllib.load, text=False)

    # if there are no cors and config is in debug mode, add default cors
    if app.debug and not app.config.get("CORS_ORIGINS", None):
        app.config["CORS_ORIGINS"] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Only allow cross-origin requests from explicitly configured origins.
    if app.config.get("CORS_ORIGINS", None):
        CORS(app, supports_credentials=True, expose_headers=["Content-Disposition"])

    # Default to SameSite=Lax for the session cookies.
    for cookie_samesite in ["SESSION_COOKIE_SAMESITE", "REMEMBER_COOKIE_SAMESITE"]:
        if app.config.get(cookie_samesite, None) is None:
            app.config[cookie_samesite] = "Lax"

    _add_request_protection(app)

    with app.app_context():
        app.register_blueprint(projects.bp)

    if app.config.get("AUTHENTICATION", True):
        # Login Manager
        login_manager = LoginManager(app)
        login_manager.init_app(app)
        login_manager.session_protection = "strong"

        # set authentication to True when no auth. arguments are provided.
        app.config["AUTHENTICATION"] = True
        app.config["LOGIN_DURATION"] = int(app.config.get("LOGIN_DURATION", 31))

        # Register a callback function for current_user.
        @login_manager.user_loader
        def load_user(user_id):
            return User.query.get(int(user_id))

        if not app.config.get("SQLALCHEMY_DATABASE_URI", None):
            env = "development" if app.debug else "production"
            env = "test" if app.testing else env
            uri = os.path.join(asreview_path(), f"asreview.{env}.sqlite")
            app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{uri}"

        # initialize app for SQLAlchemy
        DB.init_app(app)

        with app.app_context():
            # create tables in case they don't exist
            DB.create_all()

            # Run database migrations to ensure schema is up to date
            try:
                migration_tool = MigrationTool()
                migration_tool.migrate_database(
                    db_uri=app.config.get("SQLALCHEMY_DATABASE_URI")
                )
            except Exception as e:
                logger.warning(f"Database migration encountered an issue: {e}")
                logger.warning("Continuing with server startup...")

        # authentication methods that use non-local users.
        # these methods are mutually exclusive.
        external_auth_methods = {
            "OAUTH": OAuthHandler,
            "REMOTE_USER": RemoteUserHandler,
        }

        configured_external_auth_methods = [
            k for k in app.config if k in external_auth_methods
        ]
        if len(configured_external_auth_methods) > 1:
            raise ValueError(
                f"You configured multiple non-local authentication methods: {configured_external_auth_methods}. "
                "This is not supported. Please configure only one."
            )
        elif configured_external_auth_methods:
            auth_method = configured_external_auth_methods[0]
            handler = external_auth_methods[auth_method]

            # set configuration for the auth method to a newly initialized handler
            app.config[auth_method] = handler(app.config[auth_method])

            if app.config.get("ALLOW_ACCOUNT_CREATION"):
                raise ValueError(
                    f"When {auth_method} is used for authentication, the app "
                    "will not allow account creation"
                )
            # explicitly set account creation to False
            # used to avoid account conflicts.
            app.config["ALLOW_ACCOUNT_CREATION"] = False

        with app.app_context():
            app.register_blueprint(admin.bp)
            app.register_blueprint(auth.bp)
            app.register_blueprint(team.bp)

    # Ensure the instance folder exists.
    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass

    @app.route("/favicon.ico")
    @app.route("/favicon-<path:path>")
    @app.route("/android-chrome-<path:path>")
    @app.route("/apple-touch-icon.png")
    @app.route("/social-preview.png")
    @app.route("/robots.txt")
    @app.route("/app.webmanifest")
    @app.route("/offline.html")
    @app.route("/service-worker.js")
    def static_from_root(path=None):
        return send_from_directory("build", request.path[1:])

    @app.errorhandler(InternalServerError)
    def error_500(e):
        """Return JSON instead of HTML for HTTP errors."""
        response = e.get_response()
        response.data = json.dumps(
            {
                "code": e.code,
                "name": e.name,
                "description": e.description,
            }
        )
        logger.error(e.description)
        response.content_type = "application/json"
        return response

    @app.route("/signin", methods=["GET"])
    @app.route("/oauth_callback", methods=["GET"])
    @app.route("/reset_password", methods=["GET"])
    @login_remote_user
    def index(**kwargs):
        if isinstance(app.config.get("OAUTH", False), OAuthHandler):
            oauth_params = json.dumps(app.config.get("OAUTH").front_end_params())
        else:
            oauth_params = str(False).lower()

        # Handle terms of agreement config
        terms_config = app.config.get("TERMS_OF_AGREEMENT", False)
        if terms_config is True or (
            isinstance(terms_config, str) and not terms_config.strip()
        ):
            terms_of_agreement = "true"
            terms_text = "I agree to the terms of service"
        elif isinstance(terms_config, str):
            terms_of_agreement = "true"
            terms_text = terms_config
        else:
            terms_of_agreement = "false"
            terms_text = ""

        # Notice that users acknowledge before they sign in, for example on a
        # demo server. True shows the built-in notice, a string custom text.
        login_notice = app.config.get("LOGIN_NOTICE", False)
        if isinstance(login_notice, str):
            login_notice = login_notice.strip() or False
        else:
            login_notice = login_notice is True

        return render_template(
            "index.html",
            api_url=app.config.get("API_URL", "/"),
            asreview_version=asreview_version,
            authentication=str(app.config.get("AUTHENTICATION", True)).lower(),
            login_info=app.config.get("LOGIN_INFO", ""),
            login_notice=login_notice,
            allow_account_creation=str(
                app.config.get("ALLOW_ACCOUNT_CREATION", True)
            ).lower(),
            email_verification=str(app.config.get("EMAIL_VERIFICATION", False)).lower(),
            oauth=oauth_params,
            post_logout_url=str(app.config.get("POST_LOGOUT_URL", "/signin")).lower(),
            terms_of_agreement=terms_of_agreement,
            terms_text=terms_text,
        )

    @app.route("/", methods=["GET"])
    @app.route("/<path:url>", methods=["GET"])
    @login_remote_user
    def index_protected(**kwargs):
        if app.config.get("AUTHENTICATION", True) and not current_user.is_authenticated:
            return redirect("/signin")

        return index(**kwargs)

    # The task manager needs to be configured if not in testing
    if not (app.testing):
        # I want people to be able to configure the host and port of
        # the task manager by using the env var TASK_MANAGER_ENDPOINT.
        # This var needs to provide host and port in 1 string.
        endpoint = app.config.get("TASK_MANAGER_ENDPOINT", False)
        if endpoint:
            endpoint = endpoint.split(":")
            app.config["TASK_MANAGER_HOST"] = endpoint[0]
            app.config["TASK_MANAGER_PORT"] = int(endpoint[1])

    return app
