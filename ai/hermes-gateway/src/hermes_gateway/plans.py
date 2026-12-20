"""The plans Hermes proposes, and the owner's approvals on the gateway's own bot (ADR-0095).

Hermes proposes a plan through the MCP server (mcp.py); the gateway sends it to
the owner's chat with two buttons, and carries it out only when the owner
presses Approve there. Nothing Hermes sends approves a plan: the MCP server
has no such tool, and the bot acts only on a button pressed in the owner's
chat, with a token Hermes never holds.

Every step of a plan is one JSON line in the log, which systemd sends to the
journal and Grafana Alloy to Loki: proposed, approved, rejected, expired, and
then done or failed with its result. The state file keeps every plan, the
count of each step and the offset of the next Telegram update; the metrics
file holds the heartbeat and those counts for Prometheus.
"""

import json
import logging
import os
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from hermes_gateway.telegram import TelegramError

DAY_SECONDS = 24 * 60 * 60
# An unanswered plan expires after this long, and is never carried out.
WAIT_SECONDS = DAY_SECONDS
# A finished plan is kept this long, for plan_status, and then forgotten.
KEEP_SECONDS = 30 * DAY_SECONDS
# A fooled Hermes may propose in a loop: the owner is never asked about more
# than MAX_WAITING plans at once, nor about more than MAX_PER_DAY a day, so it
# can neither flood the chat nor fill the 512 MiB LXC.
MAX_WAITING = 10
MAX_PER_DAY = 50
STEPS = ("proposed", "approved", "rejected", "expired", "done", "failed")
WAITING, APPROVED = "waiting", "approved"
# Telegram refuses a message longer than this, counted in UTF-16 units.
MAX_TEXT = 4096
# Every kind's summary must stay within this many UTF-16 units: the rest of
# MAX_TEXT holds the gateway's own lines, the plan number and the approval
# line, so a plan the owner reads is never cut by _fit. A longer summary is
# refused when proposed; a kind that may pass it shortens its own summary.
SUMMARY_BUDGET = 3500
_CUT = "\n[cut]"
CLOSED = "This plan is no longer open"

log = logging.getLogger("hermes_gateway")
# A failed call to Telegram, or a file that cannot be written, is logged and retried later.
_FAILURES = (TelegramError, OSError)


class PlanError(ValueError):
    """A proposal the gateway refuses, with a reason Hermes can read."""


@dataclass(frozen=True)
class Kind:
    """A kind of plan the gateway can carry out.

    `summarize` checks the arguments and returns the text the owner reads,
    raising PlanError when they are not valid. `carry_out` does the work and
    returns its result; any exception it raises makes the plan fail.
    """

    name: str
    description: str
    input_schema: dict
    summarize: Callable[[dict], str]
    carry_out: Callable[[dict], str]


MAX_DESCRIPTION = 1000


def _summarize_test(arguments: dict) -> str:
    description = arguments.get("description")
    if not isinstance(description, str) or not description.strip():
        raise PlanError("description must be a non-empty string")
    if len(description) > MAX_DESCRIPTION:
        raise PlanError(f"description must be at most {MAX_DESCRIPTION} characters")
    return f"A test plan, which changes nothing:\n{description.strip()}"


def _carry_out_test(arguments: dict) -> str:
    return "Nothing was changed: a test plan only checks the approvals"


# Lets the owner check the whole flow, approval, log and alerts, without
# touching anything. The Gmail plans are in gmail_tools.py.
TEST = Kind(
    name="test",
    description=(
        "Proposes a test plan that changes nothing. The owner approves or rejects it on the "
        "gateway's own Telegram bot; it is carried out only then. Use it only when the owner "
        "asks to test the approvals."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "description": {
                "type": "string",
                "description": "What the owner should read about this test",
                "maxLength": MAX_DESCRIPTION,
            }
        },
        "required": ["description"],
        "additionalProperties": False,
    },
    summarize=_summarize_test,
    carry_out=_carry_out_test,
)


