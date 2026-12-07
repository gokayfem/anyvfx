#!/bin/sh
# First-use bootstrap for macOS and Linux. The Python launcher owns the rest of setup.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
if [ "$#" -lt 2 ]; then
    echo 'Usage: sh run.sh ABSOLUTE_PLUGIN_DATA_DIRECTORY setup|TOOL [args...]' >&2
    exit 2
fi
data=$1
shift
case "$data" in /*) ;; *) echo 'Plugin data must be an absolute path.' >&2; exit 2 ;; esac
read -r version uv_version python_version < "$root/runtime.lock"
runtime="$data/$version"
mkdir -p "$runtime"
uv="$runtime/uv"
python="$runtime/venv/bin/python"
if [ ! -f "$runtime/ready" ] || [ ! -x "$python" ]; then
    if [ ! -x "$uv" ]; then
        case "$(uname -sm)" in
            'Darwin arm64') target=aarch64-apple-darwin ;;
            'Darwin x86_64') target=x86_64-apple-darwin ;;
            'Linux x86_64') target=x86_64-unknown-linux-gnu ;;
            *) echo 'AnyVFX managed setup supports macOS arm64/x64 and Linux x64 via this launcher.' >&2; exit 1 ;;
        esac
        sha=$(awk -v target="$target" '$1 == target { print $2 }' "$root/runtime.lock")
        temp=$(mktemp -d "$runtime/.uv.XXXXXX")
        trap 'rm -rf "$temp"' EXIT
        asset="uv-$target.tar.gz"
        curl --fail --silent --show-error --location --retry 2 \
            "https://github.com/astral-sh/uv/releases/download/$uv_version/$asset" -o "$temp/$asset"
        actual=$(shasum -a 256 "$temp/$asset")
        if [ "${actual%% *}" != "$sha" ]; then
            echo "Checksum mismatch for $asset" >&2
            exit 1
        fi
        tar -xzf "$temp/$asset" -C "$temp" "uv-$target/uv"
        mv -f "$temp/uv-$target/uv" "$uv"
        rm -rf "$temp"
        trap - EXIT
    fi
    export UV_PYTHON_INSTALL_DIR="$runtime/python" UV_CACHE_DIR="$runtime/uv-cache"
    exec "$uv" run --no-project --no-config --managed-python --python "$python_version" -- \
        python -I "$root/runtime.py" "$runtime" "$@"
fi
exec "$python" -I "$root/runtime.py" "$runtime" "$@"
