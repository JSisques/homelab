import logging

from conftest import BOT, OWNER, STRANGER, EmptyReviewQueue, at

from smith_daemon.daemon import Daemon, LogNotifier
from smith_daemon.model import Event

R = "JSisques/skills"


class Rec:
    def __init__(self):
        self.runs = []

    def run(self, issue, prompt):
        self.runs.append(issue.number)
        return False


def d(gh, w):
    return Daemon(gh, OWNER, w, EmptyReviewQueue(), LogNotifier())


def test_owner_approved_working_continues(github):
    github.add_issue(1, labels=("smith:working",))
    w = Rec()
    d(github, w).run_once()
    d(github, w).run_once()
    assert w.runs == [1, 1] and not github.writes


def test_taken_then_continues(github):
    github.add_issue(1)
    w = Rec()
    dd = d(github, w)
    dd.run_once()
    dd.run_once()
    assert w.runs == [1, 1]
    assert [x for x in github.writes if x[0] == "remove_label"] == []


def test_smith_removed_while_working_drops(github):
    github.add_issue(1, labels=("smith:working",))
    github._relabel(R, 1, frozenset({"smith:working"}))
    w = Rec()
    d(github, w).run_once()
    assert w.runs == [] and ("remove_label", R, 1, "smith:working") in github.writes
    assert not any(x[0] in ("comment",) for x in github.writes)


def test_stranger_working_dropped_and_next_owner_issue_taken(github):
    github.add_issue(1, labelled_by=STRANGER, labels=("smith:working",), created_at=0)
    github.add_issue(2, created_at=5)
    w = Rec()
    d(github, w).run_once()
    assert w.runs == [2]
    assert "smith:working" not in github.issues[(R, 1)].labels
    w2 = Rec()
    d(github, w2).run_once()
    assert w2.runs == [2]


def test_blocked_newer_than_smith_dropped(github):
    github.add_issue(1, labels=("smith:working", "smith:blocked"))
    github.add_event(R, 1, Event("labeled", BOT, at(3), "smith:blocked"))
    w = Rec()
    d(github, w).run_once()
    assert w.runs == []


def test_owner_reapplied_after_block_working_continues(github):
    github.add_issue(1, labels=("smith:working", "smith:blocked"))
    github.add_event(R, 1, Event("labeled", BOT, at(3), "smith:blocked"))
    github.add_event(R, 1, Event("labeled", OWNER, at(4), "smith"))
    w = Rec()
    d(github, w).run_once()
    assert w.runs == [1]


def test_foreign_edit_on_approved_working_still_blocks(github):
    github.add_issue(1, labels=("smith:working",))
    github.add_event(R, 1, Event("edited", STRANGER, at(2)))
    w = Rec()
    d(github, w).run_once()
    assert w.runs == [] and "smith:blocked" in github.issues[(R, 1)].labels


def test_serve_survives_unexpected_exception(github, caplog):
    caplog.set_level(logging.INFO)

    class Boom:
        def run(self, i, p):
            raise KeyError("x")

    slept = []
    github.add_issue(1)
    d(github, Boom()).serve(interval=7, sleep=slept.append, cycles=2)
    assert slept == [7, 7] and "cycle failed" in caplog.text
