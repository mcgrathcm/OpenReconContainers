#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTAINER="${1:?Usage: bash build.sh CONTAINER [PREBUILT_BASE_IMAGE]}"
source "${ROOT}/packaging/recipe.sh"
CONTAINER_DIR="$(recipe_directory "$CONTAINER")"
NEUROCONTAINERS_ROOT="${ROOT}/build/neurocontainers"
git init -q "${NEUROCONTAINERS_ROOT}"
git -C "${NEUROCONTAINERS_ROOT}" fetch -q --depth=1 \
    https://github.com/neurodesk/neurocontainers.git \
    5fc5675e94f6148ec5e9c8f766a57dba330ef51d
git -C "${NEUROCONTAINERS_ROOT}" checkout -q --detach FETCH_HEAD
case "$CONTAINER" in
    general-template-reference|general-template-sysimage|general-template-deployment)
        prepare_args=("${CONTAINER#general-template-}")
        if [ -n "${2:-}" ]; then prepare_args+=(--base-image "$2"); fi
        uv run --project "${NEUROCONTAINERS_ROOT}" --python 3.13 --locked python \
            "${ROOT}/containers/general-template/prepare.py" "${prepare_args[@]}"
        ;;
    *)
        if [ -n "${2:-}" ]; then
            echo "PREBUILT_BASE_IMAGE is supported only for General Template variants." >&2
            exit 1
        fi
        if [ -f "${CONTAINER_DIR}/prepare.py" ]; then
            uv run --project "${NEUROCONTAINERS_ROOT}" --python 3.13 --locked python "${CONTAINER_DIR}/prepare.py"
        fi
        ;;
esac
source "${CONTAINER_DIR}/params.sh"
mkdir -p "${NEUROCONTAINERS_ROOT}/recipes/${toolName}"
cp -R "${CONTAINER_DIR}/"* "${NEUROCONTAINERS_ROOT}/recipes/${toolName}/"
cd "${NEUROCONTAINERS_ROOT}"
uv run --python 3.13 --locked sf-build "${toolName}" --architecture x86_64
uv run --python 3.13 --no-sync sf-test "${toolName}" --architecture x86_64 --offline-mode
