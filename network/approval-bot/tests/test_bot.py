import json
import logging

import pytest

from approval_bot.bot import Bot

OWNER = 1001
SMITH = "smith"
HERMES = "hermes"
CLIENTS = (SMITH, HERMES)
STRANGER = 2002
DAY = 24 * 60 * 60


class FakeTelegram:
    def __init__(self):
        self.sent = []
        self.edited = []
        self.answered = []
        self.fail_sends = False

    def send_message(self, chat_id, text, buttons):
        if self.fail_sends:
            raise OSError("Telegram is unreachable")
        self.sent.append({"chat_id": chat_id, "text": text, "buttons": buttons})
        return len(self.sent)

    def edit_message(self, chat_id, message_id, text):
        self.edited.append({"chat_id": chat_id, "message_id": message_id, "text": text})

    def answer_callback(self, callback_id, text):
        self.answered.append({"id": callback_id, "text": text})


class Clock:
    def __init__(self):
        self.now = 1_764_590_000.0

    def __call__(self):
        return self.now


class Squid:
    def __init__(self):
        self.reconfigures = 0
        self.fail = False

    def reconfigure(self):
        if self.fail:
            raise OSError("squid -k reconfigure failed")
        self.reconfigures += 1


@pytest.fixture
def env(tmp_path):
    class Env:
        telegram = FakeTelegram()
        clock = Clock()
        squid = Squid()
        state = tmp_path / "state.json"
        lists = tmp_path
        allowlist = tmp_path / "temporary-smith.txt"

        def bot(self):
            return Bot(
                telegram=self.telegram,
                owner_chat_id=OWNER,
                state_path=self.state,
                lists_dir=self.lists,
                clients=CLIENTS,
                reconfigure=self.squid.reconfigure,
                clock=self.clock,
            )

        def listed(self, client=SMITH):
            return (self.lists / f"temporary-{client}.txt").read_text().split()

    e = Env()
    e.allowlist.write_text("")
    return e


def callback(chat_id, data, update_id=1, message_id=1, callback_id="cb"):
    return {
        "update_id": update_id,
        "callback_query": {
            "id": callback_id,
            "from": {"id": chat_id},
            "message": {"message_id": message_id, "chat": {"id": chat_id}},
            "data": data,
        },
    }


def approve_button(telegram, index=-1):
    return telegram.sent[index]["buttons"][0]["callback_data"]


def deny_button(telegram, index=-1):
    return telegram.sent[index]["buttons"][1]["callback_data"]


def test_a_denial_sends_the_owner_the_domain_once(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_denial(SMITH, "example.com")

    assert len(env.telegram.sent) == 1
    sent = env.telegram.sent[0]
    assert sent["chat_id"] == OWNER
    assert "example.com" in sent["text"]
    assert [b["text"] for b in sent["buttons"]] == ["Allow for 24 hours", "Deny"]
    assert env.listed() == []


def test_approval_from_the_owner_allows_the_domain_for_24_hours(env, caplog):
    caplog.set_level(logging.INFO)
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram), callback_id="yes"))

    assert env.listed() == ["example.com"]
    assert env.squid.reconfigures == 1
    assert env.telegram.answered == [{"id": "yes", "text": "Allowed for 24 hours"}]
    assert "example.com" in env.telegram.edited[0]["text"]
    assert "approved client=smith domain=example.com expires=2025-12-02T11:53:20Z" in caplog.text


@pytest.mark.parametrize("button", [approve_button, deny_button])
def test_a_reply_from_another_chat_changes_nothing(env, caplog, button):
    caplog.set_level(logging.INFO)
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")

    bot.on_update(callback(STRANGER, button(env.telegram)))

    assert env.listed() == []
    assert env.squid.reconfigures == 0
    assert env.telegram.edited == []
    assert env.telegram.answered == []
    assert "ignored update from chat=2002" in caplog.text
    # The request is still open: the owner can still answer it.
    bot.on_update(callback(OWNER, approve_button(env.telegram), update_id=2))
    assert env.listed() == ["example.com"]


def test_a_message_from_another_chat_changes_nothing(env, caplog):
    caplog.set_level(logging.INFO)
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update({"update_id": 5, "message": {"chat": {"id": STRANGER}, "text": "approve"}})

    assert env.listed() == []
    assert env.squid.reconfigures == 0
    assert len(env.telegram.sent) == 1
    assert "ignored update from chat=2002" in caplog.text


