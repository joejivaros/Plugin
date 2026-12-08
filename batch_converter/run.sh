#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Start the Batch Converter as a stand-alone app. Uses the .venv beside this
# folder (or inside it) when there is one, python3 otherwise.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
parent="$(dirname "$here")"
py=python3
for venv in "$parent/.venv" "$here/.venv"; do
    [ -x "$venv/bin/python" ] && { py="$venv/bin/python"; break; }
done
cd "$parent" && exec "$py" -m batch_converter "$@"
