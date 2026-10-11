# SHAPEwarp MCP Scripts

Clean, self-contained scripts extracted from use cases for MCP tool wrapping.

## Design Principles

1. **Minimal Dependencies**: Only essential packages imported (pandas, numpy, pathlib)
2. **Self-Contained**: Functions inlined from original use cases where possible
3. **Configurable**: Parameters in config files, not hardcoded
4. **MCP-Ready**: Each script has a main function ready for MCP wrapping

## Scripts

| Script | Description | Dependencies | Config |
|--------|-------------|--------------|--------|
| `shape_search.py` | Search for structurally similar RNA sequences using SHAPE profiles | numpy, pandas, pathlib | `configs/shape_search_config.json` |
| `database_conversion.py` | Convert between SHAPEwarp database formats and analyze contents | numpy, pandas, pathlib, xml.etree | `configs/database_conversion_config.json` |
| `reactivity_analysis.py` | Analyze SHAPE reactivity profiles with statistics and classification | numpy, pandas, pathlib | `configs/reactivity_analysis_config.json` |

## Shared Library

Common functions are in `scripts/lib/`:
- `io.py`: File I/O, parsing/config helpers (parse_shape_query_file, parse_xml_database,
  save_dataframe, flatten_config, to_jsonable)
- `utils.py`: Analysis utilities (normalize_reactivities, classify_nucleotides,
  generate_mock_search_results)
- `shapewarp.py`: real-binary plumbing (find_shapewarp_binary, run_shapewarp_search,
  dump_database, parse_results_file)

**Helpers**: file I/O, config flattening and analysis utilities; the original
use-case logic is inlined. No fixed function count is stated here because it
kept drifting (see `git log` for the current set).

## Environment Requirements

- **Python 3.10+**
- **Required packages**: pandas, numpy, pathlib (standard library)
- **Optional**: matplotlib/seaborn (only used by `examples/use_case_3_*.py` plotting)
- **Real mode (`--no-use-mock`)**: the compiled SHAPEwarp binary. It is located
  automatically from `$SHAPEWARP_BIN`, then
  `repo/SHAPEwarp/target/release/SHAPEwarp`, then `$PATH`; without it the
  scripts abort rather than falling back to mock data.
  Build it with `cd repo/SHAPEwarp && cargo build --release`
  (needs Rust, FFTW 3 and ViennaRNA).

## Usage

```bash
# Activate environment
eval "$(mamba shell hook --shell bash)"
mamba activate ./env

# Run shape search
python scripts/shape_search.py --query examples/data/query.txt --database examples/data/test.db --output results/search

# Run database conversion
python scripts/database_conversion.py --input examples/data/test_db.xml --output results/converted.db

# Run reactivity analysis
python scripts/reactivity_analysis.py --input examples/data/query.txt --output results/analysis --normalize --window-size 15

# Use custom config
python scripts/shape_search.py --query FILE --database FILE --output DIR --config configs/shape_search_config.json

# Batch search several query files in one run
python scripts/shape_search.py --query examples/data/query.txt examples/data/query_align.txt \
    --database examples/data/test.db --output results/batch

# Real (non-mock) search; fails loudly if the binary is missing
python scripts/shape_search.py --query examples/data/query.txt --database examples/data/test.db \
    --no-use-mock

# Machine-readable summary for any of the three scripts
python scripts/reactivity_analysis.py --input examples/data/query.txt --result-json results/summary.json
```

## Input Formats

### Query File Format (query.txt)
```
16S_750
TGACGCTCAGGTGCGAAAGCGTGGGGAGCAAACAGGATTAGATACCCTGGTAGTCCACGCCGTAAACGATGTCGACTTGGAGGTTGTGCCCTTGAGGCGT
0.102,0.083,0.066,0.040,0.075,0.061,0.573,0.631,0.427,0.265,1.190,0.066,0.042,0.085,0.424,0.413...
[blank line]
```

### XML Database Format (test_db.xml)
```xml
<root>
  <transcript id="16S_Scer_0">
    <sequence>ATGC...</sequence>
    <organism>Saccharomyces cerevisiae</organism>
    <probe>2A3</probe>
    <reactivity position="1" value="0.123"/>
    ...
  </transcript>
</root>
```

## Output Formats

### Search Results (TSV)
| query | db_entry | query_start | query_end | db_start | db_end | query_seed | db_seed | score | pvalue | evalue | status |
|-------|----------|-------------|-----------|----------|--------|------------|---------|--------|---------|--------|--------|
| 16S_750 | 16S_Bsubtilis_0 | 5 | 85 | 758 | 857 | 15-79 | 773-837 | 98.59 | 4.86e-07 | 2.31e-05 | ! |

