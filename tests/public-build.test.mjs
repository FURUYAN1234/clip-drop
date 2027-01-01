import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { buildPublic, publicFiles } from '../scripts/build-public.mjs';
import { verifyBuiltSecurity } from '../scripts/web-security.mjs';

test('the static guide announces the hold and development version and serves its manual and screenshots', async () => {
  const output = await mkdtemp(join(tmpdir(), 'clip-drop-public-'));
  try {
    const html = await buildPublic(output);
    verifyBuiltSecurity(html);
    assert.match(html, /connect-src 'none'/);
    const pkg = JSON.parse(await readFile(new URL('../package.json', import.meta.url), 'utf8'));
    assert.ok(html.includes('v' + pkg.version + ' を開発中'));
    assert.match(html, /v1\.0\.1 配布一時停止中/);
    assert.doesNotMatch(html, /releases\/download\//);
    const manual = await readFile(join(output, 'docs', 'CLIP-Drop-manual.pdf'));
    assert.ok(manual.subarray(0, 5).equals(Buffer.from('%PDF-')));
    assert.doesNotMatch(html, /\{\{VERSION\}\}/);
    for (const file of publicFiles) {
      assert.ok((await readFile(join(output, file))).length > 0);
      assert.ok(html.includes(file));
    }
  } finally {
    await rm(output, { recursive: true, force: true });
  }
});

test('README headings, prose and image descriptions are bilingual', async () => {
  const doc = await readFile(new URL('../README.md', import.meta.url), 'utf8');
  const prose = doc.replace(/```[\s\S]*?```|\$\$[\s\S]*?\$\$/g, '');
  function checkPair(text) {
    const visible = text.replace(/\]\([^)]+\)/g, ']').replace(/<[^>]*>/g, '');
    assert.match(visible, /[A-Za-z]{2,}.* \/ .*[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u, text);
  }
  for (const line of prose.split(/\r?\n/)) {
    if (!line.trim() || line === '>' || line.startsWith('<') || line.includes('<img ')) continue;
    if (line.startsWith('|')) {
      for (const cell of line.split('|')) {
        if (/\p{Script=Han}|\p{Script=Hiragana}|\p{Script=Katakana}/u.test(cell)) {
          // Numeric comparisons also use the shared "pp" unit in English.
          checkPair(cell);
        }
      }
    } else {
      checkPair(line);
    }
  }
  for (const [, alt] of doc.matchAll(/!\[([^\]]+)\]/g)) checkPair(alt);
  for (const [, alt] of doc.matchAll(/<img [^>]*alt="([^"]+)"/g)) checkPair(alt);
  for (const [, url] of doc.matchAll(/<a href="([^"]+)"><img /g)) {
    assert.ok(doc.includes('](' + url + ')'), 'Missing visible link for ' + url);
  }
});

test('hold notice covers the README and the old release notes', async () => {
  for (const path of ['README.md', 'docs/v1.0.1.md']) {
    const doc = await readFile(new URL('../' + path, import.meta.url), 'utf8');
    assert.match(doc, /配布を一時停止/);
    assert.match(doc, /v1\.0\.2 を開発中/);
    assert.doesNotMatch(doc, /releases\/download\/v1\.0\.1/);
  }
});
