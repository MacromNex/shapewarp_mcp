"""Thin wrapper around the real SHAPEwarp (Rust) command line.

The MCP server historically only ever produced mock results; ``use_mock=False``
silently fell back to the mock generator. This module locates the compiled
binary and runs it, so the real code path either works or fails loudly.

Binary resolution order:

1. ``$SHAPEWARP_BIN``
2. ``<project root>/repo/SHAPEwarp/target/release/SHAPEwarp``
3. ``SHAPEwarp`` on ``$PATH``
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Union, List

import pandas as pd

#: ``project_root`` relative to this file (scripts/lib/ -> repository root).
DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

RESULT_COLUMNS = [
    "query", "db_entry", "query_start", "query_end", "db_start", "db_end",
    "query_seed", "db_seed", "score", "pvalue", "evalue", "status",
]


class ShapewarpBinaryNotFound(FileNotFoundError):
    """Raised when real mode is requested but the SHAPEwarp binary is absent."""


def find_shapewarp_binary(project_root: Union[str, Path, None] = None) -> Optional[str]:
    """Return the path to the SHAPEwarp executable, or ``None`` if absent."""
    env_bin = os.environ.get("SHAPEWARP_BIN")
    if env_bin:
        candidate = Path(env_bin).expanduser()
        return str(candidate) if candidate.exists() and os.access(candidate, os.X_OK) else None

    root = Path(project_root) if project_root else DEFAULT_PROJECT_ROOT
    candidate = root / "repo" / "SHAPEwarp" / "target" / "release" / "SHAPEwarp"
    if candidate.exists() and os.access(candidate, os.X_OK):
        return str(candidate)

    return shutil.which("SHAPEwarp")


def require_shapewarp_binary(project_root: Union[str, Path, None] = None) -> str:
    """Like :func:`find_shapewarp_binary` but raise a helpful error if missing."""
    binary = find_shapewarp_binary(project_root)
    if not binary:
        raise ShapewarpBinaryNotFound(
            "SHAPEwarp binary not found: real mode (use_mock=False) needs the "
            "compiled tool. Set $SHAPEWARP_BIN or build it with "
            "'cd repo/SHAPEwarp && cargo build --release'."
        )
    return binary


def _build_env(binary: str) -> dict:
    """Environment for the child process: make sibling shared libs findable."""
    env = dict(os.environ)
    lib_dir = str(Path(binary).resolve().parent.parent.parent / "lib")
    if Path(lib_dir).is_dir():
        env["LD_LIBRARY_PATH"] = lib_dir + os.pathsep + env.get("LD_LIBRARY_PATH", "")
    return env


#: The real binary writes a tab-separated table with these headers
#: (``Query  DB field  Qstart  Qend  Dstart  Dend  Qseed  Dseed  Score  P-value
#: E-value`` plus a trailing unnamed status column). Map them onto the column
#: names the mock path / README use.
COLUMN_ALIASES = {
    "query": "query",
    "db field": "db_entry",
    "db_field": "db_entry",
    "db_entry": "db_entry",
    "qstart": "query_start",
    "qend": "query_end",
    "query_start": "query_start",
    "query_end": "query_end",
    "dstart": "db_start",
    "dend": "db_end",
    "db_start": "db_start",
    "db_end": "db_end",
    "qseed": "query_seed",
    "dseed": "db_seed",
    "query_seed": "query_seed",
    "db_seed": "db_seed",
    "score": "score",
    "p-value": "pvalue",
    "p_value": "pvalue",
    "pvalue": "pvalue",
    "e-value": "evalue",
    "e_value": "evalue",
    "evalue": "evalue",
    "status": "status",
}


def parse_results_file(results_path: Union[str, Path]) -> pd.DataFrame:
    """Parse a SHAPEwarp ``results.out`` table into a canonical DataFrame."""
    results_path = Path(results_path)
    if not results_path.exists():
        raise FileNotFoundError(f"SHAPEwarp produced no results file: {results_path}")

    # Upstream writes TSV with a trailing tab (the status column has no name);
    # fall back to whitespace for hand-written fixtures.
    df = pd.read_csv(results_path, sep="\t", engine="python", skipinitialspace=True)
    if df.shape[1] <= 1:
        df = pd.read_csv(results_path, sep=r"\s+", skipinitialspace=True, engine="python")

    columns = [str(c).strip() for c in df.columns]
    if columns and columns[-1].lower().startswith("unnamed"):
        # the trailing, unnamed field holds the significance symbol
        columns[-1] = "status"
    mapped = [COLUMN_ALIASES.get(c.lower(), c.lower()) for c in columns]
    df.columns = mapped

    missing = [c for c in RESULT_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(
            f"Unexpected SHAPEwarp results format {columns}; missing {missing}"
        )
    df = df.dropna(how="all")
    return df[RESULT_COLUMNS].reset_index(drop=True)


def run_shapewarp_search(
    binary: str,
    query_file: Union[str, Path],
    database_file: Union[str, Path],
    threads: Optional[int] = None,
    max_reactivity: Optional[float] = None,
    max_align_overlap: Optional[float] = None,
    inclusion_evalue: Optional[float] = None,
    report_evalue: Optional[float] = None,
    keep_dir: Union[str, Path, None] = None,
) -> pd.DataFrame:
    """Run a real SHAPEwarp search and return the parsed results table."""
    created_tmp = keep_dir is None
    work_dir = Path(keep_dir) if keep_dir else Path(tempfile.mkdtemp(prefix="shapewarp_"))
    out_dir = work_dir / "out"

    cmd: List[str] = [
        binary,
        "--database", str(database_file),
        "--query", str(query_file),
        "--output", str(out_dir),
        "--overwrite",
    ]
    if threads is not None:
        cmd += ["--threads", str(int(threads))]
    if max_reactivity is not None:
        cmd += ["--max-reactivity", str(max_reactivity)]
    if max_align_overlap is not None:
        cmd += ["--max-align-overlap", str(max_align_overlap)]
    if inclusion_evalue is not None:
        cmd += ["--inclusion-evalue", str(inclusion_evalue)]
    if report_evalue is not None:
        cmd += ["--report-evalue", str(report_evalue)]

    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, env=_build_env(binary), check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                "SHAPEwarp search failed "
                f"(exit {proc.returncode}): {(proc.stderr or proc.stdout).strip()[-500:]}"
            )
        return parse_results_file(out_dir / "results.out")
    finally:
        # The scratch directory is an implementation detail; callers that want
        # to inspect it pass keep_dir explicitly.
        if created_tmp:
            shutil.rmtree(work_dir, ignore_errors=True)


def dump_database(
    binary: str,
    input_file: Union[str, Path],
    output_file: Union[str, Path],
) -> None:
    """Convert an XML (or directory of XML) database into SHAPEwarp's DB format."""
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        binary,
        "--database", str(input_file),
        "--dump-db", str(output_file),
    ]
    proc = subprocess.run(
        cmd, capture_output=True, text=True, env=_build_env(binary), check=False,
    )
    if proc.returncode != 0 or not output_file.exists() or output_file.stat().st_size == 0:
        raise RuntimeError(
            "SHAPEwarp database dump failed "
            f"(exit {proc.returncode}): {(proc.stderr or proc.stdout).strip()[-500:]}"
        )
