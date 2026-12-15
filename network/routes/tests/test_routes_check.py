import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "routes_check.py"


def run_check(tmp_path, routes, dynamic=None, static=None):
    paths = []
    for name, value in (
        ("routes", routes),
        ("dynamic", {} if dynamic is None else dynamic),
        ("static", {} if static is None else static),
    ):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(value))
        paths.append(str(path))
    return subprocess.run([sys.executable, str(SCRIPT), *paths], capture_output=True, text=True)


def route(name, address="192.168.0.202", port=3000, scheme="http", title=None, **extra):
    backend = {"scheme": scheme, "address": address, "port": port}
    if "insecure_skip_verify" in extra:
        backend["insecure_skip_verify"] = extra.pop("insecure_skip_verify")
    if title is None:
        title = name.split(".", 1)[0].title()
    return {"name": name, "title": title, "backend": backend, **extra}


def proxmox():
    return route(
        "proxmox.homelab.jsisques.net",
        address="192.168.0.200",
        port=8006,
        scheme="https",
        insecure_skip_verify=True,
    )


def shown(category="Monitoring", icon="grafana.png", description="Dashboards"):
    """The keys of a route shown on homepage."""
    return {"homepage": True, "category": category, "icon": icon, "description": description}


ENGRAM = {
    "name": "engram.homelab.jsisques.net",
    "title": "Engram via Traefik",
    "own_traefik": True,
    **shown(category="AI", icon="mdi-brain", description="Shared memory of the agents"),
}


def dynamic_skipping(service, transport="insecure"):
    """A dynamic configuration where `service` does not verify its backend's certificate."""
    return {
        "http": {
            "services": {
                service: {
                    "loadBalancer": {
                        "servers": [{"url": "https://192.168.0.200:8006"}],
                        "serversTransport": transport,
                    }
                }
            },
            "serversTransports": {transport: {"insecureSkipVerify": True}},
        }
    }


def test_no_routes_pass(tmp_path):
    result = run_check(tmp_path, [])
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_distinct_routes_pass(tmp_path):
    routes = [
        route("grafana.homelab.jsisques.net", **shown()),
        route("prometheus.homelab.jsisques.net", port=9090, homepage=False),
        proxmox(),
        ENGRAM,
    ]
    result = run_check(tmp_path, routes, dynamic=dynamic_skipping("proxmox"))
    assert result.returncode == 0, result.stderr
    assert "4 route(s)" in result.stdout


def test_two_routes_sharing_a_name_fail(tmp_path):
    routes = [
        route("grafana.homelab.jsisques.net"),
        route("Grafana.homelab.jsisques.net", port=3001),
    ]
    result = run_check(tmp_path, routes)
    assert result.returncode == 1
    assert "share the name grafana.homelab.jsisques.net" in result.stderr


def test_a_route_sharing_a_name_with_engram_fails(tmp_path):
    result = run_check(tmp_path, [ENGRAM, route("engram.homelab.jsisques.net")])
    assert result.returncode == 1
    assert "share the name engram.homelab.jsisques.net" in result.stderr


def test_two_routes_sharing_a_title_fail(tmp_path):
    routes = [
        route("grafana.homelab.jsisques.net", title="Grafana via Traefik"),
        route("prometheus.homelab.jsisques.net", title="grafana via traefik"),
    ]
    result = run_check(tmp_path, routes)
    assert result.returncode == 1
    assert "share the title grafana via traefik" in result.stderr
    assert result.stderr.count("error:") == 1


def test_an_own_traefik_route_without_a_title_passes(tmp_path):
    routes = [{"name": "engram.homelab.jsisques.net", "own_traefik": True}]
    result = run_check(tmp_path, routes)
    assert result.returncode == 0, result.stderr


def test_a_shown_route_with_its_category_icon_and_description_passes(tmp_path):
    result = run_check(tmp_path, [route("grafana.homelab.jsisques.net", **shown()), ENGRAM])
    assert result.returncode == 0, result.stderr
    assert "2 route(s)" in result.stdout


