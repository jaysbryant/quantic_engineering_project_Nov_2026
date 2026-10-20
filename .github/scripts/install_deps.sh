#!/usr/bin/env bash
# Installs requirements.txt with the CPU-only build of torch.
# Plain `pip install torch` on Linux pulls the CUDA build plus several GB of
# NVIDIA libraries, which fills the GitHub runner's disk and is too big for
# Render's free plan. Installing the matching +cpu wheel first means pip
# treats the torch pin in requirements.txt as already satisfied.
# Used by .github/workflows/ci.yml and render.yaml.
set -euo pipefail

TORCH_VERSION="$(grep -E '^torch==' requirements.txt | cut -d= -f3)"

python -m pip install --upgrade pip
if [ -n "$TORCH_VERSION" ]; then
  pip install "torch==${TORCH_VERSION}" --index-url https://download.pytorch.org/whl/cpu
fi
pip install -r requirements.txt