(The 12 columns match `save_dataframe` output from `shape_search.py`, which
is the same schema the real SHAPEwarp `results.out` is normalised into.)

In the returned summary, `best_score` is the highest score and
`best_pvalue` the smallest p-value - they can come from different hits -
while `best_hit` carries the query/db_entry/score/pvalue/evalue of the
top-scoring hit.

### Analysis Results (CSV)
- `summary_statistics.csv`: Per-entry statistics (mean reactivity, coverage, etc.)
- `nucleotide_classifications.csv`: Per-nucleotide analysis with structural classifications
- `sliding_window_analysis.csv`: Sliding window statistics

## For MCP Wrapping (Step 6)

Each script exports a main function that can be wrapped:

```python
from scripts.shape_search import run_shape_search
from scripts.database_conversion import run_database_conversion
from scripts.reactivity_analysis import run_reactivity_analysis

# In MCP tool:
@mcp.tool()
def search_shape_profiles(query_file: str, database_file: str, output_dir: str = None):
    return run_shape_search(query_file, database_file, output_dir)

@mcp.tool()
def convert_database_format(input_file: str, output_file: str = None):
    return run_database_conversion(input_file, output_file)

@mcp.tool()
def analyze_reactivity_profiles(input_file: str, output_dir: str = None, normalize: bool = False):
    return run_reactivity_analysis(input_file, output_dir, normalize=normalize)
```

## Dependency Analysis

### Dependency Notes
- **subprocess**: used by `lib/shapewarp.py` for real mode (`--no-use-mock`);
  mock mode never shells out. (An earlier version of this file claimed the
  dependency had been removed entirely, which stopped being true when real
  mode was wired in.)
- **loguru**: not used by the `scripts/*.py` entry points (only the
  `examples/use_case_*.py` scripts log through it)
- **matplotlib/seaborn**: only `examples/use_case_3_*.py --create-plots`
  draws figures; the `scripts/*.py` entry points never plot
- **complex repo imports**: all shared functions live in `scripts/lib/`

### Remaining Dependencies (Essential Only)
- **pandas**: Data manipulation and CSV I/O
- **numpy**: Numerical operations and statistics
- **pathlib**: File path handling (standard library)
- **xml.etree.ElementTree**: XML parsing (standard library)
- **json**: Configuration files (standard library)

### Repo Independence
- ✅ **shape_search.py**: independent in mock mode; `--no-use-mock` shells out to
  the SHAPEwarp binary through `lib/shapewarp.py`
- ✅ **database_conversion.py**: independent for csv/json export; `--no-use-mock
  --output-format binary` uses the binary's `--dump-db`
- ✅ **reactivity_analysis.py**: self-contained (pure Python, no binary path)

Mock mode needs no external binaries; real mode needs the compiled SHAPEwarp
binary and says so explicitly instead of silently mocking.

## Testing Results

All scripts tested successfully with example data:

```bash
# Test 1: Shape Search (mock is the default - headline says so, hits are synthetic)
python scripts/shape_search.py --query examples/data/query.txt --database examples/data/test.db --output results/test_script1
✅ Search completed (MOCK mode: synthetic results, not a real search - pass --no-use-mock for actual SHAPEwarp output)
   Queries processed: 1
   Total hits: 3
   Significant hits: 3
   Best score: <random in mock mode - scores/p-values are generated>

# ...with the compiled binary instead (real scores):
python scripts/shape_search.py --query examples/data/query.txt --database examples/data/test.db --no-use-mock --output results/test_script1_real
✅ Search completed successfully (shapewarp)
   Total hits: 1
   Best score: 109.10

# Test 2: Database Conversion
python scripts/database_conversion.py --input examples/data/test_db.xml --output results/test_script2/converted.db
✅ Database processing completed successfully
   Transcripts: 1
   Total reactivities: 1

# Test 3: Reactivity Analysis
python scripts/reactivity_analysis.py --input examples/data/query.txt --output results/test_script3 --normalize --window-size 15
✅ Analysis completed successfully
   Entries analyzed: 1
   Total nucleotides: 100
   Mean reactivity: 0.091
   Coverage: 1.000
   Classification distribution:
     structured: 96
     intermediate: 3
     flexible: 1
     (plus the output file paths: summary_statistics / nucleotide_classifications / sliding_window_analysis)
```