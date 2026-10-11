"""Regression suite for the SHAPEwarp MCP server.

Covers the defects fixed after the README walk-through: the stdio
transport, the CLI machine contract, config handling, the job pipeline,
batch aggregation and the real-binary plumbing.
"""

import asyncio
import inspect
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# The standalone scripts import their helpers as "lib.*" (scripts/ is on
# sys.path), so the tests use the same module path to avoid loading
# scripts/lib/shapewarp.py twice under two different names.
sys.path.insert(0, str(ROOT / "scripts"))

EXAMPLES = ROOT / "examples" / "data"
QUERY = EXAMPLES / "query.txt"
SHORT_QUERY = EXAMPLES / "valid_query.txt"
DATABASE = EXAMPLES / "test.db"
XML_DB = EXAMPLES / "test_db.xml"
PY = sys.executable


def _run(args, **kw):
    return subprocess.run([PY] + args, cwd=str(ROOT), capture_output=True,
                          text=True, timeout=300, **kw)


# ---------------------------------------------------------------- config ----

def test_flatten_config_lifts_sections():
    from scripts.lib.io import flatten_config

    flat = flatten_config({
        "search": {"max_reactivity": 3.0, "use_mock": True},
        "mock_settings": {"hits_per_query": 7},
        "output": {"format": "tsv"},
        "classification": {"labels": {"structured": "s"}},
    })
    assert flat["max_reactivity"] == 3.0
    assert flat["hits_per_query"] == 7
    assert flat["format"] == "tsv"
    # nested dicts such as classification.labels are not flattened into junk keys
    assert "structured" not in flat


def test_flatten_config_toplevel_scalar_wins():
    from scripts.lib.io import flatten_config

    flat = flatten_config({"max_reactivity": 9.0, "search": {"max_reactivity": 1.0}})
    assert flat["max_reactivity"] == 9.0


def test_nested_config_is_honoured(tmp_path):
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"search": {"mock_hits_per_query": 7,
                                          "max_reactivity": 3.0}}))
    from scripts.shape_search import run_shape_search

    result = run_shape_search(QUERY, DATABASE, config=json.loads(cfg.read_text()))
    assert result["metadata"]["config"]["mock_hits_per_query"] == 7
    assert result["summary"]["total_hits"] == 7


# -------------------------------------------------- example scripts ----

MALFORMED_FIXTURES = [
    "query_invalid_base", "query_invalid_lengths", "query_invalid_reactivity",
    "query_truncated_sequence", "query_truncated_reactivities",
    "query_empty_sequence",
]


@pytest.mark.parametrize("fixture", MALFORMED_FIXTURES)
def test_use_case_1_rejects_malformed_input(fixture, tmp_path):
    proc = _run(["examples/use_case_1_shape_search.py", "--use-mock",
                 "--query", str(EXAMPLES / f"{fixture}.txt"),
                 "--database", str(DATABASE),
                 "--output", str(tmp_path / "out")])
    assert proc.returncode != 0, proc.stdout + proc.stderr


@pytest.mark.parametrize("fixture", MALFORMED_FIXTURES)
def test_use_case_3_rejects_malformed_input(fixture, tmp_path):
    proc = _run(["examples/use_case_3_reactivity_analysis.py",
                 "--input", str(EXAMPLES / f"{fixture}.txt"),
                 "--output", str(tmp_path / "out")])
    assert proc.returncode != 0, proc.stdout + proc.stderr


def test_use_case_3_accepts_valid_input(tmp_path):
    proc = _run(["examples/use_case_3_reactivity_analysis.py",
                 "--input", str(QUERY), "--output", str(tmp_path / "out")])
    assert proc.returncode == 0, proc.stdout + proc.stderr


# ---------------------------------------------------------- config keys ----

#: Keys each shipped config is allowed to declare. Everything listed here is
#: read by the matching script; adding a key without wiring it up must fail.
HONOURED_CONFIG_KEYS = {
    "shape_search_config.json": {
        "max_reactivity", "max_align_overlap", "threads", "use_mock",
        "format", "output_format", "hits_per_query", "mock_hits_per_query",
        "significant_pvalue_threshold",
    },
    "database_conversion_config.json": {
        "output_format", "use_mock", "analyze_only", "generate_reports",
    },
    "reactivity_analysis_config.json": {
        "normalize", "max_reactivity", "window_size", "classification_thresholds",
    },
}


