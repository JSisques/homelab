from pathlib import Path

import pytest

from deploy_agent.__main__ import main
from deploy_agent.config import REQUIRED_SETTINGS, ConfigError, load_config

VALID_ENV = """\
# Comment lines and blank lines are ignored.

AWS_ACCESS_KEY_ID=AKIAEXAMPLE
AWS_SECRET_ACCESS_KEY=secret
TF_ENCRYPTION='key_provider "pbkdf2" "state" { passphrase = "0123456789abcdef" }'
PROXMOX_VE_API_TOKEN=root@pam!tofu=uuid
TAILSCALE_OAUTH_CLIENT_ID=client-id
TAILSCALE_OAUTH_CLIENT_SECRET=client-secret
PROXMOX_ROOT_PASSWORD="root password"
DEPLOY_MAX_MAJOR=0
NAS_USERNAME=
"""


def write_env(tmp_path: Path, content: str) -> Path:
    path = tmp_path / ".env"
    path.write_text(content, encoding="utf-8")
    return path


def without(content: str, key: str) -> str:
    return "".join(
        line for line in content.splitlines(keepends=True) if not line.startswith(f"{key}=")
    )


def test_loads_every_setting(tmp_path):
    config = load_config(write_env(tmp_path, VALID_ENV))

    assert config.max_major == 0
    assert config.env["PROXMOX_ROOT_PASSWORD"] == "root password"
    assert config.env["TF_ENCRYPTION"] == (
        'key_provider "pbkdf2" "state" { passphrase = "0123456789abcdef" }'
    )
    assert config.env["PROXMOX_VE_API_TOKEN"] == "root@pam!tofu=uuid"
    assert config.env["NAS_USERNAME"] == ""


@pytest.mark.parametrize("key", REQUIRED_SETTINGS)
def test_missing_setting_is_named(tmp_path, key):
    path = write_env(tmp_path, without(VALID_ENV, key))

    with pytest.raises(ConfigError) as error:
        load_config(path)

    assert key in str(error.value)


def test_empty_setting_counts_as_missing(tmp_path):
    path = write_env(tmp_path, VALID_ENV.replace("DEPLOY_MAX_MAJOR=0", "DEPLOY_MAX_MAJOR="))

    with pytest.raises(ConfigError, match="DEPLOY_MAX_MAJOR"):
        load_config(path)


def test_every_missing_setting_is_named_at_once(tmp_path):
    content = without(without(VALID_ENV, "TF_ENCRYPTION"), "DEPLOY_MAX_MAJOR")

    with pytest.raises(ConfigError) as error:
        load_config(write_env(tmp_path, content))

    assert "DEPLOY_MAX_MAJOR" in str(error.value)
    assert "TF_ENCRYPTION" in str(error.value)


@pytest.mark.parametrize("value", ["-1", "one", "1.5"])
def test_max_major_must_be_a_non_negative_integer(tmp_path, value):
    path = write_env(tmp_path, VALID_ENV.replace("DEPLOY_MAX_MAJOR=0", f"DEPLOY_MAX_MAJOR={value}"))

    with pytest.raises(ConfigError, match="DEPLOY_MAX_MAJOR"):
        load_config(path)


def test_missing_env_file_is_named(tmp_path):
    path = tmp_path / "absent.env"

    with pytest.raises(ConfigError, match="absent.env"):
        load_config(path)


def test_line_without_equals_sign_is_rejected(tmp_path):
    path = write_env(tmp_path, VALID_ENV + "NOT_A_SETTING\n")

    with pytest.raises(ConfigError, match="line 12"):
        load_config(path)


def test_main_exits_non_zero_naming_the_missing_setting(tmp_path, capsys):
    path = write_env(tmp_path, without(VALID_ENV, "DEPLOY_MAX_MAJOR"))

    status = main(
        [
            "--env-file",
            str(path),
            "--state-dir",
            str(tmp_path / "state"),
            "--textfile-dir",
            str(tmp_path),
        ]
    )

    assert status == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "DEPLOY_MAX_MAJOR" in captured.err
