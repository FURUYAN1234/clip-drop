import {panelOrder} from './layer-layout.mjs';
// STEP4 desktop adapter. Only generated PNGs and internal filenames enter this worker.
import {readFileSync as read,writeFileSync as write} from 'node:fs';
import {decode, encode} from 'fast-png';
import {components,detectAtSize,findBalloons,bubbleMasks,printedPaths,balloonPixels,balloonShape} from './manga-regions.mjs';
import {buildClipPayload,buildMangaPsd} from './manga-psd.js';
import {parseLayout,panelMap,balloonOwners,splitArtwork,materialLayers,materialMarkup,imageMarkup,folderName} from './layer-layout.mjs';
import {initWasm,Resvg} from '@resvg/resvg-wasm';
import {initializeCanvas} from 'ag-psd';
initializeCanvas(()=>{throw Error('canvas')},(width,height)=>({width,height,data:new Uint8ClampedArray(width*height*4)}));
const {width:W,height:H,data:src,channels}=decode(read('page.png'));
if(channels!==4 || W*H>40000000) throw Error('invalid page');
if (process.argv[2]==='scan') {
const regions=findBalloons(src,W,H);
// Independent luminance passes recover aged paper and gaps between a rim and its foreground.
const overlap=(a,b)=>Math.max(0,Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x))*
  Math.max(0,Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y))/Math.min(a.w*a.h,b.w*b.h);
const passes=[208,176,'sealed'];
for(const cutoff of passes){
  const frame=src.slice();
  const sealed=cutoff==='sealed'?decode(read('sealed.png')).data:null;
  for(let i=0;i<frame.length;i+=4){
    const lum=sealed?sealed[i/4]:.299*src[i]+.587*src[i+1]+.114*src[i+2];
    frame[i]=frame[i+1]=frame[i+2]=lum>=(sealed?128:cutoff)?255:0;
  }
  for(const b of detectAtSize(sealed?src:frame,W,H,frame)){
    if(regions.some(r=>overlap(r.rect,b.rect)>.45))continue;
    b.cutoff=sealed?205:cutoff;
    regions.push(b);
  }
}
// A narrow bridge between two white interiors should not merge their lettering.
// Erode only for seed selection, then assign the full original body by flood fill.
function separateLobes(b) {
  const {inside,rect:{x,y,w,h}}=b, n=inside.length;
  const rad=Math.max(2,Math.min(12,Math.round(Math.min(w,h)*.03)));
  let seed=inside.slice();
  for(let k=0;k<rad;k++){
    const next=new Uint8Array(n);
    for(let j=w;j<n-w;j++)if(j%w&&j%w<w-1&&seed[j])
      next[j]=seed[j-1]&seed[j+1]&seed[j-w]&seed[j+w];
    seed=next;
  }
  const parts=[];
  components(seed,w,h,false,(_,indices)=>{
    if(indices.length>n*.09)parts.push(indices.slice());
  });
  if(parts.length!==2)return [b];
  const group=new Uint8Array(n), q=new Int32Array(n);
  let end=0;
  parts.forEach((part,id)=>{for(const i of part){group[i]=id+1;q[end++]=i;}});
  for(let p=0;p<end;p++){
    const i=q[p];
    for(const j of [i-w,i+w,i-1,i+1]){
      if(!inside[j]||group[j]||Math.abs(i%w-j%w)>1)continue;
      group[j]=group[i];q[end++]=j;
    }
  }
  const out=[];
  for(const k of [1,2]){
    let l=w,r=0,t=h,d=0,marks=0;
    for(let i=0;i<n;i++)if(group[i]===k){
      const u=i%w,v=Math.floor(i/w);
      l=Math.min(l,u);r=Math.max(r,u);t=Math.min(t,v);d=Math.max(d,v);
      if(src[((y+v)*W+x+u)*4]<146)marks++;
    }
    if(marks<Math.max(16,n*.005))return [b];
    const rect={x:x+l,y:y+t,w:r-l+1,h:d-t+1}, body=new Uint8Array(rect.w*rect.h);
    for(let v=t;v<=d;v++)for(let u=l;u<=r;u++)if(group[v*w+u]===k)body[(v-t)*rect.w+u-l]=1;
    out.push({...b,rect,inside:body});
  }
  return out;
}
regions.splice(0,regions.length,...regions.flatMap(separateLobes));