def test_shipped_configs_only_use_honoured_keys():
    from scripts.lib.io import flatten_config

    for name, allowed in HONOURED_CONFIG_KEYS.items():
        raw = json.loads((ROOT / "configs" / name).read_text())
        ignored = set(flatten_config(raw)) - allowed
        assert not ignored, f"{name} declares keys the code ignores: {sorted(ignored)}"


def test_documented_hits_per_query_key_is_honoured(tmp_path):
    from scripts.shape_search import run_shape_search

    cfg = json.loads((ROOT / "configs" / "shape_search_config.json").read_text())
    cfg["mock_settings"]["hits_per_query"] = 5
    result = run_shape_search(QUERY, DATABASE, config=cfg)
    assert result["summary"]["total_hits"] == 5


def test_output_format_key_is_honoured(tmp_path):
    from scripts.shape_search import run_shape_search

    result = run_shape_search(QUERY, DATABASE, output_dir=tmp_path,
                              config={"output": {"format": "csv"}})
    assert result["output_file"].endswith("search_results.csv")
    assert (tmp_path / "search_results.csv").exists()


# ------------------------------------------------------------- jsonable ----

def test_to_jsonable_handles_dataframes_and_nan():
    from scripts.lib.io import to_jsonable

    df = pd.DataFrame({"a": [1, 2], "b": [np.float64(1.5), np.nan]})
    out = to_jsonable({"df": df, "n": np.int64(3)})
    assert out["df"] == [{"a": 1, "b": 1.5}, {"a": 2, "b": None}]
    assert out["n"] == 3
    json.dumps(out)  # must not raise


# ------------------------------------------------------- MCP tool config ----

def test_mcp_config_file_is_honoured(tmp_path):
    """config_file used to be forwarded as a *path* to code expecting a dict."""
    from src.server import analyze_reactivity_profiles

    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"processing": {"normalize": True},
                               "analysis": {"window_size": 20}}))
    result = analyze_reactivity_profiles(str(QUERY), config_file=str(cfg))
    assert result["status"] == "success", result
    assert result["metadata"]["config"]["normalize"] is True
    assert result["metadata"]["config"]["window_size"] == 20


def test_mcp_explicit_args_override_config_file(tmp_path):
    from src.server import analyze_reactivity_profiles

    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"analysis": {"window_size": 20}}))
    result = analyze_reactivity_profiles(str(QUERY), config_file=str(cfg),
                                         window_size=5)
    assert result["metadata"]["config"]["window_size"] == 5


def test_mcp_defaults_do_not_clobber_config(tmp_path):
    """The tool must not force use_mock/output_format over the config file."""
    from src.server import search_shape_profiles

    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"search": {"use_mock": False},
                               "output": {"format": "csv"}}))
    result = search_shape_profiles(str(QUERY), str(DATABASE), config_file=str(cfg))
    assert result["metadata"]["config"]["use_mock"] is False
    assert result["metadata"]["config"]["output_format"] == "csv"
    assert result["metadata"]["search_method"] == "shapewarp"


def test_mcp_defaults_match_script_defaults():
    from src.server import analyze_reactivity_profiles, search_shape_profiles

    default_window = analyze_reactivity_profiles(str(QUERY))["metadata"]["config"]["window_size"]
    assert default_window == 15, "MCP tool default must match the script default"
    assert search_shape_profiles(str(QUERY), str(DATABASE))["metadata"]["search_method"] == "mock"


def test_flatten_config_accepts_a_path(tmp_path):
    from scripts.lib.io import flatten_config

    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"search": {"max_reactivity": 2.5}}))
    assert flatten_config(str(cfg))["max_reactivity"] == 2.5


@pytest.mark.parametrize("bad", [-3, 2.5, True])
def test_get_job_log_rejects_bad_tail(tmp_path, bad):
    """A negative/odd tail used to return the wrong slice silently."""
    from src.jobs.manager import JobManager

    jm = JobManager(jobs_dir=tmp_path)
    with pytest.raises(ValueError):
        jm.get_job_log("whatever", tail=bad)


