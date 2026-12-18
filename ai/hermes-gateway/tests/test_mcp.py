import http.client
import json
import threading

import pytest
from conftest import press

from hermes_gateway import mcp, plans

ACCEPT = "application/json, text/event-stream"


@pytest.fixture
def server(make_gateway):
    gateway = make_gateway()
    httpd = mcp.server(gateway, "127.0.0.1", 0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield gateway, httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


def _post(port, body, headers=None, path="/mcp"):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    connection.request(
        "POST",
        path,
        data,
        {"Content-Type": "application/json", "Accept": ACCEPT, **(headers or {})},
    )
    answer = connection.getresponse()
    raw = answer.read()
    connection.close()
    return answer.status, json.loads(raw) if raw else None


def _rpc(port, method, params=None, request_id=1):
    status, body = _post(
        port, {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}
    )
    assert status == 200
    return body


def _call(port, name, arguments):
    return _rpc(port, "tools/call", {"name": name, "arguments": arguments})["result"]


def test_initialize_agrees_on_the_clients_version(server):
    _, port = server

    result = _rpc(port, "initialize", {"protocolVersion": "2025-06-18"})["result"]

    assert result["protocolVersion"] == "2025-06-18"
    assert result["capabilities"] == {"tools": {"listChanged": False}}
    assert result["serverInfo"]["name"] == "hermes-gateway"


def test_initialize_answers_its_newest_version_to_an_unknown_one(server):
    _, port = server

    result = _rpc(port, "initialize", {"protocolVersion": "2099-01-01"})["result"]

    assert result["protocolVersion"] == mcp.PROTOCOL_VERSIONS[0]


# AC2: Hermes has no tool that approves, rejects or carries out a plan.
def test_the_tools_propose_and_read_but_never_approve(server):
    _, port = server

    tools = _rpc(port, "tools/list")["result"]["tools"]

    assert [tool["name"] for tool in tools] == ["propose_test_plan", "plan_status"]


@pytest.mark.parametrize("name", ["approve_plan", "carry_out_plan", "approve", "reject_plan"])
def test_a_tool_that_does_not_exist_is_an_error(server, name):
    gateway, port = server
    _call(port, "propose_test_plan", {"description": "x"})

    body = _rpc(port, "tools/call", {"name": name, "arguments": {"plan": "1"}})

    assert body["error"]["code"] == -32602
    assert gateway.status("1")["status"] == "waiting"


def test_hermes_proposes_a_plan_and_reads_its_result(server, telegram):
    gateway, port = server

    proposed = _call(port, "propose_test_plan", {"description": "check the approvals"})
    gateway.on_update(press(10, "approve:1"))
    status = _call(port, "plan_status", {"plan": "1"})

    assert proposed["structuredContent"]["status"] == "waiting"
    assert json.loads(proposed["content"][0]["text"]) == proposed["structuredContent"]
    assert status["structuredContent"]["status"] == "done"
    assert len(telegram.sent) == 1


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("propose_test_plan", {}),
        ("propose_gmail_plan", {"description": "x"}),
        ("plan_status", {"plan": "7"}),
        ("plan_status", {"plan": 1}),
    ],
)
def test_a_refused_call_is_a_tool_error_hermes_can_read(server, name, arguments):
    _, port = server

    result = _call(port, name, arguments)

    assert result["isError"] is True
    assert result["content"][0]["text"]


def test_ping_and_an_unknown_method(server):
    _, port = server

    assert _rpc(port, "ping")["result"] == {}
    assert _rpc(port, "resources/list")["error"]["code"] == -32601


def test_a_notification_is_accepted_with_no_body(server):
    _, port = server

    status, body = _post(port, {"jsonrpc": "2.0", "method": "notifications/initialized"})

    assert (status, body) == (202, None)


@pytest.mark.parametrize(
    ("body", "headers", "status"),
    [
        (b"{not json", {}, 400),
        ([{"jsonrpc": "2.0", "id": 1, "method": "ping"}], {}, 400),
        ({"id": 1, "method": "ping"}, {}, 400),
        ({"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"Origin": "http://evil"}, 403),
        ({"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"MCP-Protocol-Version": "1999"}, 400),
    ],
    ids=["not json", "batch", "not json-rpc", "browser", "unknown version"],
)
def test_a_bad_request_is_refused(server, body, headers, status):
    _, port = server

    assert _post(port, body, headers)[0] == status


def test_a_body_over_64_kib_is_refused(server):
    _, port = server

    body = {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"x": "y" * 70_000}}

    assert _post(port, body)[0] == 400


def test_only_post_to_mcp(server):
    _, port = server
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("GET", "/mcp", headers={"Accept": "text/event-stream"})
    assert connection.getresponse().status == 405
    connection.close()

    assert _post(port, {"jsonrpc": "2.0", "id": 1, "method": "ping"}, path="/other")[0] == 404


def test_a_state_that_cannot_be_written_is_an_internal_error(server, monkeypatch):
    _, port = server

    def full_disk(path, text):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(plans, "_write_atomically", full_disk)
    body = _rpc(
        port, "tools/call", {"name": "propose_test_plan", "arguments": {"description": "x"}}
    )

    assert body["error"]["code"] == -32603
