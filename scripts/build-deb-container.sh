#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$script_dir/.." && pwd)"

runtime="${CONTAINER_RUNTIME:-}"
if [[ -z "$runtime" ]]; then
  if command -v docker >/dev/null 2>&1; then
    runtime="docker"
  elif command -v podman >/dev/null 2>&1; then
    runtime="podman"
  else
    echo "viboard: neither docker nor podman found; install one or set CONTAINER_RUNTIME" >&2
    exit 1
  fi
fi

base_image="${DEB_BUILD_BASE_IMAGE:-debian:trixie-slim}"
image="${DEB_BUILD_IMAGE:-viboard-deb-builder:local}"
output_dir="$repo_root/build-deb"

usage() {
  cat <<'EOF'
Usage: build-deb-container.sh [options]

Build the Viboard Debian package inside a disposable container. The source
checkout is mounted read-only; only the resulting package artifacts are written
to the host output directory.

Options:
  -o, --output DIR       Output directory (default: <repo>/build-deb)
      --base-image IMAGE Base container image (default: debian:trixie-slim)
      --image TAG        Builder image tag (default: viboard-deb-builder:local)
  -h, --help             Show this help

Environment:
  CONTAINER_RUNTIME       Container command to use (docker or podman)
  DEB_BUILD_BASE_IMAGE    Default base image
  DEB_BUILD_IMAGE         Default builder image tag
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -o|--output)
      [[ $# -ge 2 ]] || { echo "viboard: missing value for $1" >&2; exit 2; }
      output_dir="$2"
      shift 2
      ;;
    --base-image)
      [[ $# -ge 2 ]] || { echo "viboard: missing value for $1" >&2; exit 2; }
      base_image="$2"
      shift 2
      ;;
    --image)
      [[ $# -ge 2 ]] || { echo "viboard: missing value for $1" >&2; exit 2; }
      image="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "viboard: unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if ! command -v "$runtime" >/dev/null 2>&1; then
  echo "viboard: container runtime not found: $runtime" >&2
  exit 1
fi

mkdir -p "$output_dir"
output_dir="$(cd "$output_dir" && pwd)"

echo "viboard: building builder image $image (base: $base_image)"
"$runtime" build \
  --build-arg "BASE_IMAGE=$base_image" \
  -f "$repo_root/packaging/deb/Dockerfile" \
  -t "$image" \
  "$repo_root"

echo "viboard: building .deb in container"
"$runtime" run --rm \
  --user "$(id -u):$(id -g)" \
  --volume "$repo_root:/src:ro" \
  --volume "$output_dir:/out" \
  "$image" /src /out

echo "viboard: package artifacts written to $output_dir"
