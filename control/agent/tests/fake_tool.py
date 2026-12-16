"""Stands in for tofu, ansible-galaxy and ansible-playbook: `fake_tool.py <tool> <args>`.

It logs every call to calls.jsonl in FAKE_TOOLS_DIR and behaves as behaviour.json there says:
`exit` maps a step to its exit status, `changes` is the plan's resource_changes, and `show`
replaces the whole output of `tofu show -json`. `health` is the list of rounds that
platform/health.yaml answers in turn, the last one repeated: each maps an LXC to its
`docker inspect` output, or to None when it was not read; a round that is None writes nothing.
`sigterm` names a step that sends SIGTERM to the agent, as systemd does when it stops it.
Each call also logs the step the agent's progress file, FAKE_PROGRESS_FILE, shows meanwhile,
and the Ansible callbacks its environment enables.
"""

import json
import os
import signal
import sys
import time
from pathlib import Path


def step_of(tool: str, args: list[str]) -> str:
    if tool == "tofu":
        return f"tofu {args[0]}"
    if tool == "ansible-playbook" and "--check" in args:
        return "ansible-playbook --check"
    if tool == "ansible-playbook" and "platform/health.yaml" in args:
        return "ansible-playbook health"
    if tool == "ansible-playbook" and "platform/services.yaml" in args:
        return "ansible-playbook services"
    if tool == "ansible-playbook" and "storage/pbs/pbs.yaml" in args:
        return "ansible-playbook pbs"
    return tool


def progress_step(path: Path) -> str | None:
    """The step the progress file shows, or None when it shows none."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith('deploy_in_progress_step_info{step="'):
            return line.split('"')[1]
    return None


def write_health(directory: Path, behaviour: dict, args: list[str]) -> None:
    rounds = behaviour.get("health", [{}])
    calls = (directory / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    done = sum(json.loads(line)["step"] == "ansible-playbook health" for line in calls)
    answer = rounds[min(done, len(rounds)) - 1]
    if answer is None:
        return
    output = Path(args[args.index("-e") + 1].removeprefix("health_dir="))
    for lxc, containers in answer.items():
        (output / "lxc" / f"{lxc}.json").write_text(json.dumps(containers), encoding="utf-8")
    (output / "lxc.json").write_text(json.dumps(list(answer)), encoding="utf-8")


def main() -> int:
    tool, *args = sys.argv[1:]
    directory = Path(os.environ["FAKE_TOOLS_DIR"])
    behaviour = json.loads((directory / "behaviour.json").read_text(encoding="utf-8"))
    step = step_of(tool, args)

    call = {
        "step": step,
        "args": args,
        "cwd": str(Path.cwd()),
        "locked": Path(os.environ["FAKE_LOCK_FILE"]).exists(),
        "tf_encryption": os.environ.get("TF_ENCRYPTION", ""),
        "callbacks": os.environ.get("ANSIBLE_CALLBACKS_ENABLED", ""),
        "progress": progress_step(Path(os.environ["FAKE_PROGRESS_FILE"])),
    }
    with (directory / "calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(call) + "\n")

    if step == "tofu plan":
        plan = next(arg for arg in args if arg.startswith("-out="))
        Path(plan.removeprefix("-out=")).write_text("saved plan", encoding="utf-8")
    if step == "tofu show":
        default = json.dumps({"format_version": "1.2", "resource_changes": behaviour["changes"]})
        print(behaviour.get("show", default))
    if step == "ansible-playbook health":
        write_health(directory, behaviour, args)
    if step == behaviour.get("sigterm"):
        os.kill(os.getppid(), signal.SIGTERM)
        # The agent stops while it waits for this step, which it then kills.
        time.sleep(10)
    return behaviour["exit"].get(step, 0)


if __name__ == "__main__":
    sys.exit(main())
