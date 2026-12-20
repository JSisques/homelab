import json
import threading

import pytest
from conftest import gmail_message, press, text_message
from test_mcp import _call, _rpc

from hermes_gateway import gmail_tools, mcp
from hermes_gateway.gmail import MAX_MESSAGES, GmailError
from hermes_gateway.plans import MAX_PER_DAY, MAX_WAITING, TEST, PlanError

DIRECT = [
    "gmail_search",
    "gmail_read",
    "gmail_labels",
    "gmail_create_label",
    "gmail_label",
    "gmail_archive",
    "gmail_mark_read",
]


@pytest.fixture
def gateway(make_gateway, gmail):
    return make_gateway(kinds=(TEST, gmail_tools.trash_kind(gmail)))


@pytest.fixture
def server(gateway, gmail):
    httpd = mcp.server(gateway, "127.0.0.1", 0, tools=gmail_tools.tools(gmail))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


def _batch_modifies(google):
    return [json.loads(d) for m, u, _, d in google.api_calls() if u.endswith("/batchModify")]


def _trashed(google):
    return [u.split("/")[-2] for m, u, _, _ in google.api_calls() if u.endswith("/trash")]


def _messages(google, count, senders=("a@example.com",)):
    ids = [f"m{i}" for i in range(count)]
    for i, id_ in enumerate(ids):
        sender = senders[i % len(senders)]
        google.answer("GET", f"messages/{id_}", body=gmail_message(id_, f"Subject {i}", sender))
        google.answer("POST", f"messages/{id_}/trash", body={"id": id_})
    return ids


def test_hermes_sees_the_gmail_tools_and_none_that_sends_or_approves(server):
    names = [tool["name"] for tool in _rpc(server, "tools/list")["result"]["tools"]]

    assert names == ["propose_test_plan", "propose_gmail_trash_plan", *DIRECT, "plan_status"]


# AC3: no tool of the gateway sends, replies, drafts, forwards or deletes for good.
@pytest.mark.parametrize(
    "word", ["send", "reply", "forward", "draft", "delete", "untrash", "approve", "filter"]
)
def test_no_tool_sends_or_deletes(server, word):
    tools = _rpc(server, "tools/list")["result"]["tools"]

    assert [t["name"] for t in tools if word in t["name"]] == []


def test_every_direct_tool_refuses_undeclared_arguments(gmail):
    for tool in gmail_tools.tools(gmail):
        assert tool.input_schema["additionalProperties"] is False
        properties = set(tool.input_schema["properties"])
        assert set(tool.input_schema.get("required", [])) <= properties


# AC1: Hermes labels and archives messages through the gateway.
def test_hermes_labels_and_archives_through_the_gateway(server, google):
    google.answer("POST", "messages/batchModify", status=204)

    labelled = _call(
        server, "gmail_label", {"messages": ["a1", "b2"], "add": ["Label_3"], "remove": []}
    )
    archived = _call(server, "gmail_archive", {"messages": ["a1", "b2"]})
    read = _call(server, "gmail_mark_read", {"messages": ["a1"]})

    assert labelled["structuredContent"] == {"changed": 2}
    assert archived["structuredContent"] == {"archived": 2}
    assert read["structuredContent"] == {"marked_read": 1}
    assert _batch_modifies(google) == [
        {"ids": ["a1", "b2"], "addLabelIds": ["Label_3"], "removeLabelIds": []},
        {"ids": ["a1", "b2"], "addLabelIds": [], "removeLabelIds": ["INBOX"]},
        {"ids": ["a1"], "addLabelIds": [], "removeLabelIds": ["UNREAD"]},
    ]


