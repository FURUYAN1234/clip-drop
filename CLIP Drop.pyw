"""Windows drag-and-drop entry point for CLIP Drop v0.1.3."""
from dataclasses import dataclass, field
from pathlib import Path
from queue import Empty, Queue
from threading import Thread, Event
from dataclasses import replace
import cloud
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent / 'deps'))
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    from conversion import convert
    from manga import convert_page, verify_key
except ImportError as error:
    messagebox.showerror('CLIP Drop', f'変換に必要な部品を読み込めませんでした。\n{error}')
    raise SystemExit(1)


APP_VERSION = 'v0.1.3'
APP_TITLE = f'CLIP Drop {APP_VERSION}'

FORMAT_SPECS = (
    ('tiff', 'TIFF'),
    ('svg', 'SVG'),
    ('psd', 'PSD'),
    ('clip', 'CLIP'),
)
DEFAULT_FORMATS = ('psd', 'clip')
IMAGE_EXTENSIONS = (
    '.png', '.jpg', '.jpeg', '.jfif', '.tif', '.tiff',
    '.gif', '.webp', '.bmp', '.avif', '.heic', '.heif', '.psd',
)
IMAGE_SUFFIXES = frozenset(IMAGE_EXTENSIONS)
IMAGE_FILE_PATTERNS = ' '.join(f'*{ext}' for ext in IMAGE_EXTENSIONS)
CLIP_SUFFIX = '.clip'
VALID_PROVIDERS = frozenset({'OpenAI', 'Gemini'})
VERIFY_DEBOUNCE_MS = 500
AUTO_VERIFY_MIN_LEN = 12

# 和紙と深緑を基調とした高コントラスト配色
PAPER = '#F6F3ED'
CARD = '#FBF9F5'
PANEL = '#EDE9E0'
PANEL_HOVER = '#E3ECE7'
INK = '#1D302A'
SUBTLE = '#45554F'
MUTED = '#66756F'
ACCENT = '#295B48'
ACCENT_ACTIVE = '#1F4738'
ACCENT_SOFT = '#E3EDE8'
EDGE = '#C5CFC7'
DROP_EDGE = '#99ABA0'
DISABLED_BG = '#D3DBD6'
DISABLED_FG = '#66756F'
WARN_BG = '#FAF1E1'
WARN_EDGE = '#D5B073'
WARN_INK = '#6F3F08'
ERR_INK = '#9A2E25'
ERR_BG = '#F9ECEA'


@dataclass(frozen=True)
class JobMeta:
    """画面側へ安全に渡すジョブ情報（APIキーを含めない）。"""

    path: Path
    kind: str
    formats: tuple
    use_ai: bool


@dataclass(frozen=True)
class ConversionJob:
    """投入時点の設定を固定した変換ジョブ。"""

    path: Path
    kind: str
    formats: tuple
    use_ai: bool
    api_key: str = field(default='', repr=False)
    cancelled: object = field(default=None, repr=False)

    @property
    def meta(self):
        return JobMeta(self.path, self.kind, self.formats, self.use_ai)


def classify_input(path):
    """入力ファイルの拡張子から変換経路を判定する。"""
    suffix = Path(path).suffix.lower()
    if suffix == CLIP_SUFFIX:
        return 'clip'
    if suffix in IMAGE_SUFFIXES:
        return 'image'
    return 'unsupported'


def detect_api_provider(raw_key):
    """APIキーの先頭文字から送信先候補を仮判定する（キー自体は返さない）。"""
    key = (raw_key or '').strip()
    if not key:
        return 'empty', 'キー未入力'
    if key.startswith(('sk-ant-', 'sk-or-', 'sk-admin-', 'sk-rk-')):
        return 'unknown', '対象外のキーです'
    if key.startswith('sk-'):
        return 'openai', '仮判定：OpenAI'
    if key.startswith(('AIza', 'AQ.')):
        return 'gemini', '仮判定：Gemini'
    return 'unknown', '仮判定：判別不可'


def provider_destination_label(provider):
    """送信先の表示名を返す。"""
    if provider == 'OpenAI':
        return 'OpenAI'
    if provider == 'Gemini':
        return 'Google（Gemini API）'
    return 'OpenAI または Google（Gemini API）'


def format_labels(formats):
    """小文字の形式タプルを表示用の大文字表記へ整形する。"""
    label_map = dict(FORMAT_SPECS)
    return '・'.join(label_map.get(item, str(item).upper()) for item in formats)


def scrub_secret(text, secret):
    """エラー文字列等にAPIキーが含まれてもマスクする。"""
    message = str(text)
    if isinstance(secret, str) and secret and secret in message:
        return message.replace(secret, '***')
    return message


def build_jobs(paths, formats, use_ai, api_key):
    """投入時点の設定をスナップショットしてジョブ一覧を作る。"""
    normalized_formats = tuple(item for item, _ in FORMAT_SPECS if item in formats)
    if not normalized_formats:
        normalized_formats = DEFAULT_FORMATS
    effective_ai = bool(use_ai) and normalized_formats != ('tiff',)
    effective_key = (api_key.strip() if isinstance(api_key, str) else api_key) if effective_ai else ''
    jobs = []
    for raw in paths:
        if not raw:
            continue
        path = Path(raw)
        kind = classify_input(path)
        jobs.append(ConversionJob(
            path=path,
            kind=kind,
            formats=normalized_formats if kind == 'image' else (),
            use_ai=effective_ai if kind == 'image' else False,
            api_key=effective_key if kind == 'image' else '',
        ))
    return jobs


