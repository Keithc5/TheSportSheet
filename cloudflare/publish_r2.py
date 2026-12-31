"""Shadow publisher: immutable, validated R2 snapshots with manifest committed last."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

FILES = ("events.json", "competitions.json", "data-health.json", "score-version.json")
BUCKET = "the-sport-sheet-data"
# Cloudflare expires snapshots/ after seven days. Refresh unchanged objects early.
REFRESH_BEFORE_EXPIRY = timedelta(days=5)


def snapshot(data_dir):
    payload = {name: (Path(data_dir) / name).read_bytes() for name in FILES}
    parsed = {name: json.loads(raw) for name, raw in payload.items()}
    feed = parsed["events.json"]
    if not isinstance(feed, dict) or not isinstance(feed.get("events"), list) or not feed["events"]:
        raise ValueError("Missing or empty events snapshot")
    comps = parsed["competitions.json"]
    if not isinstance(comps, dict) or "tables" not in comps or "darts" not in comps:
        raise ValueError("Invalid competition snapshot")
    if not isinstance(parsed["data-health.json"], dict):
        raise ValueError("Invalid health snapshot")
    marker = "|".join(str(feed.get(key) or "") for key in ("updated", "dartsResultsUpdated", "dataRevision"))
    if not feed.get("updated") or parsed["score-version.json"] != {"version": marker}:
        raise ValueError("Score-version marker does not match events snapshot")
    hashes = {name: hashlib.sha256(raw).hexdigest() for name, raw in payload.items()}
    generation = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    manifest = {
        "schema": 1,
        "generation": generation,
        "scoreVersion": marker,
        "publishedAt": datetime.now(timezone.utc).isoformat(),
        "files": {name: {"path": f"snapshots/{generation}/{name}", "sha256": hashes[name],
                         "bytes": len(payload[name])} for name in FILES},
    }
    return payload, manifest


def needs_retention_refresh(current, now):
    """Refresh identical generation bytes before their R2 lifecycle expiry."""
    try:
        retained = datetime.fromisoformat(current.get("retainedAt") or current["publishedAt"])
        age = now - retained
    except (KeyError, TypeError, ValueError):
        return True
    return age < timedelta(0) or age >= REFRESH_BEFORE_EXPIRY


def publish(data_dir, store):
    payload, manifest = snapshot(data_dir)
    current = store.current()
    if current and current.get("generation") == manifest["generation"]:
        now = datetime.fromisoformat(manifest["publishedAt"])
        if not needs_retention_refresh(current, now):
            return "unchanged"
        # Preserve source publication freshness: rewriting identical content is not new sports data.
        manifest["retainedAt"] = manifest["publishedAt"]
        manifest["publishedAt"] = current.get("publishedAt") or manifest["publishedAt"]
    for name in FILES:
        store.put(manifest["files"][name]["path"], payload[name], immutable=True)
    # A reader sees either the previous complete generation or the new one.
    store.put("current.json", json.dumps(manifest, separators=(",", ":")).encode(), immutable=False)
    return manifest["generation"]


class AwsStore:
    def __init__(self, endpoint, bucket=BUCKET):
        url = urlparse(endpoint)
        if url.scheme != "https" or not url.hostname or not url.hostname.endswith(".r2.cloudflarestorage.com") or url.path not in ("", "/") or url.query or url.fragment or url.username or url.password or url.port is not None:
            raise ValueError("Expected the HTTPS R2 S3 API endpoint")
        self.base = ["aws", "--no-cli-pager", "--endpoint-url", endpoint, "--region", "auto", "s3api"]
        self.bucket = bucket

    def _run(self, args, allow_missing=False):
        result = subprocess.run(self.base + args, capture_output=True, timeout=30, check=False)
        if result.returncode:
            if allow_missing and any(b"(" + code + b")" in result.stderr for code in (b"NoSuchKey", b"404", b"NotFound")):
                return False
            raise RuntimeError("R2 " + args[0] + " failed; verify endpoint and credentials")
        return True

    def current(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            if not self._run(["get-object", "--bucket", self.bucket, "--key", "current.json", str(path)], allow_missing=True):
                return None
            value = json.loads(path.read_bytes())
            if not isinstance(value, dict) or value.get("schema") != 1 or not isinstance(value.get("generation"), str):
                raise ValueError("Existing R2 manifest is invalid")
            return value

    def put(self, key, body, immutable):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "object.json"
            path.write_bytes(body)
            self._run(["put-object", "--bucket", self.bucket, "--key", key, "--body", str(path),
                       "--content-type", "application/json",
                       "--cache-control", "public, max-age=31536000, immutable" if immutable else "no-store"])


def main():
    for key in ("R2_ENDPOINT", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        if not os.environ.get(key):
            raise SystemExit("Required R2 configuration missing: " + key)
    print("R2 shadow snapshot:", publish(Path(__file__).resolve().parents[1] / "data",
                                          AwsStore(os.environ["R2_ENDPOINT"])))


if __name__ == "__main__":
    main()
