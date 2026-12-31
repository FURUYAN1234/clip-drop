"""Convert a flattened page, keeping the original file untouched."""
from dataclasses import dataclass
from pathlib import Path
import json
import os
import io
import vtracer
import shutil
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage as ndi
from pi_heif import register_heif_opener
from cloud import verify_key, analyze, restore

ROOT = Path(__file__).resolve().parent
STEP = ROOT / "step4"
sys.path[:0] = [str(STEP), str(STEP / "clipvec")]
from export_page import editable_ink, export_page
from print_ink import _path

register_heif_opener()
FORMATS = {"tiff", "svg", "psd", "clip"}


@dataclass
class PageResult:
    directory: Path
    summary: str


def worker(tmp, mode):
    if mode=="scan":
        with Image.open(tmp/"page.png") as image:
            radius=min(12,max(2,round(min(image.size)*.0036)))
            edge=2*radius+1
            paper=np.asarray(image.convert("L"))>=205
            components,_=ndi.label(~paper,np.ones((3,3)))
            counts=np.bincount(components.ravel())
            blank=paper | (counts[components]<max(30,int(.0006*paper.size)))
            sealed=ndi.maximum_filter(ndi.minimum_filter(blank,edge),edge)
            Image.fromarray(sealed.astype(np.uint8)*255).save(tmp/"sealed.png")
    node = ROOT / "node.exe" if getattr(sys, "frozen", False) else shutil.which("node")
    if not node or not Path(node).is_file():
        raise ValueError("Node.js がありません。配布ZIPをすべて展開してください。")
    env = {k:v for k,v in os.environ.items() if k.upper() not in {"NODE_OPTIONS","NODE_PATH","NODE_EXTRA_CA_CERTS"}}
    proc = subprocess.run([str(node), str(STEP / "convert.mjs"), mode], cwd=tmp, env=env,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600)
    if proc.returncode:
        if not getattr(sys,"frozen",False):
            print(proc.stderr.decode("utf8","replace")[-800:], file=sys.stderr)
        raise ValueError("吹き出しの解析または保存後のレイヤー検査に失敗しました。")


def region_tile(tmp, region):
    with Image.open(tmp/f"region-{region['id']}.png") as image:
        return np.asarray(image)


def selected_mask(tmp, size, entries):
    mask=np.zeros((size[1],size[0]),dtype=bool)
    for region in entries:
        x,y,w,h=(region[k] for k in ("x","y","w","h"))
        mask[y:y+h,x:x+w] |= region_tile(tmp,region)>0
    return mask


def likely_type(img, region, tmp, strict=True):
    # Count repeated character-sized marks and reject large, connected illustrations.
    x,y,w,h = (region[k] for k in ("x","y","w","h"))
    l,t,bw,bh = region["box"]
    if min(bw,bh) <= 0:
        return False
    body=region_tile(tmp,region)==2
    ink=body & (np.asarray(img.crop((x,y,x+w,y+h)).convert("L")) < 146)
    labels,n=ndi.label(ink,np.ones((3,3)))
    dims=[max(a.stop-a.start,b.stop-b.start) for a,b in ndi.find_objects(labels)
          if min(a.stop-a.start,b.stop-b.start)>=3]
    yy,xx=np.where(body)
    if not len(xx):
        return False
    # Compute occupancy within the actual interior, independent of the rim padding.
    raw_w,raw_h=int(np.ptp(xx))+1,int(np.ptp(yy))+1
    ellipse=body.sum()/(raw_w*raw_h)
    centered=abs(l+bw/2-(xx.max()+xx.min())/2)<.24*raw_w and abs(t+bh/2-(yy.max()+yy.min())/2)<.24*raw_h
    sparse=(centered and .57<ellipse<.92 and bw/raw_w<.87 and bh/raw_h<.87
            and max(bw/raw_w,bh/raw_h)>.12 and len(dims)>0 and max(dims)<.48*min(raw_w,raw_h))
    if not strict:
        # Sparse, short dialogue can contain only one or two small characters.
        return bool(dims) and (sparse or (body.mean()>.35 and bw/w<.94 and bh/h<.94 and len(dims)>=2 and max(dims)<.88*max(bw,bh)))
    # Compact marks on tilted rectangular placards often fill both axes equally.
    if (len(dims)<20 and raw_w>=raw_h and .36<bw/w<.58 and .36<bh/h<.58
            and np.median(dims or [0])>.16*min(w,h)):
        return False
    if len(dims)<20 and max(bw/w,bh/h)<.56 and np.median(dims or [0])>.18*min(w,h):
        return False
    if (sparse and (body.mean()>.43 or raw_w/raw_h<.8) and ink.sum()/max(1,body.sum())>.002 and .1<bw/w<.71 and .08<bh/h<.71
            and 2<=len(dims)<=18 and max(dims)<.27*min(w,h)
            and abs((l+bw/2)/w-.5)<.15 and abs((t+bh/2)/h-.5)<.15
            and max(dims)<2.3*np.median(dims) and min(w,h)>.065*min(img.size)
            and max(bw/w,bh/h)>.22):
        return True
    if not dims or max(dims)>max(bw,bh)*.88 or max(dims)>np.percentile(dims,85)*2.5:
        return False
    density=ink.sum()/max(1,body.sum())
    if strict and (max(dims)>2.3*np.median(dims) or ink.sum()/max(1,bw*bh)<.07):
        return False
    # Sparse single-line Latin captions have low density across a generous white balloon.
    baseline = (max(bw,bh)>3*min(bw,bh) and len(dims)>=4
                and np.median(dims)>=.50*min(bw,bh) and .32<body.mean()<.85
                and bw/w<.9 and bh/h<.9 and .3<w/h<3.3)
    if baseline:
        return True
    return (len(dims)>=4 and (body.mean()>.52 or (body.mean()>.43 and centered and raw_w/raw_h<.85)) and np.median(dims)<.18*min(w,h) and .04<density<.41 and bw/w<.87 and bh/h<.87 and (w*h<img.width*img.height*.055 or density>=.08)
            and .27<w/h<3.8 and max(dims)<max(bw,bh)*.74)


