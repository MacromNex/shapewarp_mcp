# SHAPEwarp MCP Configuration Files

Configuration files for SHAPEwarp MCP scripts, extracted from original use case parameters.

## Configuration Files

| File | Script | Description |
|------|--------|-------------|
| `default_config.json` | *none* | **Reference template only - no script loads it.** Values live in the per-script configs below. |
| `shape_search_config.json` | `shape_search.py` | Search algorithm parameters |
| `database_conversion_config.json` | `database_conversion.py` | Database conversion and analysis settings |
| `reactivity_analysis_config.json` | `reactivity_analysis.py` | Analysis and classification parameters |

## Configuration Structure

### default_config.json
**Not loaded by any script** (kept as a reference template; see 'Honoured
keys' below). It is *not* merged into the per-script configs. The excerpt
below is illustrative - `configs/default_config.json` is the source of truth:

```json
{
  "general": {
    "use_mock": true,
    "verbose": false,
    "validate_inputs": true
  },
  "paths": {
    "models_dir": "models",
    "data_dir": "examples/data",
    "results_dir": "results"
  },
  "output": {
    "default_format": "csv",
    "include_metadata": true
  }
}
```

### shape_search_config.json
Search-specific parameters (mirrors the shipped file):

```json
{
  "search": {
    "max_reactivity": 1.0,
    "max_align_overlap": 0.5,
    "threads": null,
    "use_mock": true
  },
  "output": {
    "format": "tsv"
  },
  "mock_settings": {
    "hits_per_query": 3,
    "significant_pvalue_threshold": 1e-05
  }
}
```

### database_conversion_config.json
Database conversion parameters:

```json
{
  "conversion": {
    "output_format": "binary",
    "use_mock": true
  },
  "analysis": {
    "analyze_only": false,
    "generate_reports": true
  }
}
```

### reactivity_analysis_config.json
Analysis parameters:

```json
{
  "processing": {
    "normalize": false,
    "max_reactivity": 10.0
  },
  "analysis": {
    "window_size": 15,
    "classification_thresholds": [0.3, 0.7]
  }
}
```

## Honoured keys (and what is *not* implemented)

Every key in the shipped `*_config.json` files is read by the corresponding
script. `--config` accepts the nested sections shown above, a flat dict, or
explicit CLI flags (CLI wins, then the config file, then the built-in default).

| Config file | Honoured keys |
|---|---|
| `shape_search_config.json` | `search.max_reactivity`, `search.max_align_overlap`, `search.threads` (real mode), `search.use_mock`, `output.format` (`tsv`/`csv`/`json`), `mock_settings.hits_per_query`, `mock_settings.significant_pvalue_threshold` |
| `database_conversion_config.json` | `conversion.output_format` (`binary`/`csv`/`json`), `conversion.use_mock`, `analysis.analyze_only`, `analysis.generate_reports` |
| `reactivity_analysis_config.json` | `processing.normalize`, `processing.max_reactivity`, `analysis.window_size`, `analysis.classification_thresholds` |

The remaining keys that used to be declared here were **silently ignored**.
They were removed from the active sections (so the files no longer promise
behaviour that does not exist) but are still recorded machine-readably under
each file's `"_not_implemented"` block, and listed below. If you need one of them, it has to be implemented first:

| Removed key | Intended meaning | Status |
|---|---|---|
| `conversion.max_reactivity` (db conversion) | cap reactivities while converting | not implemented - the conversion path only dumps the DB |
| `analysis.include_global_stats`, `analysis.include_per_transcript_stats` | toggle analysis report sections | not implemented - reports are always written |
| `output.save_transcript_csv`, `output.save_database_json`, `output.save_analysis_report` | toggle individual report files | not implemented |
| `output.include_metadata` (search) | embed run metadata in the results | not implemented |
| `validation.*` (all files) | disable/enable input validation | not implemented - validation always runs |
| `processing.filter_outliers` (reactivity) | drop reactivity outliers | not implemented |
| `analysis.include_sliding_window`, `analysis.include_nucleotide_classification` | toggle analysis outputs | not implemented - both are always produced |
| `output.*` (reactivity: `format`, `save_summary_stats`, `save_nucleotide_data`, `save_window_analysis`, `generate_plots`) | choose/limit output files | not implemented - three CSVs are always written |
| `classification.structured_threshold`, `classification.flexible_threshold`, `classification.labels` | label thresholds/text | superseded by `analysis.classification_thresholds` |
| all of `default_config.json` | shared defaults | not loaded |

`tests/test_shapewarp_mcp.py::test_shipped_configs_only_use_honoured_keys`
guards this: adding a key to a shipped config without wiring it will fail CI.

## Usage

### Command Line
```bash
# Use configuration file
python scripts/shape_search.py --config configs/shape_search_config.json --query FILE --database FILE

# Override specific parameters
python scripts/reactivity_analysis.py --config configs/reactivity_analysis_config.json --normalize --window-size 20
```

### Programmatic
```python
import json
from scripts.shape_search import run_shape_search

# Load configuration
with open('configs/shape_search_config.json') as f:
    config = json.load(f)

# Use with overrides
result = run_shape_search(
    query_file="query.txt",
    database_file="db.db",
    config=config,
    max_reactivity=2.0  # Override config value
)
```

## Parameter Descriptions

### Search Parameters
| Parameter | Default | Description |
|-----------|---------|-------------|
| `max_reactivity` | 1.0 | Maximum reactivity value for capping |
| `max_align_overlap` | 0.5 | Maximum alignment overlap fraction |
| `hits_per_query` | 3 | Number of mock hits to generate per query |
| `significant_pvalue_threshold` | 1e-5 | P-value threshold for significance |

### Database Parameters
| Parameter | Default | Description |
|-----------|---------|-------------|
| `output_format` | "binary" | Database output format |
| `generate_reports` | true | Generate analysis reports |
| `analyze_only` | false | Skip conversion, only analyze |

### Analysis Parameters
| Parameter | Default | Description |
|-----------|---------|-------------|
| `normalize` | false | Normalize reactivity values to [0,1] |
| `max_reactivity` | 10.0 | Cap reactivities before analysis (applied even when `normalize` is false) |
| `window_size` | 15 | Sliding window size for analysis |
| `classification_thresholds` | [0.3, 0.7] | Thresholds for structured/flexible classification |

## Customization

Create custom configuration by copying and modifying existing files:

```bash
# Copy base configuration
cp configs/reactivity_analysis_config.json configs/my_analysis_config.json

# Edit values
{
  "processing": {
    "normalize": true,
    "max_reactivity": 5.0
  },
  "analysis": {
    "window_size": 20,
    "classification_thresholds": [0.2, 0.8]
  }
}

# Use custom config
python scripts/reactivity_analysis.py --config configs/my_analysis_config.json --input FILE
```

## For MCP Integration

Configuration files are designed for easy MCP tool integration:

```python
@mcp.tool()
def analyze_rna_reactivity(
    input_file: str,
    output_dir: str = None,
    config_name: str = "default",
    normalize: bool = None,
    window_size: int = None
):
    """Analyze RNA SHAPE reactivity profiles."""

    # Load configuration
    config_path = f"configs/reactivity_analysis_config.json"
    with open(config_path) as f:
        config = json.load(f)

    # Override with parameters
    overrides = {}
    if normalize is not None:
        overrides["normalize"] = normalize
    if window_size is not None:
        overrides["window_size"] = window_size

    return run_reactivity_analysis(input_file, output_dir, config, **overrides)
```