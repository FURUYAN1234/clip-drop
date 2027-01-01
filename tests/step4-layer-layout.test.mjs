import {DOMParser} from '@xmldom/xmldom';
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, writeFileSync, readFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import {encode as encodePng, decode as decodePng} from 'fast-png';
import {readPsd, initializeCanvas} from 'ag-psd';
initializeCanvas(()=>{throw Error('canvas')},(width,height)=>({width,height,data:new Uint8ClampedArray(width*height*4)}));
import {classifyArtwork, checkAssembly} from '../step4/artwork-separation.mjs';
import {balloonOwners, parseLayout, panelMap, objectOwner, rectOwner, splitArtwork, materialLayers, folderName} from '../step4/layer-layout.mjs';
import {initWasm, Resvg} from '@resvg/resvg-wasm';

const convert = join(import.meta.dirname, '..', 'step4', 'convert.mjs');

function rgbaPage(width, height, paint) {
  const data = new Uint8ClampedArray(width * height * 4).fill(255);
  paint?.(data, width, height);
  return data;
}

function writePng(path, width, height, data, channels = 4) {
  writeFileSync(path, encodePng({width, height, channels, depth: 8, data}));
}

function balloonTiles(dir, id, x, y, w, h) {
  const region = new Uint8Array(w * h);
  const rim = new Uint8Array(w * h);
  const text = new Uint8Array(w * h);
  for (let v = 0; v < h; v++) for (let u = 0; u < w; u++) {
    const edge = u === 0 || v === 0 || u === w - 1 || v === h - 1;
    region[v * w + u] = edge ? 1 : 2;
    if (edge) rim[v * w + u] = 1;
    if (u > 4 && u < w - 5 && v > 4 && v < h - 5 && (u + v) % 3 === 0) text[v * w + u] = 1;
  }
  writePng(join(dir, 'region-' + id + '.png'), w, h, region, 1);
  writePng(join(dir, 'rim-' + id + '.png'), w, h, rim, 1);
  writePng(join(dir, 'text-' + id + '.png'), w, h, text, 1);
  return {id, x, y, w, h, rimTone: [0, 0, 0], hasRim: true, box: [5, 5, w - 10, h - 10], vertical: false, text: 'AB'};
}

function runWrite(dir) {
  const result = spawnSync(process.execPath, [convert, 'write'], {cwd: dir, encoding: 'utf8'});
  assert.equal(result.status, 0, result.stderr || result.stdout);
}

test('unspecified layout stays flat and rejects overlapping or oversized panel boxes', () => {
  assert.deepEqual(parseLayout({}, 40, 40), {layout: 'flat'});
  assert.deepEqual(parseLayout({layout: 'flat'}, 40, 40), {layout: 'flat'});
  assert.equal(parseLayout({layout: 'materials'}, 40, 40).layout, 'materials');
  const panels = parseLayout({layout: 'panels', panels: [[0, 0, 20, 40], [20, 0, 40, 40]]}, 40, 40).panels;
  assert.equal(panels.length, 2);
  assert.throws(() => parseLayout({layout: 'panels', panels: [[0, 0, 21, 40], [20, 0, 40, 40]]}, 40, 40), /重なって/);
  assert.throws(() => parseLayout({layout: 'panels', panels: [[0, 0, 41, 10]]}, 40, 40), /範囲/);
  assert.throws(() => parseLayout({layout: 'panels', panels: Array.from({length: 9}, (_, i) => [i, 0, i + 1, 1])}, 40, 40), /8個/);
  assert.throws(() => parseLayout({layout: 'panels', panels: [[0.5, 0, 10, 10]]}, 40, 40), /整数/);
});

test('balloons stay with one panel, the margin, or crossing artwork', () => {
  const split = panelMap(parseLayout({layout: 'panels', panels: [[0, 0, 20, 20], [20, 0, 40, 20]]}, 40, 40).panels, 40, 40);
  assert.equal(rectOwner(split.panels, {x: 2, y: 2, w: 8, h: 8}), 1);
  assert.equal(rectOwner(split.panels, {x: 22, y: 2, w: 8, h: 8}), 2);
  assert.equal(rectOwner(split.panels, {x: 4, y: 24, w: 8, h: 8}), 0);
  assert.equal(rectOwner(split.panels, {x: 16, y: 4, w: 8, h: 8}), 9);
  assert.equal(objectOwner(split, {left: 2, top: 2, right: 10, bottom: 10}), 1);
  assert.equal(folderName(1), '01コマ目');
  assert.equal(folderName(0), 'ページ共通');
  assert.equal(folderName(9), '枠をまたぐ演出');
});

