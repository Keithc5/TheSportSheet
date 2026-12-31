import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cloudflare.publish_r2 import FILES, publish, snapshot, AwsStore


class Store:
    def __init__(self, fail_at=None):
        self.objects = {}
        self.writes = []
        self.fail_at = fail_at

    def current(self):
        return json.loads(self.objects["current.json"]) if "current.json" in self.objects else None

    def put(self, key, raw, immutable):
        if self.fail_at == len(self.writes):
            raise RuntimeError("simulated failure")
        self.writes.append(key)
        self.objects[key] = raw


class TestPublisher(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.write("events.json", {"updated": "2026-12-30", "events": [{"id":"test"}]})
        self.write("competitions.json", {"tables": {}, "darts": {}})
        self.write("data-health.json", {"updated":"2026-12-30"})
        self.write("score-version.json", {"version":"2026-12-30||"})

    def write(self, name, obj):
        (self.path/name).write_text(json.dumps(obj))

    def test_manifest_written_last_and_hashes_match(self):
        import hashlib
        store = Store()
        generation = publish(self.path, store)
        self.assertEqual(len(store.writes), 5)
        self.assertEqual(store.writes[-1], "current.json")
        manifest = store.current()
        self.assertEqual(manifest["generation"], generation)
        for name in FILES:
            item = manifest["files"][name]
            self.assertEqual(hashlib.sha256(store.objects[item["path"]]).hexdigest(), item["sha256"])

    def test_unchanged_snapshot_not_reuploaded(self):
        store = Store()
        publish(self.path, store)
        self.assertEqual(publish(self.path, store), "unchanged")
        self.assertEqual(len(store.writes), 5)

    def test_refresh_unchanged_generation_before_lifecycle_expiration(self):
        store = Store()
        generation = publish(self.path, store)
        old = store.current()
        old["publishedAt"] = (datetime.now(timezone.utc)-timedelta(days=5, hours=1)).isoformat()
        store.objects["current.json"] = json.dumps(old).encode()
        self.assertEqual(publish(self.path, store), generation)
        self.assertEqual(len(store.writes), 10)
        self.assertEqual(store.writes[-1], "current.json")
        refreshed = store.current()
        self.assertEqual(refreshed["publishedAt"], old["publishedAt"])
        self.assertGreater(refreshed["retainedAt"], old["publishedAt"])
        self.assertEqual(publish(self.path, store), "unchanged")

    def test_repair_expired_generation_after_collector_outage(self):
        store = Store()
        generation = publish(self.path, store)
        old = store.current()
        old["publishedAt"] = (datetime.now(timezone.utc)-timedelta(days=8)).isoformat()
        store.objects = {"current.json": json.dumps(old).encode()}
        self.assertEqual(publish(self.path, store), generation)
        self.assertEqual(len(store.objects), 5)
        for name in FILES:
            self.assertIn(old["files"][name]["path"], store.objects)

    def test_failed_upload_preserves_previous_manifest(self):
        store = Store()
        publish(self.path, store)
        before = store.objects["current.json"]
        self.write("data-health.json", {"updated":"later"})
        store.fail_at = 7
        with self.assertRaises(RuntimeError):
            publish(self.path, store)
        self.assertEqual(store.objects["current.json"], before)

    def test_empty_feed_rejected(self):
        self.write("events.json", {"updated":"2026-12-30","events":[]})
        with self.assertRaises(ValueError):
            snapshot(self.path)

    def test_marker_mismatch_rejected(self):
        self.write("score-version.json", {"version":"stale"})
        with self.assertRaises(ValueError):
            snapshot(self.path)

    def test_endpoint_allowed_only_r2(self):
        AwsStore("https://example.r2.cloudflarestorage.com")
        for endpoint in ("http://example.r2.cloudflarestorage.com", "https://example.org", "https://example.r2.cloudflarestorage.com/x"):
            with self.assertRaises(ValueError):
                AwsStore(endpoint)


if __name__ == "__main__":
    unittest.main()
