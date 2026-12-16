"""Tests for the Hermes metrics collector (ADR-0094, #288).

The collector is run as a subprocess, like a systemd timer would run it,
against a real SQLite database in WAL mode and a real gateway state file, so
the tests exercise the script exactly as deployed: env overrides, atomic
write, exit status and the contents of hermes.prom.

The database is created in WAL mode, as the gateway leaves it, and read with
mode=ro, so a passing test has read Hermes's database the way the collector
does. The spend prices are the ones of the hermes role's defaults: $1 input,
$0.05 cached input, $1.25 cache write and $5 output per million.

The tests that keep the previous file seed hermes.prom with fixed content, so
a collector that wrongly wrote on failure would fail them.
"""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "hermes-metrics.py"

MODEL = "gpt-6.1-terra"
# The prices of the hermes role's defaults, USD per million tokens, from
# developers.openai.com/api/docs/models/gpt-6.1-terra, read 2026-12-16.
PRICES = {
    MODEL: {"input": 1.0, "cached_input": 0.05, "cache_write": 1.25, "output": 5.0},
}
BUDGET = 15.0

HEARTBEAT = "hermes_heartbeat_timestamp_seconds"
TELEGRAM = "hermes_telegram_connected"
SPEND = "hermes_spend_usd_total"
TOKENS = "hermes_tokens_total"
UNPRICED = "hermes_unpriced_tokens_total"
BUDGET_METRIC = "hermes_budget_usd"

# A fixed mtime for the state file, far from the time of any test run.
BEAT = 1765000000


def write_config(path, prices=None, budget=BUDGET):
    """The config file the hermes role writes: the prices and the budget."""
    config = {"prices": PRICES if prices is None else prices, "budget_usd": budget}
    path.write_text(json.dumps(config))


def write_state(path, gateway_state="running", telegram="connected", mtime=BEAT):
    """The gateway state file, as the gateway rewrites it about every 30
    seconds while it runs, with a fixed mtime."""
    state = {
        "gateway_state": gateway_state,
        "updated_at": "2026-12-16T10:00:00Z",
        "pid": 42,
        "platforms": {"telegram": {"state": telegram}, "api_server": {"state": "disabled"}},
    }
    path.write_text(json.dumps(state))
    os.utime(path, (mtime, mtime))


def row(
    model=MODEL,
    input_tokens=0,
    output_tokens=0,
    cache_read_tokens=0,
    cache_write_tokens=0,
    reasoning_tokens=0,
):
    """One row of session_model_usage. input_tokens excludes the cached
    tokens, and reasoning is billed as output, never added to output_tokens."""
    return (
        model,
        input_tokens,
        output_tokens,
        cache_read_tokens,
        cache_write_tokens,
        reasoning_tokens,
    )


def write_database(path, rows=(), with_table=True):
    """A state.db with the schema of the gateway, in WAL mode, holding rows."""
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        if with_table:
            connection.execute(
                "CREATE TABLE session_model_usage ("
                "session_id TEXT, model TEXT, billing_provider TEXT, billing_base_url TEXT,"
                " billing_mode TEXT, task TEXT, api_call_count INT, input_tokens INT,"
                " output_tokens INT, cache_read_tokens INT, cache_write_tokens INT,"
                " reasoning_tokens INT, estimated_cost_usd REAL, actual_cost_usd REAL,"
                " cost_status TEXT, cost_source TEXT, first_seen REAL, last_seen REAL)"
            )
            for record in rows:
                connection.execute(
                    "INSERT INTO session_model_usage (model, input_tokens, output_tokens,"
                    " cache_read_tokens, cache_write_tokens, reasoning_tokens)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    record,
                )
        connection.commit()
    finally:
        connection.close()


def make_files(
    tmp_path,
    *,
    config=True,
    state=True,
    database=True,
    rows=(),
    with_table=True,
    prices=None,
    budget=BUDGET,
):
    """The files of one run, as the deploy leaves them. Each file can be left
    out, as before the first start of the gateway or the first message."""
    paths = {
        "textfile": tmp_path / "textfile",
        "config": tmp_path / "config.json",
        "state": tmp_path / "gateway_state.json",
        "database": tmp_path / "state.db",
    }
    paths["textfile"].mkdir()
    if config:
        write_config(paths["config"], prices, budget)
    if state:
        write_state(paths["state"])
    if database:
        write_database(paths["database"], rows, with_table)
    return paths


