"""Print limits and loss maps, computed in bounded bands on white paper."""
from pathlib import Path

import numpy as np
from PIL import Image

IMAGE_READERS = ("PNG","JPEG","GIF","BMP","WEBP","TIFF","AVIF","HEIF","PSD")
MAX_IMAGE_BYTES = 512 * 1024**2
MAX_LAYER_PIXELS = 40_000_000
MAX_RECORD_PIXELS = 80_000_000


def output_size(size, formats):
    if set(formats) == {"tiff"}:
        return size, 1.0
    side = 8192 if "clip" in formats else 16384
    scale = min(1.0, side / max(size), (MAX_LAYER_PIXELS / (size[0] * size[1])) ** .5)
    return tuple(max(1, int(n * scale)) for n in size), scale


def validate_frame(source, i):
    if source.format=="TIFF" and any(n not in (1,2,4,8,16) for n in source.tag_v2.get(258,(1,))):
        raise ValueError(f"{i+1}ページ目のTIFFのビット深度は未対応です。8bitに変換してください。")
    if source.mode in ("I","F") or (source.format=="TIFF" and source.mode.startswith("I;16") and source.tag_v2.get(262)==0):
        raise ValueError(f"{i+1}ページ目は特殊な階調です。白黒の向きと濃度を確認し、8bitで保存してください。")
    if max(source.size)>16384 or source.width*source.height>105_000_000:
        raise ValueError(f"{i+1}ページ目の寸法が大きすぎます。長辺16384px・1億500万画素以内に分割してください。")


def available_memory():
    """Available physical RAM on Windows, if the OS supplies it."""
    import ctypes as ct
    import sys
    if sys.platform == "win32":
        class MemoryStatus(ct.Structure):
            _fields_ = [("length", ct.c_uint32), ("load", ct.c_uint32),
                        ("total", ct.c_uint64), ("available", ct.c_uint64),
                        ("other", ct.c_uint64 * 5)]

        status = MemoryStatus()
        status.length = ct.sizeof(status)
        if ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(status)):
            return status.available
    return None


def memory_note(size, layered):
    # A decoded RGBA page. The preview, rendered output and RGB difference
    # map coexist during comparison. Layers and vector data cost extra.
    w, h = size
    pixels = w * h
    buffers = pixels * (11 if layered else 4)
    note = f"画像バッファの目安 {buffers / 2**20:.1f} MiB（別途、作業メモリが必要）"
    free = available_memory()
    if free is not None:
        note += f"・空きRAM {free / 2**30:.1f} GiB"
        if free < buffers:
            note += "・空きメモリ不足。アプリを閉じるか原稿を分割してください。"
    return note


def preflight(path, formats):
    path = Path(path)
    if path.suffix.lower() == ".clip":
        import clipparse
        from clip_vectors import read_vectors
        doc = clipparse.ClipFile()
        if not doc.load(str(path)):
            raise ValueError("CLIP を開けません。")
        size = doc.width, doc.height
        if max(size) > 16000 or size[0] * size[1] > MAX_LAYER_PIXELS or len(doc.layers) > 250:
            raise ValueError("CLIP 入力上限超過（長辺16000px・4000万画素・250層）")
        notes = list(dict.fromkeys(read_vectors(path).warnings))
        return [f"{size[0]}×{size[1]} px・{len(doc.layers)}層・原寸", memory_note(size, True), *notes]
    if not path.is_file() or path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("512 MiB以下の画像を選んでください。")
    rows = []
    largest = (0, 0)
    with Image.open(path, formats=IMAGE_READERS) as im:
        pages = im.n_frames if im.format == "TIFF" else 1
        if pages > 100:
            raise ValueError("TIFF は100ページ以内に分割してください。")
        for i in range(pages):
            im.seek(i)
            validate_frame(im, i)
            w, h = im.size
            # Pillow already swaps TIFF dimensions in the decoder.
            if im.format != "TIFF" and im.getexif().get(274) in (5, 6, 7, 8):
                w, h = h, w
            if w*h > largest[0]*largest[1]:
                largest = (w, h)
            (a, b), scale = output_size((w, h), formats)
            info = "原寸" if scale == 1 else f"レイヤーは {a}×{b} px に縮小"
            if "tiff" in formats:
                info += "・TIFF は原寸"
            rows.append(f"{i+1}ページ　{w}×{h} px　{info}")
    rows.append(memory_note(largest, set(formats) != {"tiff"}))
    return rows


def compare_images(reference, actual, path):
    """Visible RGB changes on white. Red = lost ink, blue = new, gold = other."""
    if reference.size != actual.size:
        raise ValueError("比較画像の寸法が一致しません。")
    width, height = reference.size
    diff = Image.new("RGB", reference.size)
    both = union = lost = gained = changed = 0
    for top in range(0, height, 256):
        box = (0, top, width, min(top + 256, height))
        def paper(image):
            band = image.crop(box).convert("RGBA")
            base = Image.new("RGB", band.size, "white")
            base.paste(band, mask=band.getchannel("A"))
            return base
        a, b = paper(reference), paper(actual)
        ia, ib = np.asarray(a.convert("L")) < 128, np.asarray(b.convert("L")) < 128
        delta = (np.asarray(a) != np.asarray(b)).any(axis=2)
        both += int(np.count_nonzero(ia & ib))
        union += int(np.count_nonzero(ia | ib))
        lost += int(np.count_nonzero(ia & ~ib))
        gained += int(np.count_nonzero(ib & ~ia))
        changed += int(np.count_nonzero(delta))
        view = np.asarray(a) // 4 + 192
        view[delta] = (239, 170, 43)
        view[ia & ~ib] = (212, 32, 38)
        view[ib & ~ia] = (22, 92, 221)
        diff.paste(Image.fromarray(view), (0, top))
    diff.save(path)
    return dict(ink_iou=both / union if union else None, changed_pixels=changed,
                lost_ink=lost, added_ink=gained, difference=Path(path).name)
