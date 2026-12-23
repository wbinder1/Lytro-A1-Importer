#!/bin/bash
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null; then echo 'Python 3 is required.'; read -r; exit 1; fi
echo 'Enter the published GitHub Pages website URL (https://...). Leave blank for the local website.'
read -r site
if [ -z "$site" ]; then exec python3 server.py; fi
exec python3 server.py --site "$site"
