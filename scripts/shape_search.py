#!/usr/bin/env python3
"""
Script: shape_search.py
Description: Search for structurally similar RNA sequences using SHAPE reactivity profiles

Original Use Case: examples/use_case_1_shape_search.py
Dependencies Removed: subprocess (SHAPEwarp binary), complex logging setup

Usage:
    python scripts/shape_search.py --query <query_file> --database <database_file> --output <output_dir>

Example:
    python scripts/shape_search.py --query examples/data/query.txt --database examples/data/test.db --output results/search
"""

# ==============================================================================
# Minimal Imports (only essential packages)
# ==============================================================================
import argparse
import json
from pathlib import Path
from typing import Union, Optional, Dict, Any, List

import pandas as pd

# Import shared library functions
import sys
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))
from lib.io import flatten_config, save_json, parse_shape_query_file, save_dataframe, validate_shape_data, to_jsonable
from lib.shapewarp import require_shapewarp_binary, run_shapewarp_search
from lib.utils import generate_mock_search_results

# ==============================================================================
# Configuration (extracted from use case)
# ==============================================================================
DEFAULT_CONFIG = {
    "max_reactivity": 1.0,
    "max_align_overlap": 0.5,
    "threads": None,
    "output_format": "tsv",
    "use_mock": True,  # Default to mock mode for MCP compatibility
    "mock_hits_per_query": 3,
    "significant_pvalue_threshold": 1e-5
}

