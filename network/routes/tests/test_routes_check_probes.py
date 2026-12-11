"""Probes of the independent verification of #213, kept as regression tests."""

from test_routes_check import route, run_check


def test_a_name_two_labels_deep_fails(tmp_path):
    result = run_check(tmp_path, [route("a.grafana.homelab.jsisques.net")])
    assert result.returncode == 1
    assert "a.grafana.homelab.jsisques.net is not a name under" in result.stderr


def test_an_uppercase_duplicate_fails_twice(tmp_path):
    routes = [route("grafana.homelab.jsisques.net"), route("GRAFANA.homelab.jsisques.net")]
    result = run_check(tmp_path, routes)
    assert result.returncode == 1
    assert "share the name grafana.homelab.jsisques.net" in result.stderr
    assert "GRAFANA.homelab.jsisques.net is not a name under" in result.stderr


def test_a_label_of_64_characters_fails(tmp_path):
    assert run_check(tmp_path, [route("a" * 63 + ".homelab.jsisques.net")]).returncode == 0
    assert run_check(tmp_path, [route("a" * 64 + ".homelab.jsisques.net")]).returncode == 1


def test_a_mark_does_not_cover_another_route(tmp_path):
    routes = [
        route("proxmox.homelab.jsisques.net", scheme="https", insecure_skip_verify=True),
        route("grafana.homelab.jsisques.net", scheme="https"),
    ]
    dynamic = {
        "http": {
            "services": {
                "grafana": {
                    "loadBalancer": {"servers": [{"url": "https://x"}], "serversTransport": "t"}
                }
            },
            "serversTransports": {"t": {"insecureSkipVerify": True}},
        }
    }
    result = run_check(tmp_path, routes, dynamic=dynamic)
    assert result.returncode == 1
    assert "grafana skips TLS verification" in result.stderr


def test_own_traefik_false_needs_a_backend(tmp_path):
    result = run_check(tmp_path, [{"name": "x.homelab.jsisques.net", "own_traefik": False}])
    assert result.returncode == 2
    assert "has no backend" in result.stderr


def test_a_tcp_transport_skipping_verification_without_the_mark_fails(tmp_path):
    routes = [route("proxmox.homelab.jsisques.net", scheme="https")]
    dynamic = {
        "tcp": {
            "serversTransports": {"t": {"tls": {"insecureSkipVerify": True}}},
            "services": {
                "proxmox": {
                    "loadBalancer": {"servers": [{"address": "x:1"}], "serversTransport": "t"}
                }
            },
        }
    }
    result = run_check(tmp_path, routes, dynamic=dynamic)
    assert result.returncode == 1
    assert "proxmox skips TLS verification" in result.stderr


def test_skipping_verification_for_every_tcp_backend_fails(tmp_path):
    static = {"tcpServersTransport": {"tls": {"insecureSkipVerify": True}}}
    result = run_check(tmp_path, [], static=static)
    assert result.returncode == 1
    assert "every TCP backend skips TLS verification" in result.stderr
