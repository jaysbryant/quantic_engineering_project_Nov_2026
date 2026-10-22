#!/usr/bin/env bash
# Installs the project's Python dependencies.
# Embeddings use fastembed (ONNX runtime, no torch), so there is no special
# CPU-wheel handling to do — a plain install is enough.
# Used by .github/workflows/ci.yml and render.yaml.
set -euo pipefail

python -m pip install --upgrade pip
pip install -r requirements.txt
