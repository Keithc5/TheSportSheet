"""Competition navigation must stay available without fixture data or a live scraper."""
import pathlib
import re
import shutil
import subprocess
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]

class CompetitionLinksTests(unittest.TestCase):
 def test_both_views_load_shared_catalogue_and_styles(self):
  desktop=(ROOT/'index.html').read_text()
  mobile=(ROOT/'app/index.html').read_text()
  for page, prefix in ((desktop,'./app/'),(mobile,'./')):
   self.assertIn('href="'+prefix+'competition-links.css"',page)
   self.assertIn('src="'+prefix+'competition-links.js"',page)
   self.assertIn('data-view="competitions"',page)
   self.assertIn('SportSheetCompetitionLinks?.renderDirectory()',page)
   self.assertIn('SportSheetCompetitionLinks?.eventLink(',page)
  for asset in ('competition-links.js','competition-links.css'):
   self.assertTrue((ROOT/'app'/asset).is_file())
   self.assertIn("'./"+asset+"'",(ROOT/'app/sw.js').read_text())

 def test_all_configured_football_categories_have_a_resource(self):
  desktop=(ROOT/'index.html').read_text()
  source=(ROOT/'app/competition-links.js').read_text()
  keys=set(re.findall(r"\['(soccer-[^']+)'\s*,",desktop))
  resources=set(re.findall(r"'(soccer-[^']+)'\s*:\s*\{",source))
  self.assertGreaterEqual(len(keys),14)
  self.assertEqual(keys,resources)

 @unittest.skipUnless(shutil.which('node'),'Node not installed')
 def test_lookup_and_live_source_link_safety(self):
  script="""
const assert=require('node:assert/strict');
const api=require('./app/competition-links.js');
const groups=Object.entries(api.tables);
assert.equal(groups.length,14);
assert.equal(new Set(groups.map(([,row])=>row.url)).size,groups.length);
for(const [category,row] of groups){
 assert.ok(row.url.startsWith('https://'));
 const event={category,competition:category==='soccer-fifa.world'?'FIFA World Cup':row.name};
 assert.equal(api.forEvent(event),row);
 const html=api.eventLink(event);
 assert.ok(html.includes('href="'+row.url+'"'));
 assert.ok(html.includes('target="_blank" rel="noopener noreferrer"'));
}
assert.equal(api.eventLink({category:'soccer-fifa.world',competition:'International friendly'}),'');
assert.equal(api.eventLink({category:'rugby-urc'}),'');
assert.equal(api.eventLink({category:'__proto__'}),'');
assert.equal(api.eventLink({category:'darts',competition:'Premier League Darts'}),'');
assert.equal(api.forEvent({category:'darts',competition:'PDC World Championship'}),api.darts);
assert.ok(api.eventLink({category:'darts',competition:'PDC World Championship'}).includes('View draw'));
const dir=api.renderDirectory();
for(const [,row] of groups)assert.ok(dir.includes(row.url));
assert.ok(dir.includes(api.darts.url));
for(const a of api.darts.alternatives)assert.ok(dir.includes(a.url));
assert.ok(dir.includes('Women’s football'));
assert.ok(dir.includes('new tab'));
assert.equal((dir.match(/target="_blank"/g)||[]).length,17);
"""
  subprocess.run(['node','-e',script],cwd=ROOT,check=True)

if __name__=='__main__':unittest.main()
