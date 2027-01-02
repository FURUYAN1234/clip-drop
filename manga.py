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
from diagnostics import (compare_images, output_size, validate_frame, MAX_RECORD_PIXELS,
                         IMAGE_READERS, MAX_IMAGE_BYTES)
from print_page import check_background, checked_review, extract_ink, prepare_region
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


def read_output(tmp, ext, size):
    if ext == "clip":
        import clipparse
        doc = clipparse.ClipFile()
        if not doc.load(str(tmp/"out.clip")) or (doc.width,doc.height) != size:
            raise ValueError("CLIPの原寸を再確認できませんでした。")
        return Image.frombytes("RGBA", size, doc.merged_image(), "raw", "BGRA")
    if ext == "psd":
        return Image.open(tmp/"out.psd")
    import resvg_py
    # Render the physical SVG on its original pixel grid, independent of display DPI.
    source = (tmp/"out.svg").read_text(encoding="utf8")
    header, boundary, rest = source.partition(">")
    if not boundary:
        raise ValueError("SVGの先頭を確認できませんでした。")
    head = ET.fromstring(header + "/>")
    if head.get("viewBox") != f"0 0 {size[0]} {size[1]}":
        raise ValueError("SVGの原寸を確認できませんでした。")
    source = header.replace('width="'+head.get("width")+'"',f'width="{size[0]}"')
    source = source.replace('height="'+head.get("height")+'"',f'height="{size[1]}"')
    return Image.open(io.BytesIO(resvg_py.svg_to_bytes(svg_string=source+boundary+rest)))


def save_recovery(dest, entries):
    recovery = dest / "dialogue-recovery.json"
    if not entries:
        recovery.unlink(missing_ok=True)
        return
    stage = dest / "dialogue.tmp"
    stage.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf8")
    stage.replace(recovery)


def page_files(img, formats, api, progress, tmp, dest, name, dpi, review=None, layout="flat", panels=()):
    scan=Image.new("RGBA",img.size,"white")
    scan.alpha_composite(img)
    analysis = scan
    scan_limit = 16_000_000 if "clip" in formats else 32_000_000
    if scan.width * scan.height > scan_limit:
        scale = (scan_limit / (scan.width*scan.height)) ** .5
        analysis = scan.resize(tuple(max(1,int(n*scale)) for n in scan.size), Image.Resampling.LANCZOS)
    analysis.save(tmp/"page.png")
    progress("コマ内の吹き出しと文字を解析中…")
    worker(tmp,"scan")
    candidates=json.loads((tmp/"regions.json").read_bytes())
    if len(candidates)>128:
        raise ValueError("候補が多すぎます。ページを分割してください。")
    if analysis is not scan:
        scan.save(tmp/"page.png")
    eligible = [r for r in candidates if likely_type(analysis,r,tmp,not api)]
    if analysis is not scan and not review:
        for r in eligible:
            prepare_region(tmp, scan, r, analysis.size)
        analysis = scan
    if review:
        # Manual review can reinstate a region rejected by the local text heuristic.
        selected = {r["id"] for r in eligible}
        for r in candidates:
            r["excluded"] = r["id"] not in selected
            prepare_region(tmp, scan, r, analysis.size)
        if analysis is not scan:
            analysis = scan
        eligible = checked_review(review, scan, candidates, "regions")
    if api and eligible:
        progress("AIで吹き出しと台詞を確認中…")
        try:
            entries=[]
            for start in range(0,len(eligible),12):
                entries.extend(analyze(api,analysis,eligible[start:start+12]))
                if entries:
                    save_recovery(dest, entries)
        except (KeyError,TypeError,IndexError):
            raise ValueError("台詞の応答形式を読み取れませんでした。") from None
    else:
        entries=eligible
    if review:
        by_id = {r["id"]:r for r in entries}
        entries = checked_review(review, scan, [
            by_id.get(r["id"],dict(r,text="要確認",excluded=not r.get("manual",False))) for r in eligible], "text")
    entries = [r for r in entries if not r.get("excluded")]
    if review:
        save_recovery(dest, entries)
    for row in entries:
        prepare_region(tmp, scan, row, analysis.size)
        if row.get("manual"):
            with Image.open(tmp/f"text-{row['id']}.png") as glyphs:
                if not glyphs.getbbox():
                    raise ValueError("追加範囲に印刷字形がありません。文字を含めて囲んでください。")
    for row in entries:
        if not row.get("text"):
            row["text"]="要確認"
    if "clip" in formats and len(entries)>32:
        raise ValueError("CLIPの上限は1ページ32個です。ページを分割してください。")
    mask=selected_mask(tmp,img.size,entries)
    if "clip" in formats and img.width*img.height+2*sum(r["w"]*r["h"] for r in entries)>MAX_RECORD_PIXELS:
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
    check_background(back, img, mask)
    del analysis, scan, mask
    back.save(tmp/"base.png")
    progress("線の中心・太さ・濃さを抽出中…")
    prepared=extract_ink(back,editable_ink,progress)
    lines=prepared[0]
    write_paths(tmp, lines if set(formats)&{"svg","psd"} else [])
    (tmp/"outline.xml").write_text(trace_contours(back) if set(formats)&{"svg","psd"} else "",encoding="utf8")
    (tmp/"plan.json").write_text(json.dumps(dict(entries=entries,formats=formats,dpi=dpi,layout=layout,panels=panels)),encoding="utf8")
    progress("選択した形式を書き出し、レイヤーを再検査中…")
    worker(tmp,"write")
    substitutions=[]
    quality={}
    if "clip" in formats:
        _,count=export_page(tmp/"out.bin",tmp/"out.clip",prepared=prepared,dpi=dpi,substitutions=substitutions,
                            layout=layout,panels=panels,entries=entries,
                            balloon_owners=json.loads((tmp/"owners.json").read_bytes()) if layout=="panels" else [])
        if count!=len(entries):
            raise ValueError(f"CLIPの編集用文字は{count}/{len(entries)}件です。日本語フォントと字形を確認してください。")
    if "svg" in formats:
        tree=ET.parse(tmp/"out.svg")
        if len(tree.findall(".//{http://www.w3.org/2000/svg}text"))!=len(entries):
            raise ValueError("SVGの台詞数を確認できませんでした。")
    progress("保存結果の原寸比較と差分画像を作成中…")
    measurements = {}
    for ext in ("clip", "psd", "svg"):
        if ext not in formats:
            continue
        path = dest / (name+"."+ext+".diff.png")
        with read_output(tmp, ext, img.size) as rendered:
            measurements[ext] = compare_images(img, rendered, path)
    quality = next(iter(measurements.values()))
    for ext in formats:
        if ext!="tiff":
            (tmp/("out."+ext)).replace(dest/(name+"."+ext))
    (dest/"dialogue-recovery.json").unlink(missing_ok=True)
    return dict(page=name,layout=layout,panels=panels,balloons=len(entries),pending=sum(r["text"]=="要確認" for r in entries)+len(substitutions),
                quality=quality,comparisons=measurements,dpi=dpi,clip_substitutions=substitutions,layer_size=img.size,
                pen_strokes=len(lines),candidates=len(candidates),unchanged_outside_mask=True)