def run_metrics(paths):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "HERMES_GATEWAY_STATE": str(paths["state"]),
            "HERMES_DATABASE": str(paths["database"]),
            "HERMES_METRICS_CONFIG": str(paths["config"]),
            "TEXTFILE_DIR": str(paths["textfile"]),
        },
    )


def output_path(paths):
    return paths["textfile"] / "hermes.prom"


def lines_of(paths):
    """The sample lines of hermes.prom, without HELP and TYPE."""
    text = output_path(paths).read_text()
    return [line for line in text.splitlines() if line and not line.startswith("#")]


def has_metric(paths, name):
    return any(
        line.startswith(name + " ") or line.startswith(name + "{") for line in lines_of(paths)
    )


def value_of(paths, name):
    """The value of a metric, as a float. Fails when it is not published."""
    for line in lines_of(paths):
        if line.startswith(name + " ") or line.startswith(name + "{"):
            return float(line.rsplit(" ", 1)[1])
    raise AssertionError(f"{name} is not in hermes.prom: {lines_of(paths)}")


def kind_value(paths, kind):
    return value_of(paths, f'{TOKENS}{{kind="{kind}"}}')


def test_the_heartbeat_is_the_mtime_of_the_running_gateway_state(tmp_path):
    paths = make_files(tmp_path, rows=[row(input_tokens=10)])
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert value_of(paths, HEARTBEAT) == BEAT
    assert value_of(paths, BUDGET_METRIC) == BUDGET
    # Written to a temporary file and renamed: no temporary file is left.
    assert not (paths["textfile"] / ".hermes-metrics.prom.tmp").exists()


def test_the_heartbeat_is_omitted_while_the_gateway_is_not_running(tmp_path):
    paths = make_files(tmp_path)
    write_state(paths["state"], gateway_state="stopped", telegram="disconnected")
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert not has_metric(paths, HEARTBEAT)
    assert value_of(paths, TELEGRAM) == 0
    assert value_of(paths, BUDGET_METRIC) == BUDGET


@pytest.mark.parametrize(
    "telegram, expected", [("connected", 1), ("retrying", 0), ("disconnected", 0)]
)
def test_telegram_connected_is_one_only_when_connected(tmp_path, telegram, expected):
    paths = make_files(tmp_path)
    write_state(paths["state"], telegram=telegram)
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert value_of(paths, TELEGRAM) == expected


def test_both_files_missing_removes_the_prom(tmp_path):
    paths = make_files(tmp_path, state=False, database=False)
    output_path(paths).write_text(f"{BUDGET_METRIC} {BUDGET}\n")
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert result.stderr.strip()
    assert not output_path(paths).exists()
    assert not (paths["textfile"] / ".hermes-metrics.prom.tmp").exists()


def test_a_missing_database_keeps_the_heartbeat_and_omits_the_spend(tmp_path):
    # Before the first message there is no state.db: the heartbeat and the
    # budget stay, and the spend counters are omitted, not zero.
    paths = make_files(tmp_path, database=False)
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert value_of(paths, HEARTBEAT) == BEAT
    assert value_of(paths, BUDGET_METRIC) == BUDGET
    assert not has_metric(paths, SPEND)
    assert not has_metric(paths, TOKENS)
    assert not has_metric(paths, UNPRICED)


def test_a_missing_state_file_keeps_the_spend_and_omits_the_heartbeat(tmp_path):
    # hermes.prom is removed only when neither file exists.
    paths = make_files(tmp_path, state=False, rows=[row(input_tokens=10)])
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert not has_metric(paths, HEARTBEAT)
    assert not has_metric(paths, TELEGRAM)
    assert value_of(paths, SPEND) == pytest.approx(10 / 1_000_000)
    assert value_of(paths, BUDGET_METRIC) == BUDGET


def test_an_unparsable_gateway_state_omits_the_heartbeat_but_keeps_the_spend(tmp_path):
    paths = make_files(tmp_path, rows=[row(input_tokens=10)])
    paths["state"].write_text("{not json")
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert result.stderr.strip()
    assert not has_metric(paths, HEARTBEAT)
    assert not has_metric(paths, TELEGRAM)
    assert value_of(paths, SPEND) == pytest.approx(10 / 1_000_000)


def test_an_empty_database_publishes_zero_counters(tmp_path):
    # The database exists but holds no usage yet, not even the table: the
    # counters are published at zero, the database not being missing.
    paths = make_files(tmp_path, with_table=False)
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert value_of(paths, HEARTBEAT) == BEAT
    assert value_of(paths, SPEND) == pytest.approx(0.0)
    assert kind_value(paths, "input") == 0
    assert kind_value(paths, "output") == 0
    assert value_of(paths, UNPRICED) == 0