def execute_job(job, progress_callback, clip_converter=None, page_converter=None):
    """ジョブ種別に応じて漫画画像変換または従来の .clip 変換を実行する。"""
    clip_fn = convert if clip_converter is None else clip_converter
    page_fn = convert_page if page_converter is None else page_converter
    if job.kind == 'clip':
        return clip_fn(job.path)
    if job.kind == 'image':
        return page_fn(job.path, job.formats, job.use_ai, job.api_key, progress_callback)
    if job.path.is_dir():
        raise ValueError(
            'フォルダーは変換できません。PNG・JPEG・TIFF・WebP・GIF・BMP・AVIF・HEIC・PSD 等の漫画画像、または .clip ファイルを選んでください。'
        )
    raise ValueError(
        '対応していない形式です。PNG・JPEG・TIFF・WebP・GIF・BMP・AVIF・HEIC・PSD 等の漫画画像、または .clip ファイルを選んでください。'
    )


class ApiKeyDialog:
    """OpenAI / Gemini 共通のAPIキー入力・自動検証ダイアログ。"""

    def __init__(
        self,
        owner,
        initial_notice='',
        verify_fn=None,
        debounce_ms=VERIFY_DEBOUNCE_MS,
    ):
        self.owner = owner
        self.verify_fn = verify_key if verify_fn is None else verify_fn
        self.debounce_ms = debounce_ms
        self.closed = False
        self.verify_token = owner.next_verify_token()
        self._debounce_after_id = None
        self._inflight_key = None
        self._last_failed_key = None
        self._pasted = False

        self.window = tk.Toplevel(owner.root)
        self.window.title(f'APIキー設定 · {APP_TITLE}')
        self.window.configure(background=PAPER)
        self.window.transient(owner.root)
        self.window.resizable(True, False)
        self.window.geometry('490x335')
        self.window.minsize(420, 310)
        self.window.protocol('WM_DELETE_WINDOW', self.close)

        self.key_var = tk.StringVar(value='')
        self.show_key_var = tk.BooleanVar(value=False)
        self.key_var.trace_add('write', self._on_key_edited)

        body = tk.Frame(self.window, background=PAPER, padx=16, pady=14)
        body.pack(fill='both', expand=True)

        tk.Label(
            body, text='OpenAI / Gemini（検証用）APIキー設定',
            font=('Yu Gothic UI', 12, 'bold'), background=PAPER, foreground=INK,
            anchor='w',
        ).pack(fill='x')

        # API入力前に外部送信と利用料（従量課金）を明記
        fee_box = tk.Frame(
            body, background=WARN_BG, highlightbackground=WARN_EDGE,
            highlightthickness=1, padx=10, pady=7,
        )
        fee_box.pack(fill='x', pady=(8, 10))
        self.fee_label = tk.Label(
            fee_box,
            text=(
                'AI解析を使うと原稿画像が接続先（OpenAI または Google Gemini）へ外部送信され、'
                'APIのAI利用料（従量課金・複数ページTIFFはページごと）がかかります。'
                'キーは保存しません。接続変更・解除で待機中のAI送信も止まります。'
            ),
            font=('Yu Gothic UI', 8), background=WARN_BG, foreground=WARN_INK,
            anchor='w', justify='left', wraplength=425,
        )
        self.fee_label.pack(fill='x')

        tk.Label(
            body, text='APIキー（OpenAI / Gemini 共通・1欄）',
            font=('Yu Gothic UI', 9, 'bold'), background=PAPER, foreground=INK,
            anchor='w',
        ).pack(fill='x')

        entry_row = tk.Frame(body, background=PAPER)
        entry_row.pack(fill='x', pady=(4, 0))
        self.entry = tk.Entry(
            entry_row, textvariable=self.key_var, show='*',
            font=('Consolas', 10), background='#FFFFFF', foreground=INK,
            relief='solid', bd=1,
        )
        self.entry.pack(side='left', fill='x', expand=True, ipady=3)
        self.entry.bind('<<Paste>>', self._on_paste)
        self.entry.bind('<Return>', lambda _e: self.confirm())

        self.toggle_btn = tk.Button(
            entry_row, text='表示', command=self.toggle_visibility,
            font=('Yu Gothic UI', 8), background=CARD, foreground=INK,
            activebackground=PANEL, relief='groove', padx=7, pady=2,
        )
        self.toggle_btn.pack(side='left', padx=(6, 4))
        self.clear_btn = tk.Button(
            entry_row, text='消去', command=self.clear_input,
            font=('Yu Gothic UI', 8), background=CARD, foreground=SUBTLE,
            activebackground=PANEL, relief='groove', padx=7, pady=2,
        )
        self.clear_btn.pack(side='left')

        detect_row = tk.Frame(body, background=PAPER)
        detect_row.pack(fill='x', pady=(7, 0))
        self.provider_badge = tk.Label(
            detect_row, text='キー未入力',
            font=('Yu Gothic UI', 8, 'bold'), background=PANEL,
            foreground=SUBTLE, padx=7, pady=1,
        )
        self.provider_badge.pack(side='left')
        self.detect_hint = tk.Label(
            detect_row, text='sk- はOpenAI、AIza / AQ. はGemini として仮判定します',
            font=('Yu Gothic UI', 8), background=PAPER, foreground=MUTED,
            anchor='w',
        )
        self.detect_hint.pack(side='left', padx=(8, 0))

        actions = tk.Frame(body, background=PAPER)
        actions.pack(side='bottom', fill='x', pady=(6, 0))
        self.confirm_btn = tk.Button(
            actions, text='確定して接続確認', command=self.confirm,
            font=('Yu Gothic UI', 9, 'bold'), background=DISABLED_BG,
            foreground=DISABLED_FG, activebackground=ACCENT_ACTIVE,
            activeforeground='white', disabledforeground=DISABLED_FG,
            padx=12, pady=4, state='disabled', relief='flat',
        )
        self.confirm_btn.pack(side='left')
        tk.Button(
            actions, text='閉じる', command=self.close,
            font=('Yu Gothic UI', 9), background=CARD, foreground=INK,
            activebackground=PANEL, relief='groove', padx=12, pady=3,
        ).pack(side='right')

        self.status_label = tk.Label(
            body,
            text=initial_notice or 'キーを貼り付けると自動で接続確認し、認識成功でこの窓だけ自動で閉じます。',
            font=('Yu Gothic UI', 8), background=PAPER,
            foreground=WARN_INK if initial_notice else SUBTLE,
            anchor='w', justify='left', wraplength=440,
        )
        self.status_label.pack(fill='x', pady=(8, 0))

        body.bind('<Configure>', self._on_configure)
        self.entry.focus_set()

    def _on_configure(self, event):
        wrap = max(280, event.width - 36)
        self.fee_label.configure(wraplength=max(260, wrap - 20))
        self.status_label.configure(wraplength=wrap)

    def current_key(self):
        return self.key_var.get().strip()

    def set_notice(self, message, is_warning=True):
        if self.closed:
            return
        self.status_label.configure(
            text=message, foreground=WARN_INK if is_warning else SUBTLE,
        )

    def toggle_visibility(self):
        showing = not self.show_key_var.get()
        self.show_key_var.set(showing)
        self.entry.configure(show='' if showing else '*')
        self.toggle_btn.configure(text='隠す' if showing else '表示')

    def clear_input(self):
        self.key_var.set('')
        self.entry.focus_set()

    def _set_confirm_enabled(self, enabled):
        if enabled:
            self.confirm_btn.configure(
                state='normal', background=ACCENT, foreground='white', cursor='hand2',
            )
        else:
            self.confirm_btn.configure(
                state='disabled', background=DISABLED_BG, foreground=DISABLED_FG, cursor='',
            )

    def _cancel_debounce(self):
        if self._debounce_after_id is not None:
            try:
                self.window.after_cancel(self._debounce_after_id)
            except tk.TclError:
                pass
            self._debounce_after_id = None

    def _on_paste(self, _event=None):
        if self.closed:
            return
        # 貼付け直後の値反映後にデバウンス検証を走らせる
        self._pasted = True
        self.window.after(10, self._schedule_after_paste)

    def _schedule_after_paste(self):
        if self.closed or not self._pasted:
            return
        key = self.current_key()
        if not key or key == self._inflight_key or key == self._last_failed_key:
            return
        self._schedule_debounce(self.verify_token)

    def _on_key_edited(self, *_args):
        if self.closed:
            return
        self._cancel_debounce()
        # 入力が変わったら旧キーの検証結果を無効化する
        self.verify_token = self.owner.next_verify_token()
        token = self.verify_token
        key = self.current_key()
        if key != self._last_failed_key:
            self._last_failed_key = None

        provider, badge_text = detect_api_provider(key)
        if provider in ('openai', 'gemini'):
            self.provider_badge.configure(text=badge_text, background=ACCENT_SOFT, foreground=ACCENT)
        elif provider == 'unknown':
            self.provider_badge.configure(text=badge_text, background=WARN_BG, foreground=WARN_INK)
        else:
            self.provider_badge.configure(text=badge_text, background=PANEL, foreground=SUBTLE)

        if not key:
            self._pasted = False
            self._set_confirm_enabled(False)
            self.status_label.configure(
                text='キーを貼り付けると自動で接続確認し、認識成功でこの窓だけ自動で閉じます。',
                foreground=SUBTLE,
            )
            return

        if key == self._inflight_key:
            self.verify_token = self._inflight_token
        self._set_confirm_enabled(key != self._inflight_key)
        should_auto = self._pasted or (
            provider in ('openai', 'gemini') and len(key) >= AUTO_VERIFY_MIN_LEN
        )
        if should_auto and key != self._inflight_key and key != self._last_failed_key:
            self._schedule_debounce(token)
        elif provider == 'unknown':
            self.status_label.configure(
                text='先頭形式から判別不可（仮判定）です。「確定して接続確認」で検証できます。',
                foreground=WARN_INK,
            )
        else:
            self.status_label.configure(
                text='入力完了後、自動で接続確認します。「確定して接続確認」からも実行できます。',
                foreground=SUBTLE,
            )

    def _schedule_debounce(self, token):
        self._cancel_debounce()
        self.status_label.configure(
            text='入力を確認しています…（まもなく自動で接続確認します）',
            foreground=SUBTLE,
        )
        self._debounce_after_id = self.window.after(
            self.debounce_ms, lambda t=token: self._run_debounced(t),
        )

    def _run_debounced(self, token):
        self._debounce_after_id = None
        if self.closed or token != self.verify_token:
            return
        self._pasted = False
        self.start_verification(manual=False)

    def confirm(self):
        """確定ボタンから即時に接続確認を実行する。"""
        if self.closed:
            return
        self._cancel_debounce()
        self._pasted = False
        self.start_verification(manual=True)

    def start_verification(self, manual=False):
        if self.closed:
            return
        key = self.current_key()
        if not key:
            self.status_label.configure(text='APIキーを入力してください。', foreground=WARN_INK)
            return
        # 同一キーの重複送信を防止
        if self._inflight_key == key:
            return
        if not manual and self._last_failed_key == key:
            return

        if manual:
            # 手動確定時は最新トークンを発行して旧結果を確実に排除
            self.verify_token = self.owner.next_verify_token()
        token = self.verify_token
        self._inflight_key = key
        self._inflight_token = token
        self._set_confirm_enabled(False)
        self.status_label.configure(text='接続先を検証しています…', foreground=ACCENT)

        def worker():
            try:
                provider = self.verify_fn(key)
                if provider in VALID_PROVIDERS:
                    self.owner.events.put(('verify_ok', token, key, provider))
                else:
                    self.owner.events.put((
                        'verify_err', token, key,
                        '対応する接続先（OpenAI / Gemini）として認識できませんでした。',
                    ))
            except Exception as error:
                raw_message = str(error) or type(error).__name__
                safe_message = scrub_secret(raw_message, key)
                self.owner.events.put(('verify_err', token, key, safe_message))

        Thread(target=worker, daemon=True).start()

    def handle_verify_result(self, token, key, ok, value):
        """検証結果を最新キーと照合し、一致時のみ反映する。"""
        if self._inflight_key == key:
            self._inflight_key = None
        # 窓が閉じている・旧トークン・入力欄が別キーへ変更済みなら破棄
        if self.closed or token != self.verify_token or key != self.current_key():
            return
        if ok:
            self._last_failed_key = None
            self.owner.on_api_connected(value, key)
            self.close()
            return
        # 接続失敗時は窓を維持し、安全なエラーを表示
        self._last_failed_key = key
        self._set_confirm_enabled(True)
        self.status_label.configure(text=f'接続確認に失敗しました：{value}', foreground=ERR_INK)

    def bring_to_front(self):
        if self.closed:
            return
        self.window.deiconify()
        self.window.lift()
        self.entry.focus_set()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self._cancel_debounce()
        self.verify_token = self.owner.next_verify_token()
        self._inflight_key = None
        self.owner.on_api_dialog_closed(self)
        try:
            self.window.destroy()
        except tk.TclError:
            pass