def convert_page(path, formats, use_ai=False, api_key="", progress=lambda _:None, *, review=None, layout="flat", panel_picker=None):
    path=Path(path).absolute()
    formats=tuple(dict.fromkeys(formats))
    if not formats or not set(formats)<=FORMATS:
        raise ValueError("保存形式を1つ以上選んでください。")
    if not path.is_file() or path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("512 MiB以下の画像を選んでください。")
    use_ai = use_ai and set(formats) != {'tiff'}
    if use_ai and not api_key:
        raise ValueError("API設定で接続してください。")
    stats=[]
    with tempfile.TemporaryDirectory(prefix=".clip-drop-",dir=path.parent) as folder:
        root=Path(folder)
        with Image.open(path,formats=IMAGE_READERS) as source:
            count=source.n_frames if source.format=="TIFF" else 1
            if count>100:
                raise ValueError("TIFFは100ページ以内に分割してください。")
            for i in range(count):
                if source.format=="TIFF":
                    source.seek(i)
                validate_frame(source, i)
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
                            size,scale=output_size(img.size,formats)
                            if scale<1:
                                progress(f"レイヤー出力を{size[0]}×{size[1]}pxに縮小。TIFFは原寸です。")
                                img=img.resize(size,Image.Resampling.LANCZOS)
                                dpi=max(1,round(dpi*scale))
                            try:
                                panels = ()
                                if layout not in ("materials", "panels", "flat"):
                                    raise ValueError("レイヤーの整理方法を確認してください。")
                                if layout == "panels":
                                    from panel_layout import validate_panels
                                    selected = panel_picker(img) if callable(panel_picker) else panel_picker
                                    if not selected:
                                        raise ValueError("コマ指定を中止しました。このページは送信していません。")
                                    panels = validate_panels(selected, *img.size)
                                row=page_files(img,formats,api_key if use_ai else None,progress,Path(tmp),page,name,dpi,review,layout,panels)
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
                        (directory/"report.json").write_text(json.dumps(dict(version="1.0.4",completed=i,failed_page=i+1,pages=stats),ensure_ascii=False,indent=2),encoding="utf8")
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
            scores=[m["ink_iou"] for r in stats for m in r["comparisons"].values() if m["ink_iou"] is not None]
            if scores:
                summary+=f" ／ 線画IoU（最低）{min(scores):.1%}"
            summary+=f" ／ 候補 {sum(r['candidates'] for r in stats)}件"
        (directory/"report.json").write_text(json.dumps(dict(version="1.0.4",summary=summary,
            mode="AI" if use_ai and stats else "local",pages=stats),ensure_ascii=False,indent=2),encoding="utf8")
        return PageResult(directory,summary)
