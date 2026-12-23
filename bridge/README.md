# Lytro A1 Studio

Experimental, local-only USB photo importer for the original Lytro F01, USB ID `24cf:00a1`. Built for a modern Mac (Intel or Apple Silicon). No Lytro Desktop, CMake, OpenCV, pip, Python virtual environment, or kernel extension is required.

## Start on macOS

1. Extract the ZIP to a normal folder, e.g. Downloads. Install Homebrew if you do not have it: https://brew.sh. Python 3 is required (`brew install python` if missing).
2. Connect the powered-on Lytro using a data-capable micro-USB cable. Quit any other Lytro software.
3. Double-click **Start Lytro Importer.command** (right-click > Open if macOS asks). It installs libusb through Homebrew only if needed and opens `http://127.0.0.1:8765/` in your browser.
4. Click **Connect & scan camera**. Select photographs and click **Import selected**. Originals go to `~/Pictures/Lytro Imports/`. The gallery lets you inspect previews and download the original files in ZIP archives.
5. If USB permission or interface-claim errors occur, quit the server with Ctrl-C, unplug and reconnect the camera, then use **Start with USB Permissions.command**. This asks for your Mac password in Terminal and elevates only the USB helper, not the web server. Do not run the web server with sudo.

Terminal alternative (run from the extracted folder):

```sh
brew install libusb
python3 server.py
# If USB access is denied, stop the first process and run:
python3 server.py --elevate-usb
```

Optional `--library /path/to/folder` and `--port 8766` flags. The server binds only to 127.0.0.1 and the local API uses a random session token. Closing the browser does not stop the server; use Ctrl-C in Terminal. No photos are sent to a cloud service.

## What this can do

- Scan the original A1 camera and show capture dates, favorites, and 128px color previews.
- Copy `.RAW` (light field sensor data), `.TXT` (metadata), `.128` (thumbnail), and optional `.STK` (camera-generated focus stack) files. Files are written atomically and existing nonempty files are skipped on retry. A per-capture folder includes a local record. Camera originals are never deleted.
- Browse the local library, export original files as ZIP or individually, and export the displayed preview as JPEG. Existing STK sheets are separated into individual 320px frames when their layout matches. LFP files may contain embedded JPEGs; the offline viewer searches for these, but does not reconstruct RAW captures or promise refocusing for all LFPs.
- Open existing files in the browser using the **Open files** tab (session-only, not copied into the library).

## Important limitations and troubleshooting

The physical camera and current macOS were not available for testing. The native USB transport is experimental and based on reverse-engineered protocol documentation, not official manufacturer software. If the camera freezes or a transfer fails, disconnect/reconnect it before retrying; do not repeatedly send commands to an unresponsive camera. If thumbnails fail during scan, stop and reconnect. USB interface capture can still be blocked by macOS even with the elevated helper. Try the normal launcher first. If the device is absent, check System Information > USB for vendor 0x24cf and product 0x00a1. A charge-only cable will not work. Disable optional STK import if the camera has no focus stacks. The web server reports raw libusb errors in the page. A 16-byte CDB variant is included for troubleshooting (`LYTRO_CDB=16 python3 server.py` in normal mode); the default is the documented 12-byte USB command. Do not try a variant without reconnecting first. This software only sends file listing, selection, size and read commands; the proprietary protocol can nevertheless hang the camera if the firmware behaves differently.

The display/export is a thumbnail or existing focus frame, **not** a full-resolution light-field reconstruction or the official 1080px Lytro Desktop export. Keep the RAW and metadata for future processing with camera-specific calibration. No firmware writes or camera deletion features.

## Technical references

- Lukas Jirkovsky, original USB protocol: https://ljirkovsky.wordpress.com/2015/03/16/lytro-protocol/
- Lytro Meltdown command reference: https://optics.miloush.net/lytro/TheProtocols.Commands.aspx
- Public-domain pyly implementation, USB ID, record layout and thumbnail decoding: https://github.com/lonetech/pyly
- Original open-source Lyli alternative: https://github.com/martin-pr/lyli

The USB bridge is an independent Python ctypes implementation informed by those references. `python3 test_importer.py` runs offline tests.

## New: Wi-Fi import (experimental)

1. Start `Start Wi-Fi Importer.command` (Python 3 only; no libusb or Homebrew needed for wireless). If already running an older copy, stop it with Ctrl-C first.
2. On the first-generation camera, enable Wi-Fi and note the displayed password. Firmware 1.2 or later is required.
3. In macOS Wi-Fi settings, join `lytro.camera.###` using the camera password. Your Mac may temporarily lose internet access; stay connected to the camera network.
4. In the local website, choose **Wi-Fi** in the connection menu, then **Connect & scan camera**. Select captures and import as usual.
5. Rejoin your normal Wi-Fi network afterward. If the camera turns Wi-Fi off after inactivity, enable it again and rescan. If macOS requests local network access, allow it for the launching application.

The Wi-Fi bridge sends read-only binary requests to the documented camera address 10.100.1.1, TCP 5679. It lists photos by camera ID and downloads native RAW, TXT, thumbnail and optional STK files in bounded chunks. The photo-format response length prefix is validated and removed. The same on-disk library is used for both transports. No browser-only camera connection, cloud service, firmware change or password collection is involved.

Protocol documentation: https://optics.miloush.net/lytro/TheProtocols.aspx and https://optics.miloush.net/lytro/TheProtocols.Commands.aspx (documented for firmware 1.2.2). This is an independent experimental implementation, tested against a simulated TCP peer, not real hardware. If a transfer fails, disconnect and reconnect; the program does not automatically retry alternative commands. No full-resolution light-field rendering is provided.

Run tests with `python3 -m unittest -v`.

## GitHub Pages edition

Double-click **Start GitHub Pages Bridge.command** and enter the exact HTTPS URL of your published site. It prints a pairing code and opens the hosted page. If automatic pairing fails, enter the printed code and port on the website. Keep Terminal open, allow Chrome local-network access if asked, and use the local URL printed in Terminal as a fallback. To use USB, install libusb first (`brew install libusb`). For a permission error, run `python3 server.py --site YOUR_HTTPS_URL --elevate-usb` in Terminal. Only authorize a website origin you control. The bridge accepts only that origin and a per-run token; photos remain on your Mac. Wi-Fi works without internet after joining the camera hotspot if the page is already loaded, or by using the local fallback. The hosted API and CORS tests are included (`python3 -m unittest -v`); actual hardware and browser-to-bridge access are unverified.
