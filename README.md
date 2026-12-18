# Retail Event Capture

Playwright capture engine + Streamlit UI. Full-page screenshots and element clips of retailer pages.

## Setup (Windows/Mac, Python 3.10+)
    pip install -r requirements.txt
    playwright install chrome        # or just have Chrome installed
    python capture.py --setup        # one time: set ZIP, clear any CAPTCHA, press Enter
    streamlit run app.py             # UI

## Scheduling (no UI needed)
Windows Task Scheduler: run `python capture.py` at the times you want during the event.
Set `output_dir` in config.yaml to a synced OneDrive/SharePoint folder to share results.

## Output
output/<account>/<retailer>/YYYY-MM-DD/HHMM/<name>/full.png, clips/*.png, plus manifest.json per run.

## Tuning clips
Selectors in config.yaml are starting points. Right-click the element in Chrome > Inspect,
copy a stable selector (data-* attributes beat class names), and add it under the page_type.
Anything auto-clip misses can be cut by hand in the Manual crop tab.

## Hosting
Streamlit Community Cloud can't run this reliably (no full Chrome, blocked shared IPs, no scheduler).
Run on a local PC or a small always-on Windows/Linux VM. GitHub for code + version control.

## Windows installer (.exe)
Push to GitHub, then Actions > "Build Windows installer" > Run workflow (or push a tag like v1.0).
Download `RetailCapture-Setup.exe` from the run's Artifacts. Installs per-user (no admin needed).
- Launch from the Start menu: opens the UI in your browser.
- First time: click "One-time browser setup" in the Run tab.
- Settings, URL list, browser profile and captures live in C:\Users\<you>\RetailCapture.
- Scheduling: Task Scheduler action = `RetailCapture.exe --capture`

## Accounts, import, and saving to SharePoint
- Import a CSV/Excel list in the Run tab. Columns: account, url, retailer, page_type, name (only url required).
- Captures are saved as `<save folder>/<account>/<retailer>/<date>/<time>/<name>/`.
- To save to SharePoint: in the SharePoint library click Sync (or "Add shortcut to OneDrive"), then paste that
  local folder path into Settings > Save location. OneDrive uploads the files automatically.

## Why a visible browser (mode: cdp)
Amazon withholds sponsored placements from automation-launched and headless browsers. In `mode: cdp` the app
starts your real Edge with its own profile and drives it, so a browser window appears while it captures. Run the
one-time setup after switching, browse Amazon normally for a minute, then capture. Scheduled runs need a logged-in
Windows session (screen can be locked only if the PC isn't set to sleep).

## Amazon product page data
When structured extraction is enabled, Amazon PDP `page-data.json` uses schema `1.3` and retains its existing
top-level and flat `product` fields. The product also includes:
- `offer`: price, list price, calculated discount percentage, coupon, deal, availability, stock, delivery,
  seller, fulfillment, raw seller text and Prime evidence.
- `content`: bullet points, gallery image URLs/count, video presence/count, A+ and Brand Story presence.
- `specifications`: model and name/value details; `merchandising`: badges, best-seller rank, category
  breadcrumbs, visible rating distribution and ASINs from product variation controls.
- `quality`: `field_source` maps populated field paths to evidence, and `missing_fields` lists unknown paths.

Unknown values are `null`; an empty array means the relevant section was found but contained no matching items.
Presence indicators are `true` only when observed and otherwise `null`, not proof of absence. Gallery counts
cover rendered thumbnails, and video counts cover evidenced video thumbnails, not necessarily every asset.
Brand uses byline, JSON-LD Product.brand, or the product-details Brand field; a manufacturer is used only
when it also matches the start of the title. Other page types retain schema `1.2`.

Validate with `python -m unittest test_page_data` (requires Playwright and a Chromium browser). Before merging,
also capture a real Amazon PDP in the configured browser/profile and compare `page-data.json` with the visible
page, especially price, availability, seller, fulfillment, media and missing fields. Confirm the screenshot and
saved HTML are unchanged and check a search, bestsellers and deal page for regressions.
The Python tests workflow runs `unittest` discovery with Chromium and reports passed, failed, error and skipped
counts. The existing manifest tests currently target a different manifest API and fail under discovery; they
remain enabled so the incompatibility is visible.

## Manifests for downstream automation (RIP, Copilot/Rook, Power Automate)
- Every run's `manifest.json` is still the same JSON array. Each page record keeps all its original fields and
  gains: `schema_version, event, capture_date, capture_time, run_id, manifest_url, page_id, page_folder,
  page_folder_url, full_page{file,file_url}`; each clip gains `file_url` and `rel_path`.
- `<save folder>/event-manifest.json` indexes every run for the event (upserted by `run_id`, history kept).
- `event` = config `event`, else the save folder name. SharePoint links come from the OneDrive sync client's own
  folder mapping; set `sharepoint.local_root` / `sharepoint.url_base` in config.yaml only if links are missing.
- Runs made before this feature: `RetailCapture.exe --capture --backfill` (or `python capture.py --backfill`).
- Tests: `python tests/test_manifests.py`


### Best Buy / Target profile
- Launch: `RetailCapture.exe --profile bby-target`
- Output: `<save folder>/<retailer>/<event>/<account>/<date>/<time>/<page>/`
- Run One-time browser setup once to establish Best Buy and Target ZIP/store preferences.
- Amazon remains on the default profile and retains its original layout.
