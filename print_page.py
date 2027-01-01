"""Bounded-memory processing of original-resolution comic pages."""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi


def checked_review(review, image, rows, stage):
    accepted = review(image, rows, stage)
    if accepted is None:
        raise ValueError("確認画面で中止しました。")
    if len(accepted) > 128:
        raise ValueError("候補を128件以内にしてください。")
    seen = set()
    for row in accepted:
        x, y, w, h, key = (row[k] for k in ("x", "y", "w", "h", "id"))
        if (not all(type(v) is int for v in (x, y, w, h, key)) or key in seen or key <= 0
                or min(x, y) < 0 or min(w, h) < 1 or x+w > image.width or y+h > image.height):
            raise ValueError("選択範囲が不正です。")
        if row.get("manual") and w*h > 8_000_000:
            raise ValueError("手動の範囲は800万画素以内で囲んでください。")
        seen.add(key)
        if stage == "text":
            text = row.get("text", "").strip() or "要確認"
            if any(not line.strip() for line in text.splitlines()):
                raise ValueError("台詞の途中に空行があります。空行を取り除いてください。")
            if (len(text) > 400 or len(text.splitlines()) > 24 or
                    any((ord(c) < 32 and c != "\n") or 0xD800 <= ord(c) <= 0xDFFF
                        or ord(c) in (65534, 65535) for c in text)):
                raise ValueError("台詞は400文字・24行以内で入力してください。")
            row["text"] = text
    return accepted


def prepare_region(tmp, image, row, analysis_size):
    """Map a detection to original pixels. Re-read glyphs at print resolution."""
    manual = row.get("manual")
    if not manual and image.size == analysis_size:
        return
    x, y, w, h = (row[k] for k in ("x", "y", "w", "h"))
    if manual:
        if w*h > 8_000_000:
            raise ValueError("手動の範囲は800万画素以内で囲んでください。")
        tile = image.crop((x, y, x+w, y+h)).convert("L")
        ink = np.asarray(tile) < 180
        # White interiors enclosed by the outline. If open, trust the selected rectangle.
        labels, _ = ndi.label(~ink)
        edges = np.unique(np.r_[labels[0], labels[-1], labels[:,0], labels[:,-1]])
        counts = np.bincount(labels.ravel())
        counts[edges] = counts[0] = 0
        if counts.max() >= .16*w*h:
            body = ndi.binary_fill_holes(labels == counts.argmax())
            rim = ndi.binary_propagation(ndi.binary_dilation(body) & ink, mask=ink)
            row.update(hasRim=bool(rim.any()), rimTone=[0,0,0])
        else:
            body = np.ones_like(ink)
            rim = np.zeros_like(ink)
            row.update(hasRim=False, rimTone=[0,0,0])
        region = np.where(body, 2, rim.astype(np.uint8))
        text = body & ink
    else:
        sx, sy = image.width/analysis_size[0], image.height/analysis_size[1]
        right, bottom = round((x+w)*sx), round((y+h)*sy)
        x, y = round(x*sx), round(y*sy)
        w, h = right-x, bottom-y
        row.update(x=x, y=y, w=w, h=h)
        with Image.open(tmp/f"region-{row['id']}.png") as m:
            region = np.asarray(m.resize((w,h), Image.Resampling.NEAREST))
        with Image.open(tmp/f"rim-{row['id']}.png") as m:
            rim = np.asarray(m.resize((w,h), Image.Resampling.NEAREST)) > 0
        with Image.open(tmp/f"text-{row['id']}.png") as m:
            guide = np.asarray(m.resize((w,h), Image.Resampling.NEAREST)) > 0
        tile = image.crop((x,y,right,bottom)).convert("L")
        ink = np.asarray(tile) < 205
        # Restrict high-resolution edge refinement to the low-resolution rim.
        if row.get("hasRim") and rim.any():
            radius = max(1, round(max(sx,sy)))
            border = ndi.binary_dilation(rim, iterations=radius)
            refined = border & ink
            if np.count_nonzero(refined & rim) >= rim.sum()*.65:
                body = ((region == 2) & ~refined) | (rim & ~ink & ndi.binary_dilation(region == 2, iterations=radius))
                rim = refined
                region = np.where(body, 2, np.maximum(region > 0, rim)).astype(np.uint8)
        text = ink & ndi.binary_dilation(guide, iterations=2) & (region == 2)
    glyphs = Image.fromarray(text.astype(np.uint8))
    box = glyphs.getbbox()
    if box:
        l,t,r,b = box
        row['box'] = [l,t,r-l,b-t]
    else:
        row['box'] = [0,0,w,h]
    Image.fromarray(region).save(tmp/f"region-{row['id']}.png")
    Image.fromarray(rim.astype(np.uint8)).save(tmp/f"rim-{row['id']}.png")
    glyphs.save(tmp/f"text-{row['id']}.png")


