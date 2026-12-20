import pytest
from conftest import gmail_message, text_message

from hermes_gateway.__main__ import CHAT_ID, GMAIL, TOKEN, _parse_args, kinds, main, serve
from hermes_gateway.gmail import MAX_MESSAGES
from hermes_gateway.plans import MAX_DESCRIPTION, MAX_TEXT, SUMMARY_BUDGET, utf16_length
from hermes_gateway.telegram import TelegramError


def test_the_defaults_listen_on_8000_and_write_alloys_textfile():
    args = _parse_args([])
    assert args.listen == ("0.0.0.0", 8000)
    assert str(args.metrics).replace("\\", "/") == "/var/lib/alloy/textfile/hermes-gateway.prom"


def test_listen_takes_host_and_port():
    assert _parse_args(["--listen", "127.0.0.1:9000"]).listen == ("127.0.0.1", 9000)


@pytest.mark.parametrize("value", ["8000", "host:", ":8000", "host:0", "host:70000", "host:x"])
def test_a_malformed_address_is_refused(value):
    with pytest.raises(SystemExit):
        _parse_args(["--listen", value])


@pytest.mark.parametrize(
    "environment",
    [{}, {TOKEN: "1:x"}, {CHAT_ID: "1234"}, {TOKEN: "1:x", CHAT_ID: "owner"}],
)
def test_it_will_not_start_without_its_token_and_the_owners_chat(monkeypatch, environment):
    monkeypatch.delenv(TOKEN, raising=False)
    monkeypatch.delenv(CHAT_ID, raising=False)
    for key, value in environment.items():
        monkeypatch.setenv(key, value)

    assert main([]) == 1


class _Stop(Exception):
    pass


class _Telegram:
    """get_updates answers from a script: a list of updates, or an exception to raise."""

    def __init__(self, script):
        self.script = list(script)
        self.offsets = []

    def get_updates(self, offset, timeout):
        self.offsets.append(offset)
        if not self.script:
            raise _Stop
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def test_the_loop_waits_after_a_telegram_failure_and_goes_on(make_gateway, tmp_path):
    gateway = make_gateway()
    telegram = _Telegram([TelegramError("getUpdates: URLError: down"), [text_message(7, "hi")]])
    sleeps = []

    with pytest.raises(_Stop):
        serve(gateway, telegram, alive=lambda: True, poll=10, sleep=sleeps.append)

    assert sleeps == [10]
    assert telegram.offsets == [0, 0, 8]
    assert (
        "hermes_gateway_heartbeat_timestamp_seconds"
        in (tmp_path / "hermes-gateway.prom").read_text()
    )


def test_the_loop_stops_without_a_heartbeat_once_the_mcp_server_stops(make_gateway, tmp_path):
    gateway = make_gateway()
    telegram = _Telegram([[], []])
    alive = iter([True, False])

    assert serve(gateway, telegram, alive=lambda: next(alive), poll=10, sleep=lambda s: None) == 1

    assert len(telegram.offsets) == 1
    assert "heartbeat" not in (tmp_path / "hermes-gateway.prom").read_text()


@pytest.mark.parametrize("missing", GMAIL)
def test_it_will_not_start_without_the_gmail_client_and_refresh_token(monkeypatch, missing):
    monkeypatch.setenv(TOKEN, "1:x")
    monkeypatch.setenv(CHAT_ID, "1234")
    for key in GMAIL:
        monkeypatch.setenv(key, "set")
    monkeypatch.setenv(missing, "")

    assert main(["--listen", "127.0.0.1:1"]) == 1


def _longest_test(google):
    # Emoji count two UTF-16 units each: the longest description Telegram can see.
    return {"description": "🎉" * MAX_DESCRIPTION}


def _longest_gmail_trash(google):
    ids = [f"18c2f0a1b2c3{i:04d}" for i in range(MAX_MESSAGES)]
    for i, id_ in enumerate(ids):
        sender = f"{'📣' * 200} {i}"
        google.answer("GET", f"messages/{id_}", body=gmail_message(id_, "🎉" * 500, sender))
    return {"messages": ids}


# The longest input of each kind. A new kind fails the test below until it has one here.
LONGEST = {"test": _longest_test, "gmail_trash": _longest_gmail_trash}


def test_every_registered_kind_has_a_longest_input(gmail):
    assert sorted(kind.name for kind in kinds(gmail)) == sorted(LONGEST)


# Every kind the gateway registers, at its longest input, sends a plan the owner
# reads whole, with its approval line, never cut to fit Telegram.
@pytest.mark.parametrize("name", sorted(LONGEST))
def test_every_kind_at_its_longest_input_is_sent_whole(make_gateway, gmail, google, telegram, name):
    gateway = make_gateway(kinds=kinds(gmail))

    gateway.propose(name, LONGEST[name](google))

    text = telegram.sent[0][1]
    summary = text.split("\n\n", 1)[1].rsplit("\n\n", 1)[0]
    assert utf16_length(summary) <= SUMMARY_BUDGET
    assert utf16_length(text) <= MAX_TEXT
    assert text.endswith("It is carried out only if you approve it here.")
    assert "[cut]" not in text
