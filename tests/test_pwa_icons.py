"""Both installation routes must use the approved PNG artwork and cache it."""
import json
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]

class AppIconTests(unittest.TestCase):
    def test_icon_assets_dimensions(self):
        for size in (180, 192, 512):
            with self.subTest(size=size):
                png = (ROOT / 'app' / f'football-clock-{size}.png').read_bytes()
                self.assertEqual(png[:8], b'\x89PNG\r\n\x1a\n')
                self.assertEqual(png[12:16], b'IHDR')
                self.assertEqual(struct.unpack('>II', png[16:24]), (size, size))

    def test_both_installation_routes(self):
        for root, prefix, start in ((ROOT, './app/', './'), (ROOT / 'app', './', '/TheSportSheet/app/')):
            with self.subTest(root=root):
                manifest = json.loads((root / 'manifest.webmanifest').read_text())
                self.assertEqual(manifest['id'], start)
                self.assertEqual(manifest['start_url'], start)
                self.assertEqual(manifest['display'], 'standalone')
                self.assertEqual({i['sizes'] for i in manifest['icons']}, {'192x192', '512x512'})
                for icon in manifest['icons']:
                    self.assertEqual(icon['type'], 'image/png')
                    self.assertEqual(icon['purpose'], 'any')
                    self.assertTrue((root / icon['src']).is_file())
                page = (root / 'index.html').read_text()
                self.assertIn(f'rel="apple-touch-icon" sizes="180x180" href="{prefix}football-clock-180.png"', page)
                self.assertNotIn('rel="apple-touch-icon" href=', page)
                worker = (root / 'sw.js').read_text()
                for size in (180,192,512):
                    self.assertIn(f"'{prefix}football-clock-{size}.png'", worker)