def test_get_job_log_tail_zero_returns_everything(tmp_path):
    from src.jobs.manager import JobManager

    job = tmp_path / "abcd"
    job.mkdir(parents=True)
    (job / "job.log").write_text("".join(f"l{i}\n" for i in range(5)))
    (job / "metadata.json").write_text("{}")
    log = JobManager(jobs_dir=tmp_path).get_job_log("abcd", tail=0)
    assert len(log["log_lines"]) == 5 and log["total_lines"] == 5


# ------------------------------------------------------------------ CLI ----

def test_cli_bad_input_exits_nonzero():
    proc = _run(["scripts/shape_search.py", "--query", "/nonexistent.txt",
                 "--database", str(DATABASE)])
    assert proc.returncode != 0, proc.stdout + proc.stderr


def test_cli_writes_result_json(tmp_path):
    out = tmp_path / "res.json"
    proc = _run(["scripts/reactivity_analysis.py", "--input", str(QUERY),
                 "--result-json", str(out)])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(out.read_text())
    assert payload["metadata"]["num_entries"] == 1


# --------------------------------------------- malformed database/profile ----

MALFORMED_XML = {
    "no sequence":
        "<?xml version='1.0'?><data><transcript id='x' length='3'></transcript></data>",
    "no reactivities":
        "<?xml version='1.0'?><data><transcript id='x' length='3'>"
        "<sequence>ACG</sequence></transcript></data>",
}


@pytest.mark.parametrize("case", sorted(MALFORMED_XML))
def test_malformed_xml_database_is_rejected(case, tmp_path):
    from scripts.database_conversion import run_database_conversion

    xml = tmp_path / f"{case}.xml"
    xml.write_text(MALFORMED_XML[case])
    with pytest.raises(ValueError):
        run_database_conversion(xml, output_file=tmp_path / "out.csv",
                                output_format="csv")


def test_valid_xml_database_still_converts(tmp_path):
    from scripts.database_conversion import run_database_conversion

    out = tmp_path / "out.csv"
    result = run_database_conversion(XML_DB, output_file=out, output_format="csv")
    assert result["metadata"]["num_transcripts"] == 1
    assert out.exists()


def test_empty_reactivity_profile_does_not_divide_by_zero():
    from scripts.lib.utils import analyze_reactivity_profile

    stats = analyze_reactivity_profile(
        {"id": "t", "sequence": "", "reactivities": np.array([])})
    assert stats["coverage"] == 0.0
    assert stats["structured_fraction"] == 0.0
    assert stats["total_measurements"] == 0


# ------------------------------------------------------ malformed input ----

@pytest.mark.parametrize("fixture", [
    "query_empty_sequence",
    "query_truncated_sequence",
    "query_truncated_reactivities",
    "query_invalid_reactivity",
])
def test_malformed_query_fixtures_are_rejected(fixture):
    """The shipped 'error case' fixtures must not be accepted silently."""
    from scripts.shape_search import run_shape_search

    with pytest.raises(ValueError):
        run_shape_search(EXAMPLES / f"{fixture}.txt", DATABASE)


@pytest.mark.parametrize("fixture", ["query", "query_align", "valid_query"])
def test_valid_query_fixtures_still_parse(fixture):
    from scripts.shape_search import run_shape_search

    result = run_shape_search(EXAMPLES / f"{fixture}.txt", DATABASE)
    assert result["summary"]["total_hits"] >= 1


def test_malformed_fixture_exits_nonzero_on_the_cli():
    proc = _run(["scripts/shape_search.py", "--query",
                 str(EXAMPLES / "query_invalid_reactivity.txt"),
                 "--database", str(DATABASE)])
    assert proc.returncode != 0, proc.stdout


def test_cli_marks_mock_results():
    """Synthetic results must not be reported as a plain success."""
    proc = _run(["scripts/shape_search.py", "--query", str(QUERY),
                 "--database", str(DATABASE)])
    assert proc.returncode == 0
    assert "MOCK" in proc.stdout

    real = _run(["scripts/shape_search.py", "--query", str(QUERY),
                 "--database", str(DATABASE), "--no-use-mock"])
    assert real.returncode == 0
    out = real.stdout
    assert "MOCK" not in out and "shapewarp" in out


