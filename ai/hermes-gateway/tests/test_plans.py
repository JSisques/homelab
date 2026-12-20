import json
import logging
import threading
import time

import pytest
from conftest import OWNER, press, text_message

from hermes_gateway import plans
from hermes_gateway.plans import (
    DAY_SECONDS,
    KEEP_SECONDS,
    MAX_PER_DAY,
    MAX_WAITING,
    STEPS,
    SUMMARY_BUDGET,
    WAIT_SECONDS,
    Kind,
    PlanError,
)

SPY_CALLS = []


def _spy_kind(fail=False):
    """A kind that records each time it is carried out."""

    def carry_out(arguments):
        SPY_CALLS.append(arguments)
        if fail:
            raise RuntimeError("the NAS said no")
        return "moved 3 files"

    return Kind(
        name="spy",
        description="A spy",
        input_schema={"type": "object", "properties": {"what": {"type": "string"}}},
        summarize=lambda arguments: f"Spy {arguments.get('what', '')}",
        carry_out=carry_out,
    )


@pytest.fixture(autouse=True)
def _clear_spy():
    SPY_CALLS.clear()


def _steps(caplog):
    """The JSON lines of the action log."""
    return [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.getMessage().startswith("{")
    ]


def test_a_proposed_plan_is_sent_to_the_owner_with_two_buttons(make_gateway, telegram):
    gateway = make_gateway()

    view = gateway.propose("test", {"description": "check the approvals"})

    assert view == {"plan": "1", "kind": "test", "status": "waiting", "result": None}
    [(chat, text, buttons, _)] = telegram.sent
    assert chat == OWNER
    assert "check the approvals" in text and "plan 1" in text
    assert [b["callback_data"] for b in buttons] == ["approve:1", "reject:1"]


# AC1: carried out only after the owner approves it on the gateway's bot.
def test_a_plan_is_carried_out_only_after_the_owner_approves_it(make_gateway, telegram):
    gateway = make_gateway(kinds=[_spy_kind()])
    gateway.propose("spy", {"what": "photos"})
    gateway.tick()
    assert SPY_CALLS == []

    gateway.on_update(press(10, "approve:1"))

    assert SPY_CALLS == [{"what": "photos"}]
    assert gateway.status("1") == {
        "plan": "1",
        "kind": "spy",
        "status": "done",
        "result": "moved 3 files",
    }
    assert telegram.answered == [("cb", "Carried out")]
    assert "moved 3 files" in telegram.edited[-1][2]


def test_a_rejected_plan_is_never_carried_out(make_gateway, telegram):
    gateway = make_gateway(kinds=[_spy_kind()])
    gateway.propose("spy", {})

    gateway.on_update(press(10, "reject:1"))
    gateway.on_update(press(11, "approve:1"))

    assert SPY_CALLS == []
    assert gateway.status("1")["status"] == "rejected"
    assert telegram.answered == [("cb", "Rejected"), ("cb", "This plan is no longer open")]


# AC2: an approval through Hermes's chat, or any other, is not an approval.
@pytest.mark.parametrize(
    "update",
    [
        text_message(10, "approve:1"),
        text_message(10, "/approve 1"),
        press(10, "approve:1", chat=999, user=999),
        press(10, "approve:1", chat=OWNER, user=999),
        press(10, "approve:1", chat=999, user=OWNER),
    ],
    ids=["text", "command", "other chat", "other user", "owner in another chat"],
)
def test_nothing_but_the_owners_button_approves(make_gateway, update):
    gateway = make_gateway(kinds=[_spy_kind()])
    gateway.propose("spy", {})

    gateway.on_update(update)

    assert SPY_CALLS == []
    assert gateway.status("1")["status"] == "waiting"


def test_a_button_of_another_message_does_not_approve(make_gateway, telegram, tmp_path):
    gateway = make_gateway(kinds=[_spy_kind()])
    old = gateway.propose("spy", {"what": "the plan the owner read"})
    old_message = telegram.sent[-1][3]
    # The state is lost, so the numbers start again.
    (tmp_path / "state.json").write_text("{not json")
    gateway = make_gateway(kinds=[_spy_kind()])
    new = gateway.propose("spy", {"what": "a different plan"})
    assert new["plan"] == old["plan"]

    gateway.on_update(press(1, f"approve:{new['plan']}", message_id=old_message))

    assert SPY_CALLS == []
    assert gateway.status(new["plan"])["status"] == "waiting"


