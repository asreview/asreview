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

import functools
import logging
import secrets
import shutil
import threading

from flask import Blueprint
from flask import current_app
from flask import jsonify
from flask import request
from flask_login import current_user
from flask_login import logout_user
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import check_password_hash
from werkzeug.security import generate_password_hash

from asreview.webapp import DB
from asreview.webapp._authentication.decorators import login_remote_user
from asreview.webapp._authentication.decorators import login_required
from asreview.webapp._authentication.models import Project
from asreview.webapp._authentication.models import User
from asreview.webapp._authentication.oauth_handler import OAuthHandler
from asreview.webapp._authentication.utils import has_email_configuration
from asreview.webapp._authentication.utils import perform_login_user
from asreview.webapp._authentication.utils import send_confirm_account_email
from asreview.webapp._authentication.utils import send_forgot_password_email

logger = logging.getLogger(__name__)

bp = Blueprint("auth", __name__, url_prefix="/auth")


def _signed_in_payload(user):
    return {
        "logged_in": True,
        "name": user.get_name(),
        "id": user.id,
        "role": user.role,
        "message": f"User {user.identifier} is logged in.",
    }


def _select_user_by_email(email):
    stmt = select(User).where(or_(User.identifier == email, User.email == email))
    return DB.session.execute(stmt).scalar_one_or_none()


def _select_user_by_email_or_id(email, user_id):
    """Find the user of a token flow by email (preferred) or by user id."""
    if email:
        return _select_user_by_email(email)
    return User.query.filter(User.id == user_id).one_or_none()


INVALID_CREDENTIALS_MESSAGE = "Incorrect email or password."


@functools.cache
def _dummy_password_hash():
    return generate_password_hash(secrets.token_urlsafe(16))


def _verify_credentials(user, password):
    """Verify the password, taking the same time if there is no account."""
    if user is None or not user.hashed_password:
        check_password_hash(_dummy_password_hash(), password)
        return False
    return user.verify_password(password)


# Limit the number of attempts per token. Attempts are counted per process.
MAX_TOKEN_ATTEMPTS = 5
_failed_token_attempts = {}
_failed_token_attempts_lock = threading.Lock()


def _register_failed_token_attempt(user):
    if not user.token:
        return

    with _failed_token_attempts_lock:
        token, attempts = _failed_token_attempts.get(user.id, (user.token, 0))
        attempts = attempts + 1 if token == user.token else 1

        if attempts < MAX_TOKEN_ATTEMPTS:
            _failed_token_attempts[user.id] = (user.token, attempts)
            return

        _failed_token_attempts.pop(user.id, None)

    user.token = None
    user.token_created_at = None
    try:
        DB.session.commit()
    except SQLAlchemyError:
        DB.session.rollback()


def _clear_failed_token_attempts(user):
    with _failed_token_attempts_lock:
        _failed_token_attempts.pop(user.id, None)


# ------------------
#      ROUTES
# ------------------


@bp.route("/signin", methods=["POST"])
def signin():
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")

    # get the user
    user = _select_user_by_email(email)

    # Same answer for unknown accounts, wrong passwords and accounts without
    # password (OAuth).
    if not _verify_credentials(user, password):
        result = (401, {"message": INVALID_CREDENTIALS_MESSAGE})
    elif not user.confirmed:
        result = (403, {"message": "User account is not confirmed."})
    elif perform_login_user(user, current_app):
        result = (200, _signed_in_payload(user))
    else:
        result = (401, {"message": "Unable to login user with verified password."})

    status, message = result
    response = jsonify(message)
    return response, status


