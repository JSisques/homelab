#!/usr/bin/env python3
"""Publishes the heartbeat, spend and budget of Hermes Agent (ADR-0094, #288).

Reads the gateway state file and the SQLite database of the hermes LXC, both
without writing to them, and writes hermes.prom to the textfile directory, so
Alloy publishes the metrics and the alerts of ADR-0094 fire:

    hermes_heartbeat_timestamp_seconds
        the modification time of gateway_state.json, which the gateway
        rewrites about every 30 seconds while it runs. Published only while
        the file exists, parses and its gateway_state is "running"; omitted
        otherwise, so HermesHeartbeatStale fires on a missing metric
    hermes_telegram_connected
        1 while the Telegram platform of the gateway is connected, else 0;
        omitted when the state file is missing or does not parse
    hermes_spend_usd_total
        the cost in USD of the tokens of session_model_usage whose model has
        a price in the config file: input, cached input, cache write and
        output tokens, per million. Reasoning is billed as output, and its
        column is never added to output_tokens. Prompts over 272K input
        tokens cost twice the input price and are not modeled: Hermes
        compresses its context well below that
    hermes_tokens_total{kind=...}
        the tokens of the priced rows only, by kind
    hermes_unpriced_tokens_total
        all tokens of the rows whose model has no price, which the spend does
        not count
    hermes_budget_usd
        the monthly budget of the config file

Before the first start neither file exists: hermes.prom is removed, so
HermesHeartbeatStale fires on a missing metric, and the run exits 0, as
smith-heartbeat does before its first beat. Before the first message the
database does not exist: the heartbeat and the budget stay, and the spend
counters are omitted, not zero. A database that exists but holds no table yet
holds no usage. A database that cannot be read, or a config that cannot be
read: one line on stderr and exit 1, keeping the previous file untouched.

Hermes v1.0.4 has no price for gpt-6.1-terra and cannot reach models.dev, so
the collector prices the tokens itself, with the prices of the hermes role.
The paths can be changed through the environment, for the tests:
HERMES_GATEWAY_STATE, HERMES_DATABASE, HERMES_METRICS_CONFIG and
TEXTFILE_DIR.
"""

import json
import os
import sqlite3
import sys
from pathlib import Path

GATEWAY_STATE = Path(os.environ.get("HERMES_GATEWAY_STATE", "/var/lib/hermes/gateway_state.json"))
DATABASE = Path(os.environ.get("HERMES_DATABASE", "/var/lib/hermes/state.db"))
CONFIG = Path(os.environ.get("HERMES_METRICS_CONFIG", "/etc/hermes-metrics/config.json"))
TEXTFILE_DIR = Path(os.environ.get("TEXTFILE_DIR", "/var/lib/alloy/textfile"))
OUTPUT = TEXTFILE_DIR / "hermes.prom"

HEARTBEAT = "hermes_heartbeat_timestamp_seconds"
TELEGRAM = "hermes_telegram_connected"
SPEND = "hermes_spend_usd_total"
TOKENS = "hermes_tokens_total"
UNPRICED = "hermes_unpriced_tokens_total"
BUDGET = "hermes_budget_usd"

HEARTBEAT_HELP = "The modification time of the Hermes gateway state file, while it runs."
TELEGRAM_HELP = "1 while the Telegram platform of the Hermes gateway is connected."
SPEND_HELP = "The cost in USD of the tokens Hermes used of the models priced in Git."
TOKENS_HELP = "The tokens Hermes used of the models priced in Git, by kind."
UNPRICED_HELP = "The tokens Hermes used of the models with no price in Git."
BUDGET_HELP = "The monthly budget of Hermes, in USD."

# The kinds of tokens, in the order of their columns of session_model_usage,
# and the key of each price in the config file. input_tokens excludes the
# cached tokens, and reasoning is billed as output, never added to it.
KINDS = (
    ("input", "input_tokens", "input"),
    ("cache_read", "cache_read_tokens", "cached_input"),
    ("cache_write", "cache_write_tokens", "cache_write"),
    ("output", "output_tokens", "output"),
)


def read_config():
    """The prices and the budget of the config file the hermes role writes.
    A config that cannot be read fails the run, keeping the previous file."""
    try:
        config = json.loads(CONFIG.read_text())
        prices = config["prices"]
        budget = float(config["budget_usd"])
        for per_million in prices.values():
            for _, _, price_key in KINDS:
                float(per_million[price_key])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"hermes-metrics: cannot read the config {CONFIG}: {exc}", file=sys.stderr)
        sys.exit(1)
    return prices, budget


def read_gateway_state():
    """The modification time of the state file, whether the gateway runs and
    its Telegram state, or None when the file is missing or does not parse.
    A file that does not parse omits the heartbeat and the Telegram state:
    HermesHeartbeatStale fires on the missing metric."""
    try:
        state = json.loads(GATEWAY_STATE.read_text())
        mtime = int(GATEWAY_STATE.stat().st_mtime)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        print(
            f"hermes-metrics: cannot read the gateway state {GATEWAY_STATE}: {exc}",
            file=sys.stderr,
        )
        return None
    if not isinstance(state, dict):
        print(
            f"hermes-metrics: the gateway state {GATEWAY_STATE} is not an object",
            file=sys.stderr,
        )
        return None
    telegram = None
    platforms = state.get("platforms")
    if isinstance(platforms, dict) and isinstance(platforms.get("telegram"), dict):
        telegram = platforms["telegram"].get("state")
    return {
        "mtime": mtime,
        "running": state.get("gateway_state") == "running",
        "telegram": telegram,
    }


