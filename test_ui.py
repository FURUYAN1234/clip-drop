"""Mock-based UI and queue tests for CLIP Drop v1.0.4 (no GUI/network)."""
from dataclasses import dataclass
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from threading import Event, Lock
import sys
import time
import types
from unittest import TestCase, main


APP_PATH = Path(__file__).resolve().parent / 'CLIP Drop.pyw'


class FakeVar:
    def __init__(self, value=None):
        self._value = value
        self._traces = []

    def get(self):
        return self._value

    def set(self, value):
        self._value = value
        for cb in list(self._traces):
            cb('', '', 'write')

    def trace_add(self, _mode, callback):
        self._traces.append(callback)
        return str(len(self._traces))


class FakeTkBridge:
    @staticmethod
    def splitlist(data):
        if isinstance(data, (list, tuple)):
            return tuple(data)
        return tuple(str(data).split())


class FakeWidget:
    def __init__(self, master=None, **kwargs):
        self.master = master
        self.config = dict(kwargs)
        self.bindings = {}
        self.dnd_bindings = {}
        self.dnd_targets = []
        self.destroyed = False
        self.packed = False
        self.pack_kwargs = {}
        self._after_seq = 0
        self.scheduled = {}
        self.tk = FakeTkBridge()
        self.screen_w = 1366
        self.screen_h = 768
        self.geometry_value = None
        self.minsize_value = None
        self.title_value = None

    def configure(self, **kwargs):
        self.config.update(kwargs)

    config_get = lambda self, key, default=None: self.config.get(key, default)

    def pack(self, **kwargs):
        self.packed = True
        self.pack_kwargs = dict(kwargs)
        return None

    def pack_forget(self):
        self.packed = False
        return None

    def bind(self, event, callback, add=None):
        self.bindings[event] = callback

    def drop_target_register(self, target):
        self.dnd_targets.append(target)

    def dnd_bind(self, event, callback):
        self.dnd_bindings[event] = callback

    def title(self, text):
        self.title_value = text

    def geometry(self, spec):
        self.geometry_value = spec

    def minsize(self, w, h):
        self.minsize_value = (w, h)

    def resizable(self, _w, _h):
        return None

    def transient(self, _parent):
        return None

    def protocol(self, _name, callback):
        self.bindings[_name] = callback

    def winfo_screenwidth(self):
        return self.screen_w

    def winfo_screenheight(self):
        return self.screen_h

    def after(self, delay_ms, callback):
        self._after_seq += 1
        token = f'after-{self._after_seq}'
        self.scheduled[token] = (delay_ms, callback)
        return token

    def after_cancel(self, token):
        self.scheduled.pop(token, None)

    def run_scheduled(self, max_steps=20):
        steps = 0
        while self.scheduled and steps < max_steps:
            token = next(iter(self.scheduled))
            _, cb = self.scheduled.pop(token)
            cb()
            steps += 1

    def deiconify(self):
        return None

    def lift(self):
        return None

    def focus_set(self):
        return None

    def destroy(self):
        self.destroyed = True
        self.scheduled.clear()


@dataclass(frozen=True)
class FakePageResult:
    directory: Path
    summary: str


@dataclass(frozen=True)
class FakeClipResult:
    directory: Path
    routes: tuple = ('native',)
    warnings: tuple = ()


