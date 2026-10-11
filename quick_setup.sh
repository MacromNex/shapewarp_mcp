#!/bin/bash
# Quick setup script for SHAPEwarp MCP
# Search for structurally similar RNA sequences using SHAPE chemical probing reactivity profiles

set -e
cd "$(dirname "$0")"

echo "Setting up SHAPEwarp MCP..."

# Reuse an existing environment. Re-running 'mamba create -p ./env' on an
# existing prefix re-solves and unlinks anything that was installed with pip
# afterwards (verified: a pip-installed package disappears), so only create
# the environment when it is actually missing.
if [ -x ./env/bin/python ]; then
    echo "Found existing environment at ./env - reusing it (skipping 'mamba create')."
else
    (command -v mamba >/dev/null 2>&1 && mamba create -p ./env python=3.10 -y) || \
    (command -v conda >/dev/null 2>&1 && conda create -p ./env python=3.10 -y) || \
    (echo "Warning: Neither mamba nor conda found, creating venv instead" && python3 -m venv ./env)
fi

# Install Python and MCP dependencies (idempotent: already-satisfied packages
# are skipped).
./env/bin/pip install fastmcp loguru click pandas numpy tqdm matplotlib seaborn scipy scikit-learn pytest --ignore-installed

echo "Setup complete for SHAPEwarp MCP!"
echo "To activate: eval \"\$(mamba shell hook --shell bash)\" && mamba activate ./env"
echo "Or run a single command with: mamba run -p ./env python <script>"
