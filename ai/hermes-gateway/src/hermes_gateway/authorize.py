"""Gets the Gmail refresh token of hermes-gateway, once, on the owner's laptop (ADR-0095).

    HERMES_GATEWAY_GMAIL_CLIENT_ID=... HERMES_GATEWAY_GMAIL_CLIENT_SECRET=... \\
        PYTHONPATH=ai/hermes-gateway/src python3 -m hermes_gateway.authorize

It prints Google's consent page for the scope gmail.modify; once the owner
accepts it, Google sends the browser back to this script on localhost, which
exchanges the code (with PKCE) and prints the line for the .env:
HERMES_GATEWAY_GMAIL_REFRESH_TOKEN=... The OAuth client must be of type
"Desktop app", in an app published "In production": a "Testing" app's refresh
tokens expire in 7 days.
"""

import argparse
import base64
import hashlib
import json
import os
import secrets
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer

from hermes_gateway.gmail import SCOPE, TOKEN_URL, Transport, _urlopen

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
CLIENT_ID = "HERMES_GATEWAY_GMAIL_CLIENT_ID"
CLIENT_SECRET = "HERMES_GATEWAY_GMAIL_CLIENT_SECRET"
REFRESH_TOKEN = "HERMES_GATEWAY_GMAIL_REFRESH_TOKEN"


class AuthorizeError(Exception):
    """The consent or the exchange failed."""


def pkce() -> tuple[str, str]:
    """A PKCE verifier and its S256 challenge (RFC 7636)."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).decode().rstrip("=")


def consent_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    query = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        # offline and consent: Google returns a refresh token every time.
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTH_URL}?{urllib.parse.urlencode(query)}"


def exchange(
    client_id: str,
    client_secret: str,
    code: str,
    verifier: str,
    redirect_uri: str,
    transport: Transport = _urlopen,
) -> str:
    """Exchanges the code for the refresh token, checking gmail.modify was granted."""
    form = {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    data = urllib.parse.urlencode(form).encode()
    try:
        status, body = transport("POST", TOKEN_URL, headers, data, 20)
        answer = json.loads(body) if body else {}
    except (OSError, ValueError) as error:
        raise AuthorizeError(f"token: {type(error).__name__}: {error}") from None
    if status != 200:
        raise AuthorizeError(f"token: HTTP {status} {answer.get('error', '')}".rstrip())
    if not answer.get("refresh_token"):
        raise AuthorizeError("Google returned no refresh token")
    if SCOPE not in answer.get("scope", "").split():
        raise AuthorizeError("gmail.modify was not granted: accept every permission asked")
    return answer["refresh_token"]


class _Callback(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        self.server.query = {key: values[0] for key, values in query.items()}
        state_ok = self.server.query.get("state") == self.server.state
        ok = state_ok and "code" in self.server.query
        text = "Done: go back to the terminal." if ok else "Failed: see the terminal."
        self.send_response(HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(text.encode())


def callback_server(host: str, port: int) -> HTTPServer:
    """The server Google sends the browser back to, bound but not yet serving."""
    httpd = HTTPServer((host, port), _Callback)
    httpd.query = None
    httpd.state = None
    return httpd


def receive_code(httpd: HTTPServer, state: str) -> str:
    """Serves requests until the browser comes back, and returns the code of this `state`."""
    httpd.state = state
    while httpd.query is None:
        httpd.handle_request()
    query = httpd.query
    if query.get("state") != state:
        raise AuthorizeError("the answer is for another request (state): start again")
    if "error" in query:
        raise AuthorizeError(f"Google refused: {query['error']}")
    if "code" not in query:
        raise AuthorizeError("Google returned no code")
    return query["code"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hermes_gateway.authorize", description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="the port of the callback")
    parser.add_argument(
        "--bind", default="127.0.0.1", help="0.0.0.0 inside a container published on localhost"
    )
    args = parser.parse_args(argv)
    client_id, client_secret = os.environ.get(CLIENT_ID, ""), os.environ.get(CLIENT_SECRET, "")
    if not client_id or not client_secret:
        print(f"{CLIENT_ID} and {CLIENT_SECRET} must be set", file=sys.stderr)
        return 1
    redirect_uri = f"http://127.0.0.1:{args.port}/"
    verifier, challenge = pkce()
    state = secrets.token_urlsafe(24)
    httpd = callback_server(args.bind, args.port)
    print("Open this page, sign in as the owner and accept:", file=sys.stderr)
    print(consent_url(client_id, redirect_uri, state, challenge), file=sys.stderr)
    try:
        code = receive_code(httpd, state)
        token = exchange(client_id, client_secret, code, verifier, redirect_uri)
    except AuthorizeError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        httpd.server_close()
    print(f"{REFRESH_TOKEN}={token}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