def load_clip_drop(convert_fn, convert_page_fn, verify_key_fn, filedialog_mock=None):
    fake_tk = types.ModuleType('tkinter')
    fake_tk.TclError = RuntimeError
    fake_tk.BooleanVar = lambda value=False: FakeVar(bool(value))
    fake_tk.StringVar = lambda value='': FakeVar(str(value))
    fake_tk.Frame = FakeWidget
    fake_tk.Label = FakeWidget
    fake_tk.Button = FakeWidget
    fake_tk.Checkbutton = FakeWidget
    fake_tk.Radiobutton = FakeWidget
    fake_tk.Entry = FakeWidget
    fake_tk.Toplevel = FakeWidget

    fake_filedialog = types.ModuleType('tkinter.filedialog')
    fake_filedialog.askopenfilenames = filedialog_mock or (lambda **_kw: ())
    fake_messagebox = types.ModuleType('tkinter.messagebox')
    fake_messagebox.showerror = lambda *_a, **_kw: None
    fake_tk.filedialog = fake_filedialog
    fake_messagebox.askyesno = lambda *a, **kw: False
    fake_tk.messagebox = fake_messagebox

    fake_dnd = types.ModuleType('tkinterdnd2')
    fake_dnd.DND_FILES = 'DND_FILES'
    fake_dnd.TkinterDnD = types.SimpleNamespace(Tk=FakeWidget)

    fake_conversion = types.ModuleType('conversion')
    fake_conversion.convert = convert_fn

    fake_manga = types.ModuleType('manga')
    fake_manga.convert_page = convert_page_fn
    fake_manga.verify_key = verify_key_fn

    saved = {}
    injected = {
        'tkinter': fake_tk,
        'tkinter.filedialog': fake_filedialog,
        'tkinter.messagebox': fake_messagebox,
        'tkinterdnd2': fake_dnd,
        'conversion': fake_conversion,
        'manga': fake_manga,
    }
    for name, module in injected.items():
        saved[name] = sys.modules.get(name)
        sys.modules[name] = module

    try:
        loader = SourceFileLoader('clip_drop_ui_under_test', str(APP_PATH))
        spec = spec_from_loader(loader.name, loader)
        mod = module_from_spec(spec)
        loader.exec_module(mod)
        return mod
    finally:
        for name, original in saved.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original


