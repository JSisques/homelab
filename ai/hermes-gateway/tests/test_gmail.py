import base64
import json
import urllib.parse

import pytest

from hermes_gateway.gmail import API_URL, MAX_BODY, MAX_MESSAGES, TOKEN_URL, Gmail, GmailError

SECRET, REFRESH, ACCESS = "the-client-secret", "the-refresh-token", "the-access-token"
API_PATH = urllib.parse.urlsplit(API_URL).path


class FakeGoogle:
    """Answers the token endpoint and the Gmail API, recording every request."""

    def __init__(self):
        self.calls = []
        self.answers = {}
        self.token_answer = (200, {"access_token": ACCESS, "expires_in": 3600})

    def answer(self, method, path, status=200, body=None):
        self.answers[(method, path)] = (status, body)

    def __call__(self, method, url, headers, data, timeout):
        split = urllib.parse.urlsplit(url)
        self.calls.append((method, url, headers, data))
        if url == TOKEN_URL:
            status, body = self.token_answer
        else:
            path = split.path.removeprefix(API_PATH + "/")
            status, body = self.answers.get((method, path), (404, {"error": {"message": "nope"}}))
        if callable(body):
            status, body = body()
        return status, b"" if body is None else json.dumps(body).encode()

    def api_calls(self):
        return [(m, u, h, d) for m, u, h, d in self.calls if u != TOKEN_URL]


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def gmail(google, clock):
    return Gmail("the-client-id", SECRET, REFRESH, transport=google, clock=clock)


def _b64(text):
    return base64.urlsafe_b64encode(text.encode()).decode()


def _message(id_, subject="Hello", sender="a@example.com", payload=None):
    headers = [
        {"name": "From", "value": sender},
        {"name": "To", "value": "owner@example.com"},
        {"name": "Subject", "value": subject},
        {"name": "Date", "value": "Mon, 1 Jan 2026 10:00:00 +0000"},
    ]
    return {
        "id": id_,
        "threadId": "t" + id_,
        "labelIds": ["INBOX", "UNREAD"],
        "snippet": "Hi there",
        "payload": {"headers": headers, **(payload or {})},
    }


# AC3: the gateway has no operation that sends or permanently deletes. Every
# request goes through one allowlist, so none of these ever reaches Google.
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "messages/send"),
        ("POST", "drafts"),
        ("POST", "drafts/send"),
        ("PUT", "drafts/abc"),
        ("POST", "messages/import"),
        ("POST", "messages/insert"),
        ("DELETE", "messages/abc"),
        ("POST", "messages/batchDelete"),
        ("DELETE", "threads/abc"),
        ("POST", "threads/abc/modify"),
        ("POST", "messages/abc/untrash"),
        ("DELETE", "labels/Label_1"),
        ("PUT", "labels/Label_1"),
        ("POST", "settings/filters"),
        ("POST", "settings/forwardingAddresses"),
        ("PUT", "settings/autoForwarding"),
        ("POST", "settings/sendAs"),
        ("PUT", "settings/vacation"),
        ("POST", "messages/abc/trash/../send"),
        ("GET", "messages/abc/attachments/x"),
    ],
)
def test_a_request_outside_the_allowlist_never_reaches_google(gmail, google, method, path):
    with pytest.raises(GmailError, match="not allowed"):
        gmail._request(method, path)

    assert google.calls == []


@pytest.mark.parametrize("word", ["send", "reply", "forward", "delete", "draft", "untrash"])
def test_the_client_has_no_operation_that_sends_or_deletes(word):
    names = [name for name in dir(Gmail) if not name.startswith("__")]

    assert [name for name in names if word in name.lower()] == []


def test_search_lists_the_messages_with_their_headers(gmail, google):
    google.answer("GET", "messages", body={"messages": [{"id": "a1"}, {"id": "b2"}]})
    google.answer("GET", "messages/a1", body=_message("a1", "First"))
    google.answer("GET", "messages/b2", body=_message("b2", "Second", "b@example.com"))

    found = gmail.search("is:unread", 2)

    assert [(m["id"], m["subject"], m["from"]) for m in found] == [
        ("a1", "First", "a@example.com"),
        ("b2", "Second", "b@example.com"),
    ]
    assert found[0] == {
        "id": "a1",
        "thread": "ta1",
        "from": "a@example.com",
        "to": "owner@example.com",
        "subject": "First",
        "date": "Mon, 1 Jan 2026 10:00:00 +0000",
        "snippet": "Hi there",
        "labels": ["INBOX", "UNREAD"],
    }
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(google.api_calls()[0][1]).query)
    assert query == {"q": ["is:unread"], "maxResults": ["2"]}