def clip_line(line, low, high):
    """Clip x,y,radius,opacity samples to a half-open strip; interpolate both joins."""
    ys = line[:, 1]
    if np.all((ys >= low) & (ys < high)):
        yield line
        return
    run = []
    for p, q in zip(line, line[1:]):
        y0, y1 = p[1], q[1]
        if max(y0, y1) < low or min(y0, y1) >= high:
            continue
        if y0 == y1:
            a, b = p, q
        else:
            def at(y):
                return p + (q-p)*((y-y0)/(y1-y0))
            a = p if low <= y0 < high else at(low if y0 < low else high)
            b = q if low <= y1 < high else at(low if y1 < low else high)
        if not run:
            run.append(a)
        run.append(b)
        if not low <= y1 < high:
            if len(run) > 1 and np.any(np.diff(np.asarray(run)[:,:2], axis=0)):
                yield np.asarray(run)
            run = []
    if len(run) > 1:
        yield np.asarray(run)


def join_bands(lines, incoming, boundary):
    """Join mutually unambiguous endpoints only. Never connect parallel neighbours."""
    def ends(strokes, side):
        for i, line in enumerate(strokes):
            if len(line) < 2:
                continue
            for end in (0, -1):
                p = line[end]
                if abs(p[1]-boundary) > .01:
                    continue
                delta = (line[1 if end == 0 else -2,:2] - p[:2]) * side
                length = np.linalg.norm(delta)
                if length > .01 and delta[1] > 0:
                    yield i, end, p, delta / length
    from collections import defaultdict
    buckets = defaultdict(list)
    for i, end, p, direction in ends(lines,-1):
        buckets[round(float(p[0]))].append((i,end,p,direction))
    pairs = []
    hits = defaultdict(int)
    for j, start, q, tangent in ends(incoming,1):
        key = round(float(q[0]))
        for x in range(key-2, key+3):
            for i,end,p,direction in buckets.get(x,()):
                if (abs(p[0]-q[0]) <= 1.5 and np.dot(direction,tangent) > .90
                        and abs(p[2]-q[2]) <= max(.7, .35*p[2])):
                    pairs.append((i,end,j,start))
                    hits[i] += 1
                    hits[~j] += 1
    used = set()
    for i,end,j,start in pairs:
        if hits[i] != 1 or hits[~j] != 1:
            continue
        left = lines[i] if end == -1 else lines[i][::-1]
        right = incoming[j] if start == 0 else incoming[j][::-1]
        seam = (left[-1:] + right[:1]) * .5
        lines[i] = np.concatenate((left[:-1],seam,right[1:]))
        used.add(j)
    lines.extend(line for j,line in enumerate(incoming) if j not in used)


def extract_ink(image, extract, progress):
    if image.width * image.height <= 16_000_000:
        return extract(np.asarray(image), None)
    stride = max(256, 6_000_000 // image.width)
    clean = np.empty((image.height, image.width, 4), np.uint8)
    lines = []
    for top in range(0, image.height, stride):
        bottom = min(top+stride, image.height)
        start, stop = max(0, top-96), min(image.height, bottom+96)
        progress(f"原寸のペン線を抽出中　{bottom}/{image.height} 行")
        local, band = extract(np.asarray(image.crop((0,start,image.width,stop))), None)
        clean[top:bottom] = band[top-start:bottom-start]
        incoming = []
        for line in local:
            line[:,1] += start
            incoming.extend(clip_line(line, top, bottom))
        join_bands(lines, incoming, top)
    return lines, clean


def check_background(back, source, mask):
    for y in range(0, source.height, 256):
        box = (0, y, source.width, min(source.height,y+256))
        same = np.asarray(back.crop(box)) == np.asarray(source.crop(box))
        if not np.all(same | mask[y:y+256,:,None]):
            raise ValueError("マスク外の画素が変化しました。")
