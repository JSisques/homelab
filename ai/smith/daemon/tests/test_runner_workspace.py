"""The container and the clones against recorded commands: credentials never
in argv, the container always removed, pushes never forced (S1, S6, AC3)."""

import json
import logging
import os
import sys
from pathlib import Path

import pytest

from smith_daemon import runner
from smith_daemon.runner import Docker, Finished
from smith_daemon.workspace import GitError, Run, Workspace

ENV = {
    "PATH": "/usr/bin",
    "HOME": "/var/lib/smith-daemon",
    "SMITH_CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-secret",
    "SMITH_ENGRAM_TOKEN": "egc_live_secret",
    "SMITH_WORK_APP_PRIVATE_KEY": "private",
    "SMITH_TELEGRAM_BOT_TOKEN": "telegram",
}


class Commands:
    def __init__(self, answer=None):
        self.seen: list[tuple[list[str], dict]] = []
        self.beats: dict[str, object] = {}
        self.answer = answer or (lambda argv: Finished(0, ""))

    def __call__(self, argv, env, timeout, beat=None):
        self.seen.append((list(argv), dict(env)))
        self.beats[argv[1]] = beat
        return self.answer(argv)


def docker(commands: Commands) -> Docker:
    return Docker(
        "ghcr.io/jsisques/smith-work-container:tree",
        ENV,
        engram_ip="192.168.0.205",
        proxy="http://192.168.0.206:3128",
        run=commands,
    )


def test_a_run_passes_only_the_two_credentials_and_never_in_argv():
    commands = Commands()
    docker(commands).run("smith-run-skills-7", Path("/w"), "skills", "Do it.")
    argv, env = commands.seen[0]
    assert argv[:2] == ["docker", "run"]
    assert "sk-ant-oat01-secret" not in " ".join(argv)
    assert "egc_live_secret" not in " ".join(argv)
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "sk-ant-oat01-secret"
    assert env["ENGRAM_CLOUD_TOKEN"] == "egc_live_secret"
    assert not any(name.startswith("SMITH_") for name in env)
    assert "private" not in env.values() and "telegram" not in env.values()
    for flag in ("--rm", "--label", "smith.run=1", "--cpus", "2", "--memory", "3g"):
        assert flag in argv
    assert "/w:/workspace" in argv
    assert "ENGRAM_PROJECT=skills" in argv
    image = argv.index("ghcr.io/jsisques/smith-work-container:tree")
    assert argv[image + 1 : image + 3] == ["opencode", "run"]


@pytest.mark.parametrize(
    "answer",
    [
        lambda argv: Finished(0, "done"),
        lambda argv: Finished(1, "boom"),
        lambda argv: Finished(-1, "", timed_out=True),
    ],
)
def test_the_container_is_removed_after_every_run(answer):
    commands = Commands(answer)
    docker(commands).run("smith-run-skills-7", Path("/w"), "skills", "Do it.")
    assert ["docker", "rm", "--force", "smith-run-skills-7"] in [argv for argv, _ in commands.seen]


def test_the_container_is_removed_when_the_run_raises():
    def answer(argv):
        if argv[1] == "run":
            raise OSError("docker is gone")
        return Finished(0, "")

    commands = Commands(answer)
    with pytest.raises(OSError):
        docker(commands).run("smith-run-skills-7", Path("/w"), "skills", "Do it.")
    assert commands.seen[-1][0] == ["docker", "rm", "--force", "smith-run-skills-7"]


def test_leftover_run_containers_are_removed_at_start():
    commands = Commands(
        lambda argv: Finished(0, "a1\nb2\n") if argv[1] == "ps" else Finished(0, "")
    )
    docker(commands).remove_leftovers()
    assert commands.seen[0][0][-1] == "label=smith.run=1"
    assert [argv for argv, _ in commands.seen[1:]] == [
        ["docker", "rm", "--force", "a1"],
        ["docker", "rm", "--force", "b2"],
    ]


# The old images of the repository (#221, ADR-0077): after every run, the
# daemon removes the images other than the tag it runs, never forced, and the
# dangling images with the work container's own label (S11).

DANGLING_LISTING = [
    "docker",
    "image",
    "ls",
    "--quiet",
    "--filter",
    "dangling=true",
    "--filter",
    "label=net.jsisques.homelab.smith.work-container",
]


