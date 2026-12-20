"""Check the routes of the shared Traefik and the configuration rendered from them.

Usage: python3 network/routes/routes_check.py ROUTES.json DYNAMIC.json STATIC.json

ROUTES.json is the routes list of the traefik LXC in network/lxc.yaml,
DYNAMIC.json the dynamic.yaml rendered from it and STATIC.json traefik.yaml,
each converted to JSON, as the CI does (see docs/operations/repository.md).

Each route is {name, title, backend: {scheme, address, port,
insecure_skip_verify?}, homepage?, category?, icon?, description?}, or {name,
own_traefik: true, title?, homepage?, category?, icon?, description?} for a
name served by its own Traefik (ADR-0084). The title is the readable name of
its blackbox check and of its entry on homepage. A route with homepage: true
needs a title, a category, an icon and a description (#305); a route without
it has none of the last three. The deploy renders one Traefik router
and one AdGuard Home rewrite per name, so the check fails when:

- two routes share a name, compared without case: the second would never be
  reached;
- two routes share a title, compared without case: the availability
  dashboard would show two checks under one readable name;
- a name is not one label under homelab.jsisques.net: the wildcard
  certificate covers that level only;
- a backend skips TLS verification without `insecure_skip_verify: true` on its
  route: an HTTP or TCP service of DYNAMIC.json whose servers transport skips
  it, unless it is named after a marked route, or STATIC.json skipping it for
  every HTTP or TCP backend.

Exit status: 0 when the routes pass, 1 on any of the above, every one
reported, 2 on a usage, read or format error: a list that is missing or is
not a list, a route with an unknown key, a missing name, backend or title, a route shown
on homepage without its title, category, icon or description, or one of these
three on a route not shown, or a value of the wrong type. The check fails closed rather than guess.
"""

import json
import re
import sys
from pathlib import Path

DOMAIN = "homelab.jsisques.net"
NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\." + re.escape(DOMAIN))
HOMEPAGE_KEYS = ("category", "icon", "description")
ROUTE_KEYS = {"name", "title", "backend", "homepage", "own_traefik", *HOMEPAGE_KEYS}
BACKEND_KEYS = {"scheme", "address", "port", "insecure_skip_verify"}


class Malformed(Exception):
    """A file is unreadable, or the routes are not the list the deploy renders."""


def read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise Malformed(f"cannot read {path}: {error}") from error


def read_mapping(path):
    value = read_json(path)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise Malformed(f"{path} is not a mapping")
    return value


def check_flag(route, label, key):
    if key in route and not isinstance(route[key], bool):
        raise Malformed(f"route {label}: {key} must be true or false")


def check_backend(label, backend):
    if not isinstance(backend, dict):
        raise Malformed(f"route {label} has no backend: give it {{scheme, address, port}}")
    unknown = sorted(set(backend) - BACKEND_KEYS)
    if unknown:
        raise Malformed(f"route {label}: unknown key {', '.join(unknown)} in its backend")
    if backend.get("scheme") not in ("http", "https"):
        raise Malformed(f"route {label}: scheme must be http or https")
    address = backend.get("address")
    if not isinstance(address, str) or not address.strip():
        raise Malformed(f"route {label} has no backend address")
    port = backend.get("port")
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise Malformed(f"route {label}: port must be a number from 1 to 65535")
    if "insecure_skip_verify" in backend:
        if not isinstance(backend["insecure_skip_verify"], bool):
            raise Malformed(f"route {label}: insecure_skip_verify must be true or false")
        if backend["scheme"] != "https":
            raise Malformed(f"route {label}: insecure_skip_verify only applies to https")


def check_title(route, name):
    """The readable name of the route's check: required unless it has its own Traefik."""
    if "title" not in route:
        if not route.get("own_traefik"):
            raise Malformed(f"route {name} has no title: give it the readable name of its check")
        return
    if not isinstance(route["title"], str) or not route["title"].strip():
        raise Malformed(f"route {name}: title must be a non-empty string")