@pytest.mark.parametrize("key", ["category", "icon", "description"])
def test_a_shown_route_without_a_homepage_key_fails(tmp_path, key):
    keys = shown()
    del keys[key]
    result = run_check(tmp_path, [route("grafana.homelab.jsisques.net", **keys)])
    assert result.returncode == 2
    assert f"route grafana.homelab.jsisques.net is shown on homepage with no {key}" in result.stderr


def test_a_shown_own_traefik_route_without_a_title_fails(tmp_path):
    routes = [{key: value for key, value in ENGRAM.items() if key != "title"}]
    result = run_check(tmp_path, routes)
    assert result.returncode == 2
    assert "route engram.homelab.jsisques.net is shown on homepage with no title" in result.stderr


@pytest.mark.parametrize("key", ["category", "icon", "description"])
def test_a_homepage_key_on_a_route_not_shown_fails(tmp_path, key):
    routes = [route("grafana.homelab.jsisques.net", **{key: "Monitoring"})]
    result = run_check(tmp_path, routes)
    assert result.returncode == 2
    assert f"route grafana.homelab.jsisques.net: {key} only applies with homepage: true" in (
        result.stderr
    )


@pytest.mark.parametrize("key", ["category", "icon", "description"])
@pytest.mark.parametrize("value", ["", "  ", 5])
def test_an_empty_homepage_key_fails(tmp_path, key, value):
    result = run_check(tmp_path, [route("grafana.homelab.jsisques.net", **shown(**{key: value}))])
    assert result.returncode == 2
    assert f"route grafana.homelab.jsisques.net: {key} must be a non-empty string" in (
        result.stderr
    )


@pytest.mark.parametrize(
    "name",
    [
        "grafana.example.com",
        "grafana.jsisques.net",
        "homelab.jsisques.net.evil.com",
        "grafanahomelab.jsisques.net",
        # The wildcard covers one level only: this name would get a
        # certificate warning.
        "a.grafana.homelab.jsisques.net",
        "homelab.jsisques.net",
        "-grafana.homelab.jsisques.net",
        "grafana.homelab.jsisques.net.",
    ],
)
def test_a_name_outside_the_domain_fails(tmp_path, name):
    result = run_check(tmp_path, [route(name)])
    assert result.returncode == 1
    assert f"{name} is not a name under homelab.jsisques.net" in result.stderr


def test_a_backend_skipping_verification_without_the_mark_fails(tmp_path):
    routes = [route("proxmox.homelab.jsisques.net", address="192.168.0.200", scheme="https")]
    result = run_check(tmp_path, routes, dynamic=dynamic_skipping("proxmox"))
    assert result.returncode == 1
    assert "proxmox skips TLS verification" in result.stderr


def test_a_transport_named_with_its_provider_is_followed(tmp_path):
    routes = [route("proxmox.homelab.jsisques.net", address="192.168.0.200", scheme="https")]
    dynamic = dynamic_skipping("proxmox")
    dynamic["http"]["services"]["proxmox"]["loadBalancer"]["serversTransport"] = "insecure@file"
    result = run_check(tmp_path, routes, dynamic=dynamic)
    assert result.returncode == 1
    assert "proxmox skips TLS verification" in result.stderr


def test_a_service_of_no_route_skipping_verification_fails(tmp_path):
    result = run_check(tmp_path, [proxmox()], dynamic=dynamic_skipping("other"))
    assert result.returncode == 1
    assert "other skips TLS verification" in result.stderr


def test_skipping_verification_for_every_backend_fails(tmp_path):
    static = {"serversTransport": {"insecureSkipVerify": True}}
    result = run_check(tmp_path, [proxmox()], static=static)
    assert result.returncode == 1
    assert "every backend skips TLS verification" in result.stderr