def test_summary_best_hit_is_tied_to_the_top_score():
    """best_score/best_pvalue are independent stats; best_hit ties them."""
    from scripts.shape_search import run_shape_search

    result = run_shape_search(QUERY, DATABASE)
    summary = result["summary"]
    top = max(result["results"], key=lambda r: r["score"])

    assert summary["best_hit"]["db_entry"] == top["db_entry"]
    assert summary["best_hit"]["score"] == top["score"]
    assert summary["best_hit"]["pvalue"] == top["pvalue"]
    assert summary["best_hit"]["evalue"] == top["evalue"]
    # best_pvalue is documented as the *minimum* p-value, not the top hit's
    assert summary["best_pvalue"] == min(r["pvalue"] for r in result["results"])


def test_summary_best_hit_absent_when_no_hits():
    from scripts.shape_search import analyze_search_results

    import pandas as pd

    summary = analyze_search_results(pd.DataFrame(), {})
    assert summary["best_hit"] is None and summary["best_score"] is None


# ----------------------------------------------------------------- mock ----

def test_short_query_mock_does_not_crash():
    from scripts.shape_search import run_shape_search

    result = run_shape_search(SHORT_QUERY, DATABASE, use_mock=True)
    for row in result["results"]:
        assert 0 <= row["query_start"] < row["query_end"]


# -------------------------------------------------------- output format ----

@pytest.mark.parametrize("fmt,check", [
    ("binary", lambda p: p.read_bytes()[:12] == b"SHAPEWARP_DB"),
    ("csv", lambda p: "sequence_length" in p.read_text()),
    ("json", lambda p: "transcripts" in json.loads(p.read_text())),
])
def test_output_format_variants(tmp_path, fmt, check):
    out = tmp_path / f"converted.{fmt}"
    proc = _run(["scripts/database_conversion.py", "--input", str(XML_DB),
                 "--output", str(out), "--output-format", fmt])
    assert proc.returncode == 0, proc.stderr
    assert check(out)


def test_output_format_invalid_raises():
    from scripts.database_conversion import run_database_conversion

    with pytest.raises(ValueError):
        run_database_conversion(XML_DB, "/tmp/whatever.db",
                                config={"output_format": "yaml"})


@pytest.mark.parametrize("bad", [0, -1, 1.5, "big", True])
def test_window_size_must_be_a_positive_integer(bad):
    from scripts.reactivity_analysis import run_reactivity_analysis

    with pytest.raises(ValueError):
        run_reactivity_analysis(QUERY, window_size=bad)


@pytest.mark.parametrize("window", [1, 5, 15, 100])
def test_window_size_row_count(window):
    from scripts.reactivity_analysis import run_reactivity_analysis

    result = run_reactivity_analysis(QUERY, window_size=window)
    assert len(result["sliding_window_analysis"]) == 100 - window + 1


def test_sliding_window_helper_rejects_non_positive():
    from scripts.lib.utils import calculate_sliding_window_stats

    with pytest.raises(ValueError):
        calculate_sliding_window_stats(np.arange(5.0), 0)


def test_cli_window_size_zero_exits_nonzero():
    proc = _run(["scripts/reactivity_analysis.py", "--input", str(QUERY),
                 "--window-size", "0"])
    assert proc.returncode != 0, proc.stdout


def test_get_job_log_survives_non_utf8(tmp_path):
    from src.jobs.manager import JobManager

    script = tmp_path / "binary_out.py"
    script.write_text("import sys, argparse\n"
                      "p = argparse.ArgumentParser(); p.add_argument('--result-json')\n"
                      "p.parse_args()\n"
                      "sys.stdout.buffer.write(b'\\xffbad')\n")
    jm = JobManager(jobs_dir=tmp_path / "jobs")
    sub = jm.submit_job(str(script), {})
    for _ in range(60):
        status = jm.get_job_status(sub["job_id"])["status"]
        if status in ("completed", "failed"):
            break
        time.sleep(0.2)
    log = jm.get_job_log(sub["job_id"])
    assert log["status"] == "success"
    assert "bad" in log["log_lines"][0]