def test_hermes_searches_reads_and_creates_labels(server, google):
    google.answer("GET", "messages", body={"messages": [{"id": "a1"}]})
    google.answer("GET", "messages/a1", body=gmail_message("a1", "Invoice"))
    google.answer("GET", "labels", body={"labels": [{"id": "Label_1", "name": "Bills"}]})
    google.answer("POST", "labels", body={"id": "Label_2", "name": "Trips"})

    found = _call(server, "gmail_search", {"query": "invoice"})["structuredContent"]
    message = _call(server, "gmail_read", {"message": "a1"})["structuredContent"]
    labels = _call(server, "gmail_labels", {})["structuredContent"]
    created = _call(server, "gmail_create_label", {"name": "Trips"})["structuredContent"]

    assert [m["subject"] for m in found["messages"]] == ["Invoice"]
    assert message["subject"] == "Invoice" and "body" in message
    assert labels == {"labels": [{"id": "Label_1", "name": "Bills", "type": None}]}
    assert created == {"id": "Label_2", "name": "Trips"}


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("gmail_archive", {"messages": ["a1"], "label": "TRASH"}),
        ("gmail_archive", {}),
        ("gmail_label", {"messages": ["a1"], "add": ["TRASH"], "remove": []}),
        ("gmail_label", {"messages": ["a1"], "add": [], "remove": ["SPAM"]}),
        ("gmail_read", {"message": "../send"}),
        ("gmail_search", {"query": "x", "max_results": MAX_MESSAGES + 1}),
        ("gmail_create_label", {"name": ""}),
    ],
)
def test_a_refused_gmail_call_is_a_tool_error_and_changes_nothing(server, google, name, arguments):
    result = _call(server, name, arguments)

    assert result["isError"] is True
    assert result["content"][0]["text"]
    assert google.api_calls() == []


def test_a_failure_of_gmail_is_a_tool_error_hermes_can_read(server, google):
    google.answer("POST", "messages/batchModify", status=403, body={"error": {"message": "No"}})

    result = _call(server, "gmail_archive", {"messages": ["a1"]})

    assert result["isError"] is True
    assert "HTTP 403 No" in result["content"][0]["text"]


# AC2: trashing a message waits for the owner's approval.
def test_trashing_waits_for_the_owners_approval(server, gateway, google, telegram):
    ids = _messages(google, 2)

    proposed = _call(server, "propose_gmail_trash_plan", {"messages": ids})
    gateway.on_update(text_message(1, "approve plan 1"))

    assert proposed["structuredContent"]["status"] == "waiting"
    assert _trashed(google) == []
    text = telegram.sent[0][1]
    assert "Move 2 messages to the trash" in text
    assert "a@example.com: Subject 0" in text and "a@example.com: Subject 1" in text

    gateway.on_update(press(2, "approve:1"))

    assert _trashed(google) == ids
    assert gateway.status("1")["status"] == "done"
    assert gateway.status("1")["result"] == "Moved 2 messages to the trash"


def test_a_rejected_trash_plan_trashes_nothing(server, gateway, google):
    ids = _messages(google, 1)

    _call(server, "propose_gmail_trash_plan", {"messages": ids})
    gateway.on_update(press(1, "reject:1"))

    assert _trashed(google) == []
    assert gateway.status("1")["status"] == "rejected"


def test_a_long_trash_plan_lists_the_first_messages_and_counts_the_rest(gmail, google):
    ids = _messages(google, MAX_MESSAGES, senders=("a@example.com", "b@example.com"))

    summary = gmail_tools.summarize_trash(gmail, {"messages": ids})

    lines = summary.splitlines()
    assert lines[0] == f"Move {MAX_MESSAGES} messages to the trash (Gmail keeps them 30 days):"
    assert len([line for line in lines if line.startswith("- ")]) == gmail_tools.LISTED
    assert lines[-1] == "And 80 more: 40 from a@example.com, 40 from b@example.com"


@pytest.mark.parametrize(
    "messages",
    [[], ["a1", "a1"], ["a1"] * (MAX_MESSAGES + 1), ["../send"], "a1", None],
)
def test_a_trash_plan_needs_1_to_100_distinct_message_ids(gateway, google, telegram, messages):
    with pytest.raises(PlanError):
        gateway.propose("gmail_trash", {"messages": messages})

    assert telegram.sent == []
    assert google.api_calls() == []


def test_a_trash_plan_refused_by_the_waiting_cap_reads_nothing_from_gmail(
    gateway, google, telegram
):
    ids = _messages(google, 3)
    for _ in range(MAX_WAITING):
        gateway.propose("test", {"description": "x"})

    with pytest.raises(PlanError, match="waiting"):
        gateway.propose("gmail_trash", {"messages": ids})

    assert google.api_calls() == []
    assert len(telegram.sent) == MAX_WAITING


