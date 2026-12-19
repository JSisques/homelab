import base64
import hashlib
import http.client
import json
import threading
import urllib.parse

import pytest

from hermes_gateway import authorize
from hermes_gateway.gmail import SCOPE, TOKEN_URL

REDIRECT = "http://127.0.0.1:8765/"


def test_the_consent_url_asks_offline_access_to_gmail_modify_with_pkce():
    verifier, challenge = authorize.pkce()

    url = authorize.consent_url("the-id", REDIRECT, "the-state", challenge)

    split = urllib.parse.urlsplit(url)
    assert f"{split.scheme}://{split.netloc}{split.path}" == authorize.AUTH_URL
    assert urllib.parse.parse_qs(split.query) == {
        "client_id": ["the-id"],
        "redirect_uri": [REDIRECT],
        "response_type": ["code"],
        "scope": [SCOPE],
        "access_type": ["offline"],
        "prompt": ["consent"],
        "state": ["the-state"],
        "code_challenge": [challenge],
        "code_challenge_method": ["S256"],
    }
    digest = hashlib.sha256(verifier.encode()).digest()
    assert challenge == base64.urlsafe_b64encode(digest).decode().rstrip("=")
    assert 43 <= len(verifier) <= 128


def _transport(status, body, calls):
    def call(method, url, headers, data, timeout):
        calls.append((method, url, data))
        return status, json.dumps(body).encode()

    return call


def test_the_code_is_exchanged_for_the_refresh_token():
    calls = []
    answer = {"refresh_token": "1//r", "access_token": "a", "scope": SCOPE}

    token = authorize.exchange(
        "the-id", "the-secret", "the-code", "the-verifier", REDIRECT, _transport(200, answer, calls)
    )

    assert token == "1//r"
    method, url, data = calls[0]
    assert (method, url) == ("POST", TOKEN_URL)
    assert urllib.parse.parse_qs(data.decode()) == {
        "client_id": ["the-id"],
        "client_secret": ["the-secret"],
        "code": ["the-code"],
        "code_verifier": ["the-verifier"],
        "redirect_uri": [REDIRECT],
        "grant_type": ["authorization_code"],
    }


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (400, {"error": "invalid_grant"}, "HTTP 400 invalid_grant"),
        (200, {"access_token": "a", "scope": SCOPE}, "no refresh token"),
        (200, {"refresh_token": "r", "scope": "openid"}, "gmail.modify was not granted"),
    ],
)
def test_an_exchange_without_a_usable_refresh_token_fails(status, body, error):
    with pytest.raises(authorize.AuthorizeError, match=error):
        authorize.exchange("id", "secret", "code", "v", REDIRECT, _transport(status, body, []))


def _get(port, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("GET", path)
    answer = connection.getresponse()
    answer.read()
    connection.close()
    return answer.status


def _receive(path, state="the-state"):
    httpd = authorize.callback_server("127.0.0.1", 0)
    port = httpd.server_address[1]
    result = {}

    def run():
        try:
            result["code"] = authorize.receive_code(httpd, state)
        except authorize.AuthorizeError as error:
            result["error"] = str(error)

    thread = threading.Thread(target=run)
    thread.start()
    status = _get(port, path)
    thread.join(5)
    httpd.server_close()
    return status, result


def test_the_callback_returns_the_code_of_this_request():
    status, result = _receive("/?state=the-state&code=4%2Fthe-code&scope=x")

    assert status == 200
    assert result == {"code": "4/the-code"}


@pytest.mark.parametrize(
    ("path", "error"),
    [
        ("/?state=other&code=c", "state"),
        ("/?code=c", "state"),
        ("/?state=the-state&error=access_denied", "access_denied"),
        ("/?state=the-state", "no code"),
    ],
)
def test_a_callback_of_another_request_or_a_refusal_fails(path, error):
    status, result = _receive(path)

    assert status == 400
    assert error in result["error"]


def test_it_needs_the_client_id_and_secret(monkeypatch, capsys):
    monkeypatch.delenv("HERMES_GATEWAY_GMAIL_CLIENT_ID", raising=False)
    monkeypatch.setenv("HERMES_GATEWAY_GMAIL_CLIENT_SECRET", "s")

    assert authorize.main([]) == 1
    assert "HERMES_GATEWAY_GMAIL_CLIENT_ID" in capsys.readouterr().err
