# SHAPEwarp MCP

**SHAPE reactivity database analysis (with placeholder profile search) via Docker**

An MCP (Model Context Protocol) server built around SHAPEwarp, a tool for finding RNAs with similar secondary structure from SHAPE chemical-probing reactivity profiles. This is a CPU-only, pure-Python image; the SHAPEwarp Rust binary is not built or called:
- Parse and analyze SHAPE reactivity databases (XML): transcripts, organisms, probes, coverage, reactivity statistics
- Write database analysis reports
- Reactivity profile analysis (statistics, nucleotide classification, sliding windows)
- SHAPE profile similarity search (currently returns mock hits)
- Background job submission and tracking

> **Current status:** only database analysis via `convert_database_format` returns real results. Profile search is mocked, and the reactivity-analysis tools cannot return their results (see [Troubleshooting](#troubleshooting)).

## Quick Start with Docker

### Approach 1: Pull Pre-built Image from GitHub
```bash
docker pull ghcr.io/macromnex/shapewarp_mcp:latest
claude mcp add shapewarp -- docker run -i --rm --user `id -u`:`id -g` -v `pwd`:`pwd` ghcr.io/macromnex/shapewarp_mcp:latest
```

### Approach 2: Build Docker Image Locally
```bash
git clone https://github.com/MacromNex/shapewarp_mcp.git
cd shapewarp_mcp
docker build -t shapewarp_mcp:latest .
claude mcp add shapewarp -- docker run -i --rm --user `id -u`:`id -g` -v `pwd`:`pwd` shapewarp_mcp:latest
```

**Note:** Run from your project directory; `` `pwd` `` is mounted so the server can read your inputs and write outputs.
Use absolute paths under that directory for input and output files.
CPU-only, pure-Python image (the SHAPEwarp Rust binary is not used by the scripts and is not built).

**Requirements:**
- Docker
- Claude Code installed

**About the Docker Flags:**
- `-i` — Interactive mode for Claude Code
- `--rm` — Automatically remove container after exit
- `` --user `id -u`:`id -g` `` — Runs the container as your current user, so output files are owned by you (not root)
- `-v` — Mounts your project directory so the container can access your data

---

## Verify Installation

After adding the MCP server, you can verify it's working:

```bash
# List registered MCP servers
claude mcp list

# You should see 'shapewarp' in the output
```

In Claude Code, you can now use all 12 SHAPEwarp tools:
- `convert_database_format` — Convert between SHAPEwarp database formats and analyze their contents
- `search_shape_profiles` — Search for structurally similar RNAs using SHAPE reactivity profiles (mock results)
- `analyze_reactivity_profiles` — Analyze SHAPE reactivity profiles with statistics, classification, and sliding windows
- `submit_shape_search` — Submit a SHAPE profile search as a background job
- `submit_database_conversion` — Submit a database conversion as a background job
- `submit_reactivity_analysis` — Submit reactivity analysis as a background job
- `submit_batch_shape_search` — Submit batch SHAPE profile search for multiple query files
- `get_job_status` — Get the status of a submitted job
- `get_job_result` — Get the results of a completed job
- `get_job_log` — Get log output from a running or completed job
- `cancel_job` — Cancel a running job
- `list_jobs` — List all submitted jobs

---

## Next Steps

- **Detailed documentation**: See [detail.md](detail.md) for comprehensive guides on:
  - Local conda environment setup (alternative to Docker)
  - Standalone scripts for search, database conversion, and reactivity analysis
  - Full tool reference and example prompts
  - Demo data (query profiles and test databases) and configuration files
  - Performance notes and a quick reference

---

## Usage Examples

Once registered, you can use the SHAPEwarp tools directly in Claude Code. Here are some common workflows:

### Example 1: Summarize a SHAPE Database

```
I have a SHAPEwarp XML database at /path/to/shape_db.xml. Use convert_database_format to analyze it and tell me how many transcripts it contains, their organisms and lengths, and the mean reactivity and coverage for each.
```

### Example 2: Write Database Analysis Reports

```
Run convert_database_format on /path/to/shape_db.xml with output_file /path/to/results/shape_db.db so that the analysis reports are written to /path/to/results/. List the report files it created and summarize database_analysis.txt.
```

### Example 3: Compare Two Databases

```
Use convert_database_format to analyze /path/to/db_condition_A.xml and /path/to/db_condition_B.xml, then compare the global reactivity statistics and per-transcript coverage between the two in a table.
```

---

## Troubleshooting

**Docker not found?**
```bash
docker --version  # Install Docker if missing
```

**Claude Code not found?**
```bash
# Install Claude Code
npm install -g @anthropic-ai/claude-code
```

**Search hits look generic or the converted `.db` file is not usable by SHAPEwarp?**
- Known limitation: the SHAPEwarp Rust binary is never called. `search_shape_profiles`, `submit_shape_search`, and `submit_batch_shape_search` return mock hits, and the binary database written by `convert_database_format` is a placeholder. Only the database analysis and reports are real.

**`search_shape_profiles` or `analyze_reactivity_profiles` fails with "Unable to serialize unknown type: DataFrame"?**
- Known limitation: these tools return pandas DataFrames that cannot be sent back to Claude. `analyze_reactivity_profiles` still writes its CSV files to `output_dir` before failing, so you can read them from there.

**`get_job_result` fails with "Is a directory"?**
- Known limitation for background jobs: results are written into a folder inside the container's job directory and cannot be retrieved.

---

## License

Based on [SHAPEwarp](https://github.com/dincarnato/SHAPEwarp) — GPL-3.0
