import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { buildPublic, publicFiles } from '../scripts/build-public.mjs';
import { verifyBuiltSecurity } from '../scripts/web-security.mjs';

test('the static guide points to the matching release and serves its manual and screenshots', async () => {
  const output = await mkdtemp(join(tmpdir(), 'clip-drop-public-'));
  try {
    const html = await buildPublic(output);
    verifyBuiltSecurity(html);
    assert.match(html, /connect-src 'none'/);
    const pkg = JSON.parse(await readFile(new URL('../package.json', import.meta.url), 'utf8'));
    assert.ok(html.includes('/releases/download/v' + pkg.version + '/CLIP-Drop-v' + pkg.version + '-win-x64.zip'));
    assert.ok(html.includes('/releases/download/v' + pkg.version + '/CLIP-Drop-manual.pdf'));
    assert.doesNotMatch(html, /releases\/download\/v1\.0\.1/);
    assert.doesNotMatch(html, /を開発中/);
    assert.doesNotMatch(html, /手動で開くだけ/);
    assert.match(html, /v1\.0\.1.*停止/);
    assert.match(html, /Windows によって PC が保護されました/);
    assert.match(html, /起動時に更新通信を行いません/);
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

test('v1.0.4 release docs link the new release assets, keep v1.0.1 hold and unsigned warnings, and document in-app updates', async () => {
  const pkg = JSON.parse(await readFile(new URL('../package.json', import.meta.url), 'utf8'));
  const zipUrl = `https://github.com/FURUYAN1234/clip-drop/releases/download/v${pkg.version}/CLIP-Drop-v${pkg.version}-win-x64.zip`;
  const pdfUrl = `https://github.com/FURUYAN1234/clip-drop/releases/download/v${pkg.version}/CLIP-Drop-manual.pdf`;

  for (const path of ['README.md', 'docs/v1.0.4.md']) {
    const doc = await readFile(new URL('../' + path, import.meta.url), 'utf8');
    assert.ok(doc.includes(zipUrl), `Missing ZIP URL in ${path}`);
    assert.ok(doc.includes(pdfUrl), `Missing PDF URL in ${path}`);
    assert.doesNotMatch(doc, /releases\/download\/v1\.0\.1/);
    assert.doesNotMatch(doc, /v1\.0\.2 を開発中/);
    assert.doesNotMatch(doc, /手動で開くだけ/);
    assert.match(doc, /v1\.0\.1/);
    assert.match(doc, /Microsoft/);
    assert.match(doc, /Windows protected your PC/);
    assert.match(doc, /Windows によって PC が保護されました/);
    assert.match(doc, /変換中は更新できません/);
    assert.match(doc, /同じ場所で起動/);
  }

  const oldNotes = await readFile(new URL('../docs/v1.0.1.md', import.meta.url), 'utf8');
  assert.match(oldNotes, /停止/);
  assert.match(oldNotes, /Microsoft/);
  assert.doesNotMatch(oldNotes, /releases\/download\/v1\.0\.1/);
  assert.doesNotMatch(oldNotes, /v1\.0\.2 を開発中/);
});

test('layout screenshots and both PSD comparisons appear inline', async () => {
  const readme = await readFile(new URL('../README.md', import.meta.url), 'utf8');
  for (const file of ['app-screen', 'panel-selection', 'panel-output', 'material-output']) {
    assert.ok(readme.split('\n').some(line => line.startsWith('![') && line.endsWith('](assets/' + file + '.png)')), file);
    const data = await readFile(new URL('../assets/' + file + '.png', import.meta.url));
    assert.equal(data.readUInt32BE(0), 0x89504e47);
  }
});