@bp.route("/signup", methods=["POST"])
def signup():
    # Can we create accounts?
    if current_app.config.get("ALLOW_ACCOUNT_CREATION", False):
        email = request.form.get("email", "").strip()
        name = request.form.get("name", "").strip()
        affiliation = request.form.get("affiliation", "").strip()
        password = request.form.get("password")

        # Handle terms of agreement
        terms_config = current_app.config.get("TERMS_OF_AGREEMENT", False)
        if terms_config:
            # Feature enabled: validate checkbox was checked
            terms_accepted = (
                request.form.get("terms_accepted", "false").lower() == "true"
            )
            if not terms_accepted:
                return jsonify(
                    {
                        "message": "You must accept the terms of agreement to create an account."
                    }
                ), 400
        else:
            # Feature disabled: default to True (no terms to accept)
            terms_accepted = True

        # are we going to verify the email?
        email_verification = bool(current_app.config.get("EMAIL_VERIFICATION", False))
        verification_message = (
            f"An email has been sent to {email} to verify "
            "your account. Please follow instructions."
        )

        try:
            # Validate the input before checking if the account exists. Note
            # that this route only creates 'asreview' accounts.
            user = User(
                identifier=email,
                origin="asreview",
                email=email,
                name=name,
                affiliation=affiliation,
                password=password,
                confirmed=not email_verification,
                terms_accepted=terms_accepted,
            )
        except ValueError as e:
            user = None
            result = (400, f"Unable to create your account! Reason: {e!s}")

        if user is None:
            pass
        elif _select_user_by_email(email) is not None:
            if email_verification:
                # same answer as for a new account
                result = (201, {"message": verification_message})
            else:
                # the account would be signed in right away, so there is
                # no way to hide that it already exists
                result = (403, f'User with email "{email}" already exists.')
        else:
            try:
                # if this is an un-confirmed account, set token
                if email_verification:
                    user = user.set_token()
                # store user
                DB.session.add(user)
                DB.session.commit()
                # at this stage, if all went well, the User account is
                # stored in the database, send the verification email
                # if applicable
                if email_verification:
                    send_confirm_account_email(user, current_app, "create")
                    result = (201, {"message": verification_message})
                else:
                    # immediately log user in
                    if perform_login_user(user, current_app):
                        result = (201, _signed_in_payload(user))
                    else:
                        result = (401, "Account confirmed, but unable to sign in.")
            except SQLAlchemyError:
                DB.session.rollback()
                logger.exception("Failed to create account.")
                result = (403, "Unable to create your account.")
    else:
        result = (404, "The app is not configured to create accounts")

    status, payload = result
    payload = {"message": payload} if isinstance(payload, str) else payload

    response = jsonify(payload)
    return response, status


@bp.route("/confirm_account", methods=["POST"])
def confirm_account():
    """Confirms account with email verification"""
    # https://realpython.com/handling-email-confirmation-in-flask/#handle-email-confirmation

    if not current_app.config.get("EMAIL_VERIFICATION", False):
        return "Email verification is not enabled", 400

    # find user by email or user id, then check the token
    token = request.form.get("token", "")
    user = _select_user_by_email_or_id(
        request.form.get("email", "").strip(), request.form.get("user_id", 0)
    )

    if not user or not user.token_matches(token):
        if user:
            _register_failed_token_attempt(user)
        result = (404, "No user account / correct token found.")
    elif not user.token_valid(token):
        message = (
            "Can not confirm account, token has expired. "
            + 'Use "forgot password" to obtain a new one.'
        )
        result = (403, message)
    else:
        _clear_failed_token_attempts(user)
        user = user.confirm_user()
        try:
            # commit changes
            DB.session.commit()
            # sign user in
            if perform_login_user(user, current_app):
                result = (200, _signed_in_payload(user))
            else:
                result = (401, "Account confirmed, but unable to sign in.")
        except SQLAlchemyError:
            DB.session.rollback()
            result = (500, "Account not confirmed")

    status, payload = result
    payload = {"message": payload} if isinstance(payload, str) else payload

    response = jsonify(payload)
    return response, status


@bp.route("/get_profile", methods=["GET"])
@login_required
def get_profile():
    user = User.query.filter(User.id == current_user.id).one_or_none()
    if user:
        result = (
            200,
            {
                "identifier": user.identifier,
                "email": user.email,
                "origin": user.origin,
                "name": user.name,
                "affiliation": user.affiliation,
            },
        )
    else:
        result = (404, "No user found.")

    status, message = result
    response = jsonify({"message": message})
    return response, status


