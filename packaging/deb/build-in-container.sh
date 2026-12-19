#!/usr/bin/env bash
set -euo pipefail

SRC_DIR="${1:-/src}"
OUT_DIR="${2:-/out}"

if [[ ! -d "$SRC_DIR" ]]; then
  echo "viboard: source directory not found: $SRC_DIR" >&2
  exit 1
fi

mkdir -p "$HOME" "$OUT_DIR"

# Build in a private copy under /tmp so the source checkout mounted at /src
# stays untouched and all intermediate files disappear with the container.
work_dir="$(mktemp -d "${TMPDIR:-/tmp}/viboard-deb-build.XXXXXX")"
trap 'rm -rf "$work_dir"' EXIT
mkdir -p "$work_dir/src"

tar -C "$SRC_DIR" \
  --exclude='./.git' \
  --exclude='./.venv' \
  --exclude='./.pytest_cache' \
  --exclude='./.idea' \
  --exclude='./builddir' \
  --exclude='./builddir-*' \
  --exclude='./build-deb' \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  -cf - . | tar -C "$work_dir/src" -xf -

cd "$work_dir/src"
dpkg-buildpackage -us -uc -b

shopt -s nullglob
artifacts=("$work_dir"/*.deb "$work_dir"/*.buildinfo "$work_dir"/*.changes)
if (( ${#artifacts[@]} == 0 )); then
  echo "viboard: dpkg-buildpackage did not produce any artifacts" >&2
  exit 1
fi

for artifact in "${artifacts[@]}"; do
  cp -v -- "$artifact" "$OUT_DIR/"
done
