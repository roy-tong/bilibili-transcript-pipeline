#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd -P)"
python_bin="${PYTHON_BIN:-python3}"
version="$(PYTHONPATH="$root/src" "$python_bin" -c 'from bili_transcript import __version__; print(__version__)')"
dist_dir="$root/dist"

mkdir -p "$dist_dir"
rm -f "$dist_dir/bilibili_transcript_pipeline-${version}-py3-none-any.whl"
rm -f "$dist_dir/bilibili-transcript-skill-v${version}.zip"

"$python_bin" -m build --wheel --outdir "$dist_dir" "$root"
(cd "$root/skills" && zip -qr "$dist_dir/bilibili-transcript-skill-v${version}.zip" bilibili-transcript)

if command -v shasum >/dev/null 2>&1; then
  (cd "$dist_dir" && shasum -a 256 \
    "bilibili_transcript_pipeline-${version}-py3-none-any.whl" \
    "bilibili-transcript-skill-v${version}.zip" > SHA256SUMS)
fi

printf '%s\n' \
  "$dist_dir/bilibili_transcript_pipeline-${version}-py3-none-any.whl" \
  "$dist_dir/bilibili-transcript-skill-v${version}.zip"