def test_a_trash_plan_refused_by_the_daily_cap_reads_nothing_from_gmail(gateway, google, telegram):
    ids = _messages(google, 3)
    for n in range(1, MAX_PER_DAY + 1):
        gateway.propose("test", {"description": "x"})
        gateway.on_update(press(n, f"reject:{n}"))

    with pytest.raises(PlanError, match="a day"):
        gateway.propose("gmail_trash", {"messages": ids})

    assert google.api_calls() == []
    assert len(telegram.sent) == MAX_PER_DAY


def test_a_trash_plan_of_a_message_gmail_cannot_find_is_refused(gateway, google, telegram):
    with pytest.raises(PlanError, match="HTTP 404"):
        gateway.propose("gmail_trash", {"messages": ["nope"]})

    assert telegram.sent == []


def test_a_partly_failed_trash_plan_fails_and_names_what_failed(gateway, google):
    ids = _messages(google, 3)
    google.answer("POST", "messages/m1/trash", status=500, body={"error": {"message": "Boom"}})

    gateway.propose("gmail_trash", {"messages": ids})
    gateway.on_update(press(1, "approve:1"))

    status = gateway.status("1")
    assert status["status"] == "failed"
    assert "moved 2 of 3 messages to the trash" in status["result"]
    assert "m1: POST messages/m1/trash: HTTP 500 Boom" in status["result"]
    assert _trashed(google) == ids


# S6: a trash plan of long headers still fits one Telegram message, of at most 4096 characters.
def test_a_trash_plan_fits_one_telegram_message(make_gateway, gmail, google, telegram):
    ids = [f"m{i}" for i in range(MAX_MESSAGES)]
    for i, id_ in enumerate(ids):
        sender = f"{'F' * 300}{i % 9}@example.com"
        google.answer("GET", f"messages/{id_}", body=gmail_message(id_, "S" * 300, sender))
    gateway = make_gateway(kinds=(gmail_tools.trash_kind(gmail),))

    gateway.propose("gmail_trash", {"messages": ids})

    assert len(telegram.sent) == 1
    assert len(telegram.sent[0][1]) <= 4096


def test_a_trash_plan_with_many_failures_still_fits_one_telegram_message(gateway, google, telegram):
    ids = _messages(google, MAX_MESSAGES)
    for id_ in ids:
        google.answer(
            "POST", f"messages/{id_}/trash", status=500, body={"error": {"message": "x" * 200}}
        )

    gateway.propose("gmail_trash", {"messages": ids})
    gateway.on_update(press(1, "approve:1"))

    result = gateway.status("1")["result"]
    assert result.startswith(f"GmailError: moved 0 of {MAX_MESSAGES} messages to the trash")
    assert result.endswith(f"and {MAX_MESSAGES - gmail_tools.FAILURES_NAMED} more")
    assert len(telegram.edited[-1][2]) <= 4096


def _utf16(text):
    return len(text.encode("utf-16-le")) // 2


# S6: a failed trash plan of long headers still fits one Telegram message.
@pytest.mark.parametrize(
    ("status", "message"),
    [(429, "User-rate limit exceeded.  Retry after 2026-01-01T10:00:00.000Z"), (500, "x" * 300)],
)
def test_a_failed_trash_plan_of_long_headers_fits_one_telegram_message(
    make_gateway, gmail, google, telegram, status, message
):
    ids = [f"18c2f0a1b2c3{i:04d}" for i in range(MAX_MESSAGES)]
    for i, id_ in enumerate(ids):
        sender = (
            f"Newsletter {i % 7} Marketing <no-reply-{i % 7}@mail.a-very-long-domain.example.com>"
        )
        google.answer(
            "GET", f"messages/{id_}", body=gmail_message(id_, "Weekly digest " * 30, sender)
        )
        google.answer(
            "POST", f"messages/{id_}/trash", status=status, body={"error": {"message": message}}
        )
    gateway = make_gateway(kinds=(gmail_tools.trash_kind(gmail),))

    gateway.propose("gmail_trash", {"messages": ids})
    gateway.on_update(press(1, "approve:1"))

    assert gateway.status("1")["status"] == "failed"
    assert _utf16(telegram.edited[-1][2]) <= 4096


