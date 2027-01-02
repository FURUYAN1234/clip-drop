// Layer grouping for STEP4 SVG/PSD. Unspecified layout keeps the previous flat export.
import {encode as encodePng} from 'fast-png';
import {classifyArtwork, checkAssembly} from './artwork-separation.mjs';

export const panelOrder = id => id === 0 ? -10 : id === 9 ? 1 : -id;
export const commonName = 'ページ共通';
export const crossingName = '枠をまたぐ演出';
export const folderName = id => id === 9 ? crossingName : id === 0 ? commonName : String(id).padStart(2, '0') + 'コマ目';

const LAYOUTS = new Set(['flat', 'materials', 'panels']);

export function parseLayout(plan, width, height) {
  const layout = plan?.layout;
  if (layout == null || layout === 'flat') return {layout: 'flat'};
  if (!LAYOUTS.has(layout)) throw Error('レイヤーの整理方法を確認してください。');
  if (layout === 'materials') return {layout};
  return {layout, panels: readPanels(plan.panels, width, height)};
}

function readPanels(panels, width, height) {
  if (!Array.isArray(panels) || panels.length < 1 || panels.length > 8)
    throw Error('コマの範囲は1個以上8個以下で指定してください。');
  const boxes = panels.map((box, index) => {
    if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isSafeInteger))
      throw Error('コマの範囲は原寸の整数で指定してください。');
    const [left, top, right, bottom] = box;
    if (left < 0 || top < 0 || right > width || bottom > height || right <= left || bottom <= top)
      throw Error('コマの範囲が原稿の外か、右下排他の矩形になっていません。');
    return {id: index + 1, left, top, right, bottom};
  });
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i], b = boxes[j];
    if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom)
      throw Error('コマの範囲が重なっています。');
  }
  return boxes;
}

export function panelMap(panels, width, height) {
  const boxes = panels[0]?.left != null ? panels : readPanels(panels, width, height);
  const map = new Uint8Array(width * height);
  for (const {id, left, top, right, bottom} of boxes) {
    for (let y = top; y < bottom; y++) map.fill(id, y * width + left, y * width + right);
  }
  return {map, width, height, panels: boxes, ids: [0, ...boxes.map(panel => panel.id), 9]};
}

// Same half-open rectangle rule as the desktop panel picker: fully inside one
// panel stays there, any overlap with a panel edge is crossing, otherwise common.
export function rectOwner(panels, box) {
  const left = box.left ?? box.x, top = box.top ?? box.y;
  const right = box.right ?? left + box.w, bottom = box.bottom ?? top + box.h;
  for (const {id, left: l, top: t, right: r, bottom: b} of panels) {
    if (l <= left && t <= top && right <= r && bottom <= b) return id;
    if (left < r && top < b && right > l && bottom > t) return 9;
  }
  return 0;
}

// Return the actually printed balloon pixels, excluding repaint-only halo padding in covered.
function printedPlane(mask) {
  if (mask.printed) return mask.printed;
  if (!mask.body) return mask.covered;
  const {body, rim, text, hasRim} = mask;
  const useRim = hasRim !== false && rim;
  const plane = new Uint8Array(body.length);
  for (let i = 0; i < plane.length; i++) {
    if (body[i] || (useRim && rim[i]) || text?.[i]) plane[i] = 1;
  }
  return plane;
}

// Determine ownership from the printed balloon pixels, excluding detection and repaint padding.
// Overlapping balloons must move together or regrouping changes the paint order.
export function balloonOwners(panels, masks) {
  const parent = masks.map((_, i) => i);
  const root = i => parent[i] === i ? i : (parent[i] = root(parent[i]));
  const planes = masks.map(printedPlane);
  const bounds = masks.map(({x,y,w,h}, idx) => {
    const plane = planes[idx];
    let left=w, top=h, right=0, bottom=0;
    for (let i=0;i<plane.length;i++) {
      if (!plane[i]) continue;
      const u=i%w, v=Math.floor(i/w);
      left=Math.min(left,u); right=Math.max(right,u+1);
      top=Math.min(top,v); bottom=Math.max(bottom,v+1);
    }
    if (!right) throw Error('空の吹き出しは保存できません。');
    return {left:left+x,top:top+y,right:right+x,bottom:bottom+y};
  });
  for (const [i,a] of bounds.entries()) {
    for (let j=0;j<i;j++) {
      if (root(i)===root(j)) continue;
      const b=bounds[j], s=masks[i], t=masks[j], sp=planes[i], tp=planes[j];
      const l=Math.max(a.left,b.left),r=Math.min(a.right,b.right);
      if (l>=r) continue;
      outer: for(let y=Math.max(a.top,b.top);y<Math.min(a.bottom,b.bottom);y++) {
        for(let x=l;x<r;x++) {
          if(sp[(y-s.y)*s.w+x-s.x] && tp[(y-t.y)*t.w+x-t.x]){
            parent[root(i)]=root(j);
            break outer;
          }
        }
      }
    }
  }
  const groups=new Map();
  bounds.forEach((box,i)=>{
    const key=root(i), id=rectOwner(panels,box);
    groups.set(key,groups.has(key) && groups.get(key)!==id ? 9 : id);
  });
  return bounds.map((_,i)=>groups.get(root(i)));
}