def test_a_denial_from_the_owner_closes_the_request(env, caplog):
    caplog.set_level(logging.INFO)
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update(callback(OWNER, deny_button(env.telegram)))

    assert env.listed() == []
    assert env.squid.reconfigures == 0
    assert env.telegram.answered[0]["text"] == "Denied"
    assert "refused client=smith domain=example.com" in caplog.text
    # A later denial asks again.
    bot.on_denial(SMITH, "example.com")
    assert len(env.telegram.sent) == 2


def test_an_answer_to_a_closed_request_changes_nothing(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    data = approve_button(env.telegram)
    bot.on_update(callback(OWNER, data, update_id=1))
    bot.on_update(callback(OWNER, data, update_id=2, callback_id="again"))
    bot.on_update(callback(OWNER, "approve:999", update_id=3, callback_id="unknown"))
    bot.on_update(callback(OWNER, "nonsense", update_id=4, callback_id="nonsense"))

    assert env.squid.reconfigures == 1
    assert env.telegram.answered[1:] == [
        {"id": "again", "text": "This request is no longer open"},
        {"id": "unknown", "text": "This request is no longer open"},
        {"id": "nonsense", "text": "This request is no longer open"},
    ]


def test_an_approved_domain_expires_after_24_hours(env, caplog):
    caplog.set_level(logging.INFO)
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram)))

    env.clock.now += DAY - 1
    bot.tick()
    assert env.listed() == ["example.com"]
    assert env.squid.reconfigures == 1

    env.clock.now += 1
    bot.tick()
    assert env.listed() == []
    assert env.squid.reconfigures == 2
    assert "expired client=smith domain=example.com" in caplog.text
    # Denied again, so the owner is asked again.
    bot.on_denial(SMITH, "example.com")
    assert len(env.telegram.sent) == 2


def test_each_domain_expires_on_its_own(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram)))
    env.clock.now += DAY - 10
    bot.on_denial(SMITH, "example.org")
    bot.on_update(callback(OWNER, approve_button(env.telegram), update_id=2))
    env.clock.now += 10
    bot.tick()
    assert env.listed() == ["example.org"]


def test_a_denial_of_an_approved_domain_asks_nothing(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram)))
    # A request Squid denied just before the reconfigure.
    bot.on_denial(SMITH, "example.com")
    assert len(env.telegram.sent) == 1


def test_an_unanswered_request_is_dropped_after_24_hours(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    env.clock.now += DAY
    bot.tick()
    bot.on_denial(SMITH, "example.com")
    assert len(env.telegram.sent) == 2


def test_a_failed_message_is_sent_again_on_the_next_denial(env):
    bot = env.bot()
    env.telegram.fail_sends = True
    bot.on_denial(SMITH, "example.com")
    env.telegram.fail_sends = False
    bot.on_denial(SMITH, "example.com")
    assert len(env.telegram.sent) == 1


def test_approvals_and_the_update_offset_survive_a_restart(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram), update_id=41))
    assert bot.offset == 42

    restarted = env.bot()
    assert restarted.offset == 42
    env.clock.now += DAY
    restarted.tick()
    assert env.listed() == []


def test_the_list_holds_only_approved_domains_from_the_start(env):
    # An entry the bot did not approve, such as one written by hand, has no
    # expiry, so it is removed.
    env.allowlist.write_text("by-hand.example\n")
    bot = env.bot()
    bot.tick()
    assert env.listed() == []
    assert env.squid.reconfigures == 1
    bot.tick()
    assert env.squid.reconfigures == 1


@pytest.mark.parametrize(
    "update",
    [
        # A button under a message sent inline, outside any chat.
        {
            "update_id": 1,
            "callback_query": {"id": "x", "inline_message_id": "z", "data": "approve:1"},
        },
        # The owner's chat ID as a string is not the owner's chat.
        {
            "update_id": 1,
            "callback_query": {
                "id": "x",
                "message": {"chat": {"id": str(OWNER)}},
                "data": "approve:1",
            },
        },
        # A button outside any chat next to a message from the owner's.
        {
            "update_id": 1,
            "message": {"chat": {"id": OWNER}, "text": "hi"},
            "callback_query": {"id": "x", "inline_message_id": "z", "data": "approve:1"},
        },
    ],
)
def test_a_button_outside_the_owners_chat_changes_nothing(env, update):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update(update)
    assert env.listed() == []
    assert env.squid.reconfigures == 0