def local_fill(page, mask, entries):
    # Estimate from neighbours only inside the detected masks.
    result = page.copy()
    for row in entries:
        x,y,w,h = (row[k] for k in ("x","y","w","h"))
        rect=(max(0,x-8),max(0,y-8),min(page.width,x+w+8),min(page.height,y+h+8))
        tile=np.asarray(page.crop(rect))
        area=mask[rect[1]:rect[3],rect[0]:rect[2]]
        if area.all():
            continue
        yi,xi=ndi.distance_transform_edt(area,return_distances=False,return_indices=True)
        result.paste(Image.fromarray(tile[yi,xi]),rect[:2],Image.fromarray(area))
    return result


def trace_contours(image):
    # The original is always kept. Store the monochrome perimeter separately from pen trajectories.
    paper=Image.new("RGB",image.size,"white")
    paper.paste(image,mask=image.getchannel("A"))
    data=io.BytesIO()
    paper.convert("L").point(lambda x:0 if x<128 else 255).save(data,"PNG")
    raw=vtracer.convert_raw_image_to_svg(data.getvalue(),"png",colormode="binary",mode="none",
        filter_speckle=0,length_threshold=3.5,corner_threshold=60,path_precision=3)
    result=[]
    for item in ET.fromstring(raw):
        if item.get("d"):
            result.append('<path fill="#000000" d="'+item.get("d")+'" transform="'+item.get("transform","")+'"/>')
    return "".join(result)


def write_paths(tmp, lines):
    with (tmp/"ink.xml").open("w",encoding="utf8") as stream:
        for line in lines:
            path=_path(line)
            widths=",".join(map(str,path["widths"]))
            stream.write(f'<path d="{path["d"]}" fill="#000000" opacity="{path["opacity"]}" '
                         f'data-center="{path["center"]}" data-widths="{widths}"/>\n')
            if stream.tell()>96*1024**2:
                raise ValueError("線が複雑すぎます。原稿をページごとに分割してください。")