def test_reading_the_database_creates_no_file_beside_it(tmp_path):
    # Run as root, the collector must never create state.db-shm or -wal:
    # files owned by root that the gateway, another user in its container,
    # could not open after its next start.
    paths = make_files(tmp_path, rows=[row(input_tokens=1_000_000)])
    before = sorted(path.name for path in tmp_path.iterdir())
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert value_of(paths, SPEND) == pytest.approx(1.0)
    assert sorted(path.name for path in tmp_path.iterdir()) == before


def test_the_spend_prices_the_tokens_of_the_priced_model(tmp_path):
    paths = make_files(
        tmp_path,
        rows=[
            row(
                input_tokens=1_000_000,
                output_tokens=1_000_000,
                cache_read_tokens=1_000_000,
                cache_write_tokens=1_000_000,
            )
        ],
    )
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    # $1 input + $0.05 cached input + $1.25 cache write + $5 output, per
    # million tokens.
    assert value_of(paths, SPEND) == pytest.approx(7.3)
    assert kind_value(paths, "input") == 1_000_000
    assert kind_value(paths, "cache_read") == 1_000_000
    assert kind_value(paths, "cache_write") == 1_000_000
    assert kind_value(paths, "output") == 1_000_000


def test_reasoning_tokens_are_not_added_to_output(tmp_path):
    # Reasoning is billed as output; reasoning_tokens is never added.
    paths = make_files(tmp_path, rows=[row(output_tokens=1_000_000, reasoning_tokens=500_000)])
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert kind_value(paths, "output") == 1_000_000
    assert value_of(paths, SPEND) == pytest.approx(5.0)


def test_input_tokens_exclude_cached_tokens(tmp_path):
    paths = make_files(tmp_path, rows=[row(input_tokens=100, cache_read_tokens=50)])
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert kind_value(paths, "input") == 100
    assert kind_value(paths, "cache_read") == 50
    assert value_of(paths, SPEND) == pytest.approx(100 / 1_000_000 + 50 * 0.05 / 1_000_000)


def test_unpriced_models_count_their_tokens_but_not_their_spend(tmp_path):
    paths = make_files(
        tmp_path,
        rows=[
            row(
                model="gpt-6-luna",
                input_tokens=10,
                output_tokens=20,
                cache_read_tokens=5,
                cache_write_tokens=1,
            )
        ],
    )
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert value_of(paths, UNPRICED) == 36
    assert value_of(paths, SPEND) == pytest.approx(0.0)
    # hermes_tokens_total counts the priced rows only.
    assert kind_value(paths, "input") == 0
    assert kind_value(paths, "output") == 0


def test_the_spend_sums_over_models_and_rows(tmp_path):
    luna = {"input": 2.0, "cached_input": 0.1, "cache_write": 2.5, "output": 10.0}
    prices = {**PRICES, "gpt-6.1-luna": luna}
    paths = make_files(
        tmp_path,
        prices=prices,
        rows=[row(input_tokens=500_000), row(model="gpt-6.1-luna", output_tokens=100_000)],
    )
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert value_of(paths, SPEND) == pytest.approx(0.5 + 1.0)


def test_the_budget_comes_from_the_config(tmp_path):
    paths = make_files(tmp_path, budget=20.0)
    result = run_metrics(paths)
    assert result.returncode == 0, result.stderr
    assert value_of(paths, BUDGET_METRIC) == 20.0


def test_a_corrupt_database_keeps_the_previous_file(tmp_path):
    paths = make_files(tmp_path)
    previous = f"{BUDGET_METRIC} {BUDGET}\n"
    output_path(paths).write_text(previous)
    paths["database"].write_bytes(b"this is not a database")
    result = run_metrics(paths)
    assert result.returncode != 0
    assert result.stderr.strip()
    assert output_path(paths).read_text() == previous
    assert not (paths["textfile"] / ".hermes-metrics.prom.tmp").exists()


def test_an_unreadable_config_keeps_the_previous_file(tmp_path):
    paths = make_files(tmp_path, config=False)
    previous = f"{BUDGET_METRIC} {BUDGET}\n"
    output_path(paths).write_text(previous)
    result = run_metrics(paths)
    assert result.returncode != 0
    assert result.stderr.strip()
    assert output_path(paths).read_text() == previous