def test_a_plan_never_sent_cannot_be_approved(make_gateway, telegram):
    gateway = make_gateway(kinds=[_spy_kind()])
    telegram.fail = True
    gateway.propose("spy", {})
    telegram.fail = False

    gateway.on_update(press(10, "approve:1"))

    assert SPY_CALLS == []
    assert gateway.status("1")["status"] == "waiting"


def test_a_plan_is_carried_out_once_even_if_approved_twice(make_gateway):
    gateway = make_gateway(kinds=[_spy_kind()])
    gateway.propose("spy", {})

    gateway.on_update(press(10, "approve:1"))
    gateway.on_update(press(11, "approve:1"))

    assert len(SPY_CALLS) == 1


def test_a_failure_is_the_plans_result(make_gateway, telegram):
    gateway = make_gateway(kinds=[_spy_kind(fail=True)])
    gateway.propose("spy", {})

    gateway.on_update(press(10, "approve:1"))

    assert gateway.status("1") == {
        "plan": "1",
        "kind": "spy",
        "status": "failed",
        "result": "RuntimeError: the NAS said no",
    }
    assert telegram.answered == [("cb", "Failed")]


# AC3: every step of a plan, with its result, in the action log.
def test_every_step_is_one_json_line(make_gateway, caplog):
    caplog.set_level(logging.INFO, logger="hermes_gateway")
    gateway = make_gateway(kinds=[_spy_kind(), _spy_kind(fail=True)])
    gateway.propose("spy", {"what": "a"})
    gateway.on_update(press(10, "approve:1"))
    gateway.propose("spy", {})
    gateway.on_update(press(11, "reject:2"))

    assert _steps(caplog) == [
        {"step": "proposed", "plan": "1", "kind": "spy", "summary": "Spy a"},
        {"step": "approved", "plan": "1", "kind": "spy"},
        {"step": "failed", "plan": "1", "kind": "spy", "result": "RuntimeError: the NAS said no"},
        {"step": "proposed", "plan": "2", "kind": "spy", "summary": "Spy "},
        {"step": "rejected", "plan": "2", "kind": "spy"},
    ]


def test_an_unanswered_plan_expires_and_is_never_carried_out(make_gateway, clock, caplog):
    caplog.set_level(logging.INFO, logger="hermes_gateway")
    gateway = make_gateway(kinds=[_spy_kind()])
    gateway.propose("spy", {})

    clock.now += WAIT_SECONDS
    gateway.tick()
    gateway.on_update(press(10, "approve:1"))

    assert SPY_CALLS == []
    assert gateway.status("1")["status"] == "expired"
    assert _steps(caplog)[-1] == {"step": "expired", "plan": "1", "kind": "spy"}


def test_a_plan_telegram_did_not_take_is_sent_again(make_gateway, telegram):
    gateway = make_gateway()
    telegram.fail = True
    gateway.propose("test", {"description": "x"})
    assert telegram.sent == []

    telegram.fail = False
    gateway.tick()

    assert len(telegram.sent) == 1


@pytest.mark.parametrize(
    ("kind", "arguments", "reason"),
    [
        ("gmail", {}, "no kind of plan"),
        ("test", {}, "description"),
        ("test", {"description": "  "}, "description"),
        ("test", {"description": 3}, "description"),
        ("test", {"description": "x" * 1001}, "at most 1000"),
    ],
)
def test_a_proposal_that_is_not_valid_is_refused_and_sent_nowhere(
    make_gateway, telegram, kind, arguments, reason
):
    gateway = make_gateway()

    with pytest.raises(PlanError, match=reason):
        gateway.propose(kind, arguments)

    assert telegram.sent == []


def test_the_test_plan_changes_nothing(make_gateway):
    gateway = make_gateway()
    gateway.propose("test", {"description": "x"})

    gateway.on_update(press(10, "approve:1"))

    assert gateway.status("1")["status"] == "done"
    assert "Nothing was changed" in gateway.status("1")["result"]


def test_plans_and_the_offset_outlive_a_restart(make_gateway):
    gateway = make_gateway(kinds=[_spy_kind()])
    gateway.propose("spy", {})
    gateway.on_update(text_message(41, "hi"))

    again = make_gateway(kinds=[_spy_kind()])
    again.on_update(press(42, "approve:1"))

    assert again.offset == 43
    assert again.status("1")["status"] == "done"