def test_search_of_nothing_is_empty(gmail, google):
    google.answer("GET", "messages", body={"resultSizeEstimate": 0})

    assert gmail.search("from:nobody", 10) == []


@pytest.mark.parametrize("count", [0, MAX_MESSAGES + 1])
def test_search_refuses_a_count_out_of_range(gmail, google, count):
    with pytest.raises(GmailError, match="max_results"):
        gmail.search("x", count)

    assert google.calls == []


def test_read_returns_the_plain_text_body_and_the_attachments(gmail, google):
    payload = {
        "mimeType": "multipart/mixed",
        "parts": [
            {"mimeType": "text/plain", "body": {"data": _b64("Dear owner,\nhello")}},
            {"mimeType": "text/html", "body": {"data": _b64("<p>ignored</p>")}},
            {"mimeType": "application/pdf", "filename": "bill.pdf", "body": {"size": 3}},
        ],
    }
    google.answer("GET", "messages/a1", body=_message("a1", payload=payload))

    message = gmail.read("a1")

    assert message["body"] == "Dear owner,\nhello"
    assert message["attachments"] == ["bill.pdf"]
    assert message["subject"] == "Hello"


def test_read_falls_back_to_the_text_of_the_html(gmail, google):
    html = "<html><style>p{}</style><p>Pay <b>now</b></p><script>x()</script></html>"
    payload = {"mimeType": "text/html", "body": {"data": _b64(html)}}
    google.answer("GET", "messages/a1", body=_message("a1", payload=payload))

    assert gmail.read("a1")["body"] == "Pay now"


def test_read_cuts_a_long_body(gmail, google):
    payload = {"mimeType": "text/plain", "body": {"data": _b64("x" * (MAX_BODY + 50))}}
    google.answer("GET", "messages/a1", body=_message("a1", payload=payload))

    body = gmail.read("a1")["body"]

    assert body.startswith("x" * MAX_BODY)
    assert body.endswith("[cut: 50 more characters]")


@pytest.mark.parametrize("bad", ["", "../send", "a b", "a/trash", "x" * 65, 7])
def test_a_message_id_that_is_not_one_is_refused(gmail, google, bad):
    with pytest.raises(GmailError, match="message ID"):
        gmail.read(bad)
    with pytest.raises(GmailError, match="message ID"):
        gmail.trash(bad)

    assert google.calls == []


def test_archive_removes_the_inbox_label(gmail, google):
    google.answer("POST", "messages/batchModify", status=204)

    gmail.archive(["a1", "b2"])

    method, url, _, data = google.api_calls()[0]
    assert (method, url) == ("POST", f"{API_URL}/messages/batchModify")
    assert json.loads(data) == {"ids": ["a1", "b2"], "addLabelIds": [], "removeLabelIds": ["INBOX"]}


def test_mark_read_removes_the_unread_label(gmail, google):
    google.answer("POST", "messages/batchModify", status=204)

    gmail.mark_read(["a1"])

    body = json.loads(google.api_calls()[0][3])
    assert body == {"ids": ["a1"], "addLabelIds": [], "removeLabelIds": ["UNREAD"]}


def test_label_puts_and_removes_user_labels(gmail, google):
    google.answer("POST", "messages/batchModify", status=204)

    gmail.label(["a1"], add=["Label_1"], remove=["Label_22"])

    body = json.loads(google.api_calls()[0][3])
    assert body == {"ids": ["a1"], "addLabelIds": ["Label_1"], "removeLabelIds": ["Label_22"]}


