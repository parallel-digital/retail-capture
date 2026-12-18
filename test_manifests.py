"""Run: python tests/test_manifests.py

Fixtures are SYNTHETIC: they reproduce the files/records capture_one() writes (same names, same record shape,
same clip names as config.yaml) so the manifest layer can be exercised without reaching Amazon.
Live validation = run a real capture and compare against these expectations.
"""
import json, sys, tempfile, threading, unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import manifest as M                      # noqa: E402
from common import slug                   # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
URL_BASE = "https://parallelsales.sharepoint.com/sites/PDS_Data/Shared Documents/11. Automation/Retailer_Capture"

SEARCH_CLIPS = [("top-results-1.png", "[data-component-type='s-search-result']"),
                ("top-results-2.png", "[data-component-type='s-search-result']"),
                ("sponsored-products-1.png", "[data-component-type='s-search-result']"),
                ("sponsored-brand-banner-1.png", ".s-widget-container:has(a[aria-label^='Sponsored ad from'])"),
                ("sponsored-video-1.png", ".s-widget-container:has([data-component-type^='sbv-video'])"),
                ("sponsored-carousel-1.png", ".s-widget-container:has([data-component-type='s-searchgrid-carousel'])"),
                ("sponsored-brand-footer-1.png", ".AdHolder:has([cel_widget_id*='brand-footer'])"),
                ("sponsored-display-1.png", ".AdHolder:has([cel_widget_id^='loom-desktop-skyscraper'])")]
PAGES = [
    {"page_type": "search", "name": "amplifiers", "url": "https://www.amazon.com/s?k=car+amplifier", "clips": SEARCH_CLIPS},
    {"page_type": "bestsellers", "name": "amazon-bestsellers", "url": "https://www.amazon.com/gp/bestsellers/",
     "clips": [("top-items-1.png", "#gridItemRoot"), ("top-items-2.png", "#gridItemRoot")]},
    {"page_type": "brand_store", "name": "pioneer-store", "url": "https://www.amazon.com/stores/Pioneer/page/ABC",
     "clips": [("hero-1.png", "[class*='hero']")]},
    {"page_type": "search", "name": "blocked-page", "url": "https://www.amazon.com/s?k=x", "status": "blocked", "clips": []},
]


def build_run(base, account, retailer, now, pages=PAGES):
    day, hhmm = now.strftime("%Y-%m-%d"), now.strftime("%H%M")
    run_dir = base / slug(account) / slug(retailer) / day / hhmm
    recs = []
    for p in pages:
        status = p.get("status", "ok")
        folder = run_dir / slug(p["name"])
        (folder / "clips").mkdir(parents=True, exist_ok=True)
        if status == "ok":
            (folder / "full.png").write_bytes(PNG)
        else:
            (folder / "blocked.png").write_bytes(PNG)
        clips = []
        for fn, sel in p["clips"]:
            (folder / "clips" / fn).write_bytes(PNG)
            clips.append({"file": fn, "selector": sel, "index": int(fn.rsplit("-", 1)[1].split(".")[0]) - 1})
        recs.append({"account": account, "url": p["url"], "retailer": retailer, "page_type": p["page_type"],
                     "name": p["name"], "status": status, "clips": clips, "title": "Amazon.com : test",
                     "clip_report": {"top-results": "22 found, 4 clipped"}})
    return recs


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "Retailer_Capture"
        self.base = self.root / "T12 2026"
        self.base.mkdir(parents=True)
        self.cfg = {"sharepoint": {"local_root": str(self.root), "url_base": URL_BASE}, "event": ""}

    def tearDown(self):
        self.tmp.cleanup()

    def publish(self, account, retailer, now, pages=PAGES, cfg=None):
        recs = build_run(self.base, account, retailer, now, pages)
        M.publish(cfg or self.cfg, self.base, recs, now)
        return recs, ""

    def event(self):
        return json.loads((self.base / "event-manifest.json").read_text(encoding="utf-8"))

    def run_manifest(self, account, retailer, now):
        p = self.base / slug(account) / slug(retailer) / now.strftime("%Y-%m-%d") / now.strftime("%H%M") / "manifest.json"
        return json.loads(p.read_text(encoding="utf-8"))