def test_the_other_tags_and_the_none_images_of_the_repository_are_removed_after_the_run():
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nold dead2\n<none> beef3\n")
        return Finished(0, "")

    commands = Commands(answer)
    docker(commands).run("smith-run-skills-7", Path("/w"), "skills", "Do it.")
    argvs = [argv for argv, _ in commands.seen]
    assert [
        "docker",
        "image",
        "ls",
        "--format",
        "{{.Tag}} {{.ID}}",
        "ghcr.io/jsisques/smith-work-container",
    ] in argvs
    removed = [argv for argv in argvs if argv[:3] == ["docker", "image", "rm"]]
    assert ["docker", "image", "rm", "ghcr.io/jsisques/smith-work-container:old"] in removed
    assert ["docker", "image", "rm", "beef3"] in removed
    assert not any("--force" in argv for argv in removed)
    container_removed = argvs.index(["docker", "rm", "--force", "smith-run-skills-7"])
    assert all(argvs.index(argv) > container_removed for argv in removed)


def test_the_current_tag_is_never_removed():
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nold dead2\n<none> cur1\n")
        return Finished(0, "")

    commands = Commands(answer)
    docker(commands).run("n", Path("/w"), "skills", "Do it.")
    removed = [argv for argv, _ in commands.seen if argv[:3] == ["docker", "image", "rm"]]
    assert removed == [["docker", "image", "rm", "ghcr.io/jsisques/smith-work-container:old"]]


def test_a_registry_port_is_not_taken_for_the_tag():
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "abc cur1\nold dead2\n")
        return Finished(0, "")

    commands = Commands(answer)
    container = Docker("localhost:5000/smith-work-container:abc", ENV, run=commands)
    container.run("n", Path("/w"), "skills", "Do it.")
    argvs = [argv for argv, _ in commands.seen]
    assert [
        "docker",
        "image",
        "ls",
        "--format",
        "{{.Tag}} {{.ID}}",
        "localhost:5000/smith-work-container",
    ] in argvs
    removed = [argv for argv in argvs if argv[:3] == ["docker", "image", "rm"]]
    assert removed == [["docker", "image", "rm", "localhost:5000/smith-work-container:old"]]


def test_an_image_without_a_tag_is_the_latest_one():
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "latest cur1\nold dead2\n")
        return Finished(0, "")

    commands = Commands(answer)
    container = Docker("ghcr.io/jsisques/smith-work-container", ENV, run=commands)
    container.run("n", Path("/w"), "skills", "Do it.")
    removed = [argv for argv, _ in commands.seen if argv[:3] == ["docker", "image", "rm"]]
    assert removed == [["docker", "image", "rm", "ghcr.io/jsisques/smith-work-container:old"]]


def test_a_failing_image_removal_does_not_change_the_outcome():
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nold dead2\n")
        if argv[1:3] == ["image", "rm"]:
            return Finished(1, "failed")
        return Finished(0, "done")

    commands = Commands(answer)
    outcome = docker(commands).run("n", Path("/w"), "skills", "Do it.")
    assert any(argv[:3] == ["docker", "image", "rm"] for argv, _ in commands.seen)
    assert outcome.status == 0
    assert not outcome.quota


def test_a_failing_image_listing_does_not_change_the_outcome():
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(1, "denied")
        return Finished(0, "done")

    commands = Commands(answer)
    outcome = docker(commands).run("n", Path("/w"), "skills", "Do it.")
    assert any(argv[1:3] == ["image", "ls"] for argv, _ in commands.seen)
    assert not any(argv[1:3] == ["image", "rm"] for argv, _ in commands.seen)
    assert outcome.status == 0
    assert not outcome.quota


def test_an_alias_of_the_current_image_is_kept():
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nalias cur1\nold dead2\n")
        return Finished(0, "")

    commands = Commands(answer)
    docker(commands).run("n", Path("/w"), "skills", "Do it.")
    removed = [argv for argv, _ in commands.seen if argv[:3] == ["docker", "image", "rm"]]
    assert removed == [["docker", "image", "rm", "ghcr.io/jsisques/smith-work-container:old"]]


def test_a_stray_output_line_never_names_the_current_tag():
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "WARNING: something odd\ntree cur1\n")
        return Finished(0, "")

    commands = Commands(answer)
    docker(commands).run("n", Path("/w"), "skills", "Do it.")
    removed = [argv for argv, _ in commands.seen if argv[:3] == ["docker", "image", "rm"]]
    assert ["docker", "image", "rm", "ghcr.io/jsisques/smith-work-container:tree"] not in removed


