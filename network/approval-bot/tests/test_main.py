import pytest

from approval_bot.__main__ import _parse_args


def test_each_client_is_a_name_and_its_address():
    args = _parse_args(["--client", "smith=192.168.0.207", "--client", "hermes=192.168.0.212"])
    assert args.client == [("smith", "192.168.0.207"), ("hermes", "192.168.0.212")]


def test_at_least_one_client_is_required():
    with pytest.raises(SystemExit):
        _parse_args([])


@pytest.mark.parametrize(
    "value",
    [
        "192.168.0.207",
        "smith=",
        "=192.168.0.207",
        # The name becomes a file name: temporary-<name>.txt.
        "../smith=192.168.0.207",
        "Smith=192.168.0.207",
        "smith=not-an-address",
    ],
)
def test_a_malformed_client_is_refused(value):
    with pytest.raises(SystemExit):
        _parse_args(["--client", value])


def test_a_client_named_twice_is_refused():
    with pytest.raises(SystemExit):
        _parse_args(["--client", "smith=192.168.0.207", "--client", "smith=192.168.0.212"])