T1 = datetime(2026, 11, 13, 12, 57)
T2 = datetime(2026, 11, 15, 14, 0)


class TestEventIndex(Base):
    def test_A_first_capture_creates_run_and_event_manifest(self):
        self.publish("Pioneer", "amazon", T1)
        ev = self.event()
        self.assertEqual(ev["schema_version"], "2.0")
        self.assertEqual(ev["event"], "T12 2026")
        self.assertEqual(len(ev["runs"]), 1)
        r = ev["runs"][0]
        self.assertEqual(r["run_id"], "pioneer_amazon_2026-11-13_1257")
        self.assertEqual(r["account"], "Pioneer")
        self.assertEqual(r["capture_date"], "2026-11-13")
        self.assertEqual(r["capture_time"], "1257")
        self.assertEqual(r["page_count"], 4)
        self.assertEqual(r["pages_ok"], 3)
        self.assertEqual(r["status"], "partial")
        self.assertEqual(r["manifest_path"], "pioneer/amazon/2026-11-13/1257/manifest.json")
        self.assertEqual(r["manifest_url"], f"{URL_BASE}/pioneer/amazon/2026-11-13/1257/manifest.json")
        self.assertEqual(ev["event_manifest_url"], f"{URL_BASE}/event-manifest.json")
        self.assertEqual(ev["accounts"], ["Pioneer"])

    def test_B_second_account_added_first_kept(self):
        self.publish("Pioneer", "amazon", T1)
        first = self.event()["runs"][0]
        self.publish("Cedar", "amazon", T1)
        runs = self.event()["runs"]
        self.assertEqual({r["run_id"] for r in runs}, {"pioneer_amazon_2026-11-13_1257", "cedar_amazon_2026-11-13_1257"})
        self.assertEqual([r for r in runs if r["account"] == "Pioneer"][0], first)

    def test_C_same_run_id_updates_not_duplicates(self):
        self.publish("Pioneer", "amazon", T1)
        self.publish("Pioneer", "amazon", T1, pages=PAGES[:2])      # re-run, fewer pages
        runs = self.event()["runs"]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["page_count"], 2)
        self.assertEqual(runs[0]["status"], "ok")

    def test_D_new_time_same_account_keeps_history_sorted(self):
        self.publish("Pioneer", "amazon", T2)
        self.publish("Pioneer", "amazon", T1)
        ids = [r["run_id"] for r in self.event()["runs"]]
        self.assertEqual(ids, ["pioneer_amazon_2026-11-13_1257", "pioneer_amazon_2026-11-15_1400"])

    def test_event_name_override_and_default(self):
        self.publish("Pioneer", "amazon", T1, cfg={**self.cfg, "event": "T12 Recap"})
        self.assertEqual(self.event()["event"], "T12 Recap")


