"""region_editor.py の単体・GUI統合テスト（外部通信・ファイル保存なし）。"""
from __future__ import annotations

import copy
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

import region_editor as re_mod


def _make_sample_image(width: int = 800, height: int = 1200) -> Image.Image:
    return Image.new('RGBA', (width, height), (255, 255, 255, 255))


def _sample_rows(with_text: bool = False) -> list[dict]:
    rows = [
        {
            'id': 1,
            'x': 100,
            'y': 80,
            'w': 160,
            'h': 220,
            'box': [20, 24, 120, 172],
            'vertical': True,
        },
        {
            'id': 3,
            'x': 420,
            'y': 300,
            'w': 200,
            'h': 140,
            'box': [24, 18, 152, 104],
            'vertical': False,
        },
    ]
    if with_text:
        rows[0]['text'] = 'おはよう\n元気？'
        rows[1]['text'] = 'HELLO'
    return rows


class GeometryHelperTests(unittest.TestCase):
    def test_compute_default_box_is_always_valid(self):
        for w, h in ((1, 1), (2, 3), (5, 5), (6, 6), (20, 40), (300, 180)):
            with self.subTest(w=w, h=h):
                box = re_mod.compute_default_box(w, h)
                self.assertTrue(re_mod.is_valid_box(box, w, h), f'invalid box={box} for {(w, h)}')
                bx, by, bw, bh = box
                self.assertGreaterEqual(bx, 0)
                self.assertGreaterEqual(by, 0)
                self.assertGreaterEqual(bw, 1)
                self.assertGreaterEqual(bh, 1)
                self.assertLessEqual(bx + bw, w)
                self.assertLessEqual(by + bh, h)

    def test_clamp_rect_and_rect_from_points(self):
        self.assertEqual(re_mod.clamp_rect(-20, -10, 100, 80, 500, 400), (0, 0, 100, 80))
        self.assertEqual(re_mod.clamp_rect(480, 390, 100, 80, 500, 400), (400, 320, 100, 80))
        self.assertEqual(re_mod.clamp_rect(0, 0, 999, 999, 500, 400), (0, 0, 500, 400))

        # 右下から左上への逆方向ドラッグ・画面外はみ出しも正規化される
        self.assertEqual(re_mod.rect_from_points(120.4, 240.6, -10.0, 50.2, 500, 400), (0, 50, 121, 191))
        self.assertIsNone(re_mod.rect_from_points(-30, -20, -5, -1, 500, 400))

    def test_resize_rect_by_handle_clamps_to_image_and_min_size(self):
        orig = (100, 100, 120, 80)
        self.assertEqual(re_mod.resize_rect_by_handle(orig, 'nw', -150, -150, 400, 300), (0, 0, 220, 180))
        self.assertEqual(re_mod.resize_rect_by_handle(orig, 'se', 500, 500, 400, 300), (100, 100, 300, 200))
        # 反転するほど縮めても最小幅・最小高さを下回らない
        nw_shrunk = re_mod.resize_rect_by_handle(orig, 'nw', 500, 500, 400, 300, min_size=6)
        self.assertEqual(nw_shrunk[2], 6)
        self.assertEqual(nw_shrunk[3], 6)