if(regions.length>128)throw Error('too many regions');
const masks=regions.map(b=>{
  const m=bubbleMasks(b,src,W,H);
  if(b.cutoff)for(let j=0;j<m.text.length;j++){
    const p=4*((m.y+Math.floor(j/m.w))*W+m.x+j%m.w);
    if(.299*src[p]+.587*src[p+1]+.114*src[p+2]>=b.cutoff)m.text[j]=0;
  }
  return m;
});
  // Each candidate owns its own coverage. Overlaps cannot erase another rim.
  const entries=masks.map(({x,y,w,h,covered,text},i)=>{
    const tile=new Uint8Array(covered.length);
    let l=w,r=0,t=h,b=0;
    for(let j=0;j<covered.length;j++){
      const u=j%w,v=Math.floor(j/w);
      tile[j]=masks[i].body[j]?2:covered[j];
      if(text[j]){l=Math.min(l,u);r=Math.max(r,u);t=Math.min(t,v);b=Math.max(b,v);}
    }
    write('region-'+(i+1)+'.png',encode({width:w,height:h,channels:1,depth:8,data:tile}));
    write('rim-'+(i+1)+'.png',encode({width:w,height:h,channels:1,depth:8,data:masks[i].rim}));
    write('text-'+(i+1)+'.png',encode({width:w,height:h,channels:1,depth:8,data:text}));
    const {rimTone,hasRim}=masks[i];
    return {x,y,w,h,rimTone,hasRim,id:i+1,box:[l,t,r-l+1,b-t+1],vertical:regions[i].vertical.length<=regions[i].horizontal.length};
  });
  write('regions.json',JSON.stringify(entries));
  process.exit(0);
}
function render(svg){
  const tree=new Resvg(svg,{font:{loadSystemFonts:false}});
  let pixels;
  try{
    pixels=tree.render();
    const data=new Uint8ClampedArray(pixels.pixels);
    for(let i=0;i<data.length;i+=4){
      const alpha=data[i+3];
      if(alpha&&alpha<255)for(let c=0;c<3;c++)data[i+c]=Math.round(data[i+c]*255/alpha);
    }
    return {width:pixels.width,height:pixels.height,data};
  } finally{pixels?.free();tree.free();}
}
const esc=value=>value.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const layer=(id,label,body,visible=true)=>'<g id="'+id+'" inkscape:groupmode="layer" inkscape:label="'+label+'"'+(visible?'':' style="display:none"')+'>'+body+'</g>';
const plan=JSON.parse(read('plan.json','utf8'));
const {entries,formats,dpi}=plan;
const back=read('base.png'), base=decode(back), pixels=base.data;
if (base.width!==W||base.height!==H||base.channels!==4||!Number.isInteger(dpi)||dpi<1||dpi>1200) throw Error('invalid base');
const layout=parseLayout(plan,W,H);
const masks=entries.map(item=>{
  // Use exactly the accepted masks, including manual edits. Never re-detect on write.
  const {id: key,x: left,y: top,w: width,h: height,rimTone,hasRim}=item;
  if(!Number.isSafeInteger(key)||key<1)throw Error('invalid region');
  const plane=prefix=>{
    const tile=decode(read(prefix+'-'+key+'.png'));
    if(tile.width!==width||tile.height!==height||tile.channels!==1)throw Error('mask size');
    return tile.data;
  };
  const a=plane('region');
  return {x:left,y:top,w:width,h:height,rimTone,hasRim,
    text:plane('text'),body:a.map(v=>Number(v===2)),rim:plane('rim'),covered:a.map(v=>Number(v>0))};
});
const shapes=masks.map(m=>balloonPixels(m,src,pixels,W));
const printedMasks=masks.map((m,i)=>{
  const {outer}=shapes[i];
  const printed=outer.slice();
  for(let j=0;j<printed.length;j++)if(m.text[j])printed[j]=1;
  return {...m,printed};
});
const owners=layout.layout==='panels'?balloonOwners(layout.panels,printedMasks):[];
if(formats.includes('clip') && layout.layout==='panels')write('owners.json',JSON.stringify(owners));
const bubbles=masks.map((m,i)=>{
  const entry=entries[i],id='balloon-'+(i+1);
  const shape=layer(id+'-body','形としっぽ',balloonShape(m,src,pixels,W,shapes[i]));
  const glyphs=printedPaths(m.text,m,src,W);
  const [x,y,w,h]=entry.box, v=entry.vertical, lines=entry.text.split('\n');
  const size=Math.max(1,Math.floor(Math.min((v?w:h)/lines.length/1.15,(v?h:w)/Math.max(...lines.map(s=>s.length)))));
  const spans=lines.map((s,k)=>'<tspan x="'+(v?x+w-size*(.5+1.15*k):x)+'" y="'+(v?y:y+size*(1+1.15*k))+'">'+esc(s)+'</tspan>').join('');
  const live='<text font-family="Yu Mincho" font-size="'+size+'" writing-mode="'+(v?'tb':'lr')+'">'+spans+'</text>';
  const lettering=layer(id+'-glyphs','印刷字形',glyphs)+layer(id+'-text','編集用テキスト',live,false);
  return layer(id,'フキダシ '+(i+1),'<g transform="translate('+m.x+' '+m.y+')">'+shape+layer(id+'-lettering','台詞',lettering)+'</g>');
});
const rasterHref='data:image/png;base64,'+(formats.includes('svg')||layout.layout!=='flat'?back.toString('base64'):'');
const raster=layer('art-raster','絵（原寸）','<image width="'+W+'" height="'+H+'" xlink:href="'+rasterHref+'"/>',layout.layout==='flat');
const vector=layer('art-vector','絵（ベクター）',layer('art-colors','輪郭・黒ベタ',read('outline.xml','utf8'))+layer('art-ink','ペン線',read('ink.xml','utf8'),false),false);
const header='<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'"><defs/>';
const classic=header+layer('art-raster','絵（原寸）','<image width="'+W+'" height="'+H+'" xlink:href="data:image/png;base64,'+(formats.includes('svg')?back.toString('base64'):'')+'"/>')+vector+layer('balloons','フキダシ',bubbles.join(''))+'</svg>';
let svg=classic, materials;
if(layout.layout!=='flat'){
  materials=materialLayers(pixels,W,H);
  const materialGroup=visible=>layer('art-materials','絵の分解（原寸）',materials.map(part=>materialMarkup(part,imageMarkup(part))).join(''),visible);
  if(layout.layout==='materials' && (formats.includes('svg') || formats.includes('psd'))){
    svg=header+raster+vector+materialGroup(true)+layer('balloons','フキダシ',bubbles.join(''))+'</svg>';
  }else if(formats.includes('svg') || formats.includes('psd')){
    const split=panelMap(layout.panels,W,H);
    const folders=new Map(split.ids.map(id=>[id,[]]));
    for(const part of materials){
      for(const [id,piece] of splitArtwork(split,part)){
        folders.get(id).push(layer('panel-'+id+'-material-'+part.id,piece.name,imageMarkup(piece),!piece.hidden));
      }
    }
    masks.forEach((m,i)=>{
      const owner=owners[i];
      folders.get(owner).push(bubbles[i].replace('<g id="balloon-'+(i+1)+'"','<g id="balloon-'+(i+1)+'" data-panel="'+owner+'"'));
    });
    const grouped=[...folders].filter(([,children])=>children.length).sort(([a],[b])=>panelOrder(a)-panelOrder(b))
      .map(([id,children])=>layer('panel-'+id,folderName(id),children.join(''))).join('');
    svg=header+raster+vector+materialGroup(false)+layer('balloons','フキダシ','',false)+grouped+'</svg>';
  }
}
if(formats.includes('svg'))write('out.svg',svg.replace('width="'+W+'" height="'+H+'" viewBox=',
  'width="'+W/dpi+'in" height="'+H/dpi+'in" data-dpi="'+dpi+'" viewBox='));
if(formats.includes('psd')||formats.includes('clip')){
  await initWasm(read(new URL('../node_modules/@resvg/resvg-wasm/index_bg.wasm',import.meta.url)));
  if(formats.includes('psd')){
    const psd=buildMangaPsd(svg,render,undefined,dpi,base,layout);
    if(psd.editableTextCount!==entries.length)throw Error('missing PSD type');
    write('out.psd',new Uint8Array(await psd.file.arrayBuffer()));
  }
  if(formats.includes('clip'))write('out.bin',new Uint8Array(await buildClipPayload(classic,render,base,materials).arrayBuffer()));
}