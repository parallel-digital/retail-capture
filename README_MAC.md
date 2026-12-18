# Retail Capture on macOS

This is the Python/Streamlit version, not the Windows .exe installer. It requires macOS, Microsoft Edge installed in /Applications, and Python 3.11. Intel and Apple Silicon Macs still require a real-device smoke test.

## Download

From https://<scrubbed-url-domain>/parallel-digital/retail-capture choose branch `feature/mac-support`, then Code > Download ZIP. Unzip it to a permanent folder such as Documents/retail-capture. Alternatively: `git clone -b feature/mac-support https://<scrubbed-url-domain>/parallel-digital/retail-capture.git%60.

## Install

Open Terminal and `cd` to the extracted repository folder (you can type `cd ` and drag the folder into Terminal). Run:

```bash
bash install_mac.sh
```

This creates `.venv`, installs `requirements.txt` and Playwright Chromium, and configures Edge CDP, a dedicated browser profile, and a local captures folder. The script also patches a missing `re` import in the local copy of `capture.py`. It does not alter GitHub or Windows installations.

## One-time browser setup

```bash
.venv/bin/python capture.py --setup
```

Use the Edge window that opens to set Amazon location and complete any human verification yourself. Return to Terminal and press Enter. Do not attempt to bypass Amazon's controls.

## Run

```bash
bash run_mac.sh
```

The Streamlit UI opens at http://<scrubbed-url-domain> (or the URL printed in Terminal). Import a CSV/Excel file with `account,url,retailer,page_type,name`, or edit the URL table and save it. Start with one Amazon URL and check `full.png`, `page.html`, `page-data.json`, `clips/` and the manifest. Direct command-line capture: `.venv/bin/python capture.py --only amazon`.

## Saving to SharePoint

Default output: `~/RetailCapture/captures`. To sync, use OneDrive's local SharePoint sync folder and set Settings > Save location to its macOS path. Never reuse a Windows `C:\\Users` path. Keep the Mac awake while capturing.

## Known limitations

- There is no signed Mac `.app` or `.dmg`; installation requires Terminal and Python.
- Desktop attention notifications currently work on Windows only; monitor the visible browser and UI on Mac.
- Browser CDP, page selectors, and full capture behavior are not yet validated on an actual Mac.
- The UI's Open folder button displays the path instead of opening Finder on macOS.
- The existing source and default config remain Windows-oriented on `main`; this branch isolates the Mac installation changes.
- If Edge fails to start, verify `/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge` exists and no other Retail Capture browser is using the same profile or port 9222.

## Verification

```bash
.venv/bin/python -m compileall -q capture.py app.py mac_setup.py
.venv/bin/python capture.py --setup
.venv/bin/python capture.py --only amazon
```

Confirm the captured screenshot actually contains the expected page and any sponsored placements; a successful process exit alone is insufficient.