def test_a_plan_interrupted_by_a_restart_fails_instead_of_running_again(make_gateway, tmp_path):
    gateway = make_gateway(kinds=[_spy_kind()])
    gateway.propose("spy", {})
    state = json.loads((tmp_path / "state.json").read_text())
    state["plans"]["1"]["status"] = "approved"
    (tmp_path / "state.json").write_text(json.dumps(state))

    again = make_gateway(kinds=[_spy_kind()])

    assert SPY_CALLS == []
    assert again.status("1")["status"] == "failed"
    saved = json.loads((tmp_path / "state.json").read_text())
    assert saved["plans"]["1"]["status"] == "failed"


def test_an_unreadable_state_starts_empty(make_gateway, tmp_path):
    (tmp_path / "state.json").write_text("{not json")

    gateway = make_gateway()

    assert gateway.propose("test", {"description": "x"})["plan"] == "1"


def test_a_finished_plan_is_forgotten_after_30_days(make_gateway, clock):
    gateway = make_gateway()
    gateway.propose("test", {"description": "x"})
    gateway.on_update(press(10, "reject:1"))

    clock.now += KEEP_SECONDS
    gateway.tick()

    with pytest.raises(PlanError, match="no plan"):
        gateway.status("1")


def _metrics(tmp_path):
    lines = (tmp_path / "hermes-gateway.prom").read_text().splitlines()
    return dict(line.rsplit(" ", 1) for line in lines if not line.startswith("#"))


def test_the_metrics_hold_the_heartbeat_and_every_step(make_gateway, clock, tmp_path):
    gateway = make_gateway(kinds=[_spy_kind(fail=True)])
    gateway.propose("spy", {})
    gateway.on_update(press(10, "approve:1"))

    gateway.tick()

    metrics = _metrics(tmp_path)
    assert metrics["hermes_gateway_heartbeat_timestamp_seconds"] == f"{clock.now:.0f}"
    assert {
        step: metrics[f'hermes_gateway_plan_steps_total{{step="{step}"}}'] for step in STEPS
    } == {
        "proposed": "1",
        "approved": "1",
        "rejected": "0",
        "expired": "0",
        "done": "0",
        "failed": "1",
    }


def test_no_heartbeat_while_the_gateway_is_not_alive(make_gateway, tmp_path):
    gateway = make_gateway()

    gateway.tick(alive=False)

    metrics = _metrics(tmp_path)
    assert "hermes_gateway_heartbeat_timestamp_seconds" not in metrics
    assert metrics['hermes_gateway_plan_steps_total{step="failed"}'] == "0"


def test_the_counts_outlive_a_restart(make_gateway, tmp_path):
    gateway = make_gateway()
    gateway.propose("test", {"description": "x"})

    make_gateway().tick()

    assert _metrics(tmp_path)['hermes_gateway_plan_steps_total{step="proposed"}'] == "1"


# R1: a fooled Hermes can neither flood the owner nor fill the gateway.
def test_an_argument_the_kind_does_not_declare_is_refused(make_gateway, telegram):
    gateway = make_gateway()

    with pytest.raises(PlanError, match="unknown argument"):
        gateway.propose("test", {"description": "x", "extra": "y" * 60_000})

    assert telegram.sent == []


def test_at_most_10_plans_wait_for_the_owner_at_once(make_gateway, telegram):
    gateway = make_gateway()
    for _ in range(MAX_WAITING):
        gateway.propose("test", {"description": "x"})

    with pytest.raises(PlanError, match="waiting"):
        gateway.propose("test", {"description": "x"})
    gateway.on_update(press(10, "reject:1"))
    gateway.propose("test", {"description": "x"})

    assert len(telegram.sent) == MAX_WAITING + 1


def test_at_most_50_plans_a_day(make_gateway, clock):
    gateway = make_gateway()
    for n in range(1, MAX_PER_DAY + 1):
        gateway.propose("test", {"description": "x"})
        gateway.on_update(press(n, f"reject:{n}"))

    with pytest.raises(PlanError, match="a day"):
        gateway.propose("test", {"description": "x"})
    clock.now += DAY_SECONDS
    gateway.propose("test", {"description": "x"})


