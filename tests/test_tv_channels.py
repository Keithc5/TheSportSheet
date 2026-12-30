import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

class TVChannelsTests(unittest.TestCase):
    def test_channel_labels_and_numbers(self):
        subprocess.run(["node", "-e", """
const assert = require('node:assert/strict');
const tv = require('./app/tv-channels.js');
const channels = tv.channels('Sky Sports Darts / Sky Sports Main Event / Sky Sports+ / Sky Sports+ (stream) / Sky Sports+ stream');
assert.deepEqual(channels.map(c => c.number), [407, 401, 404, null]);
assert.equal(channels[3].label, 'Sky Sports+ stream');
assert.equal(channels[3].isStream, true);
assert.deepEqual(tv.channels('TNT Sports 1 / Premier Sports 2 / RTÉ2 / TG4').map(c => c.number), [413, 418, 102, 104]);
assert.deepEqual(tv.channels('Sky Sports Cricket / Sky Sports Golf').map(c => c.number), [405, 406]);
assert.equal(tv.channels('Netflix')[0].number, null);
assert.equal(tv.channels('Sky Sports Darts / sky sports darts').length, 1);
assert.ok(tv.render({channel:'Sky Sports Darts'}).includes('channel-number">407</span>'));
assert.doesNotMatch(tv.render({channel:'Sky Sports+ (stream)'}), /channel-number/);
assert.match(tv.render({}), /TV not confirmed/);
assert.match(tv.render({channel:'<img onerror=x>'}), /&lt;img onerror=x&gt;/);
assert.doesNotMatch(tv.render({channel:'<img onerror=x>'}), /<img/);
"""], cwd=ROOT, check=True)

    def test_both_layouts_and_offline_shell_use_shared_renderer(self):
        for path in ('index.html', 'app/index.html'):
            page = (ROOT / path).read_text()
            self.assertIn('tv-channels.js?v=1', page)
            self.assertIn('SportSheetTVChannels.render(e)', page)
        self.assertIn('./tv-channels.js?v=1', (ROOT / 'app/sw.js').read_text())
