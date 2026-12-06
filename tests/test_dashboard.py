"""Regression coverage for chart dependency failures, without browser packages."""
import hashlib
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DashboardTests(unittest.TestCase):
    def test_chart_bundle_is_local_and_pinned(self):
        html = (ROOT / "index.html").read_text()
        path = "vendor/chart.js-4.4.1/chart.umd.js"
        self.assertIn(f'<script src="{path}"></script>', html)
        self.assertNotIn('src="https://cdnjs.cloudflare.com', html)
        self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(),
                         "74401d738dd3e03ee5dfb3b6841210fe2c4ead8a960c4011ca4ba0b78a9fd8f3")

    @unittest.skipUnless(shutil.which("node"), "Node needed for dashboard JS regression")
    def test_chart_failures_preserve_data_and_navigation(self):
        # Execute the real inline app against a minimal DOM surface. Check the
        # rendered table/report content, not just whether an error was caught.
        js = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync('index.html', 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const data = JSON.parse(fs.readFileSync('data.json', 'utf8'));
assert.equal(require('./vendor/chart.js-4.4.1/chart.umd.js').version, '4.4.1');
function element() {
  return {innerHTML: '', textContent: '', style: {}, children: [],
    addEventListener() {}, setAttribute() {},
    querySelector(s) { return s === '.chart-error'
      ? this.children.find(c => c.className === 'chart-error') : null; },
    appendChild(c) { this.children.push(c); }};
}
(async () => {
  for (const scenario of ['missing', 'throws', 'works']) {
    const elements = new Map(), warnings = [], drawn = [];
    const document = {
      getElementById(id) {
        if (!elements.has(id)) elements.set(id, {...element(), id, parentElement: element()});
        return elements.get(id);
      }, querySelectorAll() { return []; }, querySelector() { return null; },
      createElement: element
    };
    const context = {document, fetch: async () => ({json: async () => data}),
      console: {warn: (...args) => warnings.push(args)}};
    if (scenario !== 'missing') context.Chart = function(canvas) {
      if (scenario === 'throws') throw new Error('synthetic canvas failure');
      drawn.push(canvas.id); this.destroy = () => {};
    };
    vm.createContext(context);
    vm.runInContext(script, context);
    await new Promise(resolve => setImmediate(resolve));
    assert.ok(elements.get('mtx').innerHTML.includes('class="mc"'), scenario);
    assert.ok(!elements.get('mtx').innerHTML.includes('加载失败'), scenario);
    for (const e of data.models.filter(e => !e.retired))
      assert.ok(elements.get('tbody').innerHTML.includes(e.name), e.name);
    assert.ok(elements.get('prog-take').innerHTML.includes(data.ai_progress.takeaway));
    vm.runInContext('switchLayer("apps")', context);
    for (const e of data.apps.filter(e => !e.retired))
      assert.ok(elements.get('tbody').innerHTML.includes(e.name), e.name);
    vm.runInContext('switchLayer("candidates")', context);
    assert.ok(elements.get('thead').innerHTML.includes('候选'));
    if (scenario === 'works') {
      assert.equal(warnings.length, 0);
      assert.ok(drawn.includes('revChart'));
    } else {
      assert.ok(warnings.length > 0);
      const canvas = elements.get('revChart');
      assert.equal(canvas.hidden, true);
      assert.ok(canvas.parentElement.children[0].textContent.includes('数据列表和周报仍可查看'));
    }
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
'''
        result = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT,
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