export function objectOwner(split, box) {
  if (split.panels) return rectOwner(split.panels, box);
  const {map, width, height} = split;
  const left = Math.max(0, box.left), top = Math.max(0, box.top);
  const right = Math.min(width, box.right), bottom = Math.min(height, box.bottom);
  let id = 0, outside = false, seen = false;
  for (let y = top; y < bottom; y++) for (let x = left; x < right; x++) {
    seen = true;
    const value = map[y * width + x];
    if (!value) outside = true;
    else if (id && value !== id) return 9;
    else id = value;
  }
  if (!seen || !id) return 0;
  return outside ? 9 : id;
}

export function splitArtwork(split, layer) {
  const {map, width} = split;
  const {left = 0, top = 0, imageData: {width: w, height: h, data}} = layer;
  const bounds = new Map();
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (!data[(y * w + x) * 4 + 3]) continue;
    const id = map[(y + top) * width + x + left];
    let box = bounds.get(id);
    if (!box) { box = {x, y, r: x, b: y}; bounds.set(id, box); }
    box.x = Math.min(box.x, x); box.r = Math.max(box.r, x); box.b = y;
  }
  const pieces = new Map();
  for (const [id, box] of bounds) {
    const cw = box.r - box.x + 1, ch = box.b - box.y + 1;
    const pixels = new Uint8ClampedArray(cw * ch * 4);
    for (let y = box.y; y <= box.b; y++) for (let x = box.x; x <= box.r; x++) {
      if (map[(y + top) * width + x + left] !== id) continue;
      const i = (y * w + x) * 4;
      const j = ((y - box.y) * cw + x - box.x) * 4;
      for (let k = 0; k < 4; k++) pixels[j + k] = data[i + k];
    }
    pieces.set(id, {name: layer.name, hidden: layer.hidden, left: left + box.x, top: top + box.y,
      imageData: {width: cw, height: ch, data: pixels}});
  }
  return pieces;
}

export function materialLayers(rgba, width, height) {
  const parts = classifyArtwork(rgba, width, height);
  const layers = parts.layers.map(part => ({
    id: part.id, name: part.name, left: part.left, top: part.top, hidden: part.hidden,
    imageData: {width: part.width, height: part.height, data: parts.pixels(part)},
  }));
  const assembled = new Uint8ClampedArray(rgba.length);
  for (const layer of layers) {
    if (layer.hidden) continue;
    const {left, top, imageData: {width: w, height: h, data}} = layer;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      if (!data[i + 3]) continue;
      assembled.set(data.subarray(i, i + 4), ((y + top) * width + x + left) * 4);
    }
  }
  const score = checkAssembly(rgba, assembled);
  if (score.alphaMismatch || score.changed) throw Error('分解画像の再合成で透明度または色の差が大きい画素があります。');
  return layers;
}

export function pngHref(imageData) {
  const bytes = encodePng({
    width: imageData.width, height: imageData.height, channels: 4, depth: 8,
    data: new Uint8Array(imageData.data.buffer, imageData.data.byteOffset, imageData.data.byteLength),
  });
  return 'data:image/png;base64,' + Buffer.from(bytes).toString('base64');
}

export function materialMarkup(layer, image) {
  return '<g id="material-' + layer.id + '" inkscape:groupmode="layer" inkscape:label="' + layer.name + '"' +
    (layer.hidden ? ' style="display:none"' : '') + '>' + image + '</g>';
}

export function imageMarkup(piece) {
  const {left, top, imageData} = piece;
  return '<image x="' + left + '" y="' + top + '" width="' + imageData.width + '" height="' + imageData.height +
    '" xlink:href="' + pngHref(imageData) + '"/>';
}