def page_files(img, formats, api, progress, tmp, dest, name, dpi):
    scan=Image.new("RGBA",img.size,"white")
    scan.alpha_composite(img)
    scan.save(tmp/"page.png")
    progress("コマ内の吹き出しと文字を解析中…")
    worker(tmp,"scan")
    candidates=json.loads((tmp/"regions.json").read_bytes())
    if len(candidates)>128:
        raise ValueError("候補が多すぎます。ページを分割してください。")
    if api and candidates:
        progress("AIで吹き出しと台詞を確認中…")
        eligible=[r for r in candidates if likely_type(scan,r,tmp,False)]
        try:
            entries=[]
            for start in range(0,len(eligible),12):
                entries.extend(analyze(api,scan,eligible[start:start+12]))
                if entries:
                    stage=dest/"dialogue.tmp"
                    stage.write_text(json.dumps(entries,ensure_ascii=False,indent=2),encoding="utf8")
                    stage.replace(dest/"dialogue-recovery.json")
        except (KeyError,TypeError,IndexError):
            raise ValueError("台詞の応答形式を読み取れませんでした。") from None
    else:
        entries=[r for r in candidates if likely_type(scan,r,tmp)]
    for row in entries:
        if not row.get("text"):
            row["text"]="要確認"
    if "clip" in formats and len(entries)>32:
        raise ValueError("CLIPの上限は1ページ32個です。ページを分割してください。")
    mask=selected_mask(tmp,img.size,entries)
    if "clip" in formats and img.width*img.height+2*sum(r["w"]*r["h"] for r in entries)>48_000_000:
        raise ValueError("吹き出しの画素数が上限を超えます。CLIPを外すかページを分割してください。")
    if entries and api:
        progress("吹き出しに隠れた背景をAIで補完中…")
        try:
            back=restore(api,scan,mask)
        except (KeyError,IndexError,TypeError):
            raise ValueError("背景補完の応答形式を読み取れませんでした。") from None
        back=Image.composite(back,img,Image.fromarray(mask))
    else:
        back=local_fill(img,mask,entries)
    if not np.array_equal(np.asarray(back)[~mask],np.asarray(img)[~mask]):
        raise ValueError("マスク外の画素が変化しました。")
    back.save(tmp/"base.png")
    progress("線の中心・太さ・濃さを抽出中…")
    prepared=editable_ink(np.asarray(back),None)
    lines=prepared[0]
    write_paths(tmp, lines if set(formats)&{"svg","psd"} else [])
    (tmp/"outline.xml").write_text(trace_contours(back) if set(formats)&{"svg","psd"} else "",encoding="utf8")
    (tmp/"plan.json").write_text(json.dumps(dict(entries=entries,formats=formats)),encoding="utf8")
    progress("選択した形式を書き出し、レイヤーを再検査中…")
    worker(tmp,"write")
    substitutions=[]
    if "clip" in formats:
        _,count=export_page(tmp/"out.bin",tmp/"out.clip",prepared=prepared,dpi=dpi,substitutions=substitutions)
        if count!=len(entries):
            raise ValueError(f"CLIPの編集用文字は{count}/{len(entries)}件です。日本語フォントと字形を確認してください。")
    if "svg" in formats:
        tree=ET.parse(tmp/"out.svg")
        if len(tree.findall(".//{http://www.w3.org/2000/svg}text"))!=len(entries):
            raise ValueError("SVGの台詞数を確認できませんでした。")
    for ext in formats:
        if ext!="tiff":
            (tmp/("out."+ext)).replace(dest/(name+"."+ext))
    (dest/"dialogue-recovery.json").unlink(missing_ok=True)
    return dict(page=name,balloons=len(entries),pending=sum(r["text"]=="要確認" for r in entries)+len(substitutions),
                clip_substitutions=substitutions,layer_size=img.size,
                pen_strokes=len(lines),candidates=len(candidates),unchanged_outside_mask=True)