@bp.route("/forgot_password", methods=["POST"])
def forgot_password():
    if not has_email_configuration(current_app):
        message = "Forgot-password feature is not used in this app."
        return jsonify({"message": message}), 404

    # get email address from request
    email_address = request.form.get("email", "").strip()

    # Same answer for every email address. Only accounts with a password
    # (no OAuth or remote users) get a code.
    user = _select_user_by_email(email_address)
    if user is not None and user.origin == "asreview":
        try:
            user = user.set_token()
            DB.session.commit()
            send_forgot_password_email(user, current_app)
        except SQLAlchemyError:
            DB.session.rollback()
            logger.exception("Failed to store password reset token.")
            return jsonify({"message": "Unable to reset your password."}), 500

    message = (
        f"If an account exists for {email_address}, an email has been sent "
        "with a code to reset your password."
    )
    return jsonify({"message": message}), 200


@bp.route("/reset_password", methods=["POST"])
def reset_password():
    """Resests password of user"""
    if has_email_configuration(current_app):
        new_password = request.form.get("password", "").strip()
        token = request.form.get("token", "").strip()
        user = _select_user_by_email_or_id(
            request.form.get("email", "").strip(),
            request.form.get("user_id", "0").strip(),
        )

        # same answer for unknown accounts and wrong tokens
        if not user or not user.token_valid(token):
            if user and not user.token_matches(token):
                _register_failed_token_attempt(user)
            result = (
                404,
                "Token is invalid or too old, restart the forgot-password procedure.",
            )
        else:
            _clear_failed_token_attempts(user)
            try:
                user = user.reset_password(new_password)
                DB.session.commit()
                # sign user in after password is reset
                if perform_login_user(user, current_app):
                    result = (200, _signed_in_payload(user))
                else:
                    result = (401, "Password reset, but unable to sign in.")
            except ValueError as e:
                DB.session.rollback()
                result = (500, f"Unable to reset your password! Reason: {e!s}")
            except SQLAlchemyError:
                DB.session.rollback()
                logger.exception("Failed to reset password.")
                result = (500, "Unable to reset your password!")
    else:
        result = (404, "Reset-password feature is not used in this app.")

    status, payload = result
    payload = {"message": payload} if isinstance(payload, str) else payload

    response = jsonify(payload)
    return response, status


@bp.route("/update_profile", methods=["POST"])
@login_required
def update_profile():
    """Update user profile"""
    user = User.query.filter(User.id == current_user.id).one_or_none()
    old_email = user.email

    if user:
        email = request.form.get("email", None)
        name = request.form.get("name", None)
        affiliation = request.form.get("affiliation", None)
        old_password = request.form.get("old_password", None)
        new_password = request.form.get("new_password", None)
        reconfirm = (
            email != old_email
            and user.origin == "asreview"
            and current_app.config.get("EMAIL_VERIFICATION", False)
        )

        try:
            user = user.update_profile(
                email, name, affiliation, old_password, new_password, reconfirm
            )
            DB.session.commit()
            if reconfirm:
                # send email
                send_confirm_account_email(user, current_app, "change_email")
                # email has been changed and we verify email
                message = (
                    "User profile updated, but new email address needs verification."
                )
                result = (
                    200,
                    {"message": message, "email_changed": True, "user_id": user.id},
                )
            else:
                result = (200, "User profile updated.")
        except ValueError as e:
            DB.session.rollback()
            result = (400, f"Unable to update your profile! Reason: {e!s}")
        except IntegrityError:
            # the email address is in use by another account
            DB.session.rollback()
            result = (400, "Unable to update your profile! This email can't be used.")
        except SQLAlchemyError:
            DB.session.rollback()
            logger.exception("Failed to update profile.")
            result = (500, "Unable to update your profile!")

    else:
        result = (404, "No user found")

    status, message = result
    if isinstance(message, str):
        message = {"message": message}
    response = jsonify(message)
    return response, status


@bp.route("/user", methods=["GET"])
@login_remote_user
@login_required
def user():
    return jsonify(
        {
            "name": current_user.get_name(),
            "id": current_user.id,
            "role": current_user.role,
        }
    ), 200