def test_normalize_reactivities_stays_in_unit_range_with_cap():
    """Capping must apply to the normalised array, not only to min/max."""
    from scripts.lib.utils import normalize_reactivities

    out = normalize_reactivities(np.array([0.0, 0.5, 3.0, 5.9]), max_value=0.2)
    assert max(out) <= 1.0, out
    assert max(out) == 1.0 and min(out) == 0.0


def test_max_reactivity_caps_even_without_normalize():
    """use_case_3 / real SHAPEwarp cap unconditionally, not just when normalising."""
    from scripts.reactivity_analysis import run_reactivity_analysis

    uncapped = run_reactivity_analysis(QUERY)
    capped = run_reactivity_analysis(QUERY, max_reactivity=0.2)

    assert uncapped["analysis_summary"]["global_reactivity_stats"]["max"] > 0.2
    assert capped["analysis_summary"]["global_reactivity_stats"]["max"] == 0.2
    dist = capped["analysis_summary"]["classification_distribution"]
    assert dist.get("structured", 0) == 100, dist


def test_mcp_tool_forwards_max_reactivity():
    from src.server import analyze_reactivity_profiles

    result = analyze_reactivity_profiles(str(QUERY), max_reactivity=0.2)
    assert result["status"] == "success"
    assert result["metadata"]["config"]["max_reactivity"] == 0.2
    assert result["analysis_summary"]["global_reactivity_stats"]["max"] == 0.2


# ----------------------------------------------------------- thresholds ----

def test_classification_thresholds_applied():
    from scripts.reactivity_analysis import run_reactivity_analysis

    default = run_reactivity_analysis(QUERY)
    strict = run_reactivity_analysis(QUERY, classification_thresholds=[0.9, 0.95])

    assert strict["metadata"]["config"]["classification_thresholds"] == [0.9, 0.95]
    # Raising the low cut-off must move nucleotides into 'structured'.
    d_default = default["analysis_summary"]["classification_distribution"]
    d_strict = strict["analysis_summary"]["classification_distribution"]
    assert d_strict["structured"] > d_default["structured"], (d_default, d_strict)


def test_classification_thresholds_must_increase():
    from scripts.reactivity_analysis import run_reactivity_analysis

    with pytest.raises(ValueError):
        run_reactivity_analysis(QUERY, classification_thresholds=[0.9, 0.1])


# ---------------------------------------------------------------- batch ----

def test_batch_partial_failure_is_reported(tmp_path):
    from scripts.shape_search import run_batch_shape_search

    result = run_batch_shape_search([QUERY, str(tmp_path / "missing.txt")],
                                    DATABASE, output_dir=tmp_path / "out")
    assert result["status"] == "partial"
    assert result["num_succeeded"] == 1
    assert result["num_failed"] == 1
    assert (tmp_path / "out" / "batch_summary.json").exists()


def test_batch_cli_reports_partial_failure(tmp_path):
    """The CLI dispatch in main() must reach batch mode and exit non-zero."""
    res = tmp_path / "res.json"
    proc = _run(["scripts/shape_search.py", "--query", str(QUERY),
                 str(tmp_path / "missing.txt"), "--database", str(DATABASE),
                 "--output", str(tmp_path / "out"), "--result-json", str(res)])
    assert proc.returncode != 0, proc.stdout
    payload = json.loads(res.read_text())
    assert payload["status"] == "partial"
    assert payload["num_failed"] == 1


def test_batch_all_fail(tmp_path):
    from scripts.shape_search import run_batch_shape_search

    result = run_batch_shape_search([str(tmp_path / "a.txt"), str(tmp_path / "b.txt")],
                                    DATABASE)
    assert result["status"] == "failed"
    assert result["num_failed"] == 2


