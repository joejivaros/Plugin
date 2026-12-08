#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build the extension's release zip: <Plugin>/../release/
# batch_converter-v<version>.zip, holding ONE folder, batch_converter/,
# without tests/, caches or this script. Prints the SHA-256 for the
# catalogue entry. The zip is reproducible: same files, same bytes.
set -euo pipefail
pkg="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(dirname "$pkg")"
version="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$pkg/__init__.py")"
[ -n "$version" ] || { echo "VERSION not found in $pkg/__init__.py" >&2; exit 1; }
out_dir="$repo/../release"
mkdir -p "$out_dir"
out="$(cd "$out_dir" && pwd)/batch_converter-v$version.zip"
python3 - "$pkg" "$out" <<'EOF'
import sys, zipfile
from pathlib import Path
pkg, out = Path(sys.argv[1]), Path(sys.argv[2])
skip_dirs = {"tests", "__pycache__", ".venv"}
files = sorted(p for p in pkg.rglob("*")
               if p.is_file() and not skip_dirs & set(p.relative_to(pkg).parts)
               and p.suffix not in (".pyc", ".pyo")
               and p.name != "make_release.sh")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in files:
        info = zipfile.ZipInfo(str(p.relative_to(pkg.parent)), (2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = (0o755 if p.suffix == ".sh" else 0o644) << 16
        z.writestr(info, p.read_bytes())
print(f"{out.name}: {len(files)} files")
EOF
sha256sum "$out"
