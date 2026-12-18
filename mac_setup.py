"""Idempotent local macOS setup. Never changes Windows settings in GitHub."""
from pathlib import Path
import sys
import yaml

if sys.platform != 'darwin':
    raise SystemExit('mac_setup.py is intended for macOS only')
root = Path(__file__).resolve().parent
edge = Path('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge')
if not edge.is_file():
    raise SystemExit('Install Microsoft Edge in /Applications first')
config_path = root / 'config.yaml'
cfg = yaml.safe_load(config_path.read_text(encoding='utf-8')) or {}
original_output = str(cfg.get('output_dir', ''))
if not original_output or original_output.startswith('C:') or original_output.startswith('C\\'):
    cfg['output_dir'] = str(Path.home() / 'RetailCapture' / 'captures')
if cfg.get('event') == 'Black Friday 2026':
    cfg['event'] = 'Competitive Analysis'
browser = cfg.setdefault('browser', {})
browser.update(mode='cdp', channel='msedge', headless=False, executable=str(edge))
config_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding='utf-8')
# Existing capture.py uses re in dismiss_surveys without importing it.
capture_path = root / 'capture.py'
src = capture_path.read_text(encoding='utf-8')
if 'import re\n' not in src:
    lines = src.splitlines(keepends=True)
    idx = next((i for i, line in enumerate(lines) if line.startswith('import argparse,')), None)
    if idx is None:
        raise SystemExit('Could not locate capture.py imports; update patch manually')
    lines.insert(idx, 'import re\n')
    capture_path.write_text(''.join(lines), encoding='utf-8')
Path(cfg['output_dir']).mkdir(parents=True, exist_ok=True)
print('Mac settings saved. Browser:', edge)
print('Captures:', cfg['output_dir'])