@bp.route("/signout", methods=["DELETE"])
@login_required
def signout():
    if current_user:
        identifier = current_user.identifier
        logout_user()
        result = (200, f"User with identifier {identifier} has been signed out.")
    else:
        result = (404, "No user found, no one can be signed out.")

    status, message = result
    response = jsonify({"message": message})
    return response, status


@bp.route("/oauth_callback", methods=["POST"])
def oauth_callback():
    # get parameters
    code = request.form.get("code", "").strip()
    provider = request.form.get("provider", "").strip()
    redirect_uri = request.form.get("redirect_uri", "").strip()

    # assuming we have this provider
    oauth_handler = current_app.config.get("OAUTH", False)
    if (
        isinstance(oauth_handler, OAuthHandler)
        and provider in oauth_handler.providers()
    ):
        # get user credentials for this user
        (identifier, email, name) = oauth_handler.get_user_credentials(
            provider, code, redirect_uri
        )
        # make sure identifier is a string
        identifier = str(identifier)
        # try to find this user
        user = User.query.filter(User.identifier == identifier).one_or_none()
        # flag for response (I'd like to communicate if this user was created)
        created_account = False
        # if not create user
        if user is None:
            # Check if terms of agreement are required
            terms_required = current_app.config.get("TERMS_OF_AGREEMENT", False)

            if terms_required:
                terms_accepted = request.form.get("terms_accepted", "false") == "true"
                if not terms_accepted:
                    message = "Terms of agreement must be accepted to create an account"
                    return jsonify({"message": message}), 400
            else:
                terms_accepted = True

            try:
                origin = provider
                confirmed = True
                user = User(
                    identifier=identifier,
                    origin=origin,
                    email=email,
                    name=name,
                    confirmed=confirmed,
                    terms_accepted=terms_accepted,
                )
                DB.session.add(user)
                DB.session.commit()
                created_account = True
            except IntegrityError:
                DB.session.rollback()
                message = (
                    "OAuth: integrity error, verify if you "
                    + "already have created an account!"
                )
                # return this immediately
                return jsonify({"message": message}), 409
            except SQLAlchemyError:
                DB.session.rollback()
                message = "OAuth: unable to create your account!"
                # return this immediately
                return jsonify({"message": message}), 409

        # log in the existing/created user immediately
        logged_in = perform_login_user(user, current_app)
        result = (
            200,
            {
                "account_created": created_account,
                "logged_in": logged_in,
                "name": user.get_name(),
                "id": user.id,
            },
        )
    else:
        result = (401, {"message": f"OAuth provider {provider} could not be found"})

    status, message = result
    response = jsonify(message)
    return response, status


@bp.route("/delete_account", methods=["DELETE"])
@login_required
def delete_account():
    """Delete the current logged-in user's account"""
    try:
        user = current_user

        # Block deletion if user is an admin and the only admin
        if user.is_admin:
            admin_count = DB.session.query(User).filter_by(role="admin").count()
            if admin_count <= 1:
                return (
                    jsonify(
                        {
                            "message": "Cannot delete the only admin account. "
                            "Please create another admin account first."
                        }
                    ),
                    400,
                )

        # Block deletion if user owns projects
        if Project.query.filter_by(owner_id=user.id).count() > 0:
            return (
                jsonify(
                    {
                        "message": "You still own projects. "
                        "Please let an admin transfer ownership or delete them before deleting your account."
                    }
                ),
                400,
            )

        # delete projects from ASReview folder
        user_projects = Project.query.filter_by(owner_id=user.id).all()
        for project in user_projects:
            if project.project_path.exists():
                shutil.rmtree(project.project_path)

        # delete user plus records in projects table
        DB.session.delete(user)
        DB.session.commit()

        # Logout the user after account deletion
        logout_user()

        return jsonify({"message": "Account deleted successfully"}), 200

    except Exception:
        DB.session.rollback()
        logger.exception("Error deleting account.")
        return jsonify({"message": "Error deleting account."}), 500
