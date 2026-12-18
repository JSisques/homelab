import pytest

from hermes_gateway.__main__ import CHAT_ID, TOKEN, _parse_args, main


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