def utf16_length(text: str) -> int:
    # surrogatepass: a lone half of a pair, which JSON allows, counts as one unit.
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _fit(text: str) -> str:
    """The text, cut so Telegram takes it: an edit refused for its length would
    leave a finished plan's buttons in the owner's chat."""
    if utf16_length(text) <= MAX_TEXT:
        return text
    end = MAX_TEXT - len(_CUT)
    while utf16_length(text[:end]) > MAX_TEXT - len(_CUT):
        end -= 1
    return text[:end] + _CUT


def _write_atomically(path: Path, text: str) -> None:
    """Replaces the file at once, so no reader sees half of it."""
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        Path(temporary).chmod(0o644)
        Path(temporary).replace(path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


class Gateway:
    """The plans and the bot. Every public method takes the lock: the MCP server's
    threads and the bot's loop share them.

    The lock is held through the calls to Telegram, so a slow Telegram, each
    call at most 10 seconds, also slows the MCP server. That is deliberate:
    it is what makes a plan sent once and carried out once."""

    def __init__(
        self,
        telegram,
        owner_chat_id: int,
        state_path: Path,
        metrics_path: Path,
        kinds: Sequence[Kind] = (TEST,),
        clock: Callable[[], float] = time.time,
    ):
        self._telegram = telegram
        self._owner = owner_chat_id
        self._state_path = state_path
        self._metrics_path = metrics_path
        self._kinds = {kind.name: kind for kind in kinds}
        self._clock = clock
        self._lock = threading.RLock()
        # Proposals between their check of the caps and their record: each
        # holds a place, so concurrent proposals cannot all take the last one.
        self._proposing = 0
        try:
            state = json.loads(state_path.read_text())
        except FileNotFoundError:
            state = {}
        except ValueError as error:
            # Starting empty loses only open plans, which Hermes can propose again.
            log.error("unreadable state in %s, starting empty: %s", state_path, error)
            state = {}
        self._offset: int = state.get("offset", 0)
        self._next_id: int = state.get("next_id", 1)
        self._plans: dict[str, dict] = state.get("plans", {})
        counts = state.get("counts", {})
        self._counts: dict[str, int] = {step: counts.get(step, 0) for step in STEPS}
        # A plan approved but not finished when the gateway stopped is never
        # carried out again: whatever it did may be half done, so it fails.
        interrupted = [p for p in self._plans.items() if p[1]["status"] == APPROVED]
        for plan_id, plan in interrupted:
            self._finish(plan_id, plan, "failed", "The gateway stopped while carrying it out")
        if interrupted:
            self._save()

    @property
    def offset(self) -> int:
        """The ID of the next Telegram update to ask for."""
        return self._offset

    @property
    def kinds(self) -> list[Kind]:
        return list(self._kinds.values())

    def _save(self) -> None:
        state = {
            "offset": self._offset,
            "next_id": self._next_id,
            "plans": self._plans,
            "counts": self._counts,
        }
        _write_atomically(self._state_path, json.dumps(state, indent=2, sort_keys=True) + "\n")

    def _step(self, plan_id: str, plan: dict, step: str, **fields) -> None:
        """Counts a step and logs it as one JSON line, the action log in Loki."""
        self._counts[step] += 1
        line = {"step": step, "plan": plan_id, "kind": plan["kind"], **fields}
        log.info("%s", json.dumps(line, sort_keys=True))

    def propose(self, kind_name: str, arguments: dict) -> dict:
        """Records a plan and asks the owner about it. Raises PlanError if it is not valid."""
        kind = self._kinds.get(kind_name)
        if kind is None:
            raise PlanError(f"no kind of plan named {kind_name!r}")
        # Only what the kind declares is kept: anything else could fill the state.
        unknown = sorted(set(arguments) - set(kind.input_schema.get("properties", {})))
        if unknown:
            raise PlanError(f"unknown argument {', '.join(unknown)}")
        # The caps come before the summary, which may read Gmail: a plan they
        # refuse must cost nothing, however often a fooled Hermes proposes it.
        with self._lock:
            self._check_caps()
            self._proposing += 1
        try:
            # Outside the lock: a summary may read Gmail, and the bot must not wait for it.
            summary = kind.summarize(arguments)
            if utf16_length(summary) > SUMMARY_BUDGET:
                raise PlanError(
                    f"the summary of this plan is longer than {SUMMARY_BUDGET} UTF-16 units: "
                    "propose a smaller plan"
                )
        except BaseException:
            with self._lock:
                self._proposing -= 1
            raise
        with self._lock:
            # The place is given back and the caps checked again in the block that
            # records the plan, so no other proposal can take it in between.
            self._proposing -= 1
            now = self._check_caps()
            plan_id = str(self._next_id)
            plan = {
                "kind": kind.name,
                "arguments": arguments,
                "summary": summary,
                "status": WAITING,
                "proposed": now,
                "message_id": None,
                "result": None,
            }
            # Saved before the owner is asked: a plan the gateway could not
            # keep is never sent, and its number is not used up.
            self._plans[plan_id] = plan
            self._next_id += 1
            try:
                self._save()
            except OSError:
                del self._plans[plan_id]
                self._next_id -= 1
                raise
            self._step(plan_id, plan, "proposed", summary=summary)
            self._ask(plan_id, plan)
            self._save()
            return self._view(plan_id, plan)

    def _check_caps(self) -> float:
        """Raises PlanError when no more plans may be proposed now, counting the
        proposals still being summarized. Returns the time it checked at."""
        now = self._clock()
        plans = self._plans.values()
        waiting = sum(plan["status"] == WAITING for plan in plans) + self._proposing
        if waiting >= MAX_WAITING:
            raise PlanError(
                f"{MAX_WAITING} plans are already waiting for the owner: wait for answers"
            )
        today = sum(plan["proposed"] + DAY_SECONDS > now for plan in plans) + self._proposing
        if today >= MAX_PER_DAY:
            raise PlanError(f"at most {MAX_PER_DAY} plans a day: try again later")
        return now

    def _ask(self, plan_id: str, plan: dict) -> None:
        """Sends the plan to the owner's chat; on failure the next tick tries again."""
        text = (
            f"Hermes proposes plan {plan_id}:\n\n{plan['summary']}\n\n"
            "It is carried out only if you approve it here."
        )
        buttons = [
            {"text": "Approve", "callback_data": f"approve:{plan_id}"},
            {"text": "Reject", "callback_data": f"reject:{plan_id}"},
        ]
        try:
            plan["message_id"] = self._telegram.send_message(self._owner, _fit(text), buttons)
        except _FAILURES as error:
            log.warning("could not send plan %s to the owner, retrying later: %s", plan_id, error)

    def status(self, plan_id: str) -> dict:
        """What Hermes may know of a plan: its kind, status and result."""
        with self._lock:
            plan = self._plans.get(plan_id)
            if plan is None:
                raise PlanError(f"no plan {plan_id!r}")
            return self._view(plan_id, plan)

    @staticmethod
    def _view(plan_id: str, plan: dict) -> dict:
        return {
            "plan": plan_id,
            "kind": plan["kind"],
            "status": plan["status"],
            "result": plan["result"],
        }

    def on_update(self, update: dict) -> None:
        """Handles one Telegram update. Only a button pressed by the owner in its chat acts."""
        with self._lock:
            self._offset = max(self._offset, update.get("update_id", -1) + 1)
            callback = update.get("callback_query")
            message = (callback.get("message") if callback else update.get("message")) or {}
            chat = message.get("chat", {}).get("id")
            sender = (callback or message).get("from", {}).get("id")
            if chat != self._owner or sender != self._owner:
                log.warning("ignored update from chat=%s user=%s", chat, sender)
            elif callback:
                self._answer(callback)
            self._save()

    def _answer(self, callback: dict) -> None:
        action, _, plan_id = callback.get("data", "").partition(":")
        plan = self._plans.get(plan_id)
        # A button acts only on the plan of its own message: after a lost or
        # restored state the numbers start again, and an old message's button
        # must never approve a new plan the owner has not read.
        pressed_on = (callback.get("message") or {}).get("message_id")
        if (
            action not in ("approve", "reject")
            or plan is None
            or plan["status"] != WAITING
            or plan["message_id"] is None
            or pressed_on != plan["message_id"]
        ):
            self._reply(callback, CLOSED)
            return
        if action == "reject":
            self._finish(plan_id, plan, "rejected", None)
            text, answer = f"Rejected plan {plan_id}:\n\n{plan['summary']}", "Rejected"
        else:
            plan["status"] = APPROVED
            self._step(plan_id, plan, "approved")
            # Saved before carrying it out: a crash now leaves it approved, and
            # the next start fails it instead of carrying it out twice.
            self._save()
            kind = self._kinds.get(plan["kind"])
            try:
                if kind is None:
                    raise PlanError(f"the gateway no longer carries out plans of {plan['kind']}")
                result, step = kind.carry_out(plan["arguments"]), "done"
            # Any failure of a plan is its result, never a crash of the gateway.
            except Exception as error:
                result, step = f"{type(error).__name__}: {error}", "failed"
            self._finish(plan_id, plan, step, result)
            outcome = "Carried out" if step == "done" else "Failed"
            text = f"{outcome} plan {plan_id}:\n\n{plan['summary']}\n\n{result}"
            answer = outcome
        try:
            if plan["message_id"] is not None:
                self._telegram.edit_message(self._owner, plan["message_id"], _fit(text))
        except _FAILURES as error:
            log.warning("could not edit the message of plan %s: %s", plan_id, error)
        self._reply(callback, answer)

    def _finish(self, plan_id: str, plan: dict, step: str, result: str | None) -> None:
        plan["status"] = step
        plan["result"] = result
        plan["finished"] = self._clock()
        fields = {"result": result} if result is not None else {}
        self._step(plan_id, plan, step, **fields)

    def _reply(self, callback: dict, text: str) -> None:
        try:
            self._telegram.answer_callback(callback["id"], text)
        except _FAILURES as error:
            log.warning("could not answer a button press: %s", error)

    def tick(self, alive: bool = True) -> None:
        """Expires unanswered plans, asks again about unsent ones, forgets old ones,
        and writes the metrics, with the heartbeat only while the gateway is `alive`."""
        with self._lock:
            now = self._clock()
            changed = False
            for plan_id, plan in list(self._plans.items()):
                if plan["status"] == WAITING and plan["proposed"] + WAIT_SECONDS <= now:
                    self._finish(plan_id, plan, "expired", None)
                    self._edit(plan_id, plan, f"Expired plan {plan_id}, never carried out")
                    changed = True
                elif plan["status"] == WAITING and plan["message_id"] is None:
                    self._ask(plan_id, plan)
                    changed |= plan["message_id"] is not None
                elif plan.get("finished", now) + KEEP_SECONDS <= now:
                    del self._plans[plan_id]
                    changed = True
            if changed:
                self._save()
            self._write_metrics(now if alive else None)

    def _edit(self, plan_id: str, plan: dict, text: str) -> None:
        if plan["message_id"] is None:
            return
        try:
            self._telegram.edit_message(self._owner, plan["message_id"], _fit(text))
        except _FAILURES as error:
            log.warning("could not edit the message of plan %s: %s", plan_id, error)

    def _write_metrics(self, heartbeat: float | None) -> None:
        lines = []
        if heartbeat is not None:
            lines += [
                "# HELP hermes_gateway_heartbeat_timestamp_seconds When the gateway was alive.",
                "# TYPE hermes_gateway_heartbeat_timestamp_seconds gauge",
                f"hermes_gateway_heartbeat_timestamp_seconds {heartbeat:.0f}",
            ]
        lines += [
            "# HELP hermes_gateway_plan_steps_total Steps of the plans, by step.",
            "# TYPE hermes_gateway_plan_steps_total counter",
            *(f'hermes_gateway_plan_steps_total{{step="{s}"}} {self._counts[s]}' for s in STEPS),
        ]
        try:
            _write_atomically(self._metrics_path, "\n".join(lines) + "\n")
        except OSError as error:
            log.error("could not write %s: %s", self._metrics_path, error)