def read_usage():
    """The rows of session_model_usage, or None when the database does not
    exist yet. A database that cannot be read fails the run, keeping the
    previous file."""
    if not DATABASE.exists():
        return None
    columns = ", ".join(column for _, column, _ in KINDS)
    try:
        # Read-only and immutable, so the collector cannot damage Hermes's
        # data, and never creates state.db-shm or -wal: as root it would own
        # them, and the gateway, another user, could not open them after its
        # next start. Immutable ignores what the WAL holds until the gateway
        # checkpoints it, every 50 writes, so the spend lags by a few
        # messages; a read torn by a checkpoint fails this run, and the next
        # one publishes.
        connection = sqlite3.connect(f"file:{DATABASE}?mode=ro&immutable=1", uri=True)
    except sqlite3.Error as exc:
        print(f"hermes-metrics: cannot read the database {DATABASE}: {exc}", file=sys.stderr)
        sys.exit(1)
    try:
        rows = connection.execute(f"SELECT model, {columns} FROM session_model_usage").fetchall()
    except sqlite3.OperationalError as exc:
        # The table appears when the gateway writes its first session; until
        # then the database holds no usage.
        if "no such table" not in str(exc):
            print(f"hermes-metrics: cannot read the database {DATABASE}: {exc}", file=sys.stderr)
            sys.exit(1)
        rows = []
    except sqlite3.Error as exc:
        print(f"hermes-metrics: cannot read the database {DATABASE}: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        connection.close()
    return rows


def price(rows, prices):
    """The spend in USD, the tokens of the priced rows by kind, and the
    tokens of the rows whose model has no price."""
    spend = 0.0
    tokens = {kind: 0 for kind, _, _ in KINDS}
    unpriced = 0
    for model, *counts in rows:
        per_million = prices.get(model)
        if per_million is None:
            unpriced += sum(counts)
            continue
        for (kind, _, price_key), count in zip(KINDS, counts, strict=True):
            tokens[kind] += count
            spend += count * per_million[price_key]
    return spend / 1_000_000, tokens, unpriced


def remove():
    """Removes hermes.prom when neither file exists, so the heartbeat alert
    fires on a missing metric, as smith-heartbeat does before its first beat."""
    try:
        OUTPUT.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        print(f"hermes-metrics: cannot remove {OUTPUT}: {exc}", file=sys.stderr)
        sys.exit(1)
    print(
        f"hermes-metrics: no gateway state at {GATEWAY_STATE} and no database"
        f" at {DATABASE}; {OUTPUT} removed",
        file=sys.stderr,
    )


def write(state, rows, prices, budget):
    lines = []
    if state is not None and state["running"]:
        lines += [
            f"# HELP {HEARTBEAT} {HEARTBEAT_HELP}",
            f"# TYPE {HEARTBEAT} gauge",
            f"{HEARTBEAT} {state['mtime']}",
        ]
    if state is not None:
        connected = 1 if state["telegram"] == "connected" else 0
        lines += [
            f"# HELP {TELEGRAM} {TELEGRAM_HELP}",
            f"# TYPE {TELEGRAM} gauge",
            f"{TELEGRAM} {connected}",
        ]
    if rows is not None:
        spend, tokens, unpriced = price(rows, prices)
        lines += [
            f"# HELP {SPEND} {SPEND_HELP}",
            f"# TYPE {SPEND} counter",
            f"{SPEND} {spend}",
            f"# HELP {TOKENS} {TOKENS_HELP}",
            f"# TYPE {TOKENS} counter",
        ]
        lines += [f'{TOKENS}{{kind="{kind}"}} {tokens[kind]}' for kind, _, _ in KINDS]
        lines += [
            f"# HELP {UNPRICED} {UNPRICED_HELP}",
            f"# TYPE {UNPRICED} counter",
            f"{UNPRICED} {unpriced}",
        ]
    lines += [
        f"# HELP {BUDGET} {BUDGET_HELP}",
        f"# TYPE {BUDGET} gauge",
        f"{BUDGET} {budget}",
    ]
    # Written to a temporary file and renamed, so Alloy never reads half a
    # file; mode 0644 because Alloy reads it as another user.
    temporary = TEXTFILE_DIR / ".hermes-metrics.prom.tmp"
    try:
        temporary.write_text("\n".join(lines) + "\n")
        temporary.chmod(0o644)
        temporary.replace(OUTPUT)
    except OSError as exc:
        print(f"hermes-metrics: cannot write {OUTPUT}: {exc}", file=sys.stderr)
        sys.exit(1)


def main():
    prices, budget = read_config()
    state = read_gateway_state()
    rows = read_usage()
    if state is None and rows is None:
        remove()
        return
    write(state, rows, prices, budget)


if __name__ == "__main__":
    main()