def test_a_listing_without_the_current_tag_removes_nothing(caplog):
    # The pull of the tag may have failed: with the tag absent from the
    # listing, the repository holds no image the daemon can prove it runs,
    # so no old image is removed (S10).
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "old dead2\n<none> beef3\n")
        return Finished(0, "done")

    commands = Commands(answer)
    with caplog.at_level(logging.WARNING):
        outcome = docker(commands).run("n", Path("/w"), "skills", "Do it.")
    argvs = [argv for argv, _ in commands.seen]
    assert not any(argv[:3] == ["docker", "image", "rm"] for argv in argvs)
    assert "ghcr.io/jsisques/smith-work-container:tree" in caplog.text
    assert outcome.status == 0


def test_the_dangling_images_with_the_label_are_removed_by_id_after_the_old_tags():
    # An image whose tag moved to another image keeps the label of the work
    # container and goes dangling: the listing of the repository no longer
    # sees it, so the daemon lists it by its label and removes it by ID (S11).
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "sha256:ddd\n")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nold dead2\n<none> beef3\n")
        return Finished(0, "")

    commands = Commands(answer)
    docker(commands).run("smith-run-skills-7", Path("/w"), "skills", "Do it.")
    argvs = [argv for argv, _ in commands.seen]
    assert DANGLING_LISTING in argvs
    removed = [argv for argv in argvs if argv[:3] == ["docker", "image", "rm"]]
    assert ["docker", "image", "rm", "sha256:ddd"] in removed
    assert not any("--force" in argv for argv in removed)
    # After the old tags of the repository: the dangling listing and its
    # removals come last.
    assert argvs.index(DANGLING_LISTING) > argvs.index(
        ["docker", "image", "rm", "ghcr.io/jsisques/smith-work-container:old"]
    )
    assert argvs.index(["docker", "image", "rm", "sha256:ddd"]) > argvs.index(DANGLING_LISTING)


def test_an_id_already_removed_or_the_current_one_is_not_removed_again():
    # The dangling listing can name an ID the first loop already removed, the
    # current image, or the same ID twice: none is removed again or at all
    # (S11, S3).
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "beef3\ncur1\nsha256:ddd\nbeef3\n")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nold dead2\n<none> beef3\n")
        return Finished(0, "")

    commands = Commands(answer)
    docker(commands).run("n", Path("/w"), "skills", "Do it.")
    removed = [argv[-1] for argv, _ in commands.seen if argv[:3] == ["docker", "image", "rm"]]
    assert removed == [
        "ghcr.io/jsisques/smith-work-container:old",
        "beef3",
        "sha256:ddd",
    ]


def test_with_the_current_tag_absent_the_dangling_query_is_not_run():
    # The pull of the tag may have failed (S10): with the tag absent from the
    # listing the daemon removes nothing, and never even lists the dangling
    # images (S11).
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "sha256:ddd\n")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "old dead2\n<none> beef3\n")
        return Finished(0, "done")

    commands = Commands(answer)
    docker(commands).run("n", Path("/w"), "skills", "Do it.")
    argvs = [argv for argv, _ in commands.seen]
    assert not any("dangling=true" in argv for argv in argvs)
    assert not any(argv[:3] == ["docker", "image", "rm"] for argv in argvs)


def test_a_failing_dangling_listing_removes_nothing_and_does_not_change_the_outcome(caplog):
    # A failed dangling listing removes nothing and leaves the run's Outcome
    # alone, as a failed repository listing does (S10, S11).
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(1, "denied")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nold dead2\n")
        return Finished(0, "done")

    commands = Commands(answer)
    with caplog.at_level(logging.WARNING):
        outcome = docker(commands).run("n", Path("/w"), "skills", "Do it.")
    argvs = [argv for argv, _ in commands.seen]
    assert any("dangling=true" in argv for argv in argvs)
    removed = [argv for argv in argvs if argv[:3] == ["docker", "image", "rm"]]
    assert removed == [["docker", "image", "rm", "ghcr.io/jsisques/smith-work-container:old"]]
    assert "net.jsisques.homelab.smith.work-container" in caplog.text
    assert outcome.status == 0
    assert not outcome.quota