@pytest.mark.parametrize(
    ("add", "remove"),
    [
        (["TRASH"], []),
        (["SPAM"], []),
        (["INBOX"], []),
        (["SENT"], []),
        ([], ["TRASH"]),
        ([], ["SPAM"]),
        ([], ["INBOX"]),
        ([], ["DRAFT"]),
        (["CATEGORY_PROMOTIONS"], []),
        (["Label_x"], []),
        ([], []),
    ],
)
def test_label_never_touches_a_system_label(gmail, google, add, remove):
    with pytest.raises(GmailError, match="label"):
        gmail.label(["a1"], add=add, remove=remove)

    assert google.calls == []


@pytest.mark.parametrize("ids", [[], ["a1"] * (MAX_MESSAGES + 1), "a1", ["a1", "../x"]])
def test_a_change_needs_1_to_100_valid_message_ids(gmail, google, ids):
    with pytest.raises(GmailError, match="message"):
        gmail.archive(ids)

    assert google.calls == []


def test_labels_lists_the_labels(gmail, google):
    google.answer(
        "GET",
        "labels",
        body={"labels": [{"id": "INBOX", "name": "INBOX", "type": "system", "x": 1}]},
    )

    assert gmail.labels() == [{"id": "INBOX", "name": "INBOX", "type": "system"}]


def test_create_label_creates_a_visible_user_label(gmail, google):
    google.answer("POST", "labels", body={"id": "Label_9", "name": "Bills", "type": "user"})

    assert gmail.create_label(" Bills ") == {"id": "Label_9", "name": "Bills"}
    assert json.loads(google.api_calls()[0][3]) == {
        "name": "Bills",
        "labelListVisibility": "labelShow",
        "messageListVisibility": "show",
    }


@pytest.mark.parametrize("name", ["", "  ", "x" * 226, None])
def test_create_label_refuses_a_bad_name(gmail, google, name):
    with pytest.raises(GmailError, match="label name"):
        gmail.create_label(name)

    assert google.calls == []


def test_trash_moves_one_message_to_the_trash(gmail, google):
    google.answer("POST", "messages/a1/trash", body={"id": "a1", "labelIds": ["TRASH"]})

    gmail.trash("a1")

    assert [(m, u) for m, u, _, _ in google.api_calls()] == [
        ("POST", f"{API_URL}/messages/a1/trash")
    ]


def test_the_access_token_is_refreshed_once_and_kept_until_it_expires(gmail, google, clock):
    google.answer("GET", "labels", body={"labels": []})

    gmail.labels()
    gmail.labels()
    clock.now += 3600
    gmail.labels()

    tokens = [c for c in google.calls if c[1] == TOKEN_URL]
    assert len(tokens) == 2
    form = urllib.parse.parse_qs(tokens[0][3].decode())
    assert form == {
        "client_id": ["the-client-id"],
        "client_secret": [SECRET],
        "refresh_token": [REFRESH],
        "grant_type": ["refresh_token"],
    }
    assert google.api_calls()[0][2]["Authorization"] == f"Bearer {ACCESS}"


def test_a_refused_access_token_is_refreshed_and_the_request_tried_once_more(gmail, google):
    answers = iter([(401, {"error": {"message": "expired"}}), (200, {"labels": []})])
    google.answer("GET", "labels", body=lambda: next(answers))

    assert gmail.labels() == []
    assert len([c for c in google.calls if c[1] == TOKEN_URL]) == 2


def test_a_failed_refresh_never_shows_the_secrets(gmail, google):
    google.token_answer = (400, {"error": "invalid_grant", "error_description": "Token expired"})

    with pytest.raises(GmailError) as error:
        gmail.labels()

    text = str(error.value)
    assert "invalid_grant" in text
    assert SECRET not in text and REFRESH not in text


def test_an_api_error_is_a_gmail_error_without_the_token(gmail, google):
    google.answer("GET", "messages/a1", status=404, body={"error": {"message": "Not Found"}})

    with pytest.raises(GmailError, match="HTTP 404 Not Found") as error:
        gmail.read("a1")

    assert ACCESS not in str(error.value)


def test_a_network_failure_is_a_gmail_error(clock):
    def down(*args):
        raise OSError("connection refused")

    gmail = Gmail("id", SECRET, REFRESH, transport=down, clock=clock)

    with pytest.raises(GmailError, match="connection refused"):
        gmail.labels()