def test_cancel_kills_grandchildren(tmp_path):
    """Cancelling a job must stop the whole process tree, not just the wrapper."""
    import os
    import sys as _sys
    from src.jobs.manager import JobManager

    child = tmp_path / "child.py"
    child.write_text("import time\ntime.sleep(120)\n")
    parent = tmp_path / "parent.py"
    parent.write_text(
        "import argparse, subprocess, sys, time\n"
        "p = argparse.ArgumentParser(); p.add_argument('--result-json')\n"
        "p.parse_args()\n"
        f"sub = subprocess.Popen([sys.executable, {str(child)!r}])\n"
        "print('child pid', sub.pid, flush=True)\n"
        "time.sleep(120)\n")

    jm = JobManager(jobs_dir=tmp_path / "jobs")
    sub = jm.submit_job(str(parent), {})
    child_pid = None
    for _ in range(40):
        log = jm.get_job_log(sub["job_id"])
        if log["status"] == "success" and log["log_lines"]:
            child_pid = int(log["log_lines"][0].split()[-1])
            break
        time.sleep(0.2)
    assert child_pid, "parent never reported its child pid"
    assert os.path.exists(f"/proc/{child_pid}")
    assert jm.cancel_job(sub["job_id"])["status"] == "success"
    for _ in range(40):
        if not os.path.exists(f"/proc/{child_pid}"):
            break
        time.sleep(0.2)
    assert not os.path.exists(f"/proc/{child_pid}"), "grandchild survived cancellation"


# -------------------------------------------------------- job manager ------

def test_build_script_command_bool_list_interpreter():
    from src.jobs.manager import build_script_command

    cmd = build_script_command("s.py", {"normalize": True, "use_mock": False,
                                        "query": ["a", "b"], "skip": None,
                                        "output": "out"}, python_executable="/py")
    assert cmd[:3] == ["/py", "s.py", "--normalize"]
    assert "--use_mock" not in cmd and "--skip" not in cmd
    assert cmd[cmd.index("--query"):cmd.index("--query") + 3] == ["--query", "a", "b"]


def test_job_result_channel(tmp_path):
    from src.jobs.manager import JobManager

    jm = JobManager(jobs_dir=tmp_path)
    sub = jm.submit_job(str(ROOT / "scripts" / "reactivity_analysis.py"),
                        {"input": str(QUERY), "output": str(tmp_path / "out")})
    deadline = time.time() + 60
    while time.time() < deadline:
        if jm.get_job_status(sub["job_id"])["status"] in ("completed", "failed"):
            break
        time.sleep(0.2)
    assert jm.get_job_status(sub["job_id"])["status"] == "completed"
    res = jm.get_job_result(sub["job_id"])
    assert res["status"] == "success"
    assert res["result"]["metadata"]["num_entries"] == 1


def test_cancel_pins_terminal_state(tmp_path):
    from src.jobs.manager import JobManager

    slow = tmp_path / "slow.py"
    slow.write_text("import argparse, time\n"
                    "p=argparse.ArgumentParser();p.add_argument('--result-json')\n"
                    "p.parse_args();time.sleep(30)\n")
    jm = JobManager(jobs_dir=tmp_path / "jobs")
    sub = jm.submit_job(str(slow), {})
    time.sleep(1)
    assert jm.cancel_job(sub["job_id"])["status"] == "success"
    time.sleep(1.5)
    assert jm.get_job_status(sub["job_id"])["status"] == "cancelled"


def test_metadata_poll_never_sees_truncated_json(tmp_path):
    from src.jobs.manager import JobManager

    jm = JobManager(jobs_dir=tmp_path / "jobs")
    errors = []
    stop = False

    def poll():
        while not stop:
            try:
                jm.list_jobs()
            except Exception as exc:  # json.JSONDecodeError would land here
                errors.append(repr(exc))

    import threading
    t = threading.Thread(target=poll)
    t.start()
    ids = [jm.submit_job(str(ROOT / "scripts" / "reactivity_analysis.py"),
                         {"input": str(QUERY)}, job_name=f"race{i}")["job_id"]
           for i in range(8)]
    for _ in range(200):
        if all(jm.get_job_status(i)["status"] in ("completed", "failed") for i in ids):
            break
        time.sleep(0.1)
    stop = True
    t.join()
    assert errors == []


# ---------------------------------------------------------- real binary ----

def test_real_search_cleans_up_its_scratch_dir():
    """Real searches must not leak /tmp/shapewarp_* directories."""
    from glob import glob

    from scripts.shape_search import run_shape_search

    if _binary() is None:
        pytest.skip("SHAPEwarp binary not built")
    before = set(glob("/tmp/shapewarp_*"))
    run_shape_search(QUERY, DATABASE, use_mock=False)
    after = set(glob("/tmp/shapewarp_*"))
    assert after - before == set(), f"scratch dirs leaked: {sorted(after - before)}"


