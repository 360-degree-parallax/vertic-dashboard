#!/bin/bash
cd "$(dirname "$0")"
if [ ! -d ~/.vertic/venv ]; then python3 -m venv ~/.vertic/venv || exit 1; fi
~/.vertic/venv/bin/pip install --quiet --disable-pip-version-check cryptography || exit 1
~/.vertic/venv/bin/pip install --quiet --disable-pip-version-check playwright
~/.vertic/venv/bin/python collector.py "$@"
