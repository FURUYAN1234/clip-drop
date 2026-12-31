"""Reproduce the stroke comparison using an unmodified area of a flattened image."""
from pathlib import Path
import io,sys,json
import numpy as np
from PIL import Image
from scipy import ndimage
import resvg_py
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from manga import editable_ink, _path, trace_contours


def evaluate(image):
    pixels=np.asarray(image.convert("RGBA"))
    lines,_=editable_ink(pixels,None)
    paths=[_path(line) for line in lines]
    if not paths:
        raise ValueError("No pen strokes")
    w,h=image.size
    fixed=float(np.median([x for p in paths for x in p["widths"]]))
    source=np.asarray(image.convert("L"))<128
    result={"size":list(image.size),"strokes":len(paths),"dark_pixels":int(source.sum()),"fixed_width":fixed}
    for mode in ["fixed","fitted","outline"]:
        elements=[]
        for p in paths:
            style='fill="none" stroke="black" stroke-linecap="round" stroke-linejoin="round" stroke-width="'+str(fixed)+'"' if mode=="fixed" else 'fill="black"'
            d=p["center"] if mode=="fixed" else p["d"]
            elements.append(f'<path d="{d}" {style} opacity="{p["opacity"]}"/>')
        if mode=="outline": elements=[trace_contours(image.convert("RGBA"))]
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}"><rect width="100%" height="100%" fill="white"/>'+''.join(elements)+'</svg>'
        im=Image.open(io.BytesIO(resvg_py.svg_to_bytes(svg_string=svg))).convert("L")
        pred=np.asarray(im)<128
        both=np.sum(source & pred)
        dist=ndimage.distance_transform_edt(~pred)[source]
        result[mode]={"recall":round(float(both/source.sum()),5),"precision":round(float(both/pred.sum()),5),
                      "iou":round(float(both/np.sum(source|pred)),5),"p95_distance":round(float(np.percentile(dist,95)),3),
                      "extra":int(np.sum(pred&~source)),"missed":int(np.sum(source&~pred))}
        yield mode,im,result


if __name__=="__main__":
    # Upper left panel, middle panel and a screen-tone detail. No restoration or text overlays.
    source=Image.open(sys.argv[1])
    if source.size!=(2240,3168):
        raise ValueError("Use the 2240 x 3168 source page described in the paper")
    out=Path(sys.argv[2])
    out.mkdir(exist_ok=True,parents=True)
    results=[]
    for i,box in enumerate([(298,210,708,774),(1270,1150,1800,1590),(175,1400,580,1640)]):
        sample=source.crop(box)
        sample.save(out/f"source-{i}.png")
        for mode,im,row in evaluate(sample):
            im.save(out/f"{mode}-{i}.png")
        row['box']=box
        results.append(row)
    text=json.dumps(results,indent=2)
    (out/'evidence.json').write_text(text,encoding="utf8")
    print(text)