class TestRunManifest(Base):
    def test_backwards_compatible_and_urls_resolve(self):
        self.publish("Pioneer", "amazon", T1)
        out = self.run_manifest("Pioneer", "amazon", T1)
        self.assertEqual(out["schema_version"], "2.0")
        self.assertEqual(out["event"], "T12 2026")
        self.assertEqual(out["run_id"], "pioneer_amazon_2026-11-13_1257")
        self.assertEqual((out["page_count"], out["pages_ok"], out["pages_failed"]), (4, 3, 1))
        self.assertEqual(out["status"], "partial")
        self.assertEqual(out["page_types"], ["bestsellers", "brand_store", "search"])
        self.assertEqual(len(out["pages"]), 4)
        for page in out["pages"]:
            if page["status"] == "ok":
                self.assertEqual(page["image_relative_path"],
                                 f"pioneer/amazon/2026-11-13/1257/{slug(page['label'])}/full.png")
                self.assertEqual(page["image_sharepoint_url"], URL_BASE + "/" + page["image_relative_path"])
                self.assertTrue((self.base / page["image_relative_path"]).exists())
            else:
                self.assertEqual(page["status"], "blocked")
                self.assertIsNone(page["image_relative_path"])
            for clip in page["clips"]:
                self.assertEqual(clip["image_sharepoint_url"], URL_BASE + "/" + clip["image_relative_path"])
                self.assertTrue((self.base / clip["image_relative_path"]).exists())

    def test_page_id_stable_across_runs_and_has_no_date(self):
        self.publish("Cedar", "amazon", T1)
        self.publish("Cedar", "amazon", T2)
        a = {r["label"]: r["page_id"] for r in self.run_manifest("Cedar", "amazon", T1)["pages"]}
        b = {r["label"]: r["page_id"] for r in self.run_manifest("Cedar", "amazon", T2)["pages"]}
        self.assertEqual(a, b)
        self.assertEqual(a["amplifiers"], "cedar_amazon_search_car-amplifier")
        self.assertNotIn("2026", a["amplifiers"])
        page = next(p for p in self.run_manifest("Cedar", "amazon", T1)["pages"] if p["label"] == "amplifiers")
        self.assertEqual(page["source_url"], "https://www.amazon.com/s?k=car+amplifier")

    def test_url_normalisation(self):
        self.assertEqual(M.canonical_url("HTTPS://WWW.Amazon.com/gp/bestsellers/#x"),
                         "https://www.amazon.com/gp/bestsellers")
        self.assertEqual(M.canonical_url("https://a.com/s?b=2&utm_source=x&a=1"),
                         "https://a.com/s?b=2&a=1")

    def test_enrichment_is_idempotent(self):
        self.publish("Pioneer", "amazon", T1)
        first = self.run_manifest("Pioneer", "amazon", T1)
        self.publish("Pioneer", "amazon", T1)
        self.assertEqual(self.run_manifest("Pioneer", "amazon", T1), first)


class TestUrlResolution(Base):
    def test_special_characters_and_longest_mount(self):
        relative = "Black Friday & Cyber #1 (2026)/pioneer/a b.png"
        self.assertEqual(M._sharepoint_url(self.cfg, relative),
                         URL_BASE + "/Black%20Friday%20%26%20Cyber%20%231%20%282026%29/pioneer/a%20b.png")

    def test_no_mapping_omits_urls_but_still_writes_everything(self):
        cfg = {"sharepoint": {}, "event": ""}
        self.publish("Pioneer", "amazon", T1, cfg=cfg)
        rec = self.run_manifest("Pioneer", "amazon", T1)["pages"][0]
        self.assertIsNone(rec["image_sharepoint_url"])
        self.assertIsNone(rec["clips"][0]["image_sharepoint_url"])
        self.assertIsNone(self.event()["event_manifest_url"])
        self.assertEqual(self.event()["url_source"], "onedrive-sync")
        self.assertEqual(len(self.event()["runs"]), 1)


class TestFailureAndConcurrency(Base):
    def test_event_index_failure_leaves_run_manifest_written(self):
        orig = M.rebuild_event_manifest
        M.rebuild_event_manifest = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            with self.assertRaisesRegex(RuntimeError, "boom"):
                self.publish("Pioneer", "amazon", T1)
        finally:
            M.rebuild_event_manifest = orig
        self.assertEqual(self.run_manifest("Pioneer", "amazon", T1)["page_count"], 4)

    def test_parallel_captures_never_lose_runs(self):
        accounts = [f"Acct{i}" for i in range(8)]
        recs = {account: build_run(self.base, account, "amazon", T1, PAGES[:2])
                for account in accounts}
        errors, barrier = [], threading.Barrier(len(accounts))

        def publish(account):
            try:
                barrier.wait()
                M.publish(self.cfg, self.base, recs[account], T1)
            except Exception as exc:  # pragma: no cover
                errors.append(repr(exc))

        threads = [threading.Thread(target=publish, args=(account,)) for account in accounts]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual({r["account"] for r in self.event()["runs"]}, set(accounts))
        self.assertEqual(list(self.base.rglob(".*.tmp")), [])

    def test_corrupt_event_index_is_rebuilt_from_run_manifests(self):
        (self.base / "event-manifest.json").write_text("{not json", encoding="utf-8")
        self.publish("Pioneer", "amazon", T1)
        self.assertEqual(len(self.event()["runs"]), 1)
        self.assertEqual(list(self.base.glob("event-manifest.json.corrupt-*")), [])


