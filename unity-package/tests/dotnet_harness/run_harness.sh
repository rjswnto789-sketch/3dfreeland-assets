#!/usr/bin/env bash
# Compile the 3DFreeland Unity package sources against Unity API stubs with Roslyn
# (C# 9, warn level 4) and run the pure-logic tests on the live catalog.
#
#   unity-package/tests/dotnet_harness/run_harness.sh            # uses `dotnet` on PATH
#   DOTNET_EXE=/path/to/dotnet unity-package/tests/dotnet_harness/run_harness.sh
#   DF_FIXTURE_MTL=/path/to/wine.mtl DF_FIXTURE_ZIP=/path/to/textures.zip ...run_harness.sh
#
# Needs a .NET SDK (csc.dll in sdk/*/Roslyn/bincore). No NuGet packages are restored.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${1:-$(cd "$HERE/../../.." && pwd)}"
DOTNET="${DOTNET_EXE:-$(command -v dotnet || true)}"
if [ -z "$DOTNET" ]; then
  echo "dotnet not found — set DOTNET_EXE=/path/to/dotnet" >&2
  exit 2
fi
DOTNET_ROOT="$(cd "$(dirname "$DOTNET")" && pwd)"
SDK_VER="$(ls "$DOTNET_ROOT/sdk" | sort | tail -1)"
CSC="$DOTNET_ROOT/sdk/$SDK_VER/Roslyn/bincore/csc.dll"
REF_ROOT="$(ls -d "$DOTNET_ROOT"/packs/Microsoft.NETCore.App.Ref/* | sort | tail -1)"
TFM="$(ls "$REF_ROOT/ref" | sort | tail -1)"
REFDIR="$REF_ROOT/ref/$TFM"
RUNTIME_VER="$(ls "$DOTNET_ROOT/shared/Microsoft.NETCore.App" | sort | tail -1)"
WORK="$REPO/unity-package/dist/.harness"
PKG="$REPO/unity-package/com.dfreeland.assets"

rm -rf "$WORK"
mkdir -p "$WORK"
REFS=()
for f in "$REFDIR"/*.dll; do REFS+=("-r:$f"); done

export DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1
export DOTNET_CLI_TELEMETRY_OPTOUT=1
export DOTNET_CLI_HOME="$WORK/home"

echo "== Roslyn compile (C# 9, warn:4, sdk $SDK_VER) =="
"$DOTNET" "$CSC" -nologo -langversion:9.0 -nullable:disable -warn:4 -target:exe -out:"$WORK/UnityCheck.dll" \
  "${REFS[@]}" "$HERE/unity_stubs.cs" "$HERE/Program.cs" "$PKG"/Editor/*.cs "$PKG"/Runtime/*.cs

cat > "$WORK/UnityCheck.runtimeconfig.json" <<JSON
{
  "runtimeOptions": {
    "tfm": "$TFM",
    "framework": { "name": "Microsoft.NETCore.App", "version": "$RUNTIME_VER" },
    "configProperties": { "System.Globalization.Invariant": true }
  }
}
JSON

echo "== Logic tests =="
cd "$WORK"
"$DOTNET" "$WORK/UnityCheck.dll" "$REPO" "${DF_FIXTURE_MTL:-}" "${DF_FIXTURE_ZIP:-}"