test('material pixels reconstruct the source and split once per panel owner', () => {
  const width = 48, height = 32;
  const rgba = rgbaPage(width, height, (data, w) => {
    for (let y = 8; y < 24; y++) for (let x = 6; x < 42; x++) data.set(y === 16 ? [0, 0, 0, 255] : [210, 140, 70, 255], (y * w + x) * 4);
  });
  const classified = classifyArtwork(rgba, width, height);
  const assembled = new Uint8ClampedArray(rgba.length);
  for (const part of classified.layers) {
    if (part.hidden) continue;
    const pixels = classified.pixels(part);
    for (let y = 0; y < part.height; y++) for (let x = 0; x < part.width; x++) {
      const i = (y * part.width + x) * 4;
      if (!pixels[i + 3]) continue;
      assembled.set(pixels.subarray(i, i + 4), ((y + part.top) * width + x + part.left) * 4);
    }
  }
  assert.deepEqual(checkAssembly(rgba, assembled), {changed: 0, alphaMismatch: 0, maxError: 0});
  const layers = materialLayers(rgba, width, height);
  const split = panelMap([[0, 0, 24, 32], [24, 0, 48, 32]], width, height);
  const seen = new Uint8Array(width * height);
  for (const layer of layers) {
    if (layer.hidden) continue;
    for (const [id, piece] of splitArtwork(split, layer)) {
      const {width: w, data} = piece.imageData;
      for (let i = 0; i < data.length / 4; i++) if (data[i * 4 + 3]) {
        const at = (piece.top + Math.floor(i / w)) * width + piece.left + i % w;
        assert.equal(split.map[at], id);
        seen[at]++;
      }
    }
  }
  for (let i = 0; i < seen.length; i++) if (rgba[i * 4 + 3]) assert.equal(seen[i], 1);
});