def test_squid_is_reloaded_after_a_restart_that_followed_a_failed_reconfigure(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram)))
    env.clock.now += DAY
    env.squid.fail = True
    bot.tick()
    assert env.listed() == []

    # The list on disk already matches the state, but Squid may still hold
    # the expired domain: the restarted bot reloads it once.
    env.squid.fail = False
    reloads = env.squid.reconfigures
    env.bot().tick()
    assert env.squid.reconfigures == reloads + 1


def test_a_corrupt_state_empties_the_list(env, caplog):
    env.allowlist.write_text("example.com\n")
    env.state.write_text("{not json")
    bot = env.bot()
    bot.tick()
    assert env.listed() == []
    assert "state" in caplog.text


def test_a_failed_reconfigure_is_retried(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    env.squid.fail = True
    bot.on_update(callback(OWNER, approve_button(env.telegram)))
    assert env.listed() == ["example.com"]
    assert env.squid.reconfigures == 0

    env.squid.fail = False
    bot.tick()
    assert env.squid.reconfigures == 1
    bot.tick()
    assert env.squid.reconfigures == 1


def test_the_question_names_the_client_that_was_denied(env):
    bot = env.bot()
    bot.on_denial(HERMES, "example.com")
    assert "denied example.com to hermes" in env.telegram.sent[0]["text"]


def test_an_approval_opens_the_domain_to_its_client_alone(env, caplog):
    caplog.set_level(logging.INFO)
    bot = env.bot()
    bot.on_denial(HERMES, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram)))

    assert env.listed(HERMES) == ["example.com"]
    assert env.listed(SMITH) == []
    assert "approved client=hermes domain=example.com" in caplog.text


def test_each_client_is_asked_about_a_domain_on_its_own(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_denial(HERMES, "example.com")
    assert len(env.telegram.sent) == 2

    bot.on_update(callback(OWNER, approve_button(env.telegram, 0)))
    bot.on_denial(SMITH, "example.com")
    bot.on_denial(HERMES, "example.com")
    assert len(env.telegram.sent) == 2
    assert env.listed(SMITH) == ["example.com"]
    assert env.listed(HERMES) == []


def test_each_client_keeps_its_approvals_until_they_expire(env):
    bot = env.bot()
    bot.on_denial(SMITH, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram)))
    env.clock.now += DAY - 10
    bot.on_denial(HERMES, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram), update_id=2))

    env.clock.now += 10
    env.bot().tick()
    assert env.listed(SMITH) == []
    assert env.listed(HERMES) == ["example.com"]


def test_a_client_no_longer_configured_loses_its_approvals(env):
    bot = env.bot()
    bot.on_denial(HERMES, "example.com")
    bot.on_update(callback(OWNER, approve_button(env.telegram)))

    only_smith = Bot(
        telegram=env.telegram,
        owner_chat_id=OWNER,
        state_path=env.state,
        lists_dir=env.lists,
        clients=(SMITH,),
        reconfigure=env.squid.reconfigure,
        clock=env.clock,
    )
    only_smith.tick()
    assert env.listed(SMITH) == []
    assert json.loads(env.state.read_text())["approved"] == {SMITH: {}}


def test_the_state_of_a_single_list_belongs_to_the_first_client(env):
    # The state the bot kept before each client had its own list (#290).
    env.state.write_text(
        json.dumps(
            {
                "offset": 7,
                "next_id": 3,
                "approved": {"example.com": env.clock.now + 60},
                "requests": {
                    "2": {"domain": "example.org", "asked": env.clock.now, "message_id": 2}
                },
            }
        )
    )
    bot = env.bot()
    bot.tick()
    assert env.listed(SMITH) == ["example.com"]
    assert env.listed(HERMES) == []
    assert bot.offset == 7

    bot.on_update(callback(OWNER, "approve:2", update_id=7))
    assert env.listed(SMITH) == ["example.com", "example.org"]
