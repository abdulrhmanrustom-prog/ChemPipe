#!/bin/bash
set -euo pipefail
arch="$(uname -m)"
[[ "$arch" == "$EXPECTED_ARCH" ]]
app="$RUNNER_TEMP/image/ChemPipe.app"
res="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$res" dist
cp -R chemworkflow "$res/"
find "$res" -name '*.pyc' -delete
cp packaging/macos/{service.py,start.sh,prepare.sh} "$res"
cp LICENSE Recommended.json requirements.txt packaging/Third-party.md "$res"
python packaging/macos/notices.py "$res/Notices"
cp -R tests/fixtures "$res/examples"
cp "$CONDA_PREFIX/conda-meta/history" "$RUNNER_TEMP/build-history.txt"
# The separate packer environment is excluded from the shipped runtime.
"$RUNNER_TEMP/packer/bin/conda-pack" -p "$CONDA_PREFIX" -o "$res/runtime.tar.gz"
shasum -a 256 "$res/runtime.tar.gz" | cut -d' ' -f1 > "$res/runtime.sha256"
swiftc -O -target "$arch-apple-macos15.0" -framework AppKit packaging/macos/Desktop.swift -o "$app/Contents/MacOS/ChemPipe"
python - "$app" <<'PY'
import plistlib, sys
from pathlib import Path
from PIL import Image
app = Path(sys.argv[1])
with Image.open("packaging/windows/ChemPipe.ico") as icon:
    icon.convert("RGBA").save(app/"Contents/Resources/ChemPipe.icns")
with (app/"Contents/Info.plist").open("wb") as f:
    plistlib.dump(dict(CFBundleIdentifier="org.chempipe.desktop", CFBundleName="ChemPipe",
                       CFBundleExecutable="ChemPipe", CFBundleIconFile="ChemPipe.icns",
                       CFBundlePackageType="APPL", CFBundleShortVersionString="1.0.0",
                       CFBundleVersion="1", LSMinimumSystemVersion="15.0",
                       NSHighResolutionCapable=True), f)
PY
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
"$RUNNER_TEMP/packer/bin/dmgbuild" -s packaging/macos/window.py -D app="$app" -D art="$PWD/packaging/macos/install-window.png" ChemPipe "dist/ChemPipe_macOS_${ASSET_ARCH}.dmg"