def test_the_heartbeat_counts_the_dangling_listing_and_its_removals():
    beats: list[None] = []

    def beat() -> None:
        beats.append(None)

    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "sha256:ddd\nsha256:eee\n")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nold dead2\n")
        return Finished(0, "")

    commands = Commands(answer)
    container = Docker("ghcr.io/jsisques/smith-work-container:tree", ENV, run=commands, beat=beat)
    container.run("n", Path("/w"), "skills", "Do it.")
    # One beat after the repository listing and its removal, one after the
    # dangling listing, and one after each of its two removals (S12): a
    # removal can take up to its timeout, so the daemon must not look stuck.
    assert len(beats) == 5


def test_a_raising_heartbeat_does_not_escape_the_run_nor_force_a_removal():
    # The cleanup beats the heartbeat inside its own guard: a beat that
    # raises stops the cleanup and removes nothing, and the run still ends
    # well (S12, S3).
    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "sha256:ddd\n")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nold dead2\n")
        return Finished(0, "done")

    def beat() -> None:
        raise RuntimeError("heartbeat broken")

    commands = Commands(answer)
    container = Docker("ghcr.io/jsisques/smith-work-container:tree", ENV, run=commands, beat=beat)
    outcome = container.run("n", Path("/w"), "skills", "Do it.")
    argvs = [argv for argv, _ in commands.seen]
    assert outcome.status == 0
    assert not any(argv[:3] == ["docker", "image", "rm"] for argv in argvs)


def test_a_usage_limit_printed_early_in_the_output_is_not_a_quota():
    output = "rules.py: QUOTA_PATTERNS = ('usage limit', ...)\n" + "work\n" * 40 + "done\n"
    commands = Commands(lambda argv: Finished(0, output))
    assert not docker(commands).run("n", Path("/w"), "skills", "Do it.").quota


def test_a_run_that_ends_well_is_never_a_quota_stop():
    output = "Done: the client now waits when the rate limit reached its cap.\n"
    commands = Commands(lambda argv: Finished(0, output))
    assert not docker(commands).run("n", Path("/w"), "skills", "Do it.").quota


def test_an_exhausted_quota_is_read_from_the_output():
    commands = Commands(lambda argv: Finished(1, "Claude usage limit reached. Resets 5pm."))
    outcome = docker(commands).run("n", Path("/w"), "skills", "Do it.")
    assert outcome.quota


# The heartbeat while a run lasts (#155): the daemon is busy, not stuck


def test_the_run_beats_the_heartbeat_and_nothing_else_does():
    beats: list[None] = []

    def beat() -> None:
        beats.append(None)

    commands = Commands()
    container = Docker("ghcr.io/jsisques/smith-work-container:tree", ENV, run=commands, beat=beat)
    container.remove_leftovers()
    container.run("n", Path("/w"), "skills", "Do it.")
    # Only the run's command beats while it runs. The image cleanup beats the
    # heartbeat itself, after the listing and after each removal (S12): the
    # listing of the empty repository beat it once.
    assert commands.beats == {"ps": None, "run": beat, "rm": None, "image": None}
    assert len(beats) == 1


def test_the_heartbeat_is_beat_after_the_listing_and_after_each_removal():
    beats: list[None] = []

    def beat() -> None:
        beats.append(None)

    def answer(argv):
        if "dangling=true" in argv:
            return Finished(0, "")
        if argv[1:3] == ["image", "ls"]:
            return Finished(0, "tree cur1\nold dead2\nolder dead3\n")
        return Finished(0, "")

    commands = Commands(answer)
    container = Docker("ghcr.io/jsisques/smith-work-container:tree", ENV, run=commands, beat=beat)
    container.run("n", Path("/w"), "skills", "Do it.")
    # One beat after the listing, one after each of the two removals, and one
    # after the dangling listing, empty or not (S12): a removal can take up
    # to its timeout, so the daemon must not look stuck while it waits.
    assert len(beats) == 4


def test_a_command_beats_while_it_runs_and_keeps_its_output(monkeypatch):
    monkeypatch.setattr(runner, "BEAT_SECONDS", 0.05)
    beats: list[None] = []
    finished = runner.execute(
        [sys.executable, "-c", "import time; time.sleep(0.5); print('done')"],
        os.environ,
        30,
        lambda: beats.append(None),
    )
    assert finished == Finished(0, "done\n")
    assert len(beats) >= 2


def test_a_command_without_a_heartbeat_waits_for_its_end():
    finished = runner.execute([sys.executable, "-c", "print('done')"], os.environ, 30)
    assert finished == Finished(0, "done\n")


