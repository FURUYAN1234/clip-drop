"""Turn CLIP artwork into an editable SVG and raster deliverables."""
import base64
from copy import deepcopy
from dataclasses import dataclass
from io import BytesIO
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageChops
from scipy import ndimage as ndi
import clipparse
import psdparse
import resvg_py
import vtracer

from clip_vectors import ClipFormatError, fmt, read_vectors
from diagnostics import MAX_LAYER_PIXELS, compare_images


SVG = 'http://www.w3.org/2000/svg'
MAX_SIDE = 16000
DIFF_BAND_HEIGHT = 256
DIFF_THRESHOLD = 32
DIFF_HALO_THRESHOLD = 8
MIN_FAR_PIXELS = 4
NEAR_NATIVE_DILATION = 3
PSD_BLEND = {
    0: 'norm', 1: 'dark', 2: 'mul ', 3: 'idiv', 4: 'lbrn', 5: 'fsub',
    6: 'dkCl', 7: 'lite', 8: 'scrn', 9: 'div ', 10: 'div ', 11: 'lddg',
    12: 'lddg', 13: 'lgCl', 14: 'over', 15: 'sLit', 16: 'hLit',
    17: 'vLit', 18: 'lLit', 19: 'pLit', 20: 'hMix', 21: 'diff',
    22: 'smud', 23: 'hue ', 24: 'sat ', 25: 'colr', 26: 'lum ',
    30: 'pass', 36: 'fdiv',
}


class ConversionError(Exception):
    pass


@dataclass(frozen=True)
class ConversionResult:
    directory: Path
    routes: tuple
    warnings: tuple
    summary: str = ''


def svg_document(size):
    width, height = size
    return ET.Element('svg', {
        'xmlns': SVG, 'version': '1.1', 'width': str(width),
        'height': str(height), 'viewBox': f'0 0 {width} {height}',
    })


def to_bgra(image):
    return (image if image.mode == 'RGBA' else image.convert('RGBA')).tobytes('raw', 'BGRA')


def _premul_diff(ref_rgba, act_rgba):
    """乗算済み RGBA の最大チャネル差分 (0..255 uint8) を計算する。"""
    ra = ref_rgba[:, :, 3].astype(np.uint16)
    aa = act_rgba[:, :, 3].astype(np.uint16)
    best = np.abs(ra.astype(np.int16) - aa.astype(np.int16))
    for ch in range(3):
        rp = (ref_rgba[:, :, ch].astype(np.uint16) * ra + 127) // 255
        ap = (act_rgba[:, :, ch].astype(np.uint16) * aa + 127) // 255
        d = np.abs(rp.astype(np.int16) - ap.astype(np.int16))
        best = np.maximum(best, d)
    return best.astype(np.uint8)


def _mask_bbox(mask):
    """2次元 bool 配列の非ゼロ領域 (x0, y0, x1, y1) を返す。"""
    ys = np.flatnonzero(mask.any(axis=1))
    if not ys.size:
        return None
    xs = np.flatnonzero(mask.any(axis=0))
    return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def _embed_png_in_svg(image, parent, left, top):
    """トレースで輪郭化できない微細画素を SVG の埋め込み画像として保全する。"""
    box = image.getchannel('A').getbbox()
    if not box:
        return False
    cropped = image.crop(box)
    buf = BytesIO()
    cropped.save(buf, format='PNG')
    encoded = base64.b64encode(buf.getvalue()).decode('ascii')
    ET.SubElement(parent, 'image', {
        'x': str(left + box[0]),
        'y': str(top + box[1]),
        'width': str(cropped.width),
        'height': str(cropped.height),
        'href': f'data:image/png;base64,{encoded}',
    })
    return True


def _populate_supplement_svg(psd_image, trace_image, parent, left, top):
    """補完用 RGBA を SVG グループへ追加する（パス化を優先し、0件時のみ画像埋め込み）。"""
    traced = trace(trace_image, parent, left, top)
    if traced:
        return 'trace', traced
    parent.attrib.pop('transform', None)
    if _embed_png_in_svg(psd_image, parent, left, top):
        return 'image', 1
    return None, 0


