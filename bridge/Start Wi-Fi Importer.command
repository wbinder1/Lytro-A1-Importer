#!/bin/bash
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null; then echo 'Python 3 is required.'; read -r; exit 1; fi
exec python3 server.py "$@"