def test_two_concurrent_proposals_cannot_both_take_the_last_place(make_gateway, telegram):
    summarized, release = [], threading.Event()

    def summarize(arguments):
        summarized.append(arguments["what"])
        assert release.wait(5)
        return f"Slow {arguments['what']}"

    slow = Kind("slow", "A slow summary", {"properties": {"what": {}}}, summarize, str)
    gateway = make_gateway(kinds=[plans.TEST, slow])
    for _ in range(MAX_WAITING - 1):
        gateway.propose("test", {"description": "x"})
    first = threading.Thread(target=gateway.propose, args=("slow", {"what": "first"}), daemon=True)
    first.start()
    deadline = time.monotonic() + 5
    while not summarized:
        assert time.monotonic() < deadline, "the first proposal never reached its summary"
        time.sleep(0.01)

    try:
        with pytest.raises(PlanError, match="waiting"):
            gateway.propose("slow", {"what": "second"})
    finally:
        release.set()
        first.join(5)

    assert summarized == ["first"]
    assert len(telegram.sent) == MAX_WAITING


def test_a_refused_summary_frees_its_place(make_gateway, telegram):
    gateway = make_gateway()
    for _ in range(MAX_WAITING - 1):
        gateway.propose("test", {"description": "x"})

    with pytest.raises(PlanError):
        gateway.propose("test", {"description": ""})
    gateway.propose("test", {"description": "x"})

    assert len(telegram.sent) == MAX_WAITING


# R3: a state that cannot be written never carries a plan out twice.
def test_an_approval_that_cannot_be_saved_carries_nothing_out(make_gateway, monkeypatch):
    gateway = make_gateway(kinds=[_spy_kind()])
    gateway.propose("spy", {})

    def full_disk(path, text):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(plans, "_write_atomically", full_disk)
    with pytest.raises(OSError):
        gateway.on_update(press(10, "approve:1"))
    assert SPY_CALLS == []

    # The process dies and restarts; Telegram sends the press again.
    monkeypatch.undo()
    again = make_gateway(kinds=[_spy_kind()])
    again.on_update(press(10, "approve:1"))
    again.on_update(press(10, "approve:1"))

    assert len(SPY_CALLS) == 1
    assert again.status("1")["status"] == "done"


def test_a_proposal_that_cannot_be_saved_is_sent_nowhere(make_gateway, telegram, monkeypatch):
    gateway = make_gateway()

    def full_disk(path, text):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(plans, "_write_atomically", full_disk)
    with pytest.raises(OSError):
        gateway.propose("test", {"description": "x"})
    monkeypatch.undo()

    assert telegram.sent == []
    with pytest.raises(PlanError, match="no plan"):
        gateway.status("1")
    assert gateway.propose("test", {"description": "x"})["plan"] == "1"


APPROVAL_LINE = "It is carried out only if you approve it here."


# A summary at the budget reaches the owner whole, with the approval line.
def test_a_summary_at_the_budget_is_sent_whole(make_gateway, telegram):
    gateway = make_gateway(kinds=(_spy_kind(),))

    gateway.propose("spy", {"what": "x" * (SUMMARY_BUDGET - len("Spy "))})

    text = telegram.sent[0][1]
    assert text.endswith(APPROVAL_LINE)
    assert "[cut]" not in text


# A summary past the budget, counted in UTF-16 units as Telegram counts them,
# is refused: nothing is sent or recorded, and its place is given back.
@pytest.mark.parametrize(
    "what",
    ["x" * (SUMMARY_BUDGET - len("Spy ") + 1), "🎉" * ((SUMMARY_BUDGET - len("Spy ")) // 2 + 1)],
)
def test_a_summary_past_the_budget_is_refused_and_never_sent(
    make_gateway, telegram, tmp_path, what
):
    gateway = make_gateway(kinds=(_spy_kind(),))

    with pytest.raises(PlanError, match=f"longer than {SUMMARY_BUDGET} UTF-16 units"):
        gateway.propose("spy", {"what": what})

    assert telegram.sent == []
    assert not (tmp_path / "state.json").exists()
    gateway.tick()
    metrics = (tmp_path / "hermes-gateway.prom").read_text()
    assert 'hermes_gateway_plan_steps_total{step="proposed"} 0' in metrics
    for _ in range(MAX_WAITING):
        gateway.propose("spy", {"what": "ok"})
    assert gateway.status("1")["plan"] == "1"
