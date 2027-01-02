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
import {findBalloons, detectAtSize, bubbleMasks, balloonPixels, balloonShape, printedPaths} from '../step4/manga-regions.mjs';
import {buildMangaPsd} from '../step4/manga-psd.js';
import {initWasm, Resvg} from '@resvg/resvg-wasm';

const convert = join(import.meta.dirname, '..', 'step4', 'convert.mjs');
let wasmReady;
const ensureWasm = () => (wasmReady ??= initWasm(readFileSync(join(import.meta.dirname, '..', 'node_modules', '@resvg', 'resvg-wasm', 'index_bg.wasm'))));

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

    await ensureWasm();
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

test('covered repaint halo does not push an inside balloon into crossing, real crossings stay crossing', async () => {
  const {panels} = parseLayout({layout:'panels',panels:[[0,0,40,60],[50,0,90,60]]},90,60);
  const makeMask = (x, y, w, h, bodyBox, rimBox, coveredBox, hasRim = true) => {
    const body = new Uint8Array(w * h);
    const rim = new Uint8Array(w * h);
    const covered = new Uint8Array(w * h);
    const text = new Uint8Array(w * h);
    const fill = (arr, [x0, y0, x1, y1]) => {
      for (let v = y0; v < y1; v++) for (let u = x0; u < x1; u++) arr[v * w + u] = 1;
    };
    fill(body, bodyBox);
    if (rimBox) fill(rim, rimBox);
    fill(covered, coveredBox);
    return {x, y, w, h, body, rim, covered, text, hasRim};
  };
  // Right balloon body=[54,10,86,50], rim=[50,6,90,54] (strictly inside panel 2 [50,0,90,60]),
  // while covered repaint halo reaches x=49 (gutter).
  const insideWithHalo = makeMask(48, 4, 42, 52, [6, 6, 38, 46], [2, 2, 42, 50], [1, 1, 42, 51], true);
  assert.deepEqual(balloonOwners(panels, [insideWithHalo]), [2]);

  // Borderless balloon (hasRim=false): body=[50,10,86,50], covered halo reaches x=49.
  const borderlessWithHalo = makeMask(48, 4, 42, 52, [2, 6, 38, 46], [1, 5, 39, 47], [1, 5, 39, 47], false);
  assert.deepEqual(balloonOwners(panels, [borderlessWithHalo]), [2]);

  // Actually crossing rim: rim reaches x=49 (1px into gutter) -> must stay crossing (9).
  const realCrossing = makeMask(48, 4, 42, 52, [6, 6, 38, 46], [1, 2, 42, 50], [0, 1, 42, 51], true);
  assert.deepEqual(balloonOwners(panels, [realCrossing]), [9]);

  // Adjacent panels [0,40) and [40,80): two balloons touching only via 1px covered halos stay separate.
  const touchPanels = parseLayout({layout:'panels',panels:[[0,0,40,60],[40,0,80,60]]},80,60).panels;
  const leftB = makeMask(10, 10, 32, 32, [4, 4, 28, 28], [2, 2, 30, 30], [1, 1, 31, 31], true);
  const rightB = makeMask(38, 10, 32, 32, [4, 4, 28, 28], [2, 2, 30, 30], [1, 1, 31, 31], true);
  assert.deepEqual(balloonOwners(touchPanels, [leftB, rightB]), [1, 2]);

  // End-to-end SVG, PSD (with & without data-panel) and CLIP owners.json stay aligned.
  const width = 100, height = 60;
  const dir = mkdtempSync(join(tmpdir(), 'clip-drop-halo-'));
  try {
    // Draw a balloon strictly inside panel 1 [50,0,100,60]: rim at x=50..90, y=8..52, body at x=52..88, y=10..50.
    // Its covered mask has a 1px repaint halo at x=49 (outside panel 1).
    const page = rgbaPage(width, height, (data, w) => {
      for (let y = 8; y < 52; y++) for (let x = 50; x < 90; x++) {
        const edge = x < 52 || x >= 88 || y < 10 || y >= 50;
        const glyph = x >= 60 && x < 78 && y >= 22 && y < 38 && (x + y) % 3 === 0;
        data.set(edge || glyph ? [0, 0, 0, 255] : [255, 255, 255, 255], (y * w + x) * 4);
      }
    });
    const base = rgbaPage(width, height);
    writePng(join(dir, 'page.png'), width, height, page);
    writePng(join(dir, 'base.png'), width, height, base);
    writeFileSync(join(dir, 'outline.xml'), '');
    writeFileSync(join(dir, 'ink.xml'), '');

    const tx = 48, ty = 6, tw = 44, th = 48;
    const region = new Uint8Array(tw * th);
    const rim = new Uint8Array(tw * th);
    const text = new Uint8Array(tw * th);
    for (let v = 0; v < th; v++) for (let u = 0; u < tw; u++) {
      const px = tx + u, py = ty + v;
      const inBody = px >= 52 && px < 88 && py >= 10 && py < 50;
      const inRim = !inBody && px >= 50 && px < 90 && py >= 8 && py < 52;
      const inHalo = !inBody && !inRim && px >= 49 && px < 91 && py >= 7 && py < 53;
      region[v * tw + u] = inBody ? 2 : (inRim || inHalo ? 1 : 0);
      if (inRim) rim[v * tw + u] = 1;
      if (inBody && px >= 60 && px < 78 && py >= 22 && py < 38 && (px + py) % 3 === 0) text[v * tw + u] = 1;
    }
    writePng(join(dir, 'region-1.png'), tw, th, region, 1);
    writePng(join(dir, 'rim-1.png'), tw, th, rim, 1);
    writePng(join(dir, 'text-1.png'), tw, th, text, 1);
    const entry = {id: 1, x: tx, y: ty, w: tw, h: th, rimTone: [0, 0, 0], hasRim: true, box: [12, 16, 18, 16], vertical: true, text: 'テスト'};
    const layoutPanels = [[50, 0, 100, 60], [0, 0, 44, 60]];
    writeFileSync(join(dir, 'plan.json'), JSON.stringify({
      entries: [entry], formats: ['svg', 'psd', 'clip'], dpi: 72, layout: 'panels', panels: layoutPanels,
    }));
    runWrite(dir);
    assert.deepEqual(JSON.parse(readFileSync(join(dir, 'owners.json'), 'utf8')), [1]);
    const svgOut = readFileSync(join(dir, 'out.svg'), 'utf8');
    const xml = new DOMParser().parseFromString(svgOut, 'image/svg+xml');
    assert.equal(xml.getElementById('balloon-1').parentNode.getAttribute('id'), 'panel-1');
    assert.equal(xml.getElementById('balloon-1').getAttribute('data-panel'), '1');
    const psd = readPsd(readFileSync(join(dir, 'out.psd')), {skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true});
    const p1 = psd.children.find(l => l.name === '01コマ目');
    assert.ok(p1.children.some(l => l.name === 'フキダシ 1'));
    assert.equal(psd.children.some(l => l.name === '枠をまたぐ演出'), false);

    // Also verify buildMangaPsd fallback (without data-panel) agrees with panel 1.
    await ensureWasm();
    const render = srcSvg => {
      const tree = new Resvg(srcSvg, {font: {loadSystemFonts: false}});
      const rendered = tree.render();
      const result = {width: rendered.width, height: rendered.height, data: Uint8ClampedArray.from(rendered.pixels)};
      rendered.free(); tree.free();
      return result;
    };
    const strippedSvg = svgOut.replace(' data-panel="1"', '').replace(/width="[^"]+" height="[^"]+" data-dpi="[^"]+"/, `width="${width}" height="${height}"`);
    const fallbackPsd = buildMangaPsd(strippedSvg, render, undefined, 72, {width, height, data: base}, parseLayout({layout: 'panels', panels: layoutPanels}, width, height));
    const parsedFallback = readPsd(new Uint8Array(await fallbackPsd.file.arrayBuffer()), {skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true});
    assert.ok(parsedFallback.children.find(l => l.name === '01コマ目').children.some(l => l.name === 'フキダシ 1'));
    assert.equal(parsedFallback.children.some(l => l.name === '枠をまたぐ演出'), false);

    // Mutate rim by 1px into gutter (x=49 inked) -> must move to crossing (9) across SVG, PSD, CLIP.
    for (let y = 10; y < 50; y++) page.set([0, 0, 0, 255], (y * width + 49) * 4);
    writePng(join(dir, 'page.png'), width, height, page);
    for (let v = 4; v < 44; v++) rim[v * tw + 1] = 1;
    writePng(join(dir, 'rim-1.png'), tw, th, rim, 1);
    runWrite(dir);
    assert.deepEqual(JSON.parse(readFileSync(join(dir, 'owners.json'), 'utf8')), [9]);
    const crossXml = new DOMParser().parseFromString(readFileSync(join(dir, 'out.svg'), 'utf8'), 'image/svg+xml');
    assert.equal(crossXml.getElementById('balloon-1').parentNode.getAttribute('id'), 'panel-9');
    const crossPsd = readPsd(readFileSync(join(dir, 'out.psd')), {skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true});
    assert.ok(crossPsd.children.find(l => l.name === '枠をまたぐ演出').children.some(l => l.name === 'フキダシ 1'));

    // Restore white background at x=49 while keeping rim mask over-dilated to x=49:
    // balloonPixels trims non-ink background pixels back to x=50, so printed shape stays in panel 1.
    for (let y = 10; y < 50; y++) page.set([255, 255, 255, 255], (y * width + 49) * 4);
    writePng(join(dir, 'page.png'), width, height, page);
    runWrite(dir);
    assert.deepEqual(JSON.parse(readFileSync(join(dir, 'owners.json'), 'utf8')), [1]);
    const trimmedXml = new DOMParser().parseFromString(readFileSync(join(dir, 'out.svg'), 'utf8'), 'image/svg+xml');
    assert.equal(trimmedXml.getElementById('balloon-1').parentNode.getAttribute('id'), 'panel-1');
    const trimmedPsd = readPsd(readFileSync(join(dir, 'out.psd')), {skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true});
    assert.ok(trimmedPsd.children.find(l => l.name === '01コマ目').children.some(l => l.name === 'フキダシ 1'));
  } finally {
    rmSync(dir, {recursive: true, force: true});
  }
});

