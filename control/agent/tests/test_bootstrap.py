"""scripts/bootstrap.sh: creates only the control LXC, then installs the agent (ADR-0011).

The script runs in a copy of the repository, with tofu and docker replaced by fakes that log
their arguments, so nothing reaches the server.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "bootstrap.sh"
BASH = shutil.which("bash")

SETTINGS = {
    "AWS_ACCESS_KEY_ID": "key",
    "AWS_SECRET_ACCESS_KEY": "secret",
    "TF_ENCRYPTION": '\'key_provider "pbkdf2" "state" { passphrase = "0123456789abcdef" }\'',
    "PROXMOX_VE_API_TOKEN": "opentofu@pve!homelab=token",
    "TAILSCALE_OAUTH_CLIENT_ID": "client-id",
    "TAILSCALE_OAUTH_CLIENT_SECRET": "client-secret",
    "PROXMOX_ROOT_PASSWORD": "password",
    "DEPLOY_MAX_MAJOR": "0",
}

# One line per call: the script docker runs spans several lines.
FAKE = """#!/usr/bin/env bash
line="$(basename "$0") $*"
printf '%s\\n' "${line//$'\\n'/ }" >>"$FAKE_LOG"
[ "${FAKE_FAIL:-}" = "$(basename "$0") $1" ] && exit 3
exit 0
"""

pytestmark = pytest.mark.skipif(BASH is None, reason="bash is not installed")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, root / "scripts" / "bootstrap.sh")
    (root / ".env").write_text(
        "".join(f"{key}={value}\n" for key, value in SETTINGS.items()), encoding="utf-8"
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("tofu", "docker"):
        fake = bin_dir / tool
        fake.write_text(FAKE, encoding="utf-8", newline="\n")
        fake.chmod(0o755)
    return root


def bootstrap(repo: Path, **env: str) -> subprocess.CompletedProcess:
    environment = {
        **{key: value for key, value in os.environ.items() if key not in SETTINGS},
        "PATH": f"{repo.parent / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "FAKE_LOG": str(repo.parent / "calls.log"),
        **env,
    }
    return subprocess.run(
        [BASH, "scripts/bootstrap.sh"],
        cwd=repo,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def calls(repo: Path) -> list[str]:
    log = repo.parent / "calls.log"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def test_creates_only_the_control_lxc_then_installs_the_agent(repo):
    result = bootstrap(repo)

    assert result.returncode == 0, result.stderr
    init, apply, ansible = calls(repo)
    assert init == "tofu init -input=false -lockfile=readonly"
    assert apply == 'tofu apply -input=true -target=module.lxc["control"]'
    assert ansible.startswith("docker run ")
    assert "-v homelab-ssh:/root/.ssh" in ansible
    # The base of the control LXC first, then the agent, which needs it (ADR-0045).
    base = ansible.index("-i control/lxc.yaml platform/base.yaml")
    agent = ansible.index("-i platform/host/inventory.yaml -i control/lxc.yaml control/agent.yaml")
    assert ansible.index("ansible-galaxy collection install") < base < agent
    assert "bootstrap: the deploy agent timer is active" in result.stdout


def test_stops_before_any_tool_when_a_setting_is_missing(repo):
    (repo / ".env").write_text("AWS_ACCESS_KEY_ID=key\nDEPLOY_MAX_MAJOR=\n", encoding="utf-8")

    result = bootstrap(repo)

    assert result.returncode == 1
    assert result.stderr == (
        "bootstrap: missing settings in .env: AWS_SECRET_ACCESS_KEY TF_ENCRYPTION "
        "PROXMOX_VE_API_TOKEN TAILSCALE_OAUTH_CLIENT_ID TAILSCALE_OAUTH_CLIENT_SECRET "
        "PROXMOX_ROOT_PASSWORD DEPLOY_MAX_MAJOR\n"
    )
    assert calls(repo) == []


def test_stops_without_a_env_file(repo):
    (repo / ".env").unlink()

    result = bootstrap(repo)

    assert result.returncode == 1
    assert result.stderr == "bootstrap: .env not found; restore it from the locked note\n"
    assert calls(repo) == []


def test_stops_when_a_tool_is_missing(repo):
    (repo.parent / "bin" / "tofu").unlink()

    result = bootstrap(repo, PATH=f"{repo.parent / 'bin'}{os.pathsep}/usr/bin{os.pathsep}/bin")

    assert result.returncode == 1
    assert result.stderr == "bootstrap: tofu is not installed\n"
    assert calls(repo) == []


def test_a_failing_apply_installs_nothing(repo):
    result = bootstrap(repo, FAKE_FAIL="tofu apply")

    assert result.returncode == 3
    assert [call.split()[0:2] for call in calls(repo)] == [["tofu", "init"], ["tofu", "apply"]]


def test_a_failing_install_fails_the_bootstrap(repo):
    result = bootstrap(repo, FAKE_FAIL="docker run")

    assert result.returncode == 3
    assert "timer is active" not in result.stdout