class DropWindow:
    def __init__(self, verify_fn=None, verify_debounce_ms=VERIFY_DEBOUNCE_MS):
        self.root = TkinterDnD.Tk()
        self.root.title(APP_TITLE)
        self.root.configure(background=PAPER)
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        init_w = min(710, max(500, screen_w - 60)) if screen_w > 0 else 650
        init_h = min(676, max(510, screen_h - 90)) if screen_h > 0 else 610
        self.root.geometry(f'{init_w}x{init_h}')
        self.root.minsize(620, min(635, init_h))

        self.verify_fn = verify_key if verify_fn is None else verify_fn
        self.verify_debounce_ms = verify_debounce_ms
        self.pending = Queue()
        self.events = Queue()
        self.active = 0
        self.finished = 0
        self.failed = 0
        self.latest = None
        self.latest_error = None
        self.errors = []
        self.latest_summary = ''
        self.current_job = None
        self.current_progress = ''

        # 検証済みAPI接続情報（メモリ内のみ・永続化しない）
        self.verified_provider = None
        self.verified_api_key = ''
        self.key_dialog = None
        self._verify_seq = 0
        self._stop_ai = Event()

        self.format_vars = {
            key: tk.BooleanVar(value=(key in DEFAULT_FORMATS))
            for key, _ in FORMAT_SPECS
        }
        self.use_ai_var = tk.BooleanVar(value=False)

        self._build_ui()
        self.update_ai_state()
        self.update_format_summary()

        Thread(target=self.work, daemon=True).start()
        self.root.after(100, self.poll)

    def _build_ui(self):
        body = tk.Frame(self.root, background=PAPER, padx=18, pady=12)
        body.pack(fill='both', expand=True)

        # ヘッダー：アプリ名・正式版バージョン・最大の売り・マニュアル取得
        header = tk.Frame(body, background=PAPER)
        header.pack(side='top', fill='x')
        header_left = tk.Frame(header, background=PAPER)
        header_left.pack(side='left', fill='x', expand=True)

        title_row = tk.Frame(header_left, background=PAPER)
        title_row.pack(fill='x')
        title_label = tk.Label(
            title_row, text='CLIP Drop', font=('Segoe UI', 19, 'bold'),
            background=PAPER, foreground=INK, anchor='w',
        )
        title_label.pack(side='left')
        version_badge = tk.Label(
            title_row, text=APP_VERSION, font=('Segoe UI', 9, 'bold'),
            background=ACCENT_SOFT, foreground=ACCENT, padx=7, pady=1,
        )
        version_badge.pack(side='left', padx=(8, 0), pady=(4, 0))

        self.tagline = tk.Label(
            header_left,
            text='1枚に統合された漫画から、吹き出しと台詞を分離',
            font=('Yu Gothic UI', 9), background=PAPER, foreground=SUBTLE,
            anchor='w', justify='left', wraplength=480,
        )
        self.tagline.pack(fill='x', pady=(2, 0))

        tk.Button(
            header, text='マニュアル取得', command=self.open_manual,
            font=('Yu Gothic UI', 9), foreground=ACCENT, background=CARD,
            activebackground=ACCENT_SOFT, activeforeground=ACCENT_ACTIVE,
            relief='solid', bd=1, padx=9, pady=3, cursor='hand2',
        ).pack(side='right', anchor='n', pady=(3, 0))

        # 下部フッターを先に固定配置し、縦768pxやリサイズ時でも操作ボタンを隠さない
        footer = tk.Frame(body, background=PAPER)
        footer.pack(side='bottom', fill='x', pady=(6, 0))

        status_box = tk.Frame(
            footer, background=CARD, highlightbackground=EDGE,
            highlightthickness=1, padx=10, pady=7,
        )
        status_box.pack(fill='x')
        self.status = tk.Label(
            status_box,
            text='原稿の隣に保存。大判はレイヤーを縮小（CLIPあり1,600万／ほか3,200万画素）。TIFFは原寸。',
            font=('Yu Gothic UI', 9), foreground=SUBTLE, background=CARD,
            anchor='w', justify='left', wraplength=580,
        )
        self.status.pack(fill='x')

        actions = tk.Frame(footer, background=PAPER)
        actions.pack(fill='x', pady=(8, 0))
        self.folder = tk.Button(
            actions, text='結果フォルダーを開く', command=self.open_folder,
            font=('Yu Gothic UI', 9, 'bold'), background=DISABLED_BG,
            foreground=DISABLED_FG, activebackground=ACCENT_ACTIVE,
            activeforeground='white', disabledforeground=DISABLED_FG,
            padx=12, pady=4, state='disabled', relief='flat',
        )
        self.folder.pack(side='left')
        self.error = tk.Button(
            actions, text='エラーの詳細', command=self.show_error,
            font=('Yu Gothic UI', 9), background=PAPER, foreground=MUTED,
            activebackground=ERR_BG, activeforeground=ERR_INK,
            disabledforeground=MUTED, padx=10, pady=4,
            state='disabled', relief='flat',
        )
        self.error.pack(side='right')

        # 上部設定カード：漫画画像用の出力形式とAI解析（接続先＋変更ボタン）
        settings_card = tk.Frame(
            body, background=CARD, highlightbackground=EDGE,
            highlightthickness=1, padx=12, pady=9,
        )
        settings_card.pack(side='top', fill='x', pady=(6, 0))

        fmt_header = tk.Frame(settings_card, background=CARD)
        fmt_header.pack(fill='x')
        tk.Label(
            fmt_header, text='漫画画像の書き出し形式',
            font=('Yu Gothic UI', 9, 'bold'), background=CARD, foreground=INK,
        ).pack(side='left')
        tk.Label(
            fmt_header, text='対象：PNG / JPEG / TIFF / WebP / GIF / HEIC / PSD 等',
            font=('Yu Gothic UI', 8), background=CARD, foreground=SUBTLE,
        ).pack(side='right')

        fmt_row = tk.Frame(settings_card, background=CARD)
        fmt_row.pack(fill='x', pady=(4, 0))
        self.format_checks = {}
        for key, label in FORMAT_SPECS:
            cb = tk.Checkbutton(
                fmt_row, text=label, variable=self.format_vars[key],
                command=lambda k=key: self.on_format_toggle(k),
                font=('Segoe UI', 10, 'bold'), background=CARD,
                activebackground=CARD, foreground=INK, activeforeground=INK,
                selectcolor='#FFFFFF', padx=4, cursor='hand2',
            )
            cb.pack(side='left', padx=(0, 12))
            self.format_checks[key] = cb

        self.format_hint = tk.Label(
            fmt_row, text='1形式以上を選択',
            font=('Yu Gothic UI', 8), background=CARD, foreground=SUBTLE,
            anchor='e',
        )
        self.format_hint.pack(side='right')

        tk.Frame(settings_card, background=EDGE, height=1).pack(fill='x', pady=(4, 4))

        ai_header = tk.Frame(settings_card, background=CARD)
        ai_header.pack(fill='x')
        self.ai_check = tk.Checkbutton(
            ai_header, text='AI解析を使う（OpenAI 正式 / Gemini 検証用）',
            variable=self.use_ai_var, command=self.on_ai_toggle,
            font=('Yu Gothic UI', 9, 'bold'), background=CARD,
            activebackground=CARD, foreground=INK, activeforeground=INK,
            selectcolor='#FFFFFF', cursor='hand2',
        )
        self.ai_check.pack(side='left')
        self.ai_mode_badge = tk.Label(
            ai_header, text='ローカル自動分離',
            font=('Yu Gothic UI', 8, 'bold'), background=ACCENT_SOFT,
            foreground=ACCENT, padx=7, pady=1,
        )
        self.ai_mode_badge.pack(side='right')

        # 接続先表示と変更ボタンをメイン画面に配置
        conn_row = tk.Frame(settings_card, background=CARD)
        conn_row.pack(fill='x', pady=(6, 0))
        tk.Label(
            conn_row, text='AI接続先：',
            font=('Yu Gothic UI', 9), background=CARD, foreground=SUBTLE,
        ).pack(side='left')
        self.connection_badge = tk.Label(
            conn_row, text='未接続',
            font=('Yu Gothic UI', 9, 'bold'), background=PANEL,
            foreground=SUBTLE, padx=8, pady=1,
        )
        self.connection_badge.pack(side='left', padx=(4, 0))

        self.disconnect_btn = tk.Button(
            conn_row, text='解除', command=self.disconnect_api,
            font=('Yu Gothic UI', 8), background=CARD, foreground=SUBTLE,
            activebackground=PANEL, relief='groove', padx=7, pady=1,
            state='disabled',
        )
        self.disconnect_btn.pack(side='right')
        self.change_key_btn = tk.Button(
            conn_row, text='APIキー設定…', command=self.open_api_dialog,
            font=('Yu Gothic UI', 8, 'bold'), background=PAPER, foreground=ACCENT,
            activebackground=ACCENT_SOFT, activeforeground=ACCENT_ACTIVE,
            relief='solid', bd=1, padx=9, pady=2, cursor='hand2',
        )
        self.change_key_btn.pack(side='right', padx=(0, 6))

        self.ai_notice_frame = tk.Frame(
            settings_card, background=PANEL, highlightbackground=EDGE,
            highlightthickness=1, padx=8, pady=5,
        )
        self.ai_notice_frame.pack(fill='x', pady=(7, 0))
        self.ai_notice = tk.Label(
            self.ai_notice_frame, text='',
            font=('Yu Gothic UI', 8), background=PANEL, foreground=SUBTLE,
            anchor='w', justify='left', wraplength=560,
        )
        self.ai_notice.pack(fill='x')

        # 中央ドロップエリア（伸縮領域）
        self.drop_area = tk.Frame(
            body, background=PANEL, highlightbackground=DROP_EDGE,
            highlightcolor=ACCENT, highlightthickness=1, padx=14, pady=6,
        )
        self.drop_area.pack(side='top', fill='both', expand=True, pady=(6, 0))

        self.clip_note = tk.Label(
            self.drop_area,
            text='.clip 入力は常にオフラインで SVG・PSD・PNG を保存',
            font=('Yu Gothic UI', 8), background=PANEL, foreground=SUBTLE,
            justify='center', wraplength=560,
        )
        self.clip_note.pack(side='bottom', fill='x')
        self.format_spec_note = tk.Label(
            self.drop_area,
            text='TIFFは全ページ（AI料金はページごと）　アニメは先頭のみ　PSDは合成画像',
            font=('Yu Gothic UI', 8), background=PANEL, foreground=SUBTLE,
            justify='center', wraplength=560,
        )
        self.format_spec_note.pack(side='bottom', fill='x', pady=(0, 2))
        route_divider = tk.Frame(self.drop_area, background=EDGE, height=1)
        route_divider.pack(side='bottom', fill='x', pady=(8, 6))

        center = tk.Frame(self.drop_area, background=PANEL)
        center.pack(expand=True, fill='x')

        drop_title = tk.Label(
            center, text='漫画画像 または .clip をここにドロップ',
            font=('Yu Gothic UI', 14, 'bold'), background=PANEL, foreground=INK,
        )
        drop_title.pack()

        self.drop_subtitle = tk.Label(
            center, text='',
            font=('Yu Gothic UI', 9), background=PANEL, foreground=SUBTLE,
            justify='center', wraplength=540,
        )
        self.drop_subtitle.pack(pady=(1, 5))

        select_btn = tk.Button(
            center, text='ファイルを選ぶ…', command=self.select,
            font=('Yu Gothic UI', 9, 'bold'), foreground=ACCENT, background=CARD,
            activebackground=ACCENT_SOFT, activeforeground=ACCENT_ACTIVE,
            relief='solid', bd=1, padx=14, pady=4, cursor='hand2',
        )
        select_btn.pack()
        self.select_btn = select_btn

        self.drop_surface_widgets = (
            self.drop_area, center, drop_title, self.drop_subtitle,
            self.format_spec_note, self.clip_note,
        )
        self.drop_widgets = (
            body, header, header_left, title_row, title_label, version_badge,
            self.tagline, self.drop_area, center, drop_title, self.drop_subtitle,
            select_btn, route_divider, self.format_spec_note, self.clip_note,
            footer, status_box, self.status,
        )
        for widget in self.drop_widgets:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind('<<DropEnter>>', self.hover)
            widget.dnd_bind('<<DropLeave>>', self.leave)
            widget.dnd_bind('<<Drop>>', self.drop)

        body.bind('<Configure>', self._update_wraplengths)

    def _update_wraplengths(self, event):
        body_w = max(300, event.width - 36)
        card_w = max(260, body_w - 28)
        drop_w = max(260, body_w - 32)
        self.tagline.configure(wraplength=max(200, body_w - 130))
        self.ai_notice.configure(wraplength=max(220, card_w - 18))
        self.drop_subtitle.configure(wraplength=drop_w)
        self.format_spec_note.configure(wraplength=drop_w)
        self.clip_note.configure(wraplength=drop_w)
        self.status.configure(wraplength=max(240, body_w - 22))

    def is_api_connected(self):
        return bool(self.verified_provider in VALID_PROVIDERS and self.verified_api_key)

    def next_verify_token(self):
        self._verify_seq += 1
        return self._verify_seq

    def selected_formats(self):
        """選択中の漫画画像出力形式を小文字タプルで返す。"""
        return tuple(key for key, _ in FORMAT_SPECS if self.format_vars[key].get())

    def on_format_toggle(self, toggled_key):
        """出力形式の未選択を防ぎ、ドロップ枠の説明を同期する。"""
        if not self.selected_formats():
            self.format_vars[toggled_key].set(True)
            self.format_hint.configure(text='出力形式は1つ以上選んでください', foreground=WARN_INK)
        else:
            self.format_hint.configure(text='1形式以上を選択', foreground=SUBTLE)
        self.update_ai_state()
        self.update_format_summary()

    def update_format_summary(self):
        labels = format_labels(self.selected_formats())
        if self.selected_formats() == ('tiff',):
            mode = '原寸の統合画像をローカルで'
        elif not self.use_ai_var.get():
            mode = 'ローカル自動分離で'
        elif self.is_api_connected():
            mode = f'{self.verified_provider} AI解析で'
        else:
            mode = 'API接続後に'
        self.drop_subtitle.configure(
            text=f'{mode}{labels} を保存'
        )

    def stop_ai(self):
        self._stop_ai.set()
        self._stop_ai = Event()

    def on_ai_toggle(self):
        if not self.use_ai_var.get():
            self.stop_ai()
        self.update_ai_state()
        self.update_format_summary()
        if self.use_ai_var.get() and self.selected_formats() != ('tiff',) and not self.is_api_connected():
            self.open_api_dialog()

    def open_api_dialog(self, initial_notice=''):
        """共通のAPIキー設定ダイアログを1つだけ開く（既存なら前面へ）。"""
        if self.key_dialog is not None and not self.key_dialog.closed:
            if initial_notice:
                self.key_dialog.set_notice(initial_notice, is_warning=True)
            self.key_dialog.bring_to_front()
            return self.key_dialog
        self.key_dialog = ApiKeyDialog(
            self,
            initial_notice=initial_notice,
            verify_fn=self.verify_fn,
            debounce_ms=self.verify_debounce_ms,
        )
        return self.key_dialog

    def on_api_connected(self, provider, api_key):
        """検証成功した接続先とキーをメモリ上へ反映する。"""
        self.stop_ai()
        self.verified_provider = provider
        self.verified_api_key = api_key
        self.update_ai_state()
        self.update_format_summary()

    def on_api_dialog_closed(self, dialog):
        if self.key_dialog is dialog:
            self.key_dialog = None

    def disconnect_api(self):
        """API接続を解除し、未送信のリクエストを止める。"""
        self.stop_ai()
        self.verified_provider = None
        self.verified_api_key = ''
        self.use_ai_var.set(False)
        self.update_ai_state()
        self.update_format_summary()

    def update_ai_state(self):
        """AI解析チェックと接続状態に応じてメイン画面の表示を更新する。"""
        use_ai = self.use_ai_var.get() and self.selected_formats() != ('tiff',)
        connected = self.is_api_connected()

        if connected:
            self.connection_badge.configure(
                text=('Gemini 検証用' if self.verified_provider=='Gemini' else 'OpenAI')+'（接続済み）',
                background=ACCENT_SOFT, foreground=ACCENT,
            )
            self.change_key_btn.configure(text='変更')
            self.disconnect_btn.configure(state='normal', foreground=SUBTLE, cursor='hand2')
        else:
            self.connection_badge.configure(
                text='未接続',
                background=WARN_BG if use_ai else PANEL,
                foreground=WARN_INK if use_ai else SUBTLE,
            )
            self.change_key_btn.configure(text='APIキー設定…')
            self.disconnect_btn.configure(state='disabled', foreground=MUTED, cursor='')

        if not use_ai:
            self.ai_mode_badge.configure(
                text=('ローカル原寸保存' if self.selected_formats()==('tiff',) else 'ローカル自動分離'), background=ACCENT_SOFT, foreground=ACCENT,
            )
            self.ai_notice_frame.configure(background=PANEL, highlightbackground=EDGE)
            self.ai_notice.configure(
                text=('TIFFのみはAIを使用せず、全ページを原寸で保存します。' if self.selected_formats()==('tiff',) else '原稿の送信なし。台詞は仮文字「要確認」、背景は周囲の色で補います。'),
                background=PANEL, foreground=SUBTLE,
            )
            return

        if connected:
            dest = provider_destination_label(self.verified_provider)
            self.ai_mode_badge.configure(
                text='外部送信・従量課金', background=WARN_BG, foreground=WARN_INK,
            )
            self.ai_notice_frame.configure(background=WARN_BG, highlightbackground=WARN_EDGE)
            self.ai_notice.configure(
                text=(
                    f'原稿画像を {dest} へ外部送信します。{self.verified_provider} のAI利用料'
                    '（従量課金・複数ページTIFFはページごと）がかかります。'
                ),
                background=WARN_BG, foreground=WARN_INK,
            )
            return

        self.ai_mode_badge.configure(
            text='API未接続（送信停止）', background=WARN_BG, foreground=WARN_INK,
        )
        self.ai_notice_frame.configure(background=WARN_BG, highlightbackground=WARN_EDGE)
        self.ai_notice.configure(
            text=(
                '「APIキー設定…」から接続してください。'
                '接続後のAI解析は原稿を送信し、料金がかかります。'
            ),
            background=WARN_BG, foreground=WARN_INK,
        )

    def _set_folder_enabled(self, enabled):
        if enabled:
            self.folder.configure(
                state='normal', background=ACCENT, foreground='white', cursor='hand2',
            )
        else:
            self.folder.configure(
                state='disabled', background=DISABLED_BG, foreground=DISABLED_FG, cursor='',
            )

    def _set_error_enabled(self, enabled):
        if enabled:
            self.error.configure(
                state='normal', background=ERR_BG, foreground=ERR_INK, cursor='hand2',
            )
        else:
            self.error.configure(
                state='disabled', background=PAPER, foreground=MUTED, cursor='',
            )

    def _render_running_status(self):
        if not self.current_job:
            self.status.configure(text=f'{self.active} 件の変換を受け付けました。', foreground=INK)
            return
        waiting = max(0, self.active - 1)
        tail = f'（待機 {waiting} 件）' if waiting else ''
        line1 = f'{self.current_job.path.name} を処理中…{tail}'
        line2 = self.current_progress or '変換中…'
        self.status.configure(text=f'{line1}\n{line2}', foreground=INK)

    def _notify_api_required(self, blocked_count):
        """API未接続時に漫画画像の自動送信を止め、進行中の変換を保ったまま案内する。"""
        notice = (
            f'API未接続のため漫画画像 {blocked_count} 件は送信しませんでした。'
            'APIキーを接続するか、AI解析をオフにしてローカル分離を使ってください。'
        )
        self.ai_notice_frame.configure(background=WARN_BG, highlightbackground=WARN_EDGE)
        self.ai_notice.configure(text=notice, background=WARN_BG, foreground=WARN_INK)
        if not self.active:
            self.status.configure(text=notice, foreground=WARN_INK)
        self.open_api_dialog(initial_notice=notice)

    def hover(self, event):
        self.drop_area.configure(highlightbackground=ACCENT, highlightthickness=2)
        for widget in self.drop_surface_widgets:
            widget.configure(background=PANEL_HOVER)
        return 'copy'

    def leave(self, event=None):
        self.drop_area.configure(highlightbackground=DROP_EDGE, highlightthickness=1)
        for widget in self.drop_surface_widgets:
            widget.configure(background=PANEL)
        return 'copy'

    def drop(self, event):
        self.leave()
        self.enqueue(self.root.tk.splitlist(event.data))
        return 'copy'

    def select(self):
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title='漫画画像 または .clip ファイルを選ぶ',
            filetypes=[
                ('対応ファイル (漫画画像・PSD・.clip)', f'{IMAGE_FILE_PATTERNS} *.clip'),
                ('漫画画像・PSD (PNG/JPEG/TIFF/WebP/GIF/BMP/AVIF/HEIC/PSD)', IMAGE_FILE_PATTERNS),
                ('CLIP STUDIO PAINT (.clip)', '*.clip'),
                ('すべてのファイル', '*.*'),
            ],
        )
        self.enqueue(paths)

    def enqueue(self, paths):
        """投入時点の設定をジョブへ固定して変換キューへ積む。"""
        raw_paths = [raw for raw in paths if raw]
        if not raw_paths:
            return

        use_ai = self.use_ai_var.get() and self.selected_formats() != ('tiff',)
        connected = self.is_api_connected()
        if use_ai and not connected:
            image_paths = [raw for raw in raw_paths if classify_input(raw) == 'image']
            other_paths = [raw for raw in raw_paths if classify_input(raw) != 'image']
            if image_paths:
                # API未接続時は漫画画像を勝手に送らない（進行中の変換は維持）
                self._notify_api_required(len(image_paths))
            if not other_paths:
                return
            raw_paths = other_paths

        jobs = build_jobs(
            raw_paths,
            formats=self.selected_formats(),
            use_ai=use_ai,
            api_key=self.verified_api_key if (use_ai and connected) else '',
        )
        if not jobs:
            return
        if not self.active:
            self.finished = 0
            self.failed = 0
            self.latest_error = None
            self.errors = []
            self.latest_summary = ''
            self.current_job = None
            self.current_progress = ''
            self._set_error_enabled(False)
        for job in jobs:
            if job.use_ai:
                job = replace(job, cancelled=self._stop_ai)
            self.pending.put(job)
            self.active += 1
        self._render_running_status()

    def work(self):
        while True:
            job = self.pending.get()
            meta = job.meta
            self.events.put(('running', meta, None))

            def report_progress(message, _meta=meta):
                text = str(message).strip()
                if text:
                    self.events.put(('progress', _meta, text))

            try:
                if job.cancelled and job.cancelled.is_set():
                    raise ValueError('AI解析が解除されたため、待機中の原稿は送信していません。')
                guard = cloud.cancelled.set(job.cancelled.is_set if job.cancelled else None)
                try:
                    result = execute_job(job, report_progress)
                finally:
                    cloud.cancelled.reset(guard)
                self.events.put(('done', meta, result))
            except Exception as error:
                raw_message = str(error) or type(error).__name__
                safe_message = scrub_secret(raw_message, job.api_key)
                self.events.put(('failed', meta, safe_message))

    def drain_events(self):
        """ワーカースレッドからの通知をメインスレッドで処理する。"""
        try:
            while True:
                event = self.events.get_nowait()
                state = event[0]
                if state in ('verify_ok', 'verify_err'):
                    _, token, key, value = event
                    if self.key_dialog is not None:
                        self.key_dialog.handle_verify_result(
                            token, key, ok=(state == 'verify_ok'), value=value,
                        )
                    continue

                _, meta, payload = event
                if state == 'running':
                    self.current_job = meta
                    if meta.kind == 'clip':
                        self.current_progress = 'オフライン経路で SVG・PSD・PNG を変換中…'
                    elif meta.kind == 'image':
                        self.current_progress = (
                            'AI解析で吹き出し・文字を分離中…' if meta.use_ai
                            else 'ローカルで吹き出し・文字を自動分離中…'
                        )
                    else:
                        self.current_progress = 'ファイル形式を確認中…'
                    self._render_running_status()
                    continue
                if state == 'progress':
                    if self.current_job and self.current_job.path == meta.path:
                        self.current_progress = payload
                        self._render_running_status()
                    continue

                self.active = max(0, self.active - 1)
                if state == 'failed':
                    self.failed += 1
                    self.errors.append(f'{meta.path.name}\n{payload}')
                    self.latest_error = '\n\n'.join(self.errors)
                    self._set_error_enabled(True)
                else:
                    self.finished += 1
                    self.latest = payload
                    self._set_folder_enabled(True)
                    summary = getattr(payload, 'summary', '')
                    if summary:
                        self.latest_summary = str(summary).strip()
                    elif meta.kind == 'clip':
                        self.latest_summary = 'オフライン経路で SVG・PSD・PNG と変換メモを保存しました。'
                    else:
                        self.latest_summary = '変換結果を保存しました。'

                if self.active:
                    self.current_job = None
                    self.current_progress = ''
                    self._render_running_status()
                    continue

                self.current_job = None
                self.current_progress = ''
                headline = f'{self.finished} 件完了' if self.finished else ''
                if self.failed:
                    headline += ('  ／  ' if headline else '') + f'{self.failed} 件失敗'
                if self.finished:
                    detail = self.latest_summary or '変換結果を保存しました。'
                    if self.finished > 1 and self.latest_summary:
                        detail = f'最新結果：{self.latest_summary}'
                    color = ACCENT if not self.failed else WARN_INK
                else:
                    detail = '「エラーの詳細」で理由を確認できます。'
                    color = ERR_INK
                self.status.configure(text=f'{headline}\n{detail}', foreground=color)
        except Empty:
            pass

    def poll(self):
        self.drain_events()
        self.root.after(100, self.poll)

    def open_folder(self):
        if self.latest:
            try:
                os.startfile(self.latest.directory)
            except OSError as error:
                messagebox.showerror('CLIP Drop', str(error), parent=self.root)

    def open_manual(self):
        if getattr(sys, 'frozen', False):
            manual = Path(sys.executable).resolve().with_name('CLIP-Drop-manual.pdf')
        else:
            manual = Path(__file__).resolve().parent / 'docs' / 'CLIP-Drop-manual.pdf'
        try:
            os.startfile(manual)
        except FileNotFoundError:
            messagebox.showerror(
                'CLIP Drop',
                'マニュアルが見つかりません。配布ZIPをすべて展開してください。',
                parent=self.root,
            )
        except OSError:
            messagebox.showerror(
                'CLIP Drop',
                'PDFを開けませんでした。WindowsでPDFを開くアプリを確認してください。',
                parent=self.root,
            )

    def show_error(self):
        if self.latest_error:
            messagebox.showerror('CLIP Drop', self.latest_error, parent=self.root)


if __name__ == '__main__':
    app = DropWindow()
    app.enqueue(sys.argv[1:])
    app.root.mainloop()