class TestBackfill(Base):
    def test_old_manifests_are_enriched_and_indexed_idempotently(self):
        build_run(self.base, "Pioneer", "amazon", T1)        # files only
        mp = self.base / "pioneer" / "amazon" / "2026-11-13" / "1257" / "manifest.json"
        old = {"account": "Pioneer", "retailer": "amazon", "captured_at": "2026-11-13T12:57:00+00:00"}
        mp.write_text(json.dumps(old, indent=2), encoding="utf-8")
        M.backfill(self.cfg, self.base)
        enriched = json.loads(mp.read_text())
        self.assertEqual(enriched["schema_version"], "2.0")
        self.assertEqual(enriched["page_count"], 3)
        self.assertTrue(all(p["status"] == "ok" for p in enriched["pages"]))
        self.assertEqual(len(self.event()["runs"]), 1)
        M.backfill(self.cfg, self.base)
        self.assertEqual(json.loads(mp.read_text()), enriched)
        self.assertEqual(len(self.event()["runs"]), 1)
        self.assertTrue(self.event()["runs"][0]["captured_at"].startswith("2026-11-13T12:57:00"))


class TestManifestRebuild(Base):
    def test_preview_and_rebuild_deleted_page_and_clip(self):
        self.publish("Pioneer", "amazon", T1)
        run = self.base / "pioneer" / "amazon" / "2026-11-13" / "1257"
        import shutil
        shutil.rmtree(run / "blocked-page")
        (run / "amplifiers" / "clips" / "top-results-1.png").unlink()
        before = (run / "manifest.json").read_bytes()
        preview = M.rebuild_manifests(self.cfg, self.base, dry_run=True)
        self.assertEqual(preview["pages_removed"], 1)
        self.assertEqual(preview["clips_removed"], 1)
        self.assertEqual((run / "manifest.json").read_bytes(), before)
        M.rebuild_manifests(self.cfg, self.base)
        updated = json.loads((run / "manifest.json").read_text())
        self.assertEqual(updated["page_count"], 3)
        self.assertNotIn("blocked-page", {p["label"] for p in updated["pages"]})
        amp = next(p for p in updated["pages"] if p["label"] == "amplifiers")
        self.assertEqual(amp["page_type"], "search")
        self.assertNotIn("top-results-1.png", {c["file"] for c in amp["clips"]})

    def test_orphan_clip_is_added(self):
        self.publish("Pioneer", "amazon", T1)
        run = self.base / "pioneer" / "amazon" / "2026-11-13" / "1257"
        orphan = run / "amplifiers" / "clips" / "manual-extra.png"
        orphan.write_bytes(PNG)
        preview = M.rebuild_manifests(self.cfg, self.base, dry_run=True)
        self.assertEqual(preview["clips_added"], 1)
        M.rebuild_manifests(self.cfg, self.base)
        page = next(p for p in json.loads((run / "manifest.json").read_text())["pages"] if p["label"] == "amplifiers")
        clip = next(c for c in page["clips"] if c["file"] == "manual-extra.png")
        self.assertEqual(clip["source"], "filesystem-rebuild")

    def test_deleted_run_disappears_from_event_index(self):
        import shutil
        self.publish("Pioneer", "amazon", T1)
        self.publish("Pioneer", "amazon", T2)
        shutil.rmtree(self.base / "pioneer" / "amazon" / "2026-11-13" / "1257")
        preview = M.rebuild_manifests(self.cfg, self.base, dry_run=True)
        self.assertEqual(preview["deleted_run_references"], 1)
        M.rebuild_manifests(self.cfg, self.base)
        self.assertEqual(len(self.event()["runs"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
