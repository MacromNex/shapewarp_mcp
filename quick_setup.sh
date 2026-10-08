#!/bin/bash
# Quick setup script for SHAPEwarp MCP
# Search for structurally similar RNA sequences using SHAPE chemical probing reactivity profiles

set -e
cd "$(dirname "$0")"

echo "Setting up SHAPEwarp MCP..."

# Create conda/mamba environment with Python 3.10
(command -v mamba >/dev/null 2>&1 && mamba create -p ./env python=3.10 -y) || \
(command -v conda >/dev/null 2>&1 && conda create -p ./env python=3.10 -y) || \
(echo "Warning: Neither mamba nor conda found, creating venv instead" && python3 -m venv ./env)

# Install Python and MCP dependencies
./env/bin/pip install fastmcp loguru click pandas numpy tqdm matplotlib seaborn scipy scikit-learn pytest --ignore-installed

echo "Setup complete for SHAPEwarp MCP!"
echo "To activate: conda activate ./env"