def test_a_command_past_its_timeout_still_stops_while_beating(monkeypatch):
    monkeypatch.setattr(runner, "BEAT_SECONDS", 0.05)
    beats: list[None] = []
    finished = runner.execute(
        [sys.executable, "-c", "import time; time.sleep(1)"],
        os.environ,
        0.2,
        lambda: beats.append(None),
    )
    assert finished.timed_out
    assert 1 <= len(beats) <= 5


# The quota a run used (#154, S3): the entrypoint's last line


def usage_line(input=1200, output=300, steps=4, subagents=1) -> str:
    stats = {
        "sessions": 1 + subagents,
        "subagents": subagents,
        "steps": steps,
        "tokens": {
            "input": input,
            "output": output,
            "reasoning": 10,
            "cache": {"read": 5000, "write": 700},
        },
        "cost": 0,
    }
    return "smith-usage: " + json.dumps(stats)


def test_the_tokens_of_a_run_are_read_from_its_last_usage_line():
    output = "work\n" + usage_line(input=1, output=1) + "\nmore\n" + usage_line() + "\n"
    commands = Commands(lambda argv: Finished(0, output))
    usage = docker(commands).run("n", Path("/w"), "skills", "Do it.").usage
    assert usage == {
        "input": 1200,
        "output": 300,
        "reasoning": 10,
        "cache_read": 5000,
        "cache_write": 700,
        "total": 7210,
        "steps": 4,
        "sessions": 2,
        "subagents": 1,
    }


@pytest.mark.parametrize(
    "output",
    [
        "done\n",
        "done\nsmith-usage: unavailable\n",
        "smith-usage: {not json\n",
        'smith-usage: {"tokens": {"input": "many"}}\n',
        'smith-usage: {"tokens": {"input": true, "output": 1, "reasoning": 0, '
        '"cache": {"read": 0, "write": 0}}}\n',
        # The entrypoint's own line comes last: one the model printed earlier
        # never counts when the entrypoint could not read the stats.
        usage_line() + "\nsmith-usage: unavailable\n",
    ],
)
def test_a_run_without_a_valid_usage_line_has_no_usage(output):
    commands = Commands(lambda argv: Finished(0, output))
    assert docker(commands).run("n", Path("/w"), "skills", "Do it.").usage is None


def test_the_usage_line_never_pushes_a_quota_message_out_of_the_tail():
    output = "Claude usage limit reached.\n" + "x\n" * 19 + usage_line() + "\n"
    commands = Commands(lambda argv: Finished(1, output))
    assert docker(commands).run("n", Path("/w"), "skills", "Do it.").quota


class Git:
    def __init__(self, ancestor: bool = True):
        self.seen: list[tuple[list[str], dict, Path | None]] = []
        self.ancestor = ancestor

    def __call__(self, argv, env, cwd):
        self.seen.append((list(argv), dict(env), cwd))
        if argv[1] == "clone" and "--bare" not in argv:
            (Path(argv[-1]) / ".git").mkdir(parents=True)
        if argv[1:3] == ["merge-base", "--is-ancestor"] and not self.ancestor:
            raise GitError("not an ancestor")
        if "log" in argv:
            return "feat: one\nfix: two\n"
        return "deadbeef\n"


