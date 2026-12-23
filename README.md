# Lytro A1 Studio — GitHub Pages edition

Static website for the first-generation Lytro A1/F01. Import over USB or Wi-Fi using a local Mac bridge. GitHub Pages hosts the interface, not your photographs or camera connection.

## Publish the website

1. Create a GitHub repository, e.g. `lytro-a1-studio`.
2. Upload this repository's contents, including the `docs` directory and its files, to the `main` branch. Keep the folder structure intact. You can also use Git to push the extracted contents.
3. In the repository, open **Settings → Pages → Build and deployment**. Choose **Deploy from a branch**, select `main` and `/docs`, then Save.
4. Open the published HTTPS URL, normally `https://YOUR-USERNAME.github.io/lytro-a1-studio/`.

The `docs/` directory is self-contained and includes `index.html`, an offline service worker, `.nojekyll` and a downloadable Mac bridge ZIP. No build process or GitHub Actions workflow is needed. Alternatively upload only the contents of `docs/` to the repository root and choose `/ (root)` in Pages settings.

## Use the published importer on a Mac

1. Open the website in a recent version of Chrome while connected to the internet. Download **Mac bridge** from the pairing panel and extract it.
2. Double-click **Start GitHub Pages Bridge.command** (if needed, right-click → Open). Enter your exact published HTTPS URL. Python 3 is required. For USB, install libusb first (`brew install libusb`); Wi-Fi needs no additional libraries.
3. The bridge prints a fresh pairing code and opens the website. It attempts to pair automatically via a URL fragment that is immediately removed. If necessary, enter the displayed code and port manually, then click **Pair bridge**. Allow Chrome's local-network/loopback access permission if prompted. The bridge must remain running in Terminal.
4. Select USB or Wi-Fi. For Wi-Fi, enable wireless mode on the Lytro (firmware 1.2 or later), join its `lytro.camera.###` hotspot in macOS Wi-Fi settings, and keep the website open. The camera's Wi-Fi network may not provide internet. The site's service worker caches the page when available; wait for the offline-ready notice before switching networks if you intend to reload the page.
5. Scan the camera, select photos, and import. The originals remain in `~/Pictures/Lytro Imports/` on your Mac.
6. Stop the bridge with Ctrl-C when finished. Restarting the bridge generates a different pairing code.

If the browser blocks a public site connecting to localhost, or the cached page is unavailable, click **Open local version**, or visit `http://127.0.0.1:8765/` while the bridge is running. That page works without GitHub or internet. If you use a different port, use that port instead. No need to disable browser security. Chrome is recommended; other browsers may block these requests.

Terminal alternatives from the extracted bridge folder:

```sh
python3 server.py --site https://YOUR-USERNAME.github.io/lytro-a1-studio/
# USB setup if needed:
brew install libusb
# USB permission fallback (not for Wi-Fi):
python3 server.py --site https://YOUR-USERNAME.github.io/lytro-a1-studio/ --elevate-usb
# Local-only mode:
python3 server.py
```

## How it works and security

GitHub Pages serves static HTML and JavaScript. A regular webpage cannot open the camera's proprietary TCP socket or directly claim its USB mass-storage interface, so the local Python bridge is required for live imports. Existing LFP/JPEG/etc. files can still be opened in the hosted site's **Open files** tab without a bridge.

The bridge listens only on 127.0.0.1, accepts the exact authorized HTTPS **origin** and requires a random session token on API requests. The token is kept in the current browser tab session and passed via a request header, not a URL query. The bridge does not enable wildcard CORS, expose a public server, or upload photos to GitHub. The authorized origin may include other repositories served by the same GitHub Pages hostname; only authorize an origin you control and trust. Do not share pairing codes or publish personal photos. The offline cache stores the website HTML only, not imported photos or camera API results. Keep the bridge closed when not using it.

## Testing and limitations

Nine automated tests passed: original USB/list and Wi-Fi simulation tests, library import/export, CORS preflight, session and origin rejection, and the hosted API flow. JavaScript syntax checks passed. Full browser-to-bridge testing was blocked by this environment's browser policy; physical A1 hardware and live GitHub Pages deployment were not tested. The local fallback is included for browser permission or offline problems. Full RAW light-field rendering remains unimplemented; existing thumbnails/focus-stack frames can be exported, and originals are preserved. See `bridge/README.md` for the original protocol references and camera-specific troubleshooting.
