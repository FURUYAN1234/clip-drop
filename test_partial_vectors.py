"""Regression tests for partial vector loss detection, recovery, limits, and diff scoring."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from shutil import copy2
from struct import pack
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent / 'deps'))
import clipparse
import psdparse
import resvg_py

from clip_vectors import LayerOmission, VectorData, parse_strokes, read_vectors
from conversion import Artwork, ConversionError, convert
from diagnostics import compare_images


SAMPLES = Path(__file__).parent / 'samples'
SVG = '{http://www.w3.org/2000/svg}'


def make_partial_vector_clip(dest: Path) -> Path:
    """samples/vector.clip のコピーで 15201 バイト目の flags を & 0xf0 して 6→5 本にする。"""
    raw = bytearray((SAMPLES / 'vector.clip').read_bytes())
    raw[15201] &= 0xF0
    dest.write_bytes(raw)
    return dest


def count_dark_pixels(image: Image.Image) -> int:
    return image.convert('L').point(lambda x: 255 if x < 128 else 0).histogram()[255]


class PartialVectorConversionTests(TestCase):
    def test_structural_detection_distinguishes_approximation_from_omission(self):
        orig = read_vectors(SAMPLES / 'vector.clip')
        self.assertEqual(len(orig.strokes[5]), 6)
        self.assertEqual(orig.omitted, {})
        self.assertTrue(any('近似' in w for w in orig.warnings))

        with TemporaryDirectory() as folder:
            partial = make_partial_vector_clip(Path(folder) / 'partial.clip')
            parsed = read_vectors(partial)
            self.assertEqual(len(parsed.strokes[5]), 5)
            self.assertEqual(
                parsed.omitted,
                {5: LayerOmission(count=1, reasons=('未対応のストローク形式があります。',))},
            )

        # 未対応の曲線フラグ (curve=0x30) も構造的欠落としてカウントされる
        bad_curve = pack('>6I', 88, 72, 88, 88, 1, 0x31) + b'\x00' * (88 - 24 + 88)
        curve_result = parse_strokes(bad_curve)
        self.assertEqual(curve_result.paths, [])
        self.assertEqual(curve_result.omitted_count, 1)
        self.assertEqual(curve_result.omissions, ('未対応の曲線形式があります。',))
        self.assertEqual(curve_result.approximations, ())

    def test_partial_vector_recovers_missing_stroke_in_svg_and_psd_keeping_known_paths(self):
        with TemporaryDirectory() as folder:
            source = make_partial_vector_clip(Path(folder) / 'partial.clip')
            digest = sha256(source.read_bytes()).digest()

            result = convert(source)
            # 元ファイル不変
            self.assertEqual(sha256(source.read_bytes()).digest(), digest)
            self.assertEqual(result.routes, ('native', 'supplement'))

            # 原寸 PNG と DPI を維持
            doc = clipparse.ClipFile()
            self.assertTrue(doc.load(str(source)))
            expected_dpi = doc.resolution
            original = Image.open(BytesIO(doc.preview_png()[0])).convert('RGBA')
            del doc

            png_path = result.directory / 'partial.png'
            with Image.open(png_path) as saved_png:
                png = saved_png.convert('RGBA')
                saved_dpi = saved_png.info.get('dpi')
            self.assertEqual(png.size, original.size)
            self.assertEqual(png.tobytes(), original.tobytes())
            self.assertIsNotNone(saved_dpi)
            self.assertAlmostEqual(saved_dpi[0], expected_dpi, delta=0.5)

            # SVG: 既知 5 本のネイティブパスと別補完レイヤーが共存
            svg_path = result.directory / 'partial.svg'
            svg_text = svg_path.read_text(encoding='utf-8')
            root = ET.fromstring(svg_text)
            native_groups = [g for g in root.findall(f'.//{SVG}g') if g.get('data-route') == 'native']
            supp_groups = [g for g in root.findall(f'.//{SVG}g') if g.get('data-route') == 'supplement']
            self.assertEqual(len(native_groups), 1)
            self.assertEqual(len(native_groups[0].findall(f'.//{SVG}path')), 5)
            self.assertEqual(len(supp_groups), 1)
            self.assertTrue(
                supp_groups[0].findall(f'.//{SVG}path') or supp_groups[0].findall(f'.//{SVG}image')
            )

            # PSD: 既存レイヤーを残しつつ別補完レイヤーを追加
            psd = psdparse.PSDFile()
            self.assertTrue(psd.load_bytes((result.directory / 'partial.psd').read_bytes()))
            self.assertEqual(len(psd.layers), 3)
            self.assertIn('未対応ストローク補完', [layer.name for layer in psd.layers])

            # 黒画素の欠落 (11478) が SVG・PSD の双方で回復している
            with Image.open(BytesIO(resvg_py.svg_to_bytes(svg_string=svg_text))) as rendered:
                svg_img = rendered.convert('RGBA')
            comp, _ = psd.composite()
            psd_img = Image.frombytes('RGBA', original.size, comp, 'raw', 'BGRA')
            self.assertGreater(count_dark_pixels(svg_img), 28000)
            self.assertGreater(count_dark_pixels(psd_img), 28000)

            # 差分画像と比較スコアの確認
            svg_diff_path = result.directory / 'partial.svg.diff.png'
            psd_diff_path = result.directory / 'partial.psd.diff.png'
            self.assertTrue(svg_diff_path.is_file())
            self.assertTrue(psd_diff_path.is_file())
            svg_check = compare_images(original, svg_img, Path(folder) / 'check_svg.png')
            psd_check = compare_images(original, psd_img, Path(folder) / 'check_psd.png')
            self.assertGreater(svg_check['ink_iou'], 0.90)
            self.assertGreater(psd_check['ink_iou'], 0.95)

            # 変換メモと ConversionResult.summary（補完警告を先頭優先＋スコア出力）
            memo = (result.directory / 'partial.txt').read_text(encoding='utf-8-sig')
            self.assertIn('原寸プレビューとの比較', memo)
            self.assertIn('SVG 比較', memo)
            self.assertIn('PSD 比較', memo)
            self.assertIn('partial.svg.diff.png', memo)
            self.assertIn('partial.psd.diff.png', memo)
            self.assertIn('未対応ストローク補完', memo)

            self.assertTrue(result.summary.startswith('注意：未対応ストロークを推定補完・差分要確認'))
            self.assertIn('SVG一致', result.summary)
            self.assertIn('PSD一致', result.summary)

    def test_approximation_only_original_skips_supplement_and_records_scores(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'vector.clip'
            copy2(SAMPLES / 'vector.clip', source)
            result = convert(source)

            self.assertEqual(result.routes, ('native',))
            self.assertTrue((result.directory / 'vector.svg.diff.png').is_file())
            self.assertTrue((result.directory / 'vector.psd.diff.png').is_file())

            psd = psdparse.PSDFile()
            self.assertTrue(psd.load_bytes((result.directory / 'vector.psd').read_bytes()))
            self.assertEqual(len(psd.layers), 2)

            self.assertTrue(result.summary.startswith('SVG・PSD・PNG 保存完了'))
            self.assertIn('SVG一致', result.summary)
            self.assertIn('PSD一致', result.summary)

    def test_original_layer_pixels_preferred_when_available(self):
        with TemporaryDirectory() as folder:
            source = make_partial_vector_clip(Path(folder) / 'from_layer.clip')
            # 元レイヤー画素に既知パスにはない独立の赤い矩形を描く
            synthetic_layer = Image.new('RGBA', (1600, 1200), (0, 0, 0, 0))
            draw = ImageDraw.Draw(synthetic_layer)
            draw.rectangle((100, 100, 180, 180), fill=(220, 20, 20, 255))

            orig_get = Artwork.get_layer_image

            def patched_get(self_art, layer):
                if layer.main_id == 5:
                    return synthetic_layer.copy(), 0, 0
                return orig_get(self_art, layer)

            with patch.object(Artwork, 'get_layer_image', patched_get):
                result = convert(source)

            self.assertEqual(result.routes, ('native', 'supplement'))
            psd = psdparse.PSDFile()
            self.assertTrue(psd.load_bytes((result.directory / 'from_layer.psd').read_bytes()))
            names = [layer.name for layer in psd.layers]
            self.assertIn('レイヤー 2（未対応ストローク補完）', names)
            self.assertNotIn('未対応ストローク補完', names)

            root = ET.parse(result.directory / 'from_layer.svg').getroot()
            supp = root.find(f".//{SVG}g[@id='layer-5-supplement']")
            self.assertIsNotNone(supp)
            self.assertEqual(supp.get('data-route'), 'supplement')
            self.assertTrue(any('元レイヤー画像' in w for w in result.warnings))

    def test_unrecoverable_without_full_preview_warns_without_fabricating(self):
        for label, fake_preview in (
            ('missing', (b'', 0, 0)),
            ('thumbnail', self._png_bytes((160, 120))),
        ):
            with self.subTest(preview=label), TemporaryDirectory() as folder:
                source = make_partial_vector_clip(Path(folder) / 'no_preview.clip')
                real_clip = clipparse.ClipFile

                class NoPreviewClip(real_clip):
                    def preview_png(self_doc):
                        return fake_preview

                with patch('conversion.clipparse.ClipFile', NoPreviewClip):
                    result = convert(source)

                # 既知 5 本のパスは保持しつつ、根拠のない補完レイヤーは作らない
                self.assertEqual(result.routes, ('native',))
                psd = psdparse.PSDFile()
                self.assertTrue(psd.load_bytes((result.directory / 'no_preview.psd').read_bytes()))
                self.assertEqual(len(psd.layers), 2)
                self.assertFalse((result.directory / 'no_preview.svg.diff.png').exists())
                self.assertFalse((result.directory / 'no_preview.psd.diff.png').exists())

                self.assertTrue(result.summary.startswith('警告：未対応ストロークが欠落'))
                self.assertTrue(any('補完できませんでした' in w for w in result.warnings))

    def test_hidden_omitted_layer_without_pixels_warns_without_fabricating(self):
        with TemporaryDirectory() as folder:
            source = make_partial_vector_clip(Path(folder) / 'hidden.clip')
            real_clip = clipparse.ClipFile

            class HiddenVectorClip(real_clip):
                @property
                def layers(self_doc):
                    wrapped = []
                    for layer in super().layers:
                        if layer.main_id == 5:
                            wrapped.append(SimpleNamespace(
                                index=layer.index,
                                main_id=layer.main_id,
                                name_unicode=layer.name_unicode,
                                composite_raw=layer.composite_raw,
                                opacity=layer.opacity,
                                visible=False,
                                is_group=layer.is_group,
                                is_filter=layer.is_filter,
                                has_mask=layer.has_mask,
                                clipping=layer.clipping,
                                is_text=layer.is_text,
                                width=layer.width,
                                height=layer.height,
                                left=layer.left,
                                top=layer.top,
                                right=layer.right,
                                bottom=layer.bottom,
                            ))
                        else:
                            wrapped.append(layer)
                    return wrapped

            with patch('conversion.clipparse.ClipFile', HiddenVectorClip):
                result = convert(source)

            self.assertEqual(result.routes, ('native',))
            psd = psdparse.PSDFile()
            self.assertTrue(psd.load_bytes((result.directory / 'hidden.psd').read_bytes()))
            self.assertEqual(len(psd.layers), 2)
            self.assertTrue(result.summary.startswith('警告：未対応ストロークが欠落'))
            self.assertTrue(any('非表示レイヤー' in w and '補完できませんでした' in w for w in result.warnings))

    def test_blank_canvas_ink_iou_none_handled_gracefully(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'blank.clip'
            copy2(SAMPLES / 'vector.clip', source)

            def fake_compare(reference, actual, path):
                Image.new('RGB', (16, 16), 'white').save(path)
                return {
                    'ink_iou': None,
                    'changed_pixels': 0,
                    'lost_ink': 0,
                    'added_ink': 0,
                    'difference': Path(path).name,
                }

            with patch('conversion.compare_images', side_effect=fake_compare):
                result = convert(source)

            memo = (result.directory / 'blank.txt').read_text(encoding='utf-8-sig')
            self.assertIn('該当なし（線画なし）', memo)
            self.assertIn('変化画素 0 px', memo)
            self.assertIn('SVG線画なし（差分 0 px）', result.summary)
            self.assertIn('PSD線画なし（差分 0 px）', result.summary)

    def test_mixed_clip_partial_vector_keeps_raster_and_recovers_missing_stroke(self):
        with TemporaryDirectory() as folder:
            raw = bytearray((SAMPLES / 'mixed.clip').read_bytes())
            # mixed.clip の 2 本目ストロークの flags 下位を無効化 (2→1 本)
            raw[4064] &= 0xF0
            source = Path(folder) / 'mixed_partial.clip'
            source.write_bytes(raw)

            result = convert(source)
            self.assertEqual(result.routes, ('trace', 'native', 'supplement'))
            psd = psdparse.PSDFile()
            self.assertTrue(psd.load_bytes((result.directory / 'mixed_partial.psd').read_bytes()))
            names = [layer.name for layer in psd.layers]
            self.assertEqual(len(names), 4)
            self.assertIn('未対応ストローク補完', names)
            self.assertTrue(result.summary.startswith('注意：未対応ストロークを推定補完・差分要確認'))

    def test_all_strokes_omitted_recovers_from_preview(self):
        with TemporaryDirectory() as folder:
            raw = bytearray((SAMPLES / 'vector.clip').read_bytes())
            # vector.clip の全 6 本の flags 下位を無効化 (6→0 本)
            for offset in (11826, 14030, 15178, 17382, 18530, 19678):
                raw[offset + 23] &= 0xF0
            source = Path(folder) / 'all_omitted.clip'
            source.write_bytes(raw)

            result = convert(source)
            self.assertEqual(result.routes, ('supplement',))
            self.assertFalse(any('変換できるパスがありませんでした' in w for w in result.warnings))
            self.assertTrue(result.summary.startswith('注意：未対応ストロークを推定補完・差分要確認'))
            svg_text = (result.directory / 'all_omitted.svg').read_text(encoding='utf-8')
            with Image.open(BytesIO(resvg_py.svg_to_bytes(svg_string=svg_text))) as rendered:
                self.assertGreater(count_dark_pixels(rendered.convert('RGBA')), 28000)

    def test_clip_size_limit_extended_to_40m_pixels_and_dpi_preserved(self):
        class FakeDoc:
            def __init__(self, width, height, dpi=600.0):
                self.width = width
                self.height = height
                self.resolution = dpi
                self.layers = []
                self.roots = []
                self.error = ''

            def load(self, _path):
                return True

        empty_vec = VectorData({}, {}, [])

        # 4,000万画素（旧上限 2,400万画素超）を受け入れ、原寸を保持
        with patch('conversion.clipparse.ClipFile', lambda: FakeDoc(8000, 5000, dpi=600.0)):
            artwork = Artwork(Path('dummy.clip'), empty_vec)
            self.assertEqual(artwork.size, (8000, 5000))
            self.assertEqual(artwork.doc.resolution, 600.0)

        # 4,000万画素超は拒否
        with patch('conversion.clipparse.ClipFile', lambda: FakeDoc(8001, 5000)):
            with self.assertRaises(ConversionError):
                Artwork(Path('dummy.clip'), empty_vec)

        # 長辺 16,000px 超は拒否
        with patch('conversion.clipparse.ClipFile', lambda: FakeDoc(16001, 1000)):
            with self.assertRaises(ConversionError):
                Artwork(Path('dummy.clip'), empty_vec)

        # 高解像度 DPI が PNG と変換メモへ維持される
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'dpi600.clip'
            copy2(SAMPLES / 'vector.clip', source)
            real_clip = clipparse.ClipFile

            class HighDpiClip(real_clip):
                @property
                def resolution(self_doc):
                    return 600.0

            with patch('conversion.clipparse.ClipFile', HighDpiClip):
                result = convert(source)
            with Image.open(result.directory / 'dpi600.png') as saved:
                self.assertEqual(saved.size, (1600, 1200))
                self.assertAlmostEqual(saved.info['dpi'][0], 600.0, delta=0.5)
            memo = (result.directory / 'dpi600.txt').read_text(encoding='utf-8-sig')
            self.assertIn('600 dpi', memo)

    @staticmethod
    def _png_bytes(size):
        buf = BytesIO()
        Image.new('RGBA', size, (255, 255, 255, 255)).save(buf, format='PNG')
        return buf.getvalue(), size[0], size[1]


if __name__ == '__main__':
    main()
