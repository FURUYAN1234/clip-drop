"""Mock-based UI and queue tests for CLIP Drop v0.1.3 (no GUI/network)."""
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

    def pack(self, **_kwargs):
        return None

    def bind(self, event, callback):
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
    fake_tk.Entry = FakeWidget
    fake_tk.Toplevel = FakeWidget

    fake_filedialog = types.ModuleType('tkinter.filedialog')
    fake_filedialog.askopenfilenames = filedialog_mock or (lambda **_kw: ())
    fake_messagebox = types.ModuleType('tkinter.messagebox')
    fake_messagebox.showerror = lambda *_a, **_kw: None
    fake_tk.filedialog = fake_filedialog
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
    def test_formats_default_and_non_empty_guard(self):
        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            lambda _k: 'OpenAI',
        )
        app = mod.DropWindow()
        self.assertEqual(app.selected_formats(), ('psd', 'clip'))

        # PSDを外すとCLIPのみになる
        app.format_vars['psd'].set(False)
        app.on_format_toggle('psd')
        self.assertEqual(app.selected_formats(), ('clip',))

        # 最後の1つ（CLIP）を外そうとしても未選択にならない
        app.format_vars['clip'].set(False)
        app.on_format_toggle('clip')
        self.assertEqual(app.selected_formats(), ('clip',))
        self.assertIn('1つ以上', app.format_hint.config['text'])

        # 4形式すべてオンにすると小文字タプル順が保たれる
        for key in ('tiff', 'svg', 'psd', 'clip'):
            app.format_vars[key].set(True)
            app.on_format_toggle(key)
        self.assertEqual(app.selected_formats(), ('tiff', 'svg', 'psd', 'clip'))

        # 縦768px画面で収まる初期サイズ
        width, height = (int(v) for v in app.root.geometry_value.split('x'))
        self.assertLessEqual(height, 678)
        self.assertGreaterEqual(width, 480)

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
        app.select()
        all_filter = captured['filetypes'][0][1]
        for ext in (*expected_images, '.clip'):
            self.assertIn(f'*{ext}', all_filter)

    def test_tentative_key_detection_never_leaks_secret(self):
        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            lambda _k: 'OpenAI',
        )
        cases = (
            ('', 'empty', ''),
            ('sk-secret-openai-9999', 'openai', 'OpenAI'),
            ('AIzaSecretGemini9999', 'gemini', 'Gemini'),
            ('AQ.SecretGemini9999', 'gemini', 'Gemini'),
            ('unknown-secret-9999', 'unknown', '判別不可'),
        )
        for raw, expected_kind, expected_word in cases:
            kind, label = mod.detect_api_provider(raw)
            self.assertEqual(kind, expected_kind)
            if expected_word:
                self.assertIn('仮判定', label)
                self.assertIn(expected_word, label)
            if raw:
                self.assertNotIn(raw, label)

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
            if key == 'AIzaGoodNewKey-2222':
                return 'Gemini'
            if key == 'sk-bad-key-00000000':
                raise RuntimeError(f'認証失敗: {key}')
            raise RuntimeError('無効なキーです')

        mod = load_clip_drop(
            lambda p: FakeClipResult(Path(p).parent),
            lambda *a: FakePageResult(Path('.'), 'ok'),
            fake_verify,
        )
        app = mod.DropWindow(verify_fn=fake_verify, verify_debounce_ms=10)

        # ダイアログは1つだけ開く・入力前に料金明記
        dlg = app.open_api_dialog()
        self.assertIs(app.open_api_dialog(), dlg)
        self.assertIn('従量課金', dlg.fee_label.config['text'])
        self.assertIn('ページごと', dlg.fee_label.config['text'])

        # 失敗キー：窓は閉じず維持され、キーはマスクされ、重複送信しない
        dlg.key_var.set('sk-bad-key-00000000')
        dlg.window.run_scheduled()
        self.assertTrue(wait_until(lambda: '失敗' in dlg.status_label.config['text'], app))
        self.assertFalse(dlg.closed)
        self.assertFalse(app.is_api_connected())
        self.assertNotIn('sk-bad-key-00000000', dlg.status_label.config['text'])
        self.assertIn('***', dlg.status_label.config['text'])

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
        dlg.key_var.set('AIzaGoodNewKey-2222')
        release_old.set()  # 旧キーが先に完了して verify_ok を送る
        time.sleep(0.05)
        app.drain_events()
        # 旧キー(OpenAI)は絶対に適用されない・窓も閉じない
        self.assertFalse(app.is_api_connected())
        self.assertFalse(dlg.closed)

        # 新キーのデバウンスを実行 -> Gemini で成功し、この窓だけ自動で閉じる
        dlg.window.run_scheduled()
        self.assertTrue(wait_until(lambda: dlg.closed, app))
        self.assertIsNone(app.key_dialog)
        self.assertTrue(app.is_api_connected())
        self.assertEqual(app.verified_provider, 'Gemini')
        self.assertEqual(app.verified_api_key, 'AIzaGoodNewKey-2222')
        self.assertEqual(app.change_key_btn.config['text'], '変更')

    def test_unconnected_ai_blocks_image_drop_and_preserves_running_job_and_snapshots(self):
        first_started = Event()
        release_first = Event()
        page_calls = []
        clip_calls = []

        def fake_convert(path):
            clip_calls.append(path)
            return FakeClipResult(Path(path).parent / 'clip_out')

        def fake_convert_page(path, formats, use_ai, api_key, progress):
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

        # 1件目をローカル(PSD, CLIP)で投入
        app.enqueue(['page1.png'])
        self.assertTrue(first_started.wait(timeout=1.0))
        app.drain_events()
        self.assertIn('吹き出しを分離中', app.status.config['text'])

        # 進行中にAIオン（未接続）にして漫画画像をドロップ -> 送信せずブロック、進行中ジョブは維持
        app.use_ai_var.set(True)
        app.update_ai_state()
        app.enqueue(['blocked.png'])
        self.assertEqual(app.active, 1)
        self.assertIsNotNone(app.key_dialog)
        self.assertIn('未接続', app.key_dialog.status_label.config['text'])

        # AIオン未接続でも .clip はオフライン別経路で受け付ける
        app.enqueue(['legacy.clip'])
        self.assertEqual(app.active, 2)

        # API接続し、形式を TIFF+SVG に変更して2件目とエラー用を投入
        app.on_api_connected('OpenAI', 'sk-live-snap-999999')
        if app.key_dialog:
            app.key_dialog.close()
        app.format_vars['psd'].set(False)
        app.format_vars['clip'].set(False)
        app.format_vars['tiff'].set(True)
        app.format_vars['svg'].set(True)
        app.enqueue(['page2.tiff', 'error.webp'])
        self.assertEqual(app.active, 4)

        # 1件目を解放してすべて完了させる
        release_first.set()
        self.assertTrue(wait_until(lambda: app.active == 0, app))

        self.assertEqual(app.finished, 3)
        self.assertEqual(app.failed, 1)
        self.assertEqual(clip_calls, [Path('legacy.clip')])

        # 各ジョブが投入時の設定スナップショットを保持していることを確認
        self.assertEqual(page_calls, [
            (Path('page1.png'), ('psd', 'clip'), False, ''),
            (Path('page2.tiff'), ('tiff', 'svg'), True, 'sk-live-snap-999999'),
            (Path('error.webp'), ('tiff', 'svg'), True, 'sk-live-snap-999999'),
        ])
        # APIキーがエラー詳細へ漏れないこと
        self.assertNotIn('sk-live-snap-999999', app.latest_error)
        self.assertIn('***', app.latest_error)
        self.assertEqual(app.folder.config['state'], 'normal')
        self.assertEqual(app.error.config['state'], 'normal')

    def test_revoke_pending(self):
        for disconnect in (True,False):
            started,release=Event(),Event()
            calls=[]
            def convert(path,*args):
                calls.append(path.name)
                started.set()
                release.wait(2)
                return FakePageResult(Path('.'),'ok')
            mod=load_clip_drop(lambda *_:None,convert,lambda _:'OpenAI')
            app=mod.DropWindow()
            app.on_api_connected('OpenAI','sk-abc0123456789')
            app.use_ai_var.set(True)
            app.enqueue(['a.png','b.png','c.png'])
            self.assertTrue(started.wait(1))
            if disconnect:
                app.disconnect_api()
            else:
                app.use_ai_var.set(False)
                app.on_ai_toggle()
            release.set()
            self.assertTrue(wait_until(lambda:app.active==0,app))
            self.assertEqual(calls,['a.png'])
            self.assertEqual(app.failed,2)

    def test_repaste_same_key(self):
        started,release=Event(),Event()
        def verify(key):
            started.set()
            release.wait(2)
            return 'OpenAI'
        mod=load_clip_drop(lambda *_:None,lambda *_:None,verify)
        app=mod.DropWindow(verify_fn=verify,verify_debounce_ms=10)
        dlg=app.open_api_dialog()
        key='sk-'+'x'*45
        dlg.key_var.set(key)
        dlg.window.run_scheduled()
        self.assertTrue(started.wait(1))
        dlg.key_var.set('')
        dlg.key_var.set(key)
        release.set()
        self.assertTrue(wait_until(lambda:dlg.closed,app))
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
        dlg = app.open_api_dialog()
        dlg.key_var.set('sk-late-close-123456')
        dlg.window.run_scheduled()
        self.assertTrue(started.wait(timeout=1.0))

        # 検証完了前に閉じた場合、後から成功結果が返っても未接続のまま
        dlg.close()
        release.set()
        time.sleep(0.05)
        app.drain_events()
        self.assertFalse(app.is_api_connected())
        self.assertIsNone(app.verified_provider)


if __name__ == '__main__':
    main()