def test_real_search_keeps_scratch_dir_when_asked(tmp_path):
    from scripts.lib.shapewarp import find_shapewarp_binary, run_shapewarp_search

    binary = find_shapewarp_binary()
    if binary is None:
        pytest.skip("SHAPEwarp binary not built")
    keep = tmp_path / "keep"
    run_shapewarp_search(binary, QUERY, DATABASE, keep_dir=keep)
    assert (keep / "out" / "results.out").exists()


def _binary():
    from lib.shapewarp import find_shapewarp_binary
    return find_shapewarp_binary()


@pytest.mark.skipif(_binary() is None, reason="SHAPEwarp binary not built")
def test_real_search_runs_the_binary():
    from scripts.shape_search import run_shape_search

    result = run_shape_search(QUERY, DATABASE, use_mock=False)
    assert result["metadata"]["search_method"] == "shapewarp"
    assert result["summary"]["total_hits"] >= 1


@pytest.mark.skipif(_binary() is not None, reason="binary present; covered above")
def test_real_mode_without_binary_fails_loudly():
    from lib.shapewarp import ShapewarpBinaryNotFound
    from scripts.shape_search import run_shape_search

    with pytest.raises(ShapewarpBinaryNotFound):
        run_shape_search(QUERY, DATABASE, use_mock=False)


def test_setup_commands_report_matches_quick_setup():
    """reports/setup_commands.json must mirror the real setup script."""
    sh = (ROOT / "quick_setup.sh").read_text()
    pip_lines = [l.strip() for l in sh.splitlines()
                 if l.startswith("./env/bin/pip install")]
    documented = json.loads((ROOT / "reports" / "setup_commands.json").read_text())
    assert pip_lines, "quick_setup.sh installs nothing"
    assert pip_lines[0] in documented["setup_commands"], documented


@pytest.mark.parametrize("script", [
    "scripts/shape_search.py",
    "scripts/database_conversion.py",
    "scripts/reactivity_analysis.py",
])
def test_readme_documents_every_script_flag(script):
    """Every argparse long option must be mentioned in README.md."""
    import ast

    src = (ROOT / script).read_text()
    tree = ast.parse(src)
    options = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "add_argument":
            for arg in node.args:
                if (isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                        and arg.value.startswith("--")):
                    options.add(arg.value.split()[0])
    readme = (ROOT / "README.md").read_text()
    missing = sorted(opt for opt in options if opt not in readme)
    assert not missing, f"{script}: flags missing from README: {missing}"


@pytest.mark.parametrize("config_name", [
    "shape_search_config.json",
    "database_conversion_config.json",
    "reactivity_analysis_config.json",
])
def test_configs_readme_snippet_matches_file(config_name):
    """The JSON snippet in configs/README.md must mirror the shipped file."""
    from scripts.lib.io import flatten_config

    readme = (ROOT / "configs" / "README.md").read_text()
    m = re.search(rf"### {re.escape(config_name)}\n.*?```json\n(.*?)\n```",
                  readme, re.S)
    assert m, f"no JSON snippet for {config_name} in configs/README.md"
    snippet = json.loads(m.group(1))
    real = json.loads((ROOT / "configs" / config_name).read_text())
    assert flatten_config(snippet) == flatten_config(real), (
        f"{config_name} snippet drifted from the file: "
        f"{sorted(flatten_config(snippet))} vs {sorted(flatten_config(real))}")


def test_docs_document_all_search_result_columns():
    """scripts/README.md and examples/README.md must list the real 12 columns."""
    head = (ROOT / "examples" / "README.md").read_text()
    from scripts.shape_search import DEFAULT_CONFIG  # noqa: F401  (proves import path)
    from scripts.lib.io import to_jsonable  # noqa: F401

    out = ROOT / "test_results" / "columns_probe"
    from scripts.shape_search import run_shape_search

    result = run_shape_search(ROOT / "examples/data/query.txt",
                              ROOT / "examples/data/test.db", output_dir=out)
    assert result["results"], "no mock results to derive columns from"
    columns = list(result["results"][0].keys())
    assert columns == [
        "query", "db_entry", "query_start", "query_end", "db_start", "db_end",
        "query_seed", "db_seed", "score", "pvalue", "evalue", "status",
    ], columns
    for doc in ["scripts/README.md", "examples/README.md"]:
        text = (ROOT / doc).read_text()
        missing = [c for c in columns if c not in text]
        assert not missing, f"{doc} omits columns: {missing}"