def test_every_violation_is_reported(tmp_path):
    routes = [
        route("grafana.homelab.jsisques.net", title="Grafana one"),
        route("grafana.homelab.jsisques.net", title="Grafana two"),
        route("grafana.example.com", title="Grafana three"),
    ]
    result = run_check(tmp_path, routes, dynamic=dynamic_skipping("grafana"))
    assert result.returncode == 1
    assert result.stderr.count("error:") == 3


def test_a_route_without_a_title_fails(tmp_path):
    routes = [
        {
            "name": "grafana.homelab.jsisques.net",
            "backend": {"scheme": "http", "address": "192.168.0.202", "port": 3000},
        }
    ]
    result = run_check(tmp_path, routes)
    assert result.returncode == 2
    assert "has no title: give it the readable name of its check" in result.stderr


@pytest.mark.parametrize(
    ("routes", "message"),
    [
        ({"name": "grafana.homelab.jsisques.net"}, "not a list"),
        (None, "not a list"),
        (["grafana.homelab.jsisques.net"], "route 0 is not a mapping"),
        ([{"backend": route("a.homelab.jsisques.net")["backend"]}], "route 0 has no name"),
        ([{"name": "grafana.homelab.jsisques.net"}], "has no backend"),
        ([route("grafana.homelab.jsisques.net", tls=True)], "unknown key tls"),
        ([route("grafana.homelab.jsisques.net", homepage="yes")], "homepage must be true or false"),
        ([route("grafana.homelab.jsisques.net", scheme="h2c")], "scheme must be http or https"),
        ([route("grafana.homelab.jsisques.net", address="")], "has no backend address"),
        ([route("grafana.homelab.jsisques.net", port="3000")], "port must be a number"),
        ([route("grafana.homelab.jsisques.net", port=True)], "port must be a number"),
        ([route("grafana.homelab.jsisques.net", port=70000)], "port must be a number"),
        (
            [route("grafana.homelab.jsisques.net", insecure_skip_verify=True)],
            "insecure_skip_verify only applies to https",
        ),
        (
            [route("proxmox.homelab.jsisques.net", scheme="https", insecure_skip_verify="true")],
            "insecure_skip_verify must be true or false",
        ),
        (
            [{**ENGRAM, "backend": route("x")["backend"]}],
            "served by its own Traefik has no backend",
        ),
        ([{**ENGRAM, "own_traefik": "yes"}], "own_traefik must be true or false"),
        ([route("grafana.homelab.jsisques.net", title="")], "title must be a non-empty string"),
        (
            [route("grafana.homelab.jsisques.net", title="   ")],
            "title must be a non-empty string",
        ),
        ([route("grafana.homelab.jsisques.net", title=5)], "title must be a non-empty string"),
        ([{**ENGRAM, "title": ""}], "title must be a non-empty string"),
    ],
)
def test_a_malformed_list_fails_closed(tmp_path, routes, message):
    result = run_check(tmp_path, routes)
    assert result.returncode == 2
    assert message in result.stderr


def test_a_malformed_configuration_fails_closed(tmp_path):
    result = run_check(tmp_path, [], dynamic=["http"])
    assert result.returncode == 2
    assert "is not a mapping" in result.stderr


def test_an_unreadable_file_fails_closed(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path / "missing.json"), "x", "y"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "cannot read" in result.stderr


def test_usage(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 2
    assert "Usage" in result.stderr


def test_a_title_differing_only_in_surrounding_space_is_shared(tmp_path):
    routes = [
        route("grafana.homelab.jsisques.net", title="Grafana via Traefik"),
        route("prometheus.homelab.jsisques.net", title="  Grafana via Traefik "),
    ]
    result = run_check(tmp_path, routes)
    assert result.returncode == 1
    assert "share the title grafana via traefik" in result.stderr


def test_an_own_traefik_title_counts_for_uniqueness(tmp_path):
    routes = [{**ENGRAM, "title": "Engram"}, route("grafana.homelab.jsisques.net", title="engram")]
    result = run_check(tmp_path, routes)
    assert result.returncode == 1
    assert "share the title engram" in result.stderr