def check_homepage(route, name):
    """A route shown on homepage has its readable title, its category, the
    icon of its tool and a one-line description; a route not shown has none
    of the last three."""
    if not route.get("homepage"):
        for key in HOMEPAGE_KEYS:
            if key in route:
                raise Malformed(f"route {name}: {key} only applies with homepage: true")
        return
    for key in ("title", *HOMEPAGE_KEYS):
        if key not in route:
            raise Malformed(f"route {name} is shown on homepage with no {key}")
        if not isinstance(route[key], str) or not route[key].strip():
            raise Malformed(f"route {name}: {key} must be a non-empty string")


def read_routes(path):
    routes = read_json(path)
    if not isinstance(routes, list):
        raise Malformed(
            "the routes are not a list: network/lxc.yaml must define "
            "all.hosts.traefik.routes, [] when there is none"
        )
    for index, route in enumerate(routes):
        if not isinstance(route, dict):
            raise Malformed(f"route {index} is not a mapping")
        name = route.get("name")
        if not isinstance(name, str) or not name.strip():
            raise Malformed(f"route {index} has no name")
        unknown = sorted(set(route) - ROUTE_KEYS)
        if unknown:
            raise Malformed(f"route {name}: unknown key {', '.join(unknown)}")
        check_flag(route, name, "homepage")
        check_flag(route, name, "own_traefik")
        if route.get("own_traefik"):
            if "backend" in route:
                raise Malformed(f"route {name} served by its own Traefik has no backend")
        else:
            check_backend(name, route.get("backend"))
        check_title(route, name)
        check_homepage(route, name)
    return routes


def label_of(name):
    return name.split(".", 1)[0].lower()


def skipping_services(dynamic):
    """The services of the dynamic configuration that skip TLS verification.

    HTTP transports set insecureSkipVerify at their root, TCP ones under tls.
    """
    found = []
    for protocol in ("http", "tcp"):
        section = dynamic.get(protocol) or {}
        transports = section.get("serversTransports") or {}
        insecure = {
            name
            for name, transport in transports.items()
            if (transport or {}).get("insecureSkipVerify")
            or ((transport or {}).get("tls") or {}).get("insecureSkipVerify")
        }
        for name, service in (section.get("services") or {}).items():
            transport = ((service or {}).get("loadBalancer") or {}).get("serversTransport")
            if isinstance(transport, str) and transport.split("@", 1)[0] in insecure:
                found.append(name)
    return found


def violations(routes, dynamic, static):
    """One message for each shared name or title, foreign name and unmarked
    skip of TLS verification."""
    found = []
    seen = {}
    titles = {}
    for route in routes:
        name = route["name"]
        key = name.strip().lower()
        if key in seen:
            found.append(f"{seen[key]} and {name} share the name {key}")
        else:
            seen[key] = name
        title = route.get("title")
        if isinstance(title, str) and title.strip():
            title_key = title.strip().lower()
            if title_key in titles:
                found.append(f"{titles[title_key]} and {name} share the title {title_key}")
            else:
                titles[title_key] = name
        if not NAME.fullmatch(name):
            found.append(
                f"{name} is not a name under {DOMAIN}: one label, lowercase, before {DOMAIN}"
            )
    marked = {
        label_of(route["name"])
        for route in routes
        if (route.get("backend") or {}).get("insecure_skip_verify")
    }
    for service in skipping_services(dynamic):
        if service.lower() not in marked:
            found.append(
                f"the Traefik service {service} skips TLS verification, but no route of that "
                "name sets insecure_skip_verify: true"
            )
    if (static.get("serversTransport") or {}).get("insecureSkipVerify"):
        found.append(
            "traefik.yaml sets serversTransport.insecureSkipVerify: every backend skips TLS "
            "verification"
        )
    if ((static.get("tcpServersTransport") or {}).get("tls") or {}).get("insecureSkipVerify"):
        found.append(
            "traefik.yaml sets tcpServersTransport.tls.insecureSkipVerify: every TCP backend "
            "skips TLS verification"
        )
    return found


def main(argv):
    if len(argv) != 4:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        routes = read_routes(argv[1])
        dynamic = read_mapping(argv[2])
        static = read_mapping(argv[3])
    except Malformed as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    found = violations(routes, dynamic, static)
    for message in found:
        print(f"error: {message}", file=sys.stderr)
    if found:
        return 1
    print(
        f"OK: {len(routes)} route(s), each name once under {DOMAIN}, "
        "each title once, no unmarked TLS skip"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
