#!/bin/bash
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null; then echo 'Install Python 3 (brew install python), then try again.'; read -r; exit 1; fi
if [ ! -f /opt/homebrew/lib/libusb-1.0.dylib ] && [ ! -f /usr/local/lib/libusb-1.0.dylib ]; then
  if command -v brew >/dev/null; then
    echo 'Installing libusb (one-time dependency)...'; brew install libusb || exit 1
  elif [ -x /opt/homebrew/bin/brew ]; then /opt/homebrew/bin/brew install libusb || exit 1
  elif [ -x /usr/local/bin/brew ]; then /usr/local/bin/brew install libusb || exit 1
  else echo 'Homebrew/libusb not found. Install Homebrew from https://brew.sh, then run brew install libusb.'; read -r; exit 1; fi
fi
exec python3 server.py "$@"
