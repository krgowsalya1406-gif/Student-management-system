"""Continue with Google (OpenID Connect). Signs in existing accounts only; it never creates one."""
import base64
import hmac
import json
import secrets
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from flask import Blueprint, abort, current_app, flash, redirect, request, session, url_for

from .. import db
from .auth import start_session

bp = Blueprint("google", __name__, url_prefix="/auth/google")
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")


def enabled():
    return bool(current_app.config["GOOGLE_CLIENT_ID"] and current_app.config["GOOGLE_CLIENT_SECRET"])


def callback_url():
    return url_for("google.callback", _external=True)


def fetch_claims(code):
    body = urlencode({"code": code, "client_id": current_app.config["GOOGLE_CLIENT_ID"],
                      "client_secret": current_app.config["GOOGLE_CLIENT_SECRET"],
                      "redirect_uri": callback_url(), "grant_type": "authorization_code"}).encode()
    with urlopen(TOKEN_URL, data=body, timeout=10) as resp:
        token = json.load(resp)["id_token"]
    # Received straight from Google over TLS, so the claims are checked without re-verifying the signature.
    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


def fail(message):
    flash(message, "danger")
    return redirect(url_for("auth.login"))


@bp.get("/start")
def start():
    if not enabled():
        abort(404)
    session["oauth"] = {"state": secrets.token_urlsafe(32), "nonce": secrets.token_urlsafe(32)}
    return redirect(AUTH_URL + "?" + urlencode({
        "client_id": current_app.config["GOOGLE_CLIENT_ID"], "redirect_uri": callback_url(),
        "response_type": "code", "scope": "openid email", "prompt": "select_account", **session["oauth"]}))


@bp.get("/callback")
def callback():
    if not enabled():
        abort(404)
    saved = session.pop("oauth", None)
    state = request.args.get("state", "")
    if not saved or not hmac.compare_digest(state.encode(), saved["state"].encode()):
        return fail("Google sign-in expired. Please try again.")
    code = request.args.get("code")
    if not code:
        return fail("Google sign-in was cancelled.")
    try:
        claims = fetch_claims(code)
        valid = (claims["iss"] in ISSUERS and claims["aud"] == current_app.config["GOOGLE_CLIENT_ID"]
                 and claims["exp"] > time.time() and claims["nonce"] == saved["nonce"])
        email = claims["email"].strip().lower()
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        valid = False
    if not valid:
        current_app.logger.warning("Google sign-in could not be verified")
        return fail("Google sign-in failed. Please try again.")
    # Google only vouches for ownership of Gmail and Google Workspace addresses.
    if claims.get("email_verified") is not True or not (email.endswith("@gmail.com") or claims.get("hd")):
        return fail("Use a Gmail or Google Workspace account, or sign in with your password.")
    user = db.one("SELECT * FROM users WHERE email=%s", (email,))
    if not user or not user["is_active"]:
        return fail("No active account uses this Google email. Ask your college administrator.")
    return start_session(user)