def wait_until(predicate, app, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.drain_events()
        if predicate():
            return True
        time.sleep(0.01)
    app.drain_events()
    return predicate()


class ClipDropUiTests(TestCase):
    def test_layout_guidance_follows_image_settings(self):
        mod = load_clip_drop(lambda p: None, lambda *a: None, lambda _: 'OpenAI')
        app = mod.DropWindow()
        app.on_api_connected('OpenAI', 'test-connection')
        self.assertEqual(app.layout_var.get(), 'materials')
        self.assertIn('そのまま', app.layout_hint.config['text'])
        self.assertNotIn('送信前', app.drop_subtitle.config['text'])
        app.review_var.set(True)
        app.review_check.config['command']()
        self.assertIn('送信前', app.drop_subtitle.config['text'])
        app.review_var.set(False)
        app.review_check.config['command']()
        self.assertNotIn('送信前', app.drop_subtitle.config['text'])
        for button, key, expected in zip(app.layout_buttons, ('materials','panels','flat'),
                                        ('主線','読み順','吹き出し')):
            app.layout_var.set(key)
            button.config['command']()
            self.assertIn(expected, app.layout_hint.config['text'])
            self.assertNotIn('従来方式', button.config['text'])
        for key, var in app.format_vars.items():
            var.set(key == 'tiff')
        app.on_format_toggle('tiff')
        self.assertIn('統合', app.layout_hint.config['text'])
        self.assertTrue(all(b.config['state'] == 'disabled' for b in app.layout_buttons))
        app.format_vars['psd'].set(True)
        app.on_format_toggle('psd')
        self.assertIn('吹き出し', app.layout_hint.config['text'])
        self.assertEqual(app.layout_var.get(), 'flat')

    def test_startup_version_auto_dialog_full_lock_and_no_gemini_or_offline_toggle(self):
        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            lambda _k: 'OpenAI',
        )
        self.assertEqual(mod.APP_VERSION, 'v1.0.4')
        self.assertEqual(mod.APP_TITLE, 'CLIP Drop v1.0.4')
        self.assertEqual(mod.VALID_PROVIDERS, frozenset({'OpenAI'}))

        app = mod.DropWindow()

        # 初回起動時にOpenAI APIキー設定窓が自動で開く
        self.assertIsNotNone(app.key_dialog)
        self.assertFalse(app.key_dialog.closed)
        self.assertFalse(app.is_api_connected())

        # APIなし選択（AI解析チェック）は廃止されている
        self.assertFalse(hasattr(app, 'use_ai_var'))
        self.assertFalse(hasattr(app, 'ai_check'))

        # 設定再開ボタン（APIキー設定…）以外は全機能ロック
        self.assertEqual(app.change_key_btn.config['state'], 'normal')
        self.assertEqual(app.change_key_btn.config['text'], 'APIキー設定…')
        self.assertEqual(app.disconnect_btn.config['state'], 'disabled')
        self.assertEqual(app.select_btn.config['state'], 'disabled')
        self.assertEqual(app.manual_btn.config['state'], 'disabled')
        self.assertEqual(app.folder.config['state'], 'disabled')
        self.assertEqual(app.error.config['state'], 'disabled')
        self.assertEqual(app.update_btn.config['state'], 'disabled')
        self.assertEqual(app.mcp_connect_btn.config['state'], 'disabled')
        self.assertEqual(app.mcp_disconnect_btn.config['state'], 'disabled')
        for cb in app.format_checks.values():
            self.assertEqual(cb.config['state'], 'disabled')

        # 3つのツールボタンが同一行に並んでいること
        self.assertEqual(app.update_btn.config['text'], '更新を確認')
        self.assertEqual(app.mcp_connect_btn.config['text'], 'MCP接続')
        self.assertEqual(app.mcp_disconnect_btn.config['text'], 'MCP切断')
        self.assertIs(app.update_btn.master, app.mcp_connect_btn.master)
        self.assertIs(app.mcp_connect_btn.master, app.mcp_disconnect_btn.master)

        # Gemini 表記がUI文言に残っていないこと
        texts = [
            app.tagline.config['text'],
            app.connection_badge.config['text'],
            app.ai_mode_badge.config['text'],
            app.ai_notice.config['text'],
            app.drop_subtitle.config['text'],
            app.format_spec_note.config['text'],
            app.clip_note.config['text'],
            app.status.config['text'],
            app.key_dialog.fee_label.config['text'],
            app.key_dialog.detect_hint.config['text'],
            app.key_dialog.status_label.config['text'],
        ]
        for text in texts:
            self.assertNotIn('Gemini', text)
            self.assertNotIn('Google', text)
            self.assertNotIn('AIza', text)

        # 縦768px画面で収まる初期サイズ
        width, height = (int(v) for v in app.root.geometry_value.split('x'))
        self.assertLessEqual(height, 660)
        self.assertLessEqual(width, 700)
        self.assertGreaterEqual(width, 500)

        # API窓を閉じてもロックは維持され、APIキー設定ボタンからいつでも開き直せる
        app.key_dialog.close()
        self.assertIsNone(app.key_dialog)
        self.assertEqual(app.select_btn.config['state'], 'disabled')
        reopened = app.open_api_dialog()
        self.assertIsNotNone(reopened)
        self.assertIs(app.open_api_dialog(), reopened)

    def test_lock_cannot_be_bypassed_by_dnd_select_cli_clip_or_tiff_and_connect_never_autosends(self):
        page_calls = []
        clip_calls = []
        filedialog_calls = []

        def fake_ask(**kwargs):
            filedialog_calls.append(kwargs)
            return ('picked.png',)

        mod = load_clip_drop(
            lambda p: (clip_calls.append(p), FakeClipResult(Path(p).parent))[1],
            lambda p, *a: (page_calls.append((p, *a)), FakePageResult(Path('.'), 'ok'))[1],
            lambda _k: 'OpenAI',
            filedialog_mock=fake_ask,
        )
        app = mod.DropWindow()
        app.key_dialog.close()

        # 未接続時はフォーマット切替・select・hover・drop・CLI引数（PNG/.clip/TIFF単独すべて）を拒否
        app.format_vars['psd'].set(False)
        app.format_vars['clip'].set(False)
        app.format_vars['tiff'].set(True)
        app.on_format_toggle('tiff')  # ロック中は無視される

        self.assertEqual(app.hover(None), 'none')
        app.select()
        self.assertEqual(filedialog_calls, [])

        fake_event = types.SimpleNamespace(data=['page.png', 'legacy.clip', 'flat.tiff'])
        self.assertEqual(app.drop(fake_event), 'none')
        app.enqueue(['cli_arg.png', 'cli_arg.clip'])
        self.assertEqual(app.active, 0)
        self.assertEqual(page_calls, [])
        self.assertEqual(clip_calls, [])
        self.assertIsNotNone(app.key_dialog)

        # OpenAI接続しても、ブロックされた過去ファイルが勝手に送信・変換されることはない
        app.on_api_connected('OpenAI', 'sk-valid-key-1234567890')
        app.key_dialog.close()
        time.sleep(0.05)
        app.drain_events()
        self.assertEqual(app.active, 0)
        self.assertEqual(page_calls, [])
        self.assertEqual(clip_calls, [])

        # 接続後は全解放（更新・MCP接続が有効、MCP切断が無効）
        self.assertEqual(app.update_btn.config['state'], 'normal')
        self.assertEqual(app.mcp_connect_btn.config['state'], 'normal')
        self.assertEqual(app.mcp_disconnect_btn.config['state'], 'disabled')
        self.assertEqual(app.select_btn.config['state'], 'normal')
        self.assertEqual(app.manual_btn.config['state'], 'normal')
        self.assertEqual(app.disconnect_btn.config['state'], 'normal')
        self.assertEqual(app.change_key_btn.config['text'], 'APIキー再設定…')
        for cb in app.format_checks.values():
            self.assertEqual(cb.config['state'], 'normal')

    def test_formats_guard_and_mcp_state_preserved_after_connect(self):
        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            lambda _k: 'OpenAI',
        )
        app = mod.DropWindow()
        app.on_api_connected('OpenAI', 'sk-valid-key-1234567890')
        app.key_dialog.close()

        self.assertEqual(app.selected_formats(), ('psd', 'clip'))

        # 親がMCP接続状態へ切り替えた後、形式変更やキー再設定でMCPボタン状態が上書きされない
        app.mcp_connect_btn.configure(state='disabled')
        app.mcp_disconnect_btn.configure(state='normal')

        app.format_vars['psd'].set(False)
        app.on_format_toggle('psd')
        self.assertEqual(app.selected_formats(), ('clip',))
        self.assertEqual(app.mcp_connect_btn.config['state'], 'disabled')
        self.assertEqual(app.mcp_disconnect_btn.config['state'], 'normal')

        # 最後の1つ（CLIP）を外そうとしても未選択にならない
        app.format_vars['clip'].set(False)
        app.on_format_toggle('clip')
        self.assertEqual(app.selected_formats(), ('clip',))
        self.assertIn('1つ以上', app.format_hint.config['text'])

        # キー再設定しても接続維持中なら親制御のMCP状態を壊さない
        app.on_api_connected('OpenAI', 'sk-rotated-key-9876543210')
        self.assertEqual(app.mcp_connect_btn.config['state'], 'disabled')
        self.assertEqual(app.mcp_disconnect_btn.config['state'], 'normal')

        # 4形式すべてオンにすると小文字タプル順が保たれる
        for key in ('tiff', 'svg', 'psd', 'clip'):
            app.format_vars[key].set(True)
            app.on_format_toggle(key)
        self.assertEqual(app.selected_formats(), ('tiff', 'svg', 'psd', 'clip'))

    def test_input_classification_and_file_dialog_filters(self):
        captured = {}

        def fake_ask(**kwargs):
            captured.update(kwargs)
            return ()

        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            lambda _k: 'OpenAI',
            filedialog_mock=fake_ask,
        )
        expected_images = (
            '.png', '.jpg', '.jpeg', '.jfif', '.tif', '.tiff',
            '.gif', '.webp', '.bmp', '.avif', '.heic', '.heif', '.psd',
        )
        for ext in expected_images:
            self.assertEqual(mod.classify_input(Path(f'sample{ext}')), 'image')
            self.assertEqual(mod.classify_input(Path(f'SAMPLE{ext.upper()}')), 'image')
        self.assertEqual(mod.classify_input(Path('comic.clip')), 'clip')
        self.assertEqual(mod.classify_input(Path('memo.txt')), 'unsupported')

        app = mod.DropWindow()
        app.on_api_connected('OpenAI', 'sk-valid-key-1234567890')
        app.key_dialog.close()
        app.select()
        all_filter = captured['filetypes'][0][1]
        for ext in (*expected_images, '.clip'):
            self.assertIn(f'*{ext}', all_filter)

    def test_tentative_key_detection_openai_only_and_never_leaks_secret(self):
        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            lambda _k: 'OpenAI',
        )
        cases = (
            ('', 'empty', '未入力'),
            ('sk-secret-openai-9999', 'openai', 'OpenAI'),
            ('AIzaSecretGemini9999', 'unsupported', '非対応'),
            ('AQ.SecretGemini9999', 'unsupported', '非対応'),
            ('sk-ant-secret-999999', 'unsupported', '非対応'),
            ('sk-or-secret-9999999', 'unsupported', '非対応'),
            ('unknown-secret-9999', 'unsupported', '非対応'),
        )
        for raw, expected_kind, expected_word in cases:
            kind, label = mod.detect_api_provider(raw)
            self.assertEqual(kind, expected_kind)
            self.assertIn(expected_word, label)
            if raw:
                self.assertNotIn(raw, label)

    def test_api_dialog_rejects_gemini_and_unsupported_without_sending(self):
        calls = []

        def fake_verify(key):
            calls.append(key)
            return 'OpenAI'

        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            fake_verify,
        )
        app = mod.DropWindow(verify_fn=fake_verify, verify_debounce_ms=10)
        dlg = app.key_dialog

        for bad_key in (
            'AIzaSyDummyGeminiKey1234567890',
            'AQ.DummyGeminiKey1234567890',
            'sk-ant-dummy123456789012',
            'sk-or-dummy1234567890123',
            'not-an-openai-key-123456',
            'sk-short',
        ):
            dlg._on_paste()
            dlg.key_var.set(bad_key)
            dlg.window.run_scheduled()
            dlg.confirm()
            app.drain_events()
            self.assertEqual(calls, [], f'非対応キーが送信された: {bad_key}')
            self.assertFalse(dlg.closed)
            self.assertFalse(app.is_api_connected())
            self.assertNotIn(bad_key, dlg.status_label.config['text'])
            self.assertIn('送信していません', dlg.status_label.config['text'])

    def test_api_dialog_auto_verify_success_failure_dedup_and_stale_rejection(self):
        lock = Lock()
        calls = []
        release_old = Event()
        old_started = Event()

        def fake_verify(key):
            with lock:
                calls.append(key)
            if key == 'sk-slow-old-key-1111':
                old_started.set()
                release_old.wait(timeout=2.0)
                return 'OpenAI'
            if key == 'sk-good-new-key-2222':
                return 'OpenAI'
            if key == 'sk-bad-key-00000000':
                raise RuntimeError(f'認証失敗: {key}')
            if key == 'sk-wrong-prov-3333':
                return 'Gemini'
            raise RuntimeError('無効なキーです')

        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            fake_verify,
        )
        app = mod.DropWindow(verify_fn=fake_verify, verify_debounce_ms=10)

        # 初回ダイアログが1つだけ開く・入力前に外部送信と料金明記
        dlg = app.key_dialog
        self.assertIs(app.open_api_dialog(), dlg)
        self.assertIn('外部送信', dlg.fee_label.config['text'])
        self.assertIn('従量課金', dlg.fee_label.config['text'])
        self.assertIn('ページごと', dlg.fee_label.config['text'])
        self.assertIn('自動送信されません', dlg.fee_label.config['text'])

        # verify_fnがOpenAI以外(Gemini等)を返しても拒否する
        dlg.key_var.set('sk-wrong-prov-3333')
        dlg.window.run_scheduled()
        self.assertTrue(wait_until(lambda: '失敗' in dlg.status_label.config['text'], app))
        self.assertFalse(dlg.closed)
        self.assertFalse(app.is_api_connected())

        # 失敗キー：窓は閉じず維持され、キーはマスクされ、重複送信しない
        dlg.key_var.set('sk-bad-key-00000000')
        dlg.window.run_scheduled()
        self.assertTrue(wait_until(lambda: '***' in dlg.status_label.config['text'], app))
        self.assertFalse(dlg.closed)
        self.assertFalse(app.is_api_connected())
        self.assertNotIn('sk-bad-key-00000000', dlg.status_label.config['text'])

        # 同一失敗キーでデバウンス再送されない
        before_count = len(calls)
        dlg._on_paste()
        dlg.window.run_scheduled()
        time.sleep(0.03)
        app.drain_events()
        self.assertEqual(len(calls), before_count)

        # 旧キー検証中に確定連打しても重複送信せず、新キーへ差し替えると旧結果は破棄される
        dlg.key_var.set('sk-slow-old-key-1111')
        dlg.window.run_scheduled()
        self.assertTrue(old_started.wait(timeout=1.0))
        dlg.confirm()  # 同一キー処理中は無視される
        self.assertEqual(calls.count('sk-slow-old-key-1111'), 1)

        # 旧キー完了前に新キーへ変更
        dlg.key_var.set('sk-good-new-key-2222')
        release_old.set()  # 旧キーが先に完了して verify_ok を送る
        time.sleep(0.05)
        app.drain_events()
        # 旧キーは絶対に適用されない・窓も閉じない
        self.assertFalse(app.is_api_connected())
        self.assertFalse(dlg.closed)

        # 新キーのデバウンスを実行 -> OpenAI で成功し、この窓だけ自動で閉じる
        dlg.window.run_scheduled()
        self.assertTrue(wait_until(lambda: dlg.closed, app))
        self.assertIsNone(app.key_dialog)
        self.assertTrue(app.is_api_connected())
        self.assertEqual(app.verified_provider, 'OpenAI')
        self.assertEqual(app.verified_api_key, 'sk-good-new-key-2222')
        self.assertEqual(app.change_key_btn.config['text'], 'APIキー再設定…')

    def test_panel_choice_in_queue_and_mcp(self):
        calls = []
        def save(path, *args, layout='flat', panel_picker=None):
            calls.append((layout, panel_picker))
            return FakePageResult(Path('.'), '完了')
        mod = load_clip_drop(None, save, lambda key: 'OpenAI')
        app = mod.DropWindow()
        app.on_api_connected('OpenAI', 'sk-proj-snap-99999999')
        app.key_dialog.close()
        app.layout_var.set('panels')
        app.enqueue(['one.png'])
        app.enqueue(['two.png'], mcp_formats=('clip',))
        app.layout_var.set('flat')
        app.enqueue(['three.png'])
        self.assertTrue(wait_until(lambda: app.active == 0, app))
        self.assertEqual(calls, [('panels',app.pick_panels),('panels',app.pick_panels),('flat',None)])

    def test_connected_conversion_snapshots_tiff_clip_and_disconnect_relock(self):
        first_started = Event()
        release_first = Event()
        page_calls = []
        clip_calls = []

        def fake_convert(path):
            clip_calls.append(path)
            return FakeClipResult(Path(path).parent / 'clip_out')

        def fake_convert_page(path, formats, use_ai, api_key, progress, *, layout='flat', panel_picker=None):
            if path.name == 'page1.png':
                self.assertEqual(layout, 'materials')
                self.assertIsNone(panel_picker)
            page_calls.append((path, formats, use_ai, api_key))
            progress(f'{path.name} の吹き出しを分離中')
            if path.name == 'page1.png':
                first_started.set()
                release_first.wait(timeout=2.0)
            if path.name == 'error.webp':
                raise RuntimeError(f'API error with {api_key}')
            return FakePageResult(Path(path).parent / f'{path.stem}_out', f'{path.name} 完了サマリー')

        mod = load_clip_drop(fake_convert, fake_convert_page, lambda _k: 'OpenAI')
        app = mod.DropWindow(verify_fn=lambda _k: 'OpenAI', verify_debounce_ms=10)
        app.on_api_connected('OpenAI', 'sk-proj-snap-99999999')
        app.key_dialog.close()

        # 1件目を標準OpenAI(PSD, CLIP)で投入
        app.enqueue(['page1.png'])
        self.assertTrue(first_started.wait(timeout=1.0))
        app.drain_events()
        self.assertIn('吹き出しを分離中', app.status.config['text'])

        # 接続済みなので .clip も受け付ける
        app.enqueue(['legacy.clip'])
        self.assertEqual(app.active, 2)

        # TIFF単独へ切り替えて投入（TIFF単独はAI課金なし use_ai=False）
        app.format_vars['psd'].set(False)
        app.format_vars['clip'].set(False)
        app.format_vars['tiff'].set(True)
        app.on_format_toggle('tiff')
        app.enqueue(['flat.tiff'])

        # TIFF+SVGへ切り替えてエラー検証用を投入（use_ai=True）
        app.format_vars['svg'].set(True)
        app.on_format_toggle('svg')
        app.enqueue(['error.webp'])
        self.assertEqual(app.active, 4)

        # 1件目を解放してすべて完了させる
        release_first.set()
        self.assertTrue(wait_until(lambda: app.active == 0, app))

        self.assertEqual(app.finished, 3)
        self.assertEqual(app.failed, 1)
        self.assertEqual(clip_calls, [Path('legacy.clip')])

        # 各ジョブが投入時の設定スナップショットを保持していることを確認
        self.assertEqual(page_calls, [
            (Path('page1.png'), ('psd', 'clip'), True, 'sk-proj-snap-99999999'),
            (Path('flat.tiff'), ('tiff',), False, ''),
            (Path('error.webp'), ('tiff', 'svg'), True, 'sk-proj-snap-99999999'),
        ])
        # APIキーがエラー詳細へ漏れないこと
        self.assertNotIn('sk-proj-snap-99999999', app.latest_error)
        self.assertIn('***', app.latest_error)
        self.assertEqual(app.folder.config['state'], 'normal')
        self.assertEqual(app.error.config['state'], 'normal')

        # 解除すると全機能が再ロックされ、結果フォルダー・エラー詳細・更新・MCP・D&Dも無効化
        app.disconnect_api()
        self.assertFalse(app.is_api_connected())
        self.assertEqual(app.folder.config['state'], 'disabled')
        self.assertEqual(app.error.config['state'], 'disabled')
        self.assertEqual(app.update_btn.config['state'], 'disabled')
        self.assertEqual(app.mcp_connect_btn.config['state'], 'disabled')
        self.assertEqual(app.mcp_disconnect_btn.config['state'], 'disabled')
        self.assertEqual(app.select_btn.config['state'], 'disabled')
        self.assertEqual(app.manual_btn.config['state'], 'disabled')
        self.assertEqual(app.change_key_btn.config['state'], 'normal')
        self.assertEqual(app.change_key_btn.config['text'], 'APIキー設定…')

        # 再ロック中は .clip も TIFF も受け付けない
        app.enqueue(['blocked_after_disconnect.clip', 'blocked_after_disconnect.png'])
        self.assertEqual(app.active, 0)

    def test_revoke_pending_on_disconnect_and_rekey(self):
        for mode in ('disconnect', 'rekey'):
            started, release = Event(), Event()
            calls = []

            def convert(path, *args, **kwargs):
                calls.append(path.name)
                started.set()
                release.wait(2)
                return FakePageResult(Path('.'), 'ok')

            mod = load_clip_drop(lambda *_: None, convert, lambda _: 'OpenAI')
            app = mod.DropWindow()
            app.on_api_connected('OpenAI', 'sk-abc0123456789012')
            app.key_dialog.close()
            app.enqueue(['a.png', 'b.png', 'c.png'])
            self.assertTrue(started.wait(1))
            if mode == 'disconnect':
                app.disconnect_api()
            else:
                app.on_api_connected('OpenAI', 'sk-xyz9876543210987')
            release.set()
            self.assertTrue(wait_until(lambda: app.active == 0, app))
            self.assertEqual(calls, ['a.png'])
            self.assertEqual(app.failed, 2)

    def test_repaste_same_key(self):
        started, release = Event(), Event()

        def verify(key):
            started.set()
            release.wait(2)
            return 'OpenAI'

        mod = load_clip_drop(lambda *_: None, lambda *_: None, verify)
        app = mod.DropWindow(verify_fn=verify, verify_debounce_ms=10)
        dlg = app.key_dialog
        key = 'sk-' + 'x' * 45
        dlg.key_var.set(key)
        dlg.window.run_scheduled()
        self.assertTrue(started.wait(1))
        dlg.key_var.set('')
        dlg.key_var.set(key)
        release.set()
        self.assertTrue(wait_until(lambda: dlg.closed, app))
        self.assertTrue(app.is_api_connected())

    def test_closed_dialog_ignores_late_verify_success(self):
        started = Event()
        release = Event()

        def slow_verify(_key):
            started.set()
            release.wait(timeout=2.0)
            return 'OpenAI'

        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            slow_verify,
        )
        app = mod.DropWindow(verify_fn=slow_verify, verify_debounce_ms=10)
        dlg = app.key_dialog
        dlg.key_var.set('sk-late-close-123456')
        dlg.window.run_scheduled()
        self.assertTrue(started.wait(timeout=1.0))

        # 検証完了前に閉じた場合、後から成功結果が返っても未接続のままロック維持
        dlg.close()
        release.set()
        time.sleep(0.05)
        app.drain_events()
        self.assertFalse(app.is_api_connected())
        self.assertIsNone(app.verified_provider)
        self.assertEqual(app.select_btn.config['state'], 'disabled')


if __name__ == '__main__':
    main()