def convert_page(path, formats, use_ai=False, api_key="", progress=lambda _:None):
    path=Path(path).absolute()
    formats=tuple(dict.fromkeys(formats))
    if not formats or not set(formats)<=FORMATS:
        raise ValueError("保存形式を1つ以上選んでください。")
    if not path.is_file() or path.stat().st_size>512*1024**2:
        raise ValueError("512 MiB以下の画像を選んでください。")
    use_ai = use_ai and set(formats) != {'tiff'}
    if use_ai and not api_key:
        raise ValueError("API設定で接続してください。")
    stats=[]
    with tempfile.TemporaryDirectory(prefix=".clip-drop-",dir=path.parent) as folder:
        root=Path(folder)
        with Image.open(path,formats=("PNG","JPEG","GIF","BMP","WEBP","TIFF","AVIF","HEIF","PSD")) as source:
            count=source.n_frames if source.format=="TIFF" else 1
            if count>100:
                raise ValueError("TIFFは100ページ以内に分割してください。")
            for i in range(count):
                if source.format=="TIFF":
                    source.seek(i)
                if source.format=="TIFF" and any(n not in (1,2,4,8,16) for n in source.tag_v2.get(258,(1,))):
                    raise ValueError(f"{i+1}ページ目のTIFFのビット深度は未対応です。8bitに変換してください。")
                if source.mode in ("I","F") or (source.format=="TIFF" and source.mode.startswith("I;16") and source.tag_v2.get(262)==0):
                    raise ValueError(f"{i+1}ページ目は特殊な階調です。白黒の向きと濃度を確認し、8bitで保存してください。")
                if max(source.size)>16384 or source.width*source.height>105_000_000:
                    raise ValueError(f"{i+1}ページ目の寸法が大きすぎます。長辺16384px・1億500万画素以内に分割してください。")
            directory=None
            for i in range(count):
                if source.format=="TIFF":
                    source.seek(i)
                name=path.stem+(f"-{i+1:03d}" if count>1 else "")
                try:
                    img=ImageOps.exif_transpose(source)
                    if img.mode.startswith("I;16"):
                        img=Image.fromarray(np.rint(np.asarray(img,dtype=np.float32)/257).astype(np.uint8))
                    img=img.convert("RGBA")
                    dpi=round(float(source.info.get("dpi",(600,600))[0]))
                    dpi=dpi if 72<=dpi<=1200 else 600
                    img.info.clear()
                    original_size=img.size
                    with tempfile.TemporaryDirectory(dir=root) as tmp:
                        page=Path(tmp)/"output"
                        page.mkdir()
                        if "tiff" in formats:
                            target=page/(name+".tiff")
                            flat=img.convert("RGB") if img.getextrema()[3]==(255,255) else img
                            flat.save(target,format="TIFF",compression="tiff_adobe_deflate",dpi=(dpi,dpi))
                            with Image.open(target) as check:
                                if check.size!=img.size or check.convert("RGBA").tobytes()!=img.tobytes():
                                    raise ValueError("TIFF画素の照合に失敗しました。")
                        if set(formats)!={"tiff"}:
                            capacity=16_000_000 if "clip" in formats else 32_000_000
                            side=8192 if "clip" in formats else 16384
                            scale=min(1,side/max(img.size),(capacity/(img.width*img.height))**.5)
                            if scale<1:
                                size=tuple(max(1,int(n*scale)) for n in img.size)
                                progress(f"レイヤー出力を{size[0]}×{size[1]}pxに縮小。TIFFは原寸です。")
                                img=img.resize(size,Image.Resampling.LANCZOS)
                                dpi=max(1,round(dpi*scale))
                            try:
                                row=page_files(img,formats,api_key if use_ai else None,progress,Path(tmp),page,name,dpi)
                            except Exception as exc:
                                recovery=page/"dialogue-recovery.json"
                                if recovery.exists():
                                    rescued=Path(tempfile.mkdtemp(prefix=path.stem+" - CLIP Drop (救出) ",dir=path.parent))
                                    recovery.replace(rescued/recovery.name)
                                    for f in page.glob("*.tiff"):
                                        f.replace(rescued/f.name)
                                    raise ValueError(f"{exc}　取得済み台詞の保存先　{rescued.name}") from exc
                                raise
                            stats.append(dict(row,source_size=original_size))
                        if directory is None:
                            for serial in range(1,10001):
                                directory=path.with_name(path.stem+" - CLIP Drop"+(f" ({serial})" if serial>1 else ""))
                                try:
                                    directory.mkdir()
                                    break
                                except FileExistsError:
                                    continue
                            else:
                                directory=None
                                raise ValueError("出力フォルダー名が重複しました。")
                        for f in page.iterdir():
                            f.replace(directory/f.name)
                except Exception as exc:
                    if directory is not None:
                        (directory/"report.json").write_text(json.dumps(dict(version="1.0.0",completed=i,failed_page=i+1,pages=stats),ensure_ascii=False,indent=2),encoding="utf8")
                        raise ValueError(f"{i+1}ページ目で停止。完了した{i}ページは「{directory.name}」に保存。{exc}") from exc
                    raise
        balloons=sum(row["balloons"] for row in stats)
        pending=sum(row["pending"] for row in stats)
        summary=f"{count}ページ ／ "+ "・".join(f.upper() for f in formats)
        if stats:
            summary+=f" ／ 吹き出し {balloons}個（仮文字 {pending}個）" if balloons else " ／ 吹き出し未検出。原画を保持"
            if use_ai and balloons:
                summary+="・台詞は要校正"
            if any(row["source_size"]!=row["layer_size"] for row in stats):
                summary+="・レイヤー縮小あり"
        if stats:
            summary+=f" ／ 候補 {sum(r['candidates'] for r in stats)}件"
        (directory/"report.json").write_text(json.dumps(dict(version="1.0.0",summary=summary,
            mode="AI" if use_ai and stats else "local",pages=stats),ensure_ascii=False,indent=2),encoding="utf8")
        return PageResult(directory,summary)