test('convert writes material and panel groups while keeping flat, text and CLIP payloads', async () => {
  const width = 80, height = 60;
  const dir = mkdtempSync(join(tmpdir(), 'clip-drop-layout-'));
  try {
    const page = rgbaPage(width, height, (data, w) => {
      for (let y = 8; y < 28; y++) for (let x = 8; x < 36; x++) {
        const edge = x === 8 || y === 8 || x === 35 || y === 27;
        data.set(edge || (x > 14 && x < 28 && y > 14 && y < 22 && (x + y) % 3 === 0) ? [0, 0, 0, 255] : [255, 255, 255, 255], (y * w + x) * 4);
      }
      for (let y = 10; y < 50; y++) data.set([0, 0, 0, 255], (y * w + 40) * 4);
    });
    writePng(join(dir, 'page.png'), width, height, page);
    writePng(join(dir, 'base.png'), width, height, rgbaPage(width, height, (data, w) => {
      for (let y = 10; y < 50; y++) data.set([0, 0, 0, 255], (y * w + 40) * 4);
    }));
    writeFileSync(join(dir, 'outline.xml'), '');
    writeFileSync(join(dir, 'ink.xml'), '');
    const entry = balloonTiles(dir, 1, 8, 8, 28, 20);
    const basePlan = {entries: [entry], formats: ['svg', 'psd', 'clip'], dpi: 72};

    writeFileSync(join(dir, 'plan.json'), JSON.stringify(basePlan));
    runWrite(dir);
    const flatSvg = readFileSync(join(dir, 'out.svg'), 'utf8');
    assert.match(flatSvg, /id="art-raster"/);
    assert.doesNotMatch(flatSvg, /id="art-materials"/);
    assert.match(flatSvg, /id="balloon-1"/);
    assert.match(flatSvg, /<text /);
    const flatPsd = readPsd(readFileSync(join(dir, 'out.psd')), {skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true});
    assert.deepEqual(flatPsd.children.map(layer => layer.name), ['絵（原寸ラスター・フキダシなし）', '絵（ベクター・フキダシなし）', 'フキダシ（ベクター）']);
    const flatClip = readFileSync(join(dir, 'out.bin'));

    writeFileSync(join(dir, 'plan.json'), JSON.stringify({...basePlan, layout: 'materials'}));
    runWrite(dir);
    const materialSvg = readFileSync(join(dir, 'out.svg'), 'utf8');
    assert.match(materialSvg, /id="art-materials"/);
    assert.match(materialSvg, /id="material-0"/);
    assert.match(materialSvg, /id="art-raster"[^>]*style="display:none"/);
    assert.match(materialSvg, /id="balloon-1-text"/);
    const materialPsd = readPsd(readFileSync(join(dir, 'out.psd')), {skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true});
    assert.equal(materialPsd.width, width);
    assert.equal(materialPsd.height, height);
    assert.equal(materialPsd.children[0].hidden, true);
    assert.equal(materialPsd.children[2].name, '絵の分解（原寸）');
    assert.equal(materialPsd.children[2].hidden, false);
    assert.ok(materialPsd.children[2].children.length >= 1);
    assert.equal(materialPsd.children.at(-1).children[0].children.find(layer => layer.text).text.text.includes('AB'), true);
    const materialClip = readFileSync(join(dir, 'out.bin'));
    const splitPayload = buf => {
      const offset = 4 + buf.readUInt32LE();
      const {materialBytes = 0, ...meta} = JSON.parse(buf.subarray(4, offset));
      return {meta, original: buf.subarray(offset, buf.length-materialBytes), map: buf.subarray(buf.length-materialBytes)};
    };
    const before = splitPayload(flatClip), after = splitPayload(materialClip);
    assert.deepEqual(after.meta, before.meta);
    assert.deepEqual(after.original, before.original);
    assert.equal(before.map.length, 0);
    const owners = decodePng(after.map);
    assert.deepEqual([owners.width,owners.height,owners.channels], [width,height,1]);
    const pixels = decodePng(readFileSync(join(dir,'base.png'))).data;
    assert.ok(owners.data.every((v,i)=> (v & 127) <= 12 && Boolean(v & 127) === Boolean(pixels[4*i+3])));

    writeFileSync(join(dir, 'plan.json'), JSON.stringify({
      ...basePlan, layout: 'panels', panels: [[0, 0, 40, 60], [40, 0, 80, 60]],
    }));
    runWrite(dir);
    assert.deepEqual(readFileSync(join(dir, 'out.bin')), materialClip);
    const panelSvg = readFileSync(join(dir, 'out.svg'), 'utf8');
    assert.match(panelSvg, /inkscape:label="01コマ目"/);
    assert.match(panelSvg, /inkscape:label="02コマ目"/);
    const xml = new DOMParser().parseFromString(panelSvg,'image/svg+xml');
    const bubble = xml.getElementById('balloon-1');
    assert.equal(bubble.parentNode.getAttribute('id'), 'panel-1');
    assert.equal(bubble.getAttribute('data-panel'), '1');
    assert.ok(panelSvg.indexOf('id="panel-2"') < panelSvg.indexOf('id="panel-1"'));
    assert.equal(Array.from(xml.getElementsByTagName('g')).filter(e=>e.getAttribute('id')==='balloon-1').length,1);
    const panelPsd = readPsd(readFileSync(join(dir, 'out.psd')), {skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true});
    const names = panelPsd.children.map(layer => layer.name);
    assert.ok(names.includes('01コマ目'));
    assert.ok(names.includes('02コマ目'));
    assert.ok(names.indexOf('02コマ目') < names.indexOf('01コマ目'));
    assert.equal(panelPsd.children.find(layer => layer.name === '絵（原寸ラスター・フキダシなし）').hidden, true);
    assert.equal(panelPsd.children.find(layer => layer.name === '絵の分解（原寸）').hidden, true);
    const first = panelPsd.children.find(layer => layer.name === '01コマ目');
    assert.ok(first.children.some(layer => layer.name === 'フキダシ 1'));
    const nestedText = first.children.find(layer => layer.name === 'フキダシ 1').children.find(layer => layer.text);
    assert.equal(nestedText.hidden, true);
    assert.match(nestedText.text.text, /AB/);

    const decoded = decodePng(readFileSync(join(dir, 'base.png')));
    assert.equal(decoded.width, width);

    await initWasm(readFileSync(join(import.meta.dirname, '..', 'node_modules', '@resvg', 'resvg-wasm', 'index_bg.wasm')));
    const renderSvg = source => {
      const sized = source.replace(/width="[^"]+"/, 'width="' + width + '"').replace(/height="[^"]+"/, 'height="' + height + '"');
      const tree = new Resvg(sized, {font: {loadSystemFonts: false}});
      const rendered = tree.render();
      const data = Uint8ClampedArray.from(rendered.pixels);
      rendered.free(); tree.free();
      return data;
    };
    writeFileSync(join(dir, 'plan.json'), JSON.stringify(basePlan));
    runWrite(dir);
    const flatPixels = renderSvg(readFileSync(join(dir, 'out.svg'), 'utf8'));
    writeFileSync(join(dir, 'plan.json'), JSON.stringify({...basePlan, layout: 'materials'}));
    runWrite(dir);
    assert.deepEqual(renderSvg(readFileSync(join(dir, 'out.svg'), 'utf8')), flatPixels);
    const materialComposite = readPsd(readFileSync(join(dir, 'out.psd')), {useImageData: true}).imageData;
    writeFileSync(join(dir, 'plan.json'), JSON.stringify({...basePlan, layout: 'flat'}));
    runWrite(dir);
    const flatComposite = readPsd(readFileSync(join(dir, 'out.psd')), {useImageData: true}).imageData;
    assert.equal(materialComposite.width, width);
    assert.deepEqual(Array.from(materialComposite.data), Array.from(flatComposite.data));
    writeFileSync(join(dir, 'plan.json'), JSON.stringify({
      ...basePlan, layout: 'panels', panels: [[0, 0, 40, 60], [40, 0, 80, 60]],
    }));
    runWrite(dir);
    assert.deepEqual(renderSvg(readFileSync(join(dir, 'out.svg'), 'utf8')), flatPixels);
    const panelComposite = readPsd(readFileSync(join(dir, 'out.psd')), {useImageData: true}).imageData;
    assert.deepEqual(Array.from(panelComposite.data), Array.from(flatComposite.data));

    // The mask is entirely on the left. Only its empty padding crosses x=40.
    for (const kind of ['region', 'rim', 'text']) {
      const file = join(dir, kind + '-1.png');
      const {data} = decodePng(readFileSync(file));
      const padded = new Uint8Array(36 * entry.h);
      for (let y = 0; y < entry.h; y++) {
        padded.set(data.subarray(y * entry.w, (y + 1) * entry.w), y * 36);
      }
      writePng(file, 36, entry.h, padded, 1);
    }
    writeFileSync(join(dir, 'plan.json'), JSON.stringify({
      ...basePlan, entries: [{...entry, w: 36}], layout: 'panels', panels: [[0, 0, 40, 60], [40, 0, 80, 60]],
    }));
    runWrite(dir);
    assert.deepEqual(JSON.parse(readFileSync(join(dir, 'owners.json'), 'utf8')), [1]);
    const paddedXml = new DOMParser().parseFromString(readFileSync(join(dir, 'out.svg'), 'utf8'), 'image/svg+xml');
    assert.equal(paddedXml.getElementById('balloon-1').parentNode.getAttribute('id'), 'panel-1');
  } finally {
    rmSync(dir, {recursive: true, force: true});
  }
});

test('padding never determines panel ownership, overlapping balloons keep their order', () => {
  const {panels} = parseLayout({layout:'panels',panels:[[10,0,40,30],[40,0,60,30]]},80,40);
  const mask = (left,right) => {
    const covered=new Uint8Array(80*6);
    covered.fill(1,80+left,80+right);
    return {x:0,y:4,w:80,h:6,covered};
  };
  assert.deepEqual(balloonOwners(panels,[mask(12,38),mask(40,59),mask(70,77)]),[1,2,0]);
  assert.deepEqual(balloonOwners(panels,[mask(10,40),mask(40,60)]),[1,2]);
  assert.deepEqual(balloonOwners(panels,[mask(35,42),mask(41,53),mask(50,57)]),[9,9,9]);
  assert.throws(()=>balloonOwners(panels,[mask(0,0)]), /空の吹き出し/);
});