def _missing_components(mask, known):
    """Select connected differences with evidence outside known strokes."""
    near = ndi.binary_dilation(known, iterations=NEAR_NATIVE_DILATION) if known.any() else known
    labels, count_labels = ndi.label(mask, np.ones((3, 3), dtype=np.uint8))

    # A thin parallel mark separated by white paper can lie inside the brush halo.
    adjacent = ndi.binary_dilation(known, structure=np.ones((3,3), bool))
    far_counts = np.bincount(labels[mask & (~near | ~adjacent)], minlength=count_labels + 1)
    keep_ids = far_counts >= MIN_FAR_PIXELS
    keep_ids[0] = False
    keep = keep_ids[labels]
    return keep, labels, count_labels


def _extract_layer_missing(layer_pixels, native_crop):
    """元レイヤー画素と既知ネイティブ描画の差分から欠落画素のみを抽出する。"""
    width, height = layer_pixels.size
    x0, y0, x1, y1 = width, height, 0, 0
    for top in range(0, height, DIFF_BAND_HEIGHT):
        bottom = min(height, top + DIFF_BAND_HEIGHT)
        band_box = (0, top, width, bottom)
        ref_b = np.asarray(layer_pixels.crop(band_box))
        act_b = np.asarray(native_crop.crop(band_box))
        diff_b = _premul_diff(ref_b, act_b)
        mask_b = (ref_b[:, :, 3] >= 24) & (diff_b > DIFF_THRESHOLD)
        local = _mask_bbox(mask_b)
        if local:
            x0 = min(x0, local[0])
            y0 = min(y0, top + local[1])
            x1 = max(x1, local[2])
            y1 = max(y1, top + local[3])
    if x1 <= x0 or y1 <= y0:
        return None, None, 0, 0

    pad = NEAR_NATIVE_DILATION + 1
    bbox = (max(0, x0 - pad), max(0, y0 - pad), min(width, x1 + pad), min(height, y1 + pad))
    ref_sub = np.asarray(layer_pixels.crop(bbox))
    act_sub = np.asarray(native_crop.crop(bbox))
    diff = _premul_diff(ref_sub, act_sub)
    ref_a = ref_sub[:, :, 3]
    known = act_sub[:, :, 3] >= 16
    mask = (ref_a >= 24) & (diff > DIFF_THRESHOLD)
    keep, _, _ = _missing_components(mask, known)
    if not keep.any():
        return None, None, 0, 0

    psd_keep = keep | (ndi.binary_dilation(keep, iterations=1) & (ref_a > 0) & ~known)
    tight = _mask_bbox(psd_keep)
    if not tight:
        return None, None, 0, 0
    kx0, ky0, kx1, ky1 = tight
    sub_keep = psd_keep[ky0:ky1, kx0:kx1]
    out = np.zeros((ky1 - ky0, kx1 - kx0, 4), dtype=np.uint8)
    out[sub_keep] = ref_sub[ky0:ky1, kx0:kx1][sub_keep]
    result = Image.fromarray(out, 'RGBA')
    return result, result, bbox[0] + kx0, bbox[1] + ky0