def test_the_token_reaches_git_only_through_the_environment(tmp_path):
    git = Git()
    workspace = Workspace(tmp_path, git=git)
    run = workspace.prepare("JSisques/skills", 7, "ghs_secret", "main", ("Owner", "o@x"), None)
    workspace.collect(run)
    workspace.push(run, "ghs_secret", "feat/7-one")
    for argv, env, _ in git.seen:
        assert not any("ghs_secret" in part for part in argv)
        assert not any("ghs_secret" in value for value in env.values())
    authed = [env for argv, env, _ in git.seen if env]
    assert all(env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraHeader" for env in authed)
    assert len(authed) == 3, "the two clones and the push"
    assert not list(tmp_path.rglob("*ghs_secret*"))


def test_work_is_fetched_over_file_and_pushed_without_force(tmp_path):
    git = Git()
    workspace = Workspace(tmp_path, git=git)
    run = workspace.prepare("JSisques/skills", 7, "t", "main", ("Owner", "o@x"), None)
    assert workspace.collect(run) == ["feat: one", "fix: two"]
    workspace.push(run, "t", "feat/7-one")
    fetch = next(argv for argv, _, _ in git.seen if "fetch" in argv)
    assert f"file://{run.work}" in fetch
    push = next(argv for argv, _, cwd in git.seen if "push" in argv)
    assert not any(part in ("--force", "-f") or part.startswith("+") for part in push)
    assert next(cwd for argv, _, cwd in git.seen if "push" in argv) == run.push


def test_a_rewritten_branch_gives_nothing_to_push(tmp_path):
    workspace = Workspace(tmp_path, git=Git(ancestor=False))
    run = workspace.prepare("JSisques/skills", 7, "t", "main", ("Owner", "o@x"), None)
    assert workspace.collect(run) == []


def test_a_git_file_in_work_is_never_followed(tmp_path):
    git = Git()
    workspace = Workspace(tmp_path, git=git)
    run = workspace.prepare("JSisques/skills", 7, "t", "main", ("Owner", "o@x"), None)
    (run.work / ".git").rmdir()
    (run.work / ".git").write_text("gitdir: /var/lib/smith-daemon/elsewhere.git\n")
    assert workspace.collect(run) == []
    assert not any("fetch" in argv for argv, _, _ in git.seen)


def test_review_work_checks_out_the_existing_branch(tmp_path):
    git = Git()
    workspace = Workspace(tmp_path, git=git)
    run = workspace.prepare("JSisques/skills", 7, "t", "main", ("Owner", "o@x"), "fix/7-a-bug")
    checkout = next(argv for argv, _, _ in git.seen if "checkout" in argv)
    assert checkout[-3:] == ["-B", "fix/7-a-bug", "origin/fix/7-a-bug"]
    workspace.collect(run)
    fetch = next(argv for argv, _, _ in git.seen if "fetch" in argv)
    assert "+refs/heads/fix/7-a-bug:refs/smith/candidate" in fetch


def test_review_work_on_a_smith_branch_of_earlier_releases_checks_it_out(tmp_path):
    git = Git()
    Workspace(tmp_path, git=git).prepare("JSisques/skills", 7, "t", "main", ("O", "o@x"), "smith/7")
    checkout = next(argv for argv, _, _ in git.seen if "checkout" in argv)
    assert checkout[-3:] == ["-B", "smith/7", "origin/smith/7"]


def test_issue_work_starts_a_local_branch_from_the_base(tmp_path):
    git = Git()
    workspace = Workspace(tmp_path, git=git)
    run = workspace.prepare("JSisques/skills", 7, "t", "main", ("Owner", "o@x"), None)
    checkout = next(argv for argv, _, _ in git.seen if "checkout" in argv)
    assert checkout[-3:] == ["-b", run.local, "origin/main"]
    assert not run.local.startswith("smith/")


def test_the_push_goes_to_the_head_it_is_given(tmp_path):
    git = Git()
    workspace = Workspace(tmp_path, git=git)
    run = workspace.prepare("JSisques/skills", 7, "t", "main", ("Owner", "o@x"), None)
    workspace.collect(run)
    workspace.push(run, "t", "feat/7-one")
    push = next(argv for argv, _, _ in git.seen if "push" in argv)
    assert push[-1] == "refs/smith/candidate:refs/heads/feat/7-one"


def test_the_commits_of_a_run_carry_the_identity_it_is_given(tmp_path):
    git = Git()
    workspace = Workspace(tmp_path, git=git)
    run = workspace.prepare("JSisques/skills", 7, "t", "main", ("Javier", "1+JSisques@x"), None)
    configs = [argv[-2:] for argv, _, cwd in git.seen if argv[1] == "config" and cwd == run.work]
    assert configs == [["user.name", "Javier"], ["user.email", "1+JSisques@x"]]


def test_the_run_directory_is_removed(tmp_path):
    workspace = Workspace(tmp_path, git=Git())
    run = workspace.prepare("JSisques/skills", 7, "t", "main", ("Owner", "o@x"), None)
    assert run.root.exists()
    workspace.remove(run)
    assert not run.root.exists()
    assert isinstance(run, Run)


def test_a_run_stopped_at_its_limit_has_no_usage():  # verifier advisory
    # The entrypoint never printed its own line: any usage line is the model's.
    commands = Commands(lambda argv: Finished(-1, usage_line() + "\n", timed_out=True))
    assert docker(commands).run("n", Path("/w"), "skills", "Do it.").usage is None