# ==============================================================================
# Core Function (main logic extracted from use case)
# ==============================================================================
def run_shape_search(
    query_file: Union[str, Path],
    database_file: Union[str, Path],
    output_dir: Optional[Union[str, Path]] = None,
    config: Optional[Dict[str, Any]] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Search for structurally similar RNA sequences using SHAPE reactivity profiles.

    Args:
        query_file: Path to query file with RNA sequences and SHAPE reactivities
        database_file: Path to database file with reference sequences
        output_dir: Directory to save search results (optional)
        config: Configuration dict (uses DEFAULT_CONFIG if not provided)
        **kwargs: Override specific config parameters

    Returns:
        Dict containing:
            - results: DataFrame with search results
            - output_file: Path to output file (if saved)
            - metadata: Execution metadata
            - summary: Search results summary

    Example:
        >>> result = run_shape_search("query.txt", "database.db", "output/")
        >>> print(f"Found {len(result['results'])} hits")
    """
    # Setup
    query_file = Path(query_file)
    database_file = Path(database_file)
    config = {**DEFAULT_CONFIG, **flatten_config(config), **kwargs}

    if not query_file.exists():
        raise FileNotFoundError(f"Query file not found: {query_file}")

    if not database_file.exists():
        raise FileNotFoundError(f"Database file not found: {database_file}")

    # Parse query file
    try:
        query_entries = parse_shape_query_file(query_file)
    except Exception as e:
        raise ValueError(f"Failed to parse query file: {e}")

    if not query_entries:
        raise ValueError("No valid query entries found in query file")

    # Validate query data
    validation_errors = validate_shape_data(query_entries)
    if validation_errors:
        raise ValueError(f"Query validation failed: {'; '.join(validation_errors)}")

    # Generate search results (mock mode for MCP compatibility)
    if config.get("use_mock", True):
        results_df = generate_mock_search_results(
            query_entries,
            # 'hits_per_query' is the name documented in configs/README.md;
            # 'mock_hits_per_query' is the historical internal name. The
            # documented name must win, otherwise DEFAULT_CONFIG's internal
            # key would shadow it.
            num_hits_per_query=config.get(
                "hits_per_query", config.get("mock_hits_per_query", 3)
            )
        )
        search_method = "mock"
    else:
        # Real mode: run the compiled SHAPEwarp binary. Never fall back to
        # mock results silently - a missing/broken binary must surface.
        binary = require_shapewarp_binary()
        results_df = run_shapewarp_search(
            binary,
            query_file=query_file,
            database_file=database_file,
            threads=config.get("threads"),
            max_reactivity=config.get("max_reactivity"),
            max_align_overlap=config.get("max_align_overlap"),
            inclusion_evalue=config.get("inclusion_evalue"),
            report_evalue=config.get("report_evalue"),
        )
        search_method = "shapewarp"

    # Analyze results
    summary = analyze_search_results(results_df, config)

    # 'output.format' is the documented spelling (it flattens to 'format');
    # DEFAULT_CONFIG carries the internal 'output_format'. Resolve it even when
    # no output directory was given, and record the effective value so callers
    # can see what was really used.
    output_format = str(
        config.get("format", config.get("output_format", "tsv"))
    ).lower()
    if output_format not in ("tsv", "csv", "json"):
        raise ValueError(
            f"Unsupported output_format {output_format!r}: expected "
            "'tsv', 'csv' or 'json'"
        )
    config["output_format"] = output_format

    # Save output if requested
    output_file = None
    if output_dir:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir / f"search_results.{output_format}"
        save_dataframe(results_df, output_file, format=output_format)

    return to_jsonable({
        "results": results_df,
        "output_file": str(output_file) if output_file else None,
        "metadata": {
            "query_file": str(query_file),
            "database_file": str(database_file),
            "num_queries": len(query_entries),
            "config": config,
            "search_method": search_method
        },
        "summary": summary
    })


def run_batch_shape_search(
    query_files,
    database_file: Union[str, Path],
    output_dir: Optional[Union[str, Path]] = None,
    config: Optional[Dict[str, Any]] = None,
    **kwargs
) -> Dict[str, Any]:
    """Run :func:`run_shape_search` once per query file and aggregate.

    Each query file gets its own sub-directory under ``output_dir`` named after
    the file stem; a ``batch_summary.json`` is written next to them. Files that
    raise are recorded under ``failures`` instead of aborting the run, and the
    returned ``status`` is ``success``/``partial``/``failed`` so callers can
    tell "ran to completion" from "succeeded".
    """
    if isinstance(query_files, (str, Path)):
        query_files = [query_files]
    query_files = [Path(q) for q in query_files]

    out_root = Path(output_dir) if output_dir else None
    file_results: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []
    total_hits = 0
    significant_hits = 0

    for query_file in query_files:
        sub_dir = (out_root / query_file.stem) if out_root else None
        try:
            res = run_shape_search(
                query_file=query_file,
                database_file=database_file,
                output_dir=sub_dir,
                config=config,
                **kwargs
            )
            summary = res["summary"]
            total_hits += summary.get("total_hits") or 0
            significant_hits += summary.get("significant_hits") or 0
            file_results.append({
                "query_file": str(query_file),
                "status": "success",
                "search_method": res["metadata"].get("search_method"),
                "output_file": res.get("output_file"),
                "total_hits": summary.get("total_hits"),
                "significant_hits": summary.get("significant_hits"),
                "best_score": summary.get("best_score"),
                "best_pvalue": summary.get("best_pvalue"),
            })
        except Exception as exc:  # one bad file must not hide the others
            file_results.append({
                "query_file": str(query_file),
                "status": "failed",
                "error": str(exc),
            })
            failures.append({"query_file": str(query_file), "error": str(exc)})

    if not failures:
        status = "success"
    elif len(failures) == len(query_files):
        status = "failed"
    else:
        status = "partial"

    result = to_jsonable({
        "status": status,
        "num_query_files": len(query_files),
        "num_succeeded": len(query_files) - len(failures),
        "num_failed": len(failures),
        "total_hits": total_hits,
        "significant_hits": significant_hits,
        "files": file_results,
        "failures": failures,
        "output_dir": str(out_root) if out_root else None,
        "metadata": {
            "database_file": str(database_file),
            "query_files": [str(q) for q in query_files],
        },
    })

    if out_root:
        out_root.mkdir(parents=True, exist_ok=True)
        save_json(result, out_root / "batch_summary.json")

    return result


def analyze_search_results(results_df: pd.DataFrame,
                         config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyze search results and generate summary statistics.

    Inlined from examples/use_case_1_shape_search.py:analyze_search_results()

    Args:
        results_df: DataFrame with search results
        config: Configuration dictionary

    Returns:
        Dictionary with summary statistics. ``best_score`` is the highest
        score and ``best_pvalue`` the smallest p-value across all hits (they
        may belong to different hits); ``best_hit`` ties the score, p-value
        and e-value of the top-scoring hit together.
    """
    if results_df.empty:
        return {
            "total_hits": 0,
            "significant_hits": 0,
            "queries_with_hits": 0,
            "best_score": None,
            "best_pvalue": None,
            "best_hit": None,
        }

    # Count significant hits based on p-value threshold
    pvalue_threshold = config.get("significant_pvalue_threshold", 1e-5)
    significant_hits = results_df[results_df['pvalue'] < pvalue_threshold]

    # Get unique queries that have hits
    unique_queries = results_df['query'].nunique()

    # 'best_score' is the highest score and 'best_pvalue' the smallest p-value;
    # the two can come from *different* hits, so also report the hit that owns
    # the best score (bug reported from a live MCP session).
    top_row = results_df.loc[results_df['score'].idxmax()]

    summary = {
        "total_hits": len(results_df),
        "significant_hits": len(significant_hits),
        "queries_with_hits": unique_queries,
        "best_score": float(results_df['score'].max()) if len(results_df) > 0 else None,
        "best_pvalue": float(results_df['pvalue'].min()) if len(results_df) > 0 else None,
        "best_hit": {
            "query": str(top_row['query']),
            "db_entry": str(top_row['db_entry']),
            "score": float(top_row['score']),
            "pvalue": float(top_row['pvalue']),
            "evalue": float(top_row['evalue']),
        },
        "score_stats": {
            "mean": float(results_df['score'].mean()),
            "median": float(results_df['score'].median()),
            "std": float(results_df['score'].std())
        } if len(results_df) > 0 else None
    }

    return summary


# ==============================================================================
# CLI Interface
# ==============================================================================
def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        '--query', '-q', required=True, nargs='+',
        help='One or more query files containing RNA sequences and SHAPE '
             'reactivities (several files trigger batch mode)'
    )
    parser.add_argument(
        '--database', '-d', required=True,
        help='Path to database file containing reference RNA structures'
    )
    parser.add_argument(
        '--output', '-o',
        help='Output directory for search results'
    )
    parser.add_argument(
        '--config', '-c',
        help='Configuration file (JSON)'
    )
    parser.add_argument(
        '--max-reactivity', type=float, default=None,
        help='Maximum value to which reactivities will be capped '
             '(default: config value or 1.0)'
    )
    parser.add_argument(
        '--max-align-overlap', type=float, default=None,
        help='Maximum alignment overlap fraction (default: config value or 0.5)'
    )
    parser.add_argument(
        '--use-mock', action=argparse.BooleanOptionalAction, default=None,
        help='Use mock search results (default: config value or True)'
    )

    parser.add_argument(
        '--result-json',
        help='Path to write a machine-readable JSON summary of the run'
    )

    args = parser.parse_args()

    # Load config if provided
    config = None
    if args.config:
        with open(args.config) as f:
            config = json.load(f)

    # Override config with CLI arguments
    # Only forward options the user actually passed, otherwise the argparse
    # defaults would silently clobber values coming from --config.
    cli_overrides = {
        key: value for key, value in {
            "max_reactivity": args.max_reactivity,
            "max_align_overlap": args.max_align_overlap,
            "use_mock": args.use_mock,
        }.items() if value is not None
    }

    try:
        if len(args.query) > 1:
            # Batch mode: aggregate per-file summaries and surface failures.
            result = run_batch_shape_search(
                query_files=args.query,
                database_file=args.database,
                output_dir=args.output,
                config=config,
                **cli_overrides
            )
            if result["status"] == "success":
                print(f"✅ Batch search completed: {result['num_succeeded']}/"
                      f"{result['num_query_files']} files")
            else:
                print(f"⚠️ Batch search {result['status']}: "
                      f"{result['num_succeeded']}/{result['num_query_files']} "
                      f"files succeeded")
            methods = {f.get("search_method") for f in result["files"]}
            if methods == {"mock"}:
                print("   ⚠️  MOCK mode: these hits are synthetic, not a real "
                      "SHAPEwarp search (pass --no-use-mock)")
            print(f"   Total hits: {result['total_hits']}")
            print(f"   Significant hits: {result['significant_hits']}")
            for failure in result["failures"]:
                print(f"   ❌ {failure['query_file']}: {failure['error']}")
            if result["output_dir"]:
                print(f"   Per-file results: {result['output_dir']}/<file>/")
            if args.result_json:
                save_json(result, args.result_json)
            return 0 if result["status"] == "success" else 1

        # Single-file mode
        result = run_shape_search(
            query_file=args.query[0],
            database_file=args.database,
            output_dir=args.output,
            config=config,
            **cli_overrides
        )

        # Print summary. Mock results are fabricated, so say so explicitly.
        if result["metadata"]["search_method"] == "mock":
            print("✅ Search completed (MOCK mode: synthetic results, not a real "
                  "search - pass --no-use-mock for actual SHAPEwarp output)")
        else:
            print(f"✅ Search completed successfully ({result['metadata']['search_method']})")
        print(f"   Queries processed: {result['metadata']['num_queries']}")
        print(f"   Total hits: {result['summary']['total_hits']}")
        print(f"   Significant hits: {result['summary']['significant_hits']}")
        if result['summary']['best_score']:
            print(f"   Best score (max): {result['summary']['best_score']:.2f}")
            print(f"   Best p-value (min, may be a different hit): "
                  f"{result['summary']['best_pvalue']:.2e}")
            hit = result['summary'].get('best_hit')
            if hit:
                print(f"   Top hit: {hit['query']} -> {hit['db_entry']} "
                      f"score={hit['score']:.2f} pvalue={hit['pvalue']:.2e}")

        if result['output_file']:
            print(f"   Results saved: {result['output_file']}")

        if args.result_json:
            save_json(to_jsonable(result), args.result_json)
        return 0

    except Exception as e:
        print(f"❌ Error: {e}")
        if args.result_json:
            save_json({"status": "error", "error": str(e)}, args.result_json)
        return 1


if __name__ == '__main__':
    sys.exit(main())