def _extract_composite_missing(preview_image, psd_image, native_mask, *, guard_full_canvas=False):
    """原寸合成 PNG と PSD 再合成の差分から未対応ストロークの不足分を帯域処理で抽出する。"""
    width, height = preview_image.size
    x0, y0, x1, y1 = width, height, 0, 0
    total_diff = 0
    for top in range(0, height, DIFF_BAND_HEIGHT):
        bottom = min(height, top + DIFF_BAND_HEIGHT)
        band_box = (0, top, width, bottom)
        ref_b = np.asarray(preview_image.crop(band_box))
        act_b = np.asarray(psd_image.crop(band_box))
        mask_b = _premul_diff(ref_b, act_b) > DIFF_THRESHOLD
        hits = int(np.count_nonzero(mask_b))
        if hits:
            total_diff += hits
            local = _mask_bbox(mask_b)
            if local:
                x0 = min(x0, local[0])
                y0 = min(y0, top + local[1])
                x1 = max(x1, local[2])
                y1 = max(y1, top + local[3])
    if total_diff == 0 or x1 <= x0 or y1 <= y0:
        return None, None, 0, 0
    # 調整レイヤー等で画面全体の色調が変わっている場合は根拠のない全面転記を避ける。
    if guard_full_canvas and total_diff > width * height * 0.25:
        return None, None, 0, 0

    pad = NEAR_NATIVE_DILATION + 1
    bx0, by0 = max(0, x0 - pad), max(0, y0 - pad)
    bx1, by1 = min(width, x1 + pad), min(height, y1 + pad)
    bw, bh = bx1 - bx0, by1 - by0
    diff = np.empty((bh, bw), dtype=np.uint8)
    for rel_top in range(0, bh, DIFF_BAND_HEIGHT):
        rel_bottom = min(bh, rel_top + DIFF_BAND_HEIGHT)
        sub_box = (bx0, by0 + rel_top, bx1, by0 + rel_bottom)
        ref_b = np.asarray(preview_image.crop(sub_box))
        act_b = np.asarray(psd_image.crop(sub_box))
        diff[rel_top:rel_bottom, :] = _premul_diff(ref_b, act_b)

    mask = diff > DIFF_THRESHOLD
    if native_mask is not None:
        native_sub = np.asarray(native_mask.crop((bx0, by0, bx1, by1))) > 0
    else:
        native_sub = np.zeros((bh, bw), dtype=bool)
    keep, labels, count_labels = _missing_components(mask, native_sub)
    if not keep.any():
        return None, None, 0, 0

    # 各連結成分の最大差分に対する 50% 以上をトレース対象にし、背景混色フリンジでの色ずれを抑える。
    peak_by_label = np.zeros(count_labels + 1, dtype=np.uint8)
    np.maximum.at(peak_by_label, labels[keep], diff[keep])
    thresholds = np.maximum(DIFF_THRESHOLD, (peak_by_label.astype(np.uint16) + 1) // 2).astype(np.uint8)
    trace_keep = keep & (diff >= thresholds[labels])
    psd_keep = keep | (ndi.binary_dilation(keep, iterations=1) & (diff > DIFF_HALO_THRESHOLD) & ~native_sub)

    tight = _mask_bbox(psd_keep)
    if not tight:
        return None, None, 0, 0
    kx0, ky0, kx1, ky1 = tight
    crop_box = (bx0 + kx0, by0 + ky0, bx0 + kx1, by0 + ky1)
    ref_crop = np.asarray(preview_image.crop(crop_box))
    sub_psd = psd_keep[ky0:ky1, kx0:kx1]
    sub_trace = trace_keep[ky0:ky1, kx0:kx1]

    psd_rgba = np.zeros((ky1 - ky0, kx1 - kx0, 4), dtype=np.uint8)
    psd_rgba[sub_psd] = ref_crop[sub_psd]
    if not np.any(psd_rgba[:, :, 3]):
        return None, None, 0, 0
    trace_rgba = np.zeros((ky1 - ky0, kx1 - kx0, 4), dtype=np.uint8)
    trace_rgba[sub_trace] = ref_crop[sub_trace]
    return Image.fromarray(psd_rgba, 'RGBA'), Image.fromarray(trace_rgba, 'RGBA'), crop_box[0], crop_box[1]


def _format_score_memo(label, score):
    iou = score.get('ink_iou')
    changed = int(score.get('changed_pixels', 0))
    diff_name = score.get('difference', '')
    iou_text = f'{iou:.4f}（{iou * 100:.1f}%）' if iou is not None else '該当なし（線画なし）'
    tail = f'／差分画像 {diff_name}' if diff_name else ''
    return f'{label} 比較：線画一致率(ink_iou) {iou_text}／変化画素 {changed:,} px{tail}'


def _format_score_short(label, score):
    iou = score.get('ink_iou')
    changed = int(score.get('changed_pixels', 0))
    if iou is not None:
        return f'{label}一致 {iou * 100:.1f}%（差分 {changed:,} px）'
    return f'{label}線画なし（差分 {changed:,} px）'


def trace(image, parent, left, top):
    box = image.getchannel('A').getbbox()
    if not box:
        return 0
    image = image.crop(box)
    alpha = image.getchannel('A')
    if alpha.getextrema() == (0, 255):
        # Trace the mid-point of anti-aliased opaque edges.
        image.putalpha(alpha.point(lambda value: 255 if value >= 128 else 0))
    # Keep a transparent border so an outline which touches the crop remains closed.
    padded = Image.new('RGBA', (image.width + 2, image.height + 2))
    padded.paste(image, (1, 1))
    data = BytesIO()
    padded.save(data, format='PNG')
    output = ET.fromstring(vtracer.convert_raw_image_to_svg(
        data.getvalue(), 'png', colormode='color', hierarchical='cutout',
        mode='spline', filter_speckle=1, color_precision=6, path_precision=4,
    ))
    parent.set('transform', f'translate({left + box[0] - 1} {top + box[1] - 1})')
    paths = output.findall(f'{{{SVG}}}path')
    for path in paths:
        ET.SubElement(parent, 'path', {
            key: value for key, value in path.attrib.items()
            if key in {'d', 'fill', 'transform', 'fill-rule'}
        })
    return len(paths)


class Artwork:
    def __init__(self, source, vector_data):
        self.doc = clipparse.ClipFile()
        if not self.doc.load(str(source)):
            raise ConversionError('CLIP を開けません。' + str(self.doc.error))
        self.size = self.doc.width, self.doc.height
        if not all(0 < n <= MAX_SIDE for n in self.size) or self.size[0] * self.size[1] > MAX_LAYER_PIXELS:
            raise ConversionError('扱える画像サイズを超えています（長辺16,000px・4,000万画素まで）。')
        self.layers = self.doc.layers
        if len(self.layers) > 250:
            raise ConversionError('扱えるレイヤー数を超えています（250枚まで）。')

        self.vector = vector_data
        self.notes, self.routes = [], []
        self.priority_warnings = []
        self.warnings = list(vector_data.warnings)
        self.supplemented = []
        self.unrecovered = []
        self.unresolved_omitted = []
        self.comparisons = {}
        self._has_visible_filter = False
        # 欠落レイヤーがある原稿のみ既知ベクター被覆マスクを保持し、通常時のメモリ消費を抑える。
        self._native_mask = Image.new('L', self.size, 0) if vector_data.omitted else None
        self.root = svg_document(self.size)
        self.psd = psdparse.PSDFile()
        self.psd.create_blank(*self.size)

    def _mark_coverage(self, image, left, top):
        if self._native_mask is None:
            return
        box = image.getchannel('A').getbbox()
        if not box:
            return
        cropped = image.crop(box).getchannel('A').point(lambda v: 255 if v >= 16 else 0)
        dest = (left + box[0], top + box[1], left + box[2], top + box[3])
        current = self._native_mask.crop(dest)
        self._native_mask.paste(ImageChops.lighter(current, cropped), dest[:2])

    def get_layer_image(self, layer):
        if layer.width <= 0 or layer.height <= 0:
            return None, 0, 0
        # Decode only the part intersecting the canvas.
        left, top = max(0, layer.left), max(0, layer.top)
        right, bottom = min(self.size[0], layer.right), min(self.size[1], layer.bottom)
        if right <= left or bottom <= top:
            return None, 0, 0
        size = right - left, bottom - top
        content = self.doc.layer_region(
            layer.index, left - layer.left, top - layer.top, *size, 'masked',
        )
        if not content:
            return None, left, top
        return Image.frombytes('RGBA', size, content, 'raw', 'BGRA'), left, top

    def add_pixels(self, layer, image, left, top, blend, *, name=None):
        if image is None or image.getchannel('A').getbbox() is None:
            return
        index = self.psd.add_layer(
            name or layer.name_unicode or 'レイヤー', left, top, to_bgra(image),
            *image.size, blend, layer.opacity,
        )
        self.psd.layers[index].visible = layer.visible

    def add_tree(self, indices, parent, depth=0, ancestor_visible=True):
        if depth > 30:
            raise ConversionError('レイヤーの入れ子が深すぎます。')
        for index in indices:
            layer = self.layers[index]
            name = layer.name_unicode or 'レイヤー'
            blend = PSD_BLEND.get(layer.composite_raw, 'norm')
            eff_visible = ancestor_visible and bool(layer.visible)
            svg_group = ET.Element('g', {
                'id': f'layer-{layer.main_id}', 'opacity': fmt(layer.opacity / 255),
            })
            ET.SubElement(svg_group, 'title').text = name
            if not layer.visible:
                svg_group.set('display', 'none')

            if layer.is_group:
                start = len(self.psd.layers)
                self.add_tree(self.doc.children(index), svg_group, depth + 1, eff_visible)
                children = len(self.psd.layers) - start
                if children:
                    idx = self.psd.add_folder(name, start, children, False, blend, layer.opacity)
                    self.psd.layers[idx].visible = layer.visible
                if len(svg_group) > 1:
                    parent.append(svg_group)
                continue

            if layer.is_filter:
                if eff_visible:
                    self._has_visible_filter = True
                self.warnings.append(f'{name}：調整レイヤーは PNG の見た目に含まれます。')
                continue
            if layer.has_mask:
                self.warnings.append(f'{name}：マスクは PSD のピクセルに反映します。ベクター線には適用しません。')
            if layer.clipping or layer.composite_raw not in (0, 30):
                self.warnings.append(f'{name}：クリッピング・合成モードの見た目は PNG で確認してください。')
            if layer.is_text:
                self.warnings.append(f'{name}：テキストは画像として扱います。')

            layer_type, is_vector = self.vector.layer_types.get(layer.main_id, (None, False))
            paths = self.vector.strokes.get(layer.main_id, ())
            omission = self.vector.omitted.get(layer.main_id)
            if paths:
                svg_group.set('data-route', 'native')
                svg_group.extend(paths)
                parent.append(svg_group)
                self.routes.append('native')
                self.notes.append(f'{name}：元のストロークから図形 {len(paths)} 個')
                draft = svg_document(self.size)
                draft.extend(deepcopy(paths))
                rendered_bytes = resvg_py.svg_to_bytes(svg_string=ET.tostring(draft, encoding='unicode'))
                with Image.open(BytesIO(rendered_bytes)) as rendered:
                    raw = rendered.convert('RGBA')
                del rendered_bytes
                if layer.has_mask:
                    mask = self.doc.layer_region(index, -layer.left, -layer.top, *self.size, 'mask')
                    if len(mask) == self.size[0] * self.size[1] * 4:
                        alpha = Image.frombytes('RGBA', self.size, mask, 'raw', 'BGRA').getchannel('A')
                        raw.putalpha(ImageChops.multiply(raw.getchannel('A'), alpha))
                        del alpha
                    del mask
                box = raw.getchannel('A').getbbox()
                if box:
                    self.add_pixels(layer, raw.crop(box), box[0], box[1], blend)
                    if eff_visible:
                        self._mark_coverage(raw, 0, 0)
                if omission is not None:
                    layer_pixels, px_left, px_top = self.get_layer_image(layer)
                    if layer_pixels is not None and layer_pixels.getchannel('A').getbbox() is not None:
                        native_crop = raw.crop((
                            px_left, px_top,
                            px_left + layer_pixels.width, px_top + layer_pixels.height,
                        ))
                        supp_psd, supp_trace, sx, sy = _extract_layer_missing(layer_pixels, native_crop)
                        del native_crop, layer_pixels
                        if supp_psd is not None:
                            supp_name = f'{name}（未対応ストローク補完）'
                            supp_group = ET.Element('g', {
                                'id': f'layer-{layer.main_id}-supplement',
                                'opacity': fmt(layer.opacity / 255),
                                'data-route': 'supplement',
                            })
                            ET.SubElement(supp_group, 'title').text = supp_name
                            if not layer.visible:
                                supp_group.set('display', 'none')
                            kind, count_items = _populate_supplement_svg(
                                supp_psd, supp_trace, supp_group, px_left + sx, px_top + sy,
                            )
                            if kind:
                                self.add_pixels(layer, supp_psd, px_left + sx, px_top + sy, blend, name=supp_name)
                                parent.append(supp_group)
                                self.routes.append('supplement')
                                if eff_visible:
                                    self._mark_coverage(supp_psd, px_left + sx, px_top + sy)
                                detail = f'パス {count_items} 個' if kind == 'trace' else '埋め込み画像 1 件'
                                self.notes.append(f'{supp_name}：元レイヤー画像から不足分を補完（{detail}）')
                                self.priority_warnings.append(
                                    f'{name}：未対応ストローク {omission.count} 件の不足分を、元レイヤー画像から別レイヤー「{supp_name}」として SVG・PSD に推定補完しました。残る欠落や余分な部分を差分で確認してください。'
                                )
                                self.supplemented.append((name, 'layer'))
                            else:
                                self.unrecovered.append((name, 'layer-empty'))
                                self.priority_warnings.append(
                                    f'{name}：未対応ストローク {omission.count} 件の補完レイヤーを SVG へ書き出せませんでした。'
                                )
                            del supp_psd, supp_trace
                        else:
                            self.unrecovered.append((name, 'layer-no-diff'))
                            self.priority_warnings.append(
                                f'{name}：未対応ストロークが {omission.count} 件ありましたが、元レイヤー画像から不足画素を特定できませんでした。'
                            )
                    else:
                        self.unresolved_omitted.append((layer.main_id, name, omission, eff_visible))
                del raw
                continue

            pixels, left, top = self.get_layer_image(layer)
            if pixels is None or pixels.getchannel('A').getbbox() is None:
                if omission is not None:
                    self.unresolved_omitted.append((layer.main_id, name, omission, eff_visible))
                elif is_vector:
                    self.warnings.append(f'{name}：パスとピクセルを取り出せませんでした。')
                continue
            self.add_pixels(layer, pixels, left, top, blend)
            if omission is not None:
                kind, count_items = _populate_supplement_svg(pixels, pixels, svg_group, left, top)
                if kind:
                    svg_group.set('data-route', 'supplement')
                    parent.append(svg_group)
                    self.routes.append('supplement')
                    if eff_visible:
                        self._mark_coverage(pixels, left, top)
                    detail = f'パス {count_items} 個' if kind == 'trace' else '埋め込み画像 1 件'
                    self.notes.append(f'{name}：未対応ストロークのため元レイヤー画像から補完（{detail}）')
                    self.priority_warnings.append(
                        f'{name}：未対応ストローク {omission.count} 件を元レイヤー画像から SVG・PSD に補完しました。'
                    )
                    self.supplemented.append((name, 'layer'))
                else:
                    self.unrecovered.append((name, 'layer-empty'))
                    self.priority_warnings.append(
                        f'{name}：未対応ストローク {omission.count} 件を元レイヤー画像から SVG へ変換できませんでした。'
                    )
                continue
            # The paper layer is a background, and remains a clean rectangle in the SVG.
            if layer_type == 1584 and pixels.getbbox() == (0, 0, *pixels.size):
                rgba = pixels.getpixel((0, 0))
                if all(lo == hi for lo, hi in pixels.getextrema()) and rgba[3] == 255:
                    color = '#%02x%02x%02x' % rgba[:3]
                    ET.SubElement(svg_group, 'rect', {
                        'x': str(left), 'y': str(top), 'width': str(pixels.width),
                        'height': str(pixels.height), 'fill': color,
                    })
                    parent.append(svg_group)
                    continue
            traced = trace(pixels, svg_group, left, top)
            if traced:
                svg_group.set('data-route', 'trace')
                parent.append(svg_group)
                self.routes.append('trace')
                self.notes.append(f'{name}：画像から輪郭をトレースしてパス {traced} 個')
            else:
                self.warnings.append(f'{name}：画像から輪郭を取り出せませんでした。')

    def _resolve_omitted_from_preview(self, preview_image):
        if not self.unresolved_omitted:
            return
        hidden = [item for item in self.unresolved_omitted if not item[3]]
        visible = [item for item in self.unresolved_omitted if item[3]]
        for _, name, omission, _ in hidden:
            self.unrecovered.append((name, 'hidden'))
            self.priority_warnings.append(
                f'{name}：非表示レイヤーで未対応ストロークが {omission.count} 件欠落していますが、元レイヤー画像がないため補完できませんでした。'
            )
        if not visible:
            return
        names = '・'.join(dict.fromkeys(name for _, name, _, _ in visible))
        total_omitted = sum(omission.count for _, _, omission, _ in visible)
        if preview_image is None:
            for _, name, _, _ in visible:
                self.unrecovered.append((name, 'no-preview'))
            self.priority_warnings.append(
                f'{names}：未対応ストロークが {total_omitted} 件欠落していますが、元レイヤー画像も原寸の合成画像もないため補完できませんでした。'
            )
            return

        comp_data, _ = self.psd.composite()
        psd_before = Image.frombytes('RGBA', self.size, comp_data, 'raw', 'BGRA')
        del comp_data
        supp_psd, supp_trace, sx, sy = _extract_composite_missing(
            preview_image, psd_before, self._native_mask,
            guard_full_canvas=self._has_visible_filter,
        )
        del psd_before
        if supp_psd is None:
            for _, name, _, _ in visible:
                self.unrecovered.append((name, 'no-diff'))
            self.priority_warnings.append(
                f'{names}：未対応ストロークが {total_omitted} 件欠落していますが、原寸合成 PNG との差分から補完画素を特定できませんでした。'
            )
            return

        supp_name = '未対応ストローク補完'
        supp_group = ET.Element('g', {
            'id': 'layer-vector-supplement',
            'data-route': 'supplement',
        })
        ET.SubElement(supp_group, 'title').text = supp_name
        kind, count_items = _populate_supplement_svg(supp_psd, supp_trace, supp_group, sx, sy)
        if kind:
            psd_idx = self.psd.add_layer(
                supp_name, sx, sy, to_bgra(supp_psd), *supp_psd.size, 'norm', 255,
            )
            self.psd.layers[psd_idx].visible = True
            self.root.append(supp_group)
            self.routes.append('supplement')
            detail = f'パス {count_items} 個' if kind == 'trace' else '埋め込み画像 1 件'
            self.notes.append(f'{supp_name}：原寸合成 PNG との差分から不足分を補完（{detail}）')
            self.priority_warnings.append(
                f'{names}：未対応ストローク {total_omitted} 件の不足分を、原寸合成 PNG との差分から別レイヤー「{supp_name}」として SVG・PSD に推定補完しました。残る欠落や余分な部分を差分で確認してください。'
            )
            for _, name, _, _ in visible:
                self.supplemented.append((name, 'preview'))
        else:
            for _, name, _, _ in visible:
                self.unrecovered.append((name, 'svg-empty'))
            self.priority_warnings.append(
                f'{names}：未対応ストローク {total_omitted} 件の補完レイヤーを SVG へ書き出せませんでした。'
            )
        del supp_psd, supp_trace

    def build_summary(self):
        if self.unrecovered and self.supplemented:
            lead = '警告：未対応ストロークの一部は補完不可・一部は推定補完・差分要確認'
        elif self.unrecovered:
            lead = '警告：未対応ストロークが欠落（補完不可・変換メモを確認）'
        elif self.supplemented:
            lead = '注意：未対応ストロークを推定補完・差分要確認'
        else:
            lead = 'SVG・PSD・PNG 保存完了'
        if 'svg' in self.comparisons and 'psd' in self.comparisons:
            scores = (
                f"{_format_score_short('SVG', self.comparisons['svg'])}・"
                f"{_format_score_short('PSD', self.comparisons['psd'])}"
            )
            return f'{lead} ／ {scores}'
        return lead

    def save(self, stage, stem):
        self.add_tree(self.doc.roots, self.root)
        preview, _, _ = self.doc.preview_png()
        preview_image = None
        if preview:
            with Image.open(BytesIO(preview)) as saved:
                candidate = saved.convert('RGBA')
            del preview
            if candidate.size == self.size:
                preview_image = candidate
            else:
                del candidate

        self._resolve_omitted_from_preview(preview_image)
        self._native_mask = None

        if not self.routes:
            self.warnings.append('この原稿には変換できるパスがありませんでした。')
        if preview_image is not None:
            image = preview_image
        else:
            data, _ = self.psd.composite()
            image = Image.frombytes('RGBA', self.size, data, 'raw', 'BGRA')
            del data
            self.warnings.append('原寸の合成画像が保存されていないため、PNG はレイヤーから再合成しました。')
        dpi = self.doc.resolution
        image.save(stage / f'{stem}.png', dpi=(dpi, dpi) if dpi > 0 else None)
        self.psd.set_merged_image(to_bgra(image))
        if not self.psd.save(str(stage / f'{stem}.psd')):
            raise ConversionError('PSD の保存に失敗しました。')
        if 'native' in self.routes:
            self.warnings.append('PSD のベクター線は描画し直した画像です。元のブラシの形状・質感は PNG で確認できます。')
        svg = stage / f'{stem}.svg'
        ET.ElementTree(self.root).write(svg, encoding='utf-8', xml_declaration=True)

        if preview_image is not None:
            svg_bytes = resvg_py.svg_to_bytes(svg_string=svg.read_text(encoding='utf-8'))
            with Image.open(BytesIO(svg_bytes)) as rendered:
                svg_img = rendered.convert('RGBA')
            del svg_bytes
            svg_score = compare_images(preview_image, svg_img, stage / f'{stem}.svg.diff.png')
            del svg_img

            saved_psd = psdparse.PSDFile()
            if not saved_psd.load_bytes((stage / f'{stem}.psd').read_bytes()):
                raise ConversionError('保存したPSDを再確認できませんでした。')
            psd_bytes, _ = saved_psd.composite()
            psd_img = Image.frombytes('RGBA', self.size, psd_bytes, 'raw', 'BGRA')
            del psd_bytes
            psd_score = compare_images(preview_image, psd_img, stage / f'{stem}.psd.diff.png')
            del psd_img

            self.comparisons = {'svg': svg_score, 'psd': psd_score}


def convert(source):
    source = Path(source)
    if source.suffix.lower() != '.clip' or not source.is_file():
        raise ConversionError('クリスタの .clip ファイルを選んでください。')
    try:
        artwork = Artwork(source, read_vectors(source))
        with TemporaryDirectory(prefix='.clip-drop-', dir=source.parent) as temp:
            stage = Path(temp)
            artwork.save(stage, source.stem)
            dpi = artwork.doc.resolution
            size_line = f'{artwork.size[0]} × {artwork.size[1]} px'
            if dpi > 0:
                size_line += f'（{fmt(dpi)} dpi）'
            ordered_warnings = tuple(dict.fromkeys([*artwork.priority_warnings, *artwork.warnings]))
            lines = [source.name, size_line, '', *artwork.notes]
            if artwork.comparisons:
                lines.extend([
                    '',
                    '原寸プレビューとの比較',
                    _format_score_memo('SVG', artwork.comparisons['svg']),
                    _format_score_memo('PSD', artwork.comparisons['psd']),
                ])
            if ordered_warnings:
                lines.extend(['', '変換時の補足', *ordered_warnings])
            (stage / f'{source.stem}.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8-sig')
            for version in count(1):
                postfix = '' if version == 1 else f' ({version})'
                output = source.parent / f'{source.stem} - 変換結果{postfix}'
                if output.exists():
                    continue
                try:
                    stage.rename(output)
                except FileExistsError:
                    continue
                break
    except (ClipFormatError, sqlite3.DatabaseError, ET.ParseError, OSError, ValueError, RuntimeError) as error:
        raise ConversionError(str(error)) from error
    return ConversionResult(output, tuple(artwork.routes), ordered_warnings, artwork.build_summary())