class RegionEditorModelTests(unittest.TestCase):
    def test_input_rows_not_mutated_and_ids_preserved_when_untouched(self):
        raw = _sample_rows(with_text=False)
        raw[0]['extra_meta'] = {'keep': 1}
        snapshot = copy.deepcopy(raw)

        model = re_mod.RegionEditorModel((800, 1200), raw, stage='regions')
        model.toggle_exclude(0)
        model.toggle_exclude(0)
        model.add_region(20, 20, 100, 120)
        model.update_rect(1, 400, 280, 220, 160)
        exported = model.export_rows()

        # 元データ破壊なし
        self.assertEqual(raw, snapshot)
        # 戻り値を改変してもモデル内部へ波及しない
        exported[0]['box'][0] = 999
        self.assertEqual(model.export_rows()[0]['box'], [20, 24, 120, 172])

        # 未変更の候補 #1 は元の id / box / extra_meta を保持し manual は付与しない
        first = model.export_rows()[0]
        self.assertEqual(first['id'], 1)
        self.assertEqual(first['box'], [20, 24, 120, 172])
        self.assertEqual(first['extra_meta'], {'keep': 1})
        self.assertNotIn('manual', first)

    def test_exclude_restore_and_all_excluded_returns_empty_list(self):
        model = re_mod.RegionEditorModel((800, 1200), _sample_rows(), stage='regions')
        self.assertEqual(model.active_count, 2)
        self.assertEqual(model.excluded_count, 0)

        self.assertTrue(model.toggle_exclude(0))
        self.assertEqual([r['id'] for r in model.export_rows()], [3])

        self.assertTrue(model.toggle_exclude(1))
        self.assertEqual(model.export_rows(), [])

        # 復帰すると元のID・矩形・boxで戻る
        self.assertFalse(model.toggle_exclude(0))
        restored = model.export_rows()
        self.assertEqual(len(restored), 1)
        self.assertEqual(restored[0]['id'], 1)
        self.assertNotIn('manual', restored[0])

    def test_add_and_reshape_assign_unique_positive_id_manual_true_and_valid_box(self):
        raw = _sample_rows()  # ids = 1, 3
        model = re_mod.RegionEditorModel((800, 1200), raw, stage='regions')

        # 既存 #3 を除外しても、以降のID採番は既存ID (1, 3) と重複しない
        model.toggle_exclude(1)
        idx = model.add_region(50, 500, 120, 180)
        added = model.items[idx]['data']
        self.assertIs(type(added['id']), int)
        self.assertGreater(added['id'], 3)
        self.assertTrue(added['manual'])
        self.assertTrue(added['vertical'])
        self.assertTrue(re_mod.is_valid_box(added['box'], added['w'], added['h']))
        self.assertNotIn('text', added)

        # 同一矩形の update_rect は無変更（id や manual を汚さない）
        self.assertFalse(model.update_rect(0, 100, 80, 160, 220))
        self.assertEqual(model.items[0]['data']['id'], 1)
        self.assertNotIn('manual', model.items[0]['data'])

        # 形状変更時は重複しない正整数 id, manual=True, 適正 box
        self.assertTrue(model.update_rect(0, 110, 90, 150, 210))
        reshaped = model.items[0]['data']
        self.assertIs(type(reshaped['id']), int)
        self.assertGreater(reshaped['id'], 0)
        self.assertNotIn(reshaped['id'], {1, 3, added['id']})
        self.assertTrue(reshaped['manual'])
        self.assertTrue(re_mod.is_valid_box(reshaped['box'], reshaped['w'], reshaped['h']))

    def test_split_region_lr_and_tb_and_undo_redo_reset(self):
        model = re_mod.RegionEditorModel((800, 1200), _sample_rows(), stage='regions')

        # 縦書き領域 #1 (x=100, w=160) を左右分割 -> 右半分が先、左半分が後
        i1, i2 = model.split_region(0, direction='lr')
        r1 = model.items[i1]['data']
        r2 = model.items[i2]['data']
        self.assertEqual((r1['x'], r1['y'], r1['w'], r1['h']), (180, 80, 80, 220))
        self.assertEqual((r2['x'], r2['y'], r2['w'], r2['h']), (100, 80, 80, 220))
        self.assertTrue(r1['manual'])
        self.assertTrue(r2['manual'])
        self.assertNotIn(r1['id'], {1, 3})
        self.assertNotIn(r2['id'], {1, 3, r1['id']})
        self.assertTrue(re_mod.is_valid_box(r1['box'], r1['w'], r1['h']))
        self.assertTrue(re_mod.is_valid_box(r2['box'], r2['w'], r2['h']))

        # 上下分割
        j1, j2 = model.split_region(i1, direction='tb')
        t1 = model.items[j1]['data']
        t2 = model.items[j2]['data']
        self.assertEqual((t1['x'], t1['y'], t1['w'], t1['h']), (180, 80, 80, 110))
        self.assertEqual((t2['x'], t2['y'], t2['w'], t2['h']), (180, 190, 80, 110))
        all_ids = [item['data']['id'] for item in model.items]
        self.assertEqual(len(all_ids), len(set(all_ids)))

        # 戻す・やり直し・初期に戻す
        self.assertTrue(model.undo())
        self.assertEqual(len(model.items), 3)
        self.assertTrue(model.redo())
        self.assertEqual(len(model.items), 4)
        self.assertTrue(model.reset())
        self.assertEqual([r['id'] for r in model.export_rows()], [1, 3])
        # 初期に戻した後でも戻すで直前の分割状態へ戻せる
        self.assertTrue(model.undo())
        self.assertEqual(len(model.items), 4)

        # 戻した後に新規追加しても過去に発行したIDとは絶対に重複しない
        used_before = {1, 3, r1['id'], r2['id'], t1['id'], t2['id']}
        model.reset()
        added_idx = model.add_region(10, 10, 50, 50)
        self.assertNotIn(model.items[added_idx]['data']['id'], used_before)

    def test_split_rejects_too_small_region(self):
        model = re_mod.RegionEditorModel(
            (100, 100),
            [{'id': 1, 'x': 10, 'y': 10, 'w': 3, 'h': 3, 'box': [0, 0, 3, 3], 'vertical': True}],
            stage='regions',
        )
        with self.assertRaises(ValueError):
            model.split_region(0, direction='lr')
        with self.assertRaises(ValueError):
            model.split_region(0, direction='tb')

    def test_text_stage_edit_preserves_id_and_allows_manual_addition_with_text(self):
        raw = _sample_rows(with_text=True)
        raw_copy = copy.deepcopy(raw)
        model = re_mod.RegionEditorModel((800, 1200), raw, stage='text')

        # 台詞修正・縦横変更は形状を変えないため id / box / manual を維持する
        self.assertTrue(model.set_text(0, '修正した\r\n台詞です'))
        self.assertTrue(model.set_vertical(0, False))
        self.assertTrue(model.toggle_exclude(1))

        # stage='text' での追加分にも台詞入力できる
        new_idx = model.add_region(20, 600, 180, 90)
        self.assertTrue(model.set_text(new_idx, '追加した台詞'))

        exported = model.export_rows()
        self.assertEqual(raw, raw_copy)
        self.assertEqual(len(exported), 2)

        self.assertEqual(exported[0]['id'], 1)
        self.assertEqual(exported[0]['text'], '修正した\n台詞です')
        self.assertFalse(exported[0]['vertical'])
        self.assertEqual(exported[0]['box'], [20, 24, 120, 172])
        self.assertNotIn('manual', exported[0])

        self.assertGreater(exported[1]['id'], 3)
        self.assertTrue(exported[1]['manual'])
        self.assertEqual(exported[1]['text'], '追加した台詞')
        self.assertFalse(exported[1]['vertical'])
        self.assertTrue(re_mod.is_valid_box(exported[1]['box'], exported[1]['w'], exported[1]['h']))

    def test_hit_test_prefers_smaller_overlapping_region(self):
        rows = [
            {'id': 1, 'x': 0, 'y': 0, 'w': 300, 'h': 300, 'box': [10, 10, 280, 280], 'vertical': True},
            {'id': 2, 'x': 100, 'y': 100, 'w': 60, 'h': 60, 'box': [6, 6, 48, 48], 'vertical': True},
        ]
        model = re_mod.RegionEditorModel((400, 400), rows, stage='regions')
        self.assertEqual(model.hit_test(120, 120), 1)
        self.assertEqual(model.hit_test(20, 20), 0)
        self.assertIsNone(model.hit_test(350, 350))

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            re_mod.RegionEditorModel((800, 1200), [], stage='invalid')
        with self.assertRaises(ValueError):
            re_mod.RegionEditorModel((0, 100), [], stage='regions')
        with self.assertRaises(ValueError):
            re_mod.edit_regions(None, _make_sample_image(), [], stage='invalid')
        with self.assertRaises(TypeError):
            re_mod.edit_regions(None, 'not-an-image', [], stage='regions')


class RegionEditorDialogTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()

    def tearDown(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _event(self, dlg: re_mod.RegionEditorDialog, img_x: float, img_y: float):
        # canvas のスクロール位置を考慮してイベント座標へ変換する
        cx = img_x * dlg.zoom - dlg.canvas.canvasx(0)
        cy = img_y * dlg.zoom - dlg.canvas.canvasy(0)
        return SimpleNamespace(x=cx, y=cy, delta=0)

    def test_regions_dialog_canvas_interactions_zoom_and_confirm(self):
        img = _make_sample_image(1200, 1800)
        raw = _sample_rows(with_text=False)
        raw_before = copy.deepcopy(raw)

        dlg = re_mod.RegionEditorDialog(self.root, img, raw, stage='regions')
        self.addCleanup(lambda: dlg.cancel() if not dlg.closed else None)
        self.root.update_idletasks()

        # 既存配色・日本語タイトルの確認
        self.assertEqual(dlg.window.cget('background'), re_mod.PAPER)
        self.assertEqual(dlg.confirm_btn.cget('background'), re_mod.ACCENT)
        self.assertIn('吹き出し候補', dlg.window.title())
        self.assertIsNone(dlg.text_widget)

        # ズーム拡大縮小・100%・スクロール領域
        dlg.set_zoom(1.0)
        self.assertEqual(dlg.zoom_var.get(), '100%')
        dlg.zoom_in()
        self.assertGreater(dlg.zoom, 1.0)
        dlg.zoom_out()
        self.assertAlmostEqual(dlg.zoom, 1.0)
        self.assertEqual(dlg.canvas.cget('scrollregion'), '0 0 1200 1800')

        # 1) クリック除外/復帰モードで #1 をクリック除外
        dlg.set_mode(re_mod.MODE_TOGGLE)
        ev_click = self._event(dlg, 150, 150)
        dlg._on_canvas_press(ev_click)
        dlg._on_canvas_release(ev_click)
        self.assertTrue(dlg.model.items[0]['excluded'])

        # もう一度クリックして復帰
        dlg._on_canvas_press(ev_click)
        dlg._on_canvas_release(ev_click)
        self.assertFalse(dlg.model.items[0]['excluded'])

        # 2) ドラッグ追加モードで新規枠を作成
        dlg.set_mode(re_mod.MODE_ADD)
        dlg._on_canvas_press(self._event(dlg, 50, 700))
        dlg._on_canvas_drag(self._event(dlg, 210, 900))
        dlg._on_canvas_release(self._event(dlg, 210, 900))
        self.assertEqual(len(dlg.model.items), 3)
        added = dlg.model.items[2]['data']
        self.assertTrue(added['manual'])
        self.assertGreater(added['id'], 3)
        self.assertEqual((added['x'], added['y'], added['w'], added['h']), (50, 700, 160, 200))

        # 3) キャンバス上のハンドルドラッグでリサイズ調整
        dlg.set_mode(re_mod.MODE_SELECT)
        dlg.model.select(0)
        dlg._refresh_all()
        # #1 は (100, 80, 160, 220) -> SEハンドルは (260, 300)
        dlg._on_canvas_press(self._event(dlg, 260, 300))
        dlg._on_canvas_drag(self._event(dlg, 280, 330))
        dlg._on_canvas_release(self._event(dlg, 280, 330))
        resized = dlg.model.items[0]['data']
        self.assertTrue(resized['manual'])
        self.assertNotEqual(resized['id'], 1)
        self.assertEqual((resized['x'], resized['y'], resized['w'], resized['h']), (100, 80, 180, 250))

        # 4) 選択領域の数値調整と分割
        dlg.model.select(1)
        dlg._refresh_all()
        dlg.x_var.set('410')
        dlg.y_var.set('310')
        dlg.w_var.set('220')
        dlg.h_var.set('150')
        dlg.apply_rect_inputs()
        self.assertTrue(dlg.model.items[1]['data']['manual'])
        self.assertNotEqual(dlg.model.items[1]['data']['id'], 3)

        dlg.split_selected('lr')
        self.assertEqual(len(dlg.model.items), 4)

        # 戻すで分割前の 3 件に戻る
        dlg.undo()
        self.assertEqual(len(dlg.model.items), 3)

        # 確定して戻り値を検証
        dlg.confirm()
        self.assertTrue(dlg.closed)
        self.assertIsNotNone(dlg.result)
        self.assertEqual(len(dlg.result), 3)
        ids = [r['id'] for r in dlg.result]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(type(i) is int and i > 0 for i in ids))
        self.assertEqual(raw, raw_before)

    def test_empty_rows_in_text_stage_allows_adding_and_typing(self):
        img = Image.new('LA', (600, 800), (255, 255))
        dlg = re_mod.RegionEditorDialog(self.root, img, [], stage='text')
        self.addCleanup(lambda: dlg.cancel() if not dlg.closed else None)
        self.root.update_idletasks()
        dlg.set_zoom(1.0)

        self.assertEqual(str(dlg.text_widget.cget('state')), 'disabled')
        dlg.set_mode(re_mod.MODE_ADD)
        dlg._on_canvas_press(self._event(dlg, 40, 60))
        dlg._on_canvas_drag(self._event(dlg, 160, 220))
        dlg._on_canvas_release(self._event(dlg, 160, 220))

        self.assertEqual(str(dlg.text_widget.cget('state')), 'normal')
        dlg.text_widget.insert('1.0', '空から追加')
        dlg.confirm()
        self.assertEqual(len(dlg.result), 1)
        self.assertEqual(dlg.result[0]['id'], 1)
        self.assertTrue(dlg.result[0]['manual'])
        self.assertEqual(dlg.result[0]['text'], '空から追加')

    def test_invalid_line_keeps_dialog_and_unsubmitted_edits(self):
        dlg = re_mod.RegionEditorDialog(self.root, _make_sample_image(800, 1000),
                                        _sample_rows(with_text=True), stage='text')
        self.addCleanup(lambda: dlg.cancel() if not dlg.closed else None)
        self.root.update_idletasks()
        dlg.text_widget.delete('1.0', 'end')
        dlg.text_widget.insert('1.0', 'ここから\n\n続き')
        dlg.confirm_btn.invoke()
        self.assertTrue(dlg.window.winfo_exists())
        self.assertIn('空行', dlg.status_var.get())
        self.assertEqual(dlg.text_widget.get('1.0', 'end-1c'), 'ここから\n\n続き')
        dlg.text_widget.delete('2.0', '3.0')
        dlg.confirm_btn.invoke()
        self.assertTrue(dlg.closed)
        self.assertEqual(dlg.result[0]['text'], 'ここから\n続き')

    def test_text_dialog_edits_text_vertical_exclude_and_added_region(self):
        img = _make_sample_image(800, 1000)
        raw = _sample_rows(with_text=True)
        raw_before = copy.deepcopy(raw)

        dlg = re_mod.RegionEditorDialog(self.root, img, raw, stage='text')
        self.addCleanup(lambda: dlg.cancel() if not dlg.closed else None)
        self.root.update_idletasks()
        dlg.set_zoom(1.0)

        self.assertIsNotNone(dlg.text_widget)
        self.assertEqual(dlg.text_widget.get('1.0', 'end-1c'), 'おはよう\n元気？')

        # 台詞修正 + 横書き変更（フォーカスを外さずに別操作へ移っても反映される）
        dlg.text_widget.delete('1.0', 'end')
        dlg.text_widget.insert('1.0', 'こんばんは\nおつかれさま')
        dlg.vertical_var.set(False)
        dlg._on_vertical_changed()

        # 2件目を除外
        dlg.model.select(1)
        dlg._refresh_all()
        dlg.toggle_selected_exclude()

        # 新規枠を追加してそのまま台詞入力 -> 即確定でフラッシュされる
        dlg.set_mode(re_mod.MODE_ADD)
        dlg._on_canvas_press(self._event(dlg, 30, 600))
        dlg._on_canvas_drag(self._event(dlg, 150, 760))
        dlg._on_canvas_release(self._event(dlg, 150, 760))
        dlg.text_widget.delete('1.0', 'end')
        dlg.text_widget.insert('1.0', '新規セリフ')

        dlg.confirm()
        self.assertEqual(raw, raw_before)
        self.assertIsNotNone(dlg.result)
        self.assertEqual(len(dlg.result), 2)
        self.assertEqual(dlg.result[0]['id'], 1)
        self.assertEqual(dlg.result[0]['text'], 'こんばんは\nおつかれさま')
        self.assertFalse(dlg.result[0]['vertical'])
        self.assertEqual(dlg.result[1]['text'], '新規セリフ')
        self.assertTrue(dlg.result[1]['manual'])
        self.assertTrue(re_mod.is_valid_box(dlg.result[1]['box'], dlg.result[1]['w'], dlg.result[1]['h']))

    def test_small_windows_screen_geometry_fits_within_display(self):
        img = _make_sample_image(1600, 2400)
        with (
            patch.object(tk.Toplevel, 'winfo_screenwidth', return_value=1024),
            patch.object(tk.Toplevel, 'winfo_screenheight', return_value=600),
        ):
            dlg = re_mod.RegionEditorDialog(self.root, img, _sample_rows(), stage='regions')
            self.addCleanup(lambda: dlg.cancel() if not dlg.closed else None)
            self.root.update_idletasks()
            geom = dlg.window.geometry().split('+')[0]
            w_str, h_str = geom.split('x')
            self.assertLessEqual(int(w_str), 1024)
            self.assertLessEqual(int(h_str), 600)
            self.assertTrue(dlg.confirm_btn.winfo_ismapped() or dlg.confirm_btn.winfo_manager() == 'pack')
            self.assertEqual(dlg.cancel_btn.winfo_manager(), 'pack')

    def test_edit_regions_modal_confirm_and_cancel_return_values(self):
        img = _make_sample_image(600, 800)
        raw = _sample_rows(with_text=False)
        raw_before = copy.deepcopy(raw)

        # 確定パターン
        def auto_confirm():
            for child in self.root.winfo_children():
                if isinstance(child, tk.Toplevel):
                    # confirm ボタンをクリック実行
                    for widget in _walk_widgets(child):
                        if isinstance(widget, tk.Button) and '確定' in str(widget.cget('text')):
                            widget.invoke()
                            return

        self.root.after(40, auto_confirm)
        confirmed = re_mod.edit_regions(self.root, img, raw, stage='regions')
        self.assertIsNotNone(confirmed)
        self.assertEqual([r['id'] for r in confirmed], [1, 3])
        self.assertEqual(raw, raw_before)

        # 中止パターン（None を返す）
        def auto_cancel():
            for child in self.root.winfo_children():
                if isinstance(child, tk.Toplevel):
                    for widget in _walk_widgets(child):
                        if isinstance(widget, tk.Button) and str(widget.cget('text')) == '中止':
                            widget.invoke()
                            return

        self.root.after(40, auto_cancel)
        cancelled = re_mod.edit_regions(self.root, img, raw, stage='text')
        self.assertIsNone(cancelled)
        self.assertEqual(raw, raw_before)


def _walk_widgets(root):
    yield root
    for child in root.winfo_children():
        yield from _walk_widgets(child)


if __name__ == '__main__':
    unittest.main()