@pytest.mark.parametrize("script", [
    "scripts/shape_search.py",
    "scripts/database_conversion.py",
    "scripts/reactivity_analysis.py",
    "examples/use_case_1_shape_search.py",
    "examples/use_case_2_database_conversion.py",
    "examples/use_case_3_reactivity_analysis.py",
])
def test_no_dead_cli_flags(script):
    """Every parsed flag must actually be read (guard for BUG-AG/AK/AL)."""
    import ast

    src = (ROOT / script).read_text()
    dead = []
    for node in ast.walk(ast.parse(src)):
        if not (isinstance(node, ast.Call)
                and getattr(node.func, "attr", "") == "add_argument"):
            continue
        longs = [a.value for a in node.args
                 if isinstance(a, ast.Constant) and isinstance(a.value, str)
                 and a.value.startswith("--")]
        if not longs:
            continue
        dest = next((k.value for k in node.keywords
                     if k.arg == "dest" and isinstance(k.value, str)),
                    longs[0][2:].replace("-", "_"))
        if f"args.{dest}" not in src:
            dead.append(dest)
    assert not dead, f"{script} parses flags it never reads: {dead}"


def test_docs_do_not_show_a_bare_success_for_mock_runs():
    """The CLI marks mock runs; no user-facing doc may still quote a bare success."""
    for doc in ["README.md", "scripts/README.md", "examples/README.md", "configs/README.md"]:
        text = (ROOT / doc).read_text()
        assert "✅ Search completed successfully\n" not in text, \
            f"{doc} still shows the old, unmarked success headline"
        if "Search completed successfully" in text:
            assert "shapewarp" in text.split("Search completed successfully")[1][:40], \
                f"{doc} quotes a success headline without the method marker"


def test_historical_reports_are_labelled():
    """Every preserved upstream step report must say it is historical."""
    reports = sorted((ROOT / "reports").glob("step*.md"))
    assert reports, "no upstream step reports found"
    for report in reports:
        text = report.read_text()
        assert "Historical upstream artifact" in text, \
            f"{report.name} is not labelled as historical"
        assert "execution-log-1008.md" in text, \
            f"{report.name} does not point at the current execution log"


# ----------------------------------------------------------- docs guard ----

def test_readme_tool_tables_match_signatures():
    """The Available Tools tables must list exactly the real parameters."""
    from src.server import mcp

    sig = {t.name: list(inspect.signature(t.fn).parameters)
           for t in asyncio.run(mcp.list_tools())}
    text = (ROOT / "README.md").read_text()
    assert not [n for n in sig if f"`{n}`" not in text], "README omits some tools"

    # The five job tools are documented without a parameter column; the other
    # rows must list exactly the real parameters, in order.
    checked = 0
    for line in text.splitlines():
        m = re.match(r"\| `([a-z_]+)` \|.*\| (.*) \|$", line)
        if not m or m.group(1) not in sig:
            continue
        documented = [p.strip().strip("`") for p in m.group(2).split(",")]
        assert documented == sig[m.group(1)], (m.group(1), documented, sig[m.group(1)])
        checked += 1
    assert checked >= 7, f"only {checked} parameterised tool rows parsed"


# ------------------------------------------------------------- transport ----

def test_stdio_transport_serves_sync_tools():
    from fastmcp import Client

    async def main():
        async with Client(ROOT / "src" / "server.py") as client:
            tools = await client.list_tools()
            names = {t.name for t in tools}
            assert {"search_shape_profiles", "convert_database_format",
                    "analyze_reactivity_profiles"} <= names
            r = await client.call_tool(
                "search_shape_profiles",
                {"query_file": str(QUERY), "database_file": str(DATABASE)})
            assert not r.is_error
            return (r.structured_content or r.data)

    payload = asyncio.run(asyncio.wait_for(main(), timeout=90))
    assert payload["status"] == "success"
    assert payload["results"]