test('glyphs touching any clipped page edge stay in printed text rather than balloon rim', () => {
  const fillRect = (data, W, x0, y0, x1, y1, color) => {
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) data.set(color, (y * W + x) * 4);
  };
  const drawClippedCase = edge => {
    const W = 600, H = 500;
    const data = rgbaPage(W, H, (buf, w) => {
      // Shaded panel background so balloon outline is clear
      fillRect(buf, w, 0, 0, W, H, [190, 190, 190, 255]);
      let bx0, by0, bx1, by1, glyphs;
      if (edge === 'right') {
        bx0 = W - 120; by0 = 120; bx1 = W; by1 = 340;
        // Hollow square glyph + bar glyph both touching x=W-1, plus interior glyph
        glyphs = [
          [W - 26, 160, W, 166], [W - 26, 160, W - 20, 194], [W - 26, 188, W, 194],
          [W - 14, 220, W, 228],
          [bx0 + 35, 170, bx0 + 55, 178], [bx0 + 42, 170, bx0 + 49, 210],
        ];
      } else if (edge === 'left') {
        bx0 = 0; by0 = 120; bx1 = 120; by1 = 340;
        glyphs = [
          [0, 160, 26, 166], [20, 160, 26, 194], [0, 188, 26, 194],
          [0, 220, 14, 228],
          [65, 170, 85, 178], [72, 170, 79, 210],
        ];
      } else if (edge === 'top') {
        bx0 = 180; by0 = 0; bx1 = 420; by1 = 120;
        glyphs = [
          [240, 0, 246, 26], [240, 20, 274, 26], [268, 0, 274, 26],
          [300, 0, 308, 14],
          [250, 58, 290, 65], [266, 58, 273, 86],
        ];
      } else {
        bx0 = 180; by0 = H - 120; bx1 = 420; by1 = H;
        glyphs = [
          [240, H - 26, 246, H], [240, H - 26, 274, H - 20], [268, H - 26, 274, H],
          [300, H - 14, 308, H],
          [250, H - 86, 290, H - 79], [266, H - 86, 273, H - 58],
        ];
      }
      // 4px black rim on non-clipped sides, white interior on clipped side
      fillRect(buf, w, Math.max(0, bx0 - (edge === 'left' ? 0 : 4)), Math.max(0, by0 - (edge === 'top' ? 0 : 4)),
        Math.min(W, bx1 + (edge === 'right' ? 0 : 4)), Math.min(H, by1 + (edge === 'bottom' ? 0 : 4)), [0, 0, 0, 255]);
      fillRect(buf, w, bx0, by0, bx1, by1, [255, 255, 255, 255]);
      for (const [gx0, gy0, gx1, gy1] of glyphs) fillRect(buf, w, gx0, gy0, gx1, gy1, [0, 0, 0, 255]);
    });
    return {W, H, data};
  };

  for (const edge of ['right', 'left', 'top', 'bottom']) {
    const {W, H, data} = drawClippedCase(edge);
    const found = findBalloons(data, W, H);
    assert.equal(found.length, 1, `expected 1 balloon on ${edge} edge`);
    const m = bubbleMasks(found[0], data, W, H);
    const sample = (px, py) => {
      const i = (py - m.y) * m.w + (px - m.x);
      return {body: m.body[i], rim: m.rim[i], text: m.text[i]};
    };
    if (edge === 'right') {
      // Stroke right on x=W-1 must be text & body, NOT rim; enclosed white pocket inside hollow glyph must be body & NOT text/rim.
      assert.deepEqual(sample(W - 1, 163), {body: 1, rim: 0, text: 1});
      assert.deepEqual(sample(W - 1, 176), {body: 1, rim: 0, text: 0});
      assert.deepEqual(sample(W - 1, 224), {body: 1, rim: 0, text: 1});
      // Actual top rim above balloon must remain rim, NOT body/text.
      assert.deepEqual(sample(W - 1, 118), {body: 0, rim: 1, text: 0});
    } else if (edge === 'left') {
      assert.deepEqual(sample(0, 163), {body: 1, rim: 0, text: 1});
      assert.deepEqual(sample(0, 176), {body: 1, rim: 0, text: 0});
      assert.deepEqual(sample(0, 224), {body: 1, rim: 0, text: 1});
      assert.deepEqual(sample(0, 118), {body: 0, rim: 1, text: 0});
    } else if (edge === 'top') {
      assert.deepEqual(sample(243, 0), {body: 1, rim: 0, text: 1});
      assert.deepEqual(sample(256, 0), {body: 1, rim: 0, text: 0});
      assert.deepEqual(sample(304, 0), {body: 1, rim: 0, text: 1});
      assert.deepEqual(sample(178, 0), {body: 0, rim: 1, text: 0});
    } else {
      assert.deepEqual(sample(243, H - 1), {body: 1, rim: 0, text: 1});
      assert.deepEqual(sample(256, H - 1), {body: 1, rim: 0, text: 0});
      assert.deepEqual(sample(304, H - 1), {body: 1, rim: 0, text: 1});
      assert.deepEqual(sample(178, H - 1), {body: 0, rim: 1, text: 0});
    }
    const bg = rgbaPage(W, H, (buf, w) => fillRect(buf, w, 0, 0, W, H, [190, 190, 190, 255]));
    const shapeSvg = balloonShape(m, data, bg, W);
    const glyphsSvg = printedPaths(m.text, m, data, W);
    assert.ok(shapeSvg.includes('fill="white"'));
    assert.ok(glyphsSvg.length > 0);
  }

  // Non-ink gray bay on a clipped edge must NOT be swallowed into balloon interior.
  const W = 500, H = 400;
  const grayBay = rgbaPage(W, H, (buf, w) => {
    fillRect(buf, w, 0, 0, W, H, [180, 180, 180, 255]);
    fillRect(buf, w, W - 124, 100, W, 284, [0, 0, 0, 255]);
    fillRect(buf, w, W - 120, 104, W, 280, [255, 255, 255, 255]);
    // Pure mid-gray bay entering from right edge (no dark ink)
    fillRect(buf, w, W - 30, 170, W, 210, [185, 185, 185, 255]);
    // Regular text elsewhere in the balloon
    fillRect(buf, w, W - 95, 130, W - 75, 136, [0, 0, 0, 255]);
    fillRect(buf, w, W - 88, 130, W - 82, 160, [0, 0, 0, 255]);
    fillRect(buf, w, W - 95, 210, W - 75, 216, [0, 0, 0, 255]);
    fillRect(buf, w, W - 88, 210, W - 82, 240, [0, 0, 0, 255]);
  });
  const grayFound = detectAtSize(grayBay, W, H);
  assert.equal(grayFound.length, 1);
  const gm = bubbleMasks(grayFound[0], grayBay, W, H);
  const gi = (190 - gm.y) * gm.w + (W - 10 - gm.x);
  assert.equal(gm.body[gi], 0, 'mid-gray external bay must stay outside body');
  assert.equal(gm.text[gi], 0, 'mid-gray external bay must not become text');
});