# Telegram counts UTF-16 units: a plan of emoji headers still reaches the owner whole.
def test_a_trash_plan_of_emoji_headers_fits_in_utf16_units(make_gateway, gmail, google, telegram):
    ids = [f"m{i}" for i in range(MAX_MESSAGES)]
    for i, id_ in enumerate(ids):
        sender = f"{'📣' * 200}{i % 9}"
        google.answer("GET", f"messages/{id_}", body=gmail_message(id_, "🎉" * 300, sender))
    gateway = make_gateway(kinds=(gmail_tools.trash_kind(gmail),))

    gateway.propose("gmail_trash", {"messages": ids})

    text = telegram.sent[0][1]
    assert _utf16(text) <= 4096
    assert text.splitlines()[-3].startswith("And ")
    assert "It is carried out only if you approve it here." in text


# A lone UTF-16 half in a header, which JSON allows, never breaks a proposal.
def test_a_header_with_a_lone_surrogate_is_still_proposed(make_gateway, gmail, google, telegram):
    google.answer("GET", "messages/a1", body=gmail_message("a1", "Hi \ud83d there"))
    gateway = make_gateway(kinds=(gmail_tools.trash_kind(gmail),))

    gateway.propose("gmail_trash", {"messages": ["a1"]})

    assert gateway.status("1")["status"] == "waiting"
    assert len(telegram.sent) == 1


class _UncheckedGmail:
    """A Gmail that checks nothing, so each tool must check its own arguments (#327)."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def record(*args):
            self.calls.append((name, args))
            return [] if name in ("search", "labels") else {}

        return record


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("gmail_search", {"query": None}),
        ("gmail_search", {"query": "x", "max_results": "20"}),
        ("gmail_search", {"query": "x", "max_results": True}),
        ("gmail_search", {"query": "x", "max_results": MAX_MESSAGES + 1}),
        ("gmail_read", {"message": None}),
        ("gmail_read", {"message": "../send"}),
        ("gmail_create_label", {"name": 3}),
        ("gmail_label", {"messages": None, "add": ["Label_1"]}),
        ("gmail_label", {"messages": 5, "add": ["Label_1"]}),
        ("gmail_label", {"messages": ["a1"], "add": "Label_1"}),
        ("gmail_label", {"messages": ["a1"], "add": [], "remove": [3]}),
        ("gmail_archive", {"messages": None}),
        ("gmail_archive", {"messages": 5}),
        ("gmail_archive", {"messages": []}),
        ("gmail_archive", {"messages": ["a1", None]}),
        ("gmail_mark_read", {"messages": None}),
        ("gmail_mark_read", {"messages": "a1"}),
        ("gmail_mark_read", {"messages": ["a"] * (MAX_MESSAGES + 1)}),
    ],
)
def test_each_tool_refuses_a_bad_argument_before_calling_gmail(name, arguments):
    gmail = _UncheckedGmail()
    tool = next(t for t in gmail_tools.tools(gmail) if t.name == name)

    with pytest.raises(GmailError):
        tool.call(arguments)
    assert gmail.calls == []


@pytest.mark.parametrize(
    ("name", "arguments", "answer", "call"),
    [
        ("gmail_search", {"query": "x"}, {"messages": []}, ("search", ("x", 20))),
        ("gmail_read", {"message": "a1"}, {}, ("read", ("a1",))),
        ("gmail_labels", {}, {"labels": []}, ("labels", ())),
        ("gmail_create_label", {"name": "Trips"}, {}, ("create_label", ("Trips",))),
        (
            "gmail_label",
            {"messages": ["a1", "b2"], "add": ["Label_1"]},
            {"changed": 2},
            ("label", (["a1", "b2"], ["Label_1"], [])),
        ),
        ("gmail_archive", {"messages": ["a1"]}, {"archived": 1}, ("archive", (["a1"],))),
        ("gmail_mark_read", {"messages": ["a1"]}, {"marked_read": 1}, ("mark_read", (["a1"],))),
    ],
)
def test_each_tool_passes_valid_arguments_to_gmail_unchanged(name, arguments, answer, call):
    gmail = _UncheckedGmail()
    tool = next(t for t in gmail_tools.tools(gmail) if t.name == name)

    assert tool.call(arguments) == answer
    assert gmail.calls == [call]
