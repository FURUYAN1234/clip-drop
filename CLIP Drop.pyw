"""Windows drag-and-drop entry point for CLIP Drop v1.0.4."""
from dataclasses import replace
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
import cloud
from clip_mcp import Bridge
from manual_update import check_update, install, acknowledge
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


APP_VERSION = 'v1.0.4'
APP_TITLE = f'CLIP Drop {APP_VERSION}'

from jobs import (FORMAT_SPECS, DEFAULT_FORMATS, IMAGE_EXTENSIONS, IMAGE_SUFFIXES,
                  IMAGE_FILE_PATTERNS, CLIP_SUFFIX, JobMeta, ConversionJob,
                  classify_input, build_jobs, format_labels, scrub_secret)
from diagnostics import preflight

VALID_PROVIDERS = frozenset({cloud.OPENAI})
VERIFY_DEBOUNCE_MS = 500
AUTO_VERIFY_MIN_LEN = 15

# 和紙と深緑を基調とした高コントラスト配色
PAPER = '#F6F3ED'
CARD = '#FBF9F5'
PANEL = '#EDE9E0'
PANEL_HOVER = '#E3ECE7'
PANEL_LOCKED = '#E7E4DC'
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


def detect_api_provider(raw_key):
    """APIキーの先頭文字から OpenAI キー候補か非対応かを仮判定する（キー自体は返さない）。"""
    key = (raw_key or '').strip()
    if not key:
        return 'empty', 'キー未入力'
    if key.startswith(cloud.UNSUPPORTED_PREFIXES):
        return 'unsupported', '非対応のキーです（送信しません）'
    if key.startswith('sk-'):
        if len(key) >= AUTO_VERIFY_MIN_LEN:
            try:
                cloud.provider(key)
            except ValueError:
                return 'unsupported', '非対応の形式です（送信しません）'
        return 'openai', '仮判定：OpenAI'
    return 'unsupported', '非対応のキーです（送信しません）'


def provider_destination_label(_provider=None):
    """送信先の表示名を返す（OpenAI専用）。"""
    return cloud.OPENAI


def execute_job(job, progress_callback, clip_converter=None, page_converter=None):
    """ジョブ種別に応じて漫画画像変換または従来の .clip 変換を実行する。"""
    clip_fn = convert if clip_converter is None else clip_converter
    page_fn = convert_page if page_converter is None else page_converter
    if job.review and job.kind in ('clip', 'image'):
        notes = preflight(job.path, job.formats)
        if not job.review(None, notes, 'preflight'):
            raise ValueError('事前診断で中止しました。原稿は送信していません。')
    if job.kind == 'clip':
        return clip_fn(job.path)
    if job.kind == 'image':
        return page_fn(job.path, job.formats, job.use_ai, job.api_key, progress_callback,
                       **({"review": job.review} if job.review else {}),
                       **({"layout": job.layout, "panel_picker": job.panel_picker} if job.layout != "flat" else {}))
    if job.path.is_dir():
        raise ValueError(
            'フォルダーは変換できません。PNG・JPEG・TIFF・WebP・GIF・BMP・AVIF・HEIC・PSD 等の漫画画像、または .clip ファイルを選んでください。'
        )
    raise ValueError(
        '対応していない形式です。PNG・JPEG・TIFF・WebP・GIF・BMP・AVIF・HEIC・PSD 等の漫画画像、または .clip ファイルを選んでください。'
    )


class ApiKeyDialog:
    """OpenAI 専用のAPIキー入力・自動検証ダイアログ（1欄入力・成功時自動閉じ）。"""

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
        self._inflight_token = None
        self._last_failed_key = None
        self._pasted = False

        self.window = tk.Toplevel(owner.root)
        self.window.title(f'OpenAI APIキー設定 · {APP_TITLE}')
        self.window.configure(background=PAPER)
        self.window.transient(owner.root)
        self.window.resizable(True, False)
        self.window.geometry('560x390')
        self.window.minsize(480, 380)
        self.window.protocol('WM_DELETE_WINDOW', self.close)

        self.key_var = tk.StringVar(value='')
        self.show_key_var = tk.BooleanVar(value=False)
        self.key_var.trace_add('write', self._on_key_edited)

        body = tk.Frame(self.window, background=PAPER, padx=16, pady=12)
        body.pack(fill='both', expand=True)

        tk.Label(
            body, text='OpenAI APIキー設定（必須）',
            font=('Yu Gothic UI', 12, 'bold'), background=PAPER, foreground=INK,
            anchor='w',
        ).pack(fill='x')

        # API入力前に外部送信・従量課金・自動送信しない旨を明記
        fee_box = tk.Frame(
            body, background=WARN_BG, highlightbackground=WARN_EDGE,
            highlightthickness=1, padx=10, pady=6,
        )
        fee_box.pack(fill='x', pady=(8, 9))
        self.fee_label = tk.Label(
            fee_box,
            text=(
                '分離する原稿はOpenAIに外部送信し、'
                'API利用料がかかります（従量課金、複数ページTIFFはページごと）。'
                '接続だけでは画像は自動送信されません。キーはアプリ終了時に破棄します。'
            ),
            font=('Yu Gothic UI', 8), background=WARN_BG, foreground=WARN_INK,
            anchor='w', justify='left', wraplength=425,
        )
        self.fee_label.pack(fill='x')

        tk.Label(
            body, text='OpenAI APIキー',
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
            detect_row, text='sk- で始まる OpenAI APIキーのみ対応（非対応キーは送信しません）',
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
            text=initial_notice or '貼り付けると接続を確認し、成功するとこの窓が閉じます。',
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
        # 貼付け直後の値反映後にデバウンス検証を走らせる（非対応キーは送信しない）
        self._pasted = True
        self.window.after(10, self._schedule_after_paste)

    def _schedule_after_paste(self):
        if self.closed or not self._pasted:
            return
        key = self.current_key()
        if not key or key == self._inflight_key or key == self._last_failed_key:
            return
        kind, _ = detect_api_provider(key)
        if kind != 'openai':
            self._pasted = False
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
        if provider == 'openai':
            self.provider_badge.configure(text=badge_text, background=ACCENT_SOFT, foreground=ACCENT)
        elif provider == 'unsupported':
            self.provider_badge.configure(text=badge_text, background=ERR_BG, foreground=ERR_INK)
        else:
            self.provider_badge.configure(text=badge_text, background=PANEL, foreground=SUBTLE)

        if not key:
            self._pasted = False
            self._set_confirm_enabled(False)
            self.status_label.configure(
                text='貼り付けると接続を確認し、成功するとこの窓が閉じます。',
                foreground=SUBTLE,
            )
            return

        if key == self._inflight_key:
            self.verify_token = self._inflight_token
        self._set_confirm_enabled(key != self._inflight_key)

        if provider == 'unsupported':
            self._pasted = False
            self.status_label.configure(
                text='非対応のキーです。OpenAI APIキー（sk- で始まるキー）を入力してください。送信しません。',
                foreground=ERR_INK,
            )
            return

        should_auto = (self._pasted and len(key) >= AUTO_VERIFY_MIN_LEN) or (
            provider == 'openai' and len(key) >= AUTO_VERIFY_MIN_LEN
        )
        if should_auto and key != self._inflight_key and key != self._last_failed_key:
            self._schedule_debounce(token)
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
            self.status_label.configure(text='OpenAI APIキーを入力してください。', foreground=WARN_INK)
            return
        # 非対応キー・形式不正は外部送信せずローカルでエラーにする
        try:
            cloud.provider(key)
        except ValueError as error:
            self._last_failed_key = key
            self._set_confirm_enabled(True)
            safe_message = scrub_secret(error, key)
            self.status_label.configure(text=f'接続確認に失敗しました：{safe_message}', foreground=ERR_INK)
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
        self.status_label.configure(text='OpenAI 接続先を検証しています…', foreground=ACCENT)

        def worker():
            try:
                provider = self.verify_fn(key)
                if provider in VALID_PROVIDERS:
                    self.owner.events.put(('verify_ok', token, key, provider))
                else:
                    self.owner.events.put((
                        'verify_err', token, key,
                        'OpenAI として認識できませんでした。OpenAI APIキーをご確認ください。',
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
        init_w = min(700, max(500, screen_w - 60)) if screen_w > 0 else 650
        init_h = min(660, max(520, screen_h - 90)) if screen_h > 0 else 610
        self.root.geometry(f'{init_w}x{init_h}')
        self.root.minsize(600, min(600, init_h))

        self.verify_fn = verify_key if verify_fn is None else verify_fn
        self.verify_debounce_ms = verify_debounce_ms
        self.pending = Queue()
        self.events = Queue()
        self.active = 0
        self.finished = 0
        self.failed = 0
        self.diff_window = None
        self.latest = None
        self.latest_error = None
        self.errors = []
        self.latest_summary = ''
        self.current_job = None
        self.current_progress = ''

        # 検証済みOpenAI接続情報（メモリ内のみ・永続化しない）
        self.verified_provider = None
        self.verified_api_key = ''
        self.key_dialog = None
        self._verify_seq = 0
        self._stop_ai = Event()
        self._tools_unlocked = False

        self.format_vars = {
            key: tk.BooleanVar(value=(key in DEFAULT_FORMATS))
            for key, _ in FORMAT_SPECS
        }

        self._build_ui()
        self.bridge = Bridge(self, IMAGE_SUFFIXES)
        self.update_ai_state()
        self.update_format_summary()

        Thread(target=self.work, daemon=True).start()
        self.poll_timer = self.root.after(100, self.poll)
        # 初回起動時にOpenAI APIキー設定窓を自動で開く
        self.open_api_dialog()

    def _build_ui(self):
        body = tk.Frame(self.root, background=PAPER, padx=16, pady=10)
        body.pack(fill='both', expand=True)

        # ヘッダー：アプリ名・版番号・概要・マニュアル取得
        header = tk.Frame(body, background=PAPER)
        header.pack(side='top', fill='x')
        header_left = tk.Frame(header, background=PAPER)
        header_left.pack(side='left', fill='x', expand=True)

        title_row = tk.Frame(header_left, background=PAPER)
        title_row.pack(fill='x')
        title_label = tk.Label(
            title_row, text='CLIP Drop', font=('Segoe UI', 18, 'bold'),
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
            text='1枚に統合された漫画から、OpenAI解析で吹き出しと台詞を分離',
            font=('Yu Gothic UI', 9), background=PAPER, foreground=SUBTLE,
            anchor='w', justify='left', wraplength=480,
        )
        self.tagline.pack(fill='x', pady=(1, 0))

        self.manual_btn = tk.Button(
            header, text='マニュアル取得', command=self.open_manual,
            font=('Yu Gothic UI', 9), foreground=DISABLED_FG, background=DISABLED_BG,
            activebackground=ACCENT_SOFT, activeforeground=ACCENT_ACTIVE,
            disabledforeground=DISABLED_FG, relief='solid', bd=1, padx=9, pady=2,
            state='disabled',
        )
        self.manual_btn.pack(side='right', anchor='n', pady=(2, 0))

        # 1行3つのツールボタン：更新確認・MCP接続・MCP切断
        tools_row = tk.Frame(body, background=PAPER)
        tools_row.pack(side='top', fill='x', pady=(6, 0))
        self.update_btn = tk.Button(
            tools_row, text='更新を確認', command=lambda: check_update(self, APP_VERSION),
            font=('Yu Gothic UI', 8, 'bold'), background=DISABLED_BG,
            foreground=DISABLED_FG, activebackground=ACCENT_SOFT,
            activeforeground=ACCENT_ACTIVE, disabledforeground=DISABLED_FG,
            relief='solid', bd=1, padx=10, pady=2, state='disabled',
        )
        self.update_btn.pack(side='left')
        self.mcp_connect_btn = tk.Button(
            tools_row, text='MCP接続',
            font=('Yu Gothic UI', 8, 'bold'), background=DISABLED_BG,
            foreground=DISABLED_FG, activebackground=ACCENT_SOFT,
            activeforeground=ACCENT_ACTIVE, disabledforeground=DISABLED_FG,
            relief='solid', bd=1, padx=10, pady=2, state='disabled',
        )
        self.mcp_connect_btn.pack(side='left', padx=(6, 0))
        self.mcp_disconnect_btn = tk.Button(
            tools_row, text='MCP切断',
            font=('Yu Gothic UI', 8, 'bold'), background=DISABLED_BG,
            foreground=DISABLED_FG, activebackground=PANEL,
            activeforeground=INK, disabledforeground=DISABLED_FG,
            relief='solid', bd=1, padx=10, pady=2, state='disabled',
        )
        self.mcp_disconnect_btn.pack(side='left', padx=(6, 0))

        # 下部フッターを先に固定配置し、縦768pxやリサイズ時でも操作ボタンを隠さない
        footer = tk.Frame(body, background=PAPER)
        footer.pack(side='bottom', fill='x', pady=(6, 0))

        status_box = tk.Frame(
            footer, background=CARD, highlightbackground=EDGE,
            highlightthickness=1, padx=10, pady=6,
        )
        status_box.pack(fill='x')
        self.status = tk.Label(
            status_box,
            text='変換を始めるには「APIキー設定…」でOpenAIに接続してください。',
            font=('Yu Gothic UI', 9), foreground=WARN_INK, background=CARD,
            anchor='w', justify='left', wraplength=580,
        )
        self.status_details = tk.Button(status_box, text='全文', command=self.show_full_status,
                                        font=('Yu Gothic UI', 8), foreground=ACCENT, background=CARD,
                                        relief='solid', bd=1, padx=5)
        self.status_details.pack(side='right', padx=(6, 0))
        self.status.pack(fill='x')
        self.status.bind('<Button-1>', self.show_full_status)
        self.status.bind('<Return>', self.show_full_status)
        self.status.bind('<space>', self.show_full_status)
        self.status.configure(cursor='hand2', takefocus=True, height=2, anchor='nw')

        actions = tk.Frame(footer, background=PAPER)
        actions.pack(fill='x', pady=(6, 0))
        self.folder = tk.Button(
            actions, text='結果フォルダーを開く', command=self.open_folder,
            font=('Yu Gothic UI', 9, 'bold'), background=DISABLED_BG,
            foreground=DISABLED_FG, activebackground=ACCENT_ACTIVE,
            activeforeground='white', disabledforeground=DISABLED_FG,
            padx=12, pady=3, state='disabled', relief='flat',
        )
        self.folder.pack(side='left')
        self.error = tk.Button(
            actions, text='エラーの詳細', command=self.show_error,
            font=('Yu Gothic UI', 9), background=PAPER, foreground=MUTED,
            activebackground=ERR_BG, activeforeground=ERR_INK,
            disabledforeground=MUTED, padx=10, pady=3,
            state='disabled', relief='flat',
        )
        self.error.pack(side='right')
        self.difference = tk.Button(actions, text='差分を見る', command=self.show_difference,
            font=('Yu Gothic UI', 9), background=PAPER, foreground=ACCENT, relief='flat',
            disabledforeground=MUTED, padx=8, pady=3, state='disabled')
        self.difference.pack(side='left', padx=6)

        # 上部設定カード：漫画画像用の出力形式とOpenAI接続状態
        settings_card = tk.Frame(
            body, background=CARD, highlightbackground=EDGE,
            highlightthickness=1, padx=12, pady=8,
        )
        settings_card.pack(side='top', fill='x', pady=(6, 0))

        fmt_header = tk.Frame(settings_card, background=CARD)
        fmt_header.pack(fill='x')
        tk.Label(
            fmt_header, text='漫画画像の書き出し形式',
            font=('Yu Gothic UI', 9, 'bold'), background=CARD, foreground=INK,
        ).pack(side='left')
        tk.Label(
            fmt_header, text='PNG・JPEG・TIFF・PSD など',
            font=('Yu Gothic UI', 8), background=CARD, foreground=SUBTLE,
        ).pack(side='right')

        fmt_row = tk.Frame(settings_card, background=CARD)
        fmt_row.pack(fill='x', pady=(3, 0))
        self.format_checks = {}
        for key, label in FORMAT_SPECS:
            cb = tk.Checkbutton(
                fmt_row, text=label, variable=self.format_vars[key],
                command=lambda k=key: self.on_format_toggle(k),
                font=('Segoe UI', 10, 'bold'), background=CARD,
                activebackground=CARD, foreground=INK, activeforeground=INK,
                disabledforeground=MUTED, selectcolor='#FFFFFF', padx=4,
                state='disabled',
            )
            cb.pack(side='left', padx=(0, 12))
            self.format_checks[key] = cb

        self.review_var = tk.BooleanVar(value=False)
        self.review_check = tk.Checkbutton(
            fmt_row, text='事前診断・吹き出し確認', variable=self.review_var, command=self.update_format_summary,
            font=('Yu Gothic UI', 9, 'bold'), background=CARD, foreground=ACCENT,
            disabledforeground=MUTED, activebackground=CARD, state='disabled')
        self.review_check.pack(side='left', padx=(4, 0))
        layout_row = tk.Frame(settings_card, background=CARD)
        layout_row.pack(fill='x', pady=(3,0))
        tk.Label(layout_row, text='画像のレイヤー整理', font=('Yu Gothic UI', 9, 'bold'),
                 foreground=INK, background=CARD).pack(side='left', padx=(0,10))
        self.layout_var = tk.StringVar(value='materials')
        self.layout_buttons = []
        for value, label in (('materials','素材別'), ('panels','コマ別（変換前に囲む）'), ('flat','素材分解なし')):
            button = tk.Radiobutton(layout_row, text=label, variable=self.layout_var, value=value,
                                    command=self.update_layout_hint,
                                    font=('Yu Gothic UI',9), background=CARD, foreground=INK,
                                    activebackground=CARD, selectcolor='#FFFFFF', state='disabled')
            button.pack(side='left',padx=(0,12))
            self.layout_buttons.append(button)
        self.layout_hint = tk.Label(settings_card, text='', font=('Yu Gothic UI', 9),
                                    background=CARD, foreground=ACCENT, anchor='w', justify='left')
        self.layout_hint.pack(fill='x', padx=3, pady=(2, 1))
        self.format_hint = tk.Label(
            fmt_header, text='API接続後に選択可能',
            font=('Yu Gothic UI', 8), background=CARD, foreground=SUBTLE,
            anchor='e',
        )
        self.format_hint.pack(side='left', padx=(12, 0))

        tk.Frame(settings_card, background=EDGE, height=1).pack(fill='x', pady=(4, 5))

        # OpenAI接続先表示と設定/再設定・解除ボタン（APIキー設定ボタンは未接続でも常に有効）
        conn_row = tk.Frame(settings_card, background=CARD)
        conn_row.pack(fill='x')
        tk.Label(
            conn_row, text='接続先：',
            font=('Yu Gothic UI', 9, 'bold'), background=CARD, foreground=INK,
        ).pack(side='left')
        self.connection_badge = tk.Label(
            conn_row, text='未接続（ロック中）',
            font=('Yu Gothic UI', 8, 'bold'), background=WARN_BG,
            foreground=WARN_INK, padx=8, pady=1,
        )
        self.connection_badge.pack(side='left', padx=(4, 0))
        self.ai_mode_badge = tk.Label(
            conn_row, text='API未接続（全機能ロック）',
            font=('Yu Gothic UI', 8, 'bold'), background=WARN_BG,
            foreground=WARN_INK, padx=7, pady=1,
        )
        self.ai_mode_badge.pack(side='left', padx=(6, 0))

        self.disconnect_btn = tk.Button(
            conn_row, text='解除', command=self.disconnect_api,
            font=('Yu Gothic UI', 8), background=CARD, foreground=MUTED,
            activebackground=PANEL, disabledforeground=MUTED,
            relief='groove', padx=7, pady=1, state='disabled',
        )
        self.disconnect_btn.pack(side='right')
        self.change_key_btn = tk.Button(
            conn_row, text='APIキー設定…', command=self.open_api_dialog,
            font=('Yu Gothic UI', 8, 'bold'), background=ACCENT, foreground='white',
            activebackground=ACCENT_ACTIVE, activeforeground='white',
            relief='flat', padx=10, pady=2, cursor='hand2',
        )
        self.change_key_btn.pack(side='right', padx=(0, 6))

        self.ai_notice_frame = tk.Frame(
            settings_card, background=WARN_BG, highlightbackground=WARN_EDGE,
            highlightthickness=1, padx=8, pady=5,
        )
        self.ai_notice_frame.pack(fill='x', pady=(6, 0))
        self.ai_notice = tk.Label(
            self.ai_notice_frame, text='',
            font=('Yu Gothic UI', 8), background=WARN_BG, foreground=WARN_INK,
            anchor='w', justify='left', wraplength=560,
        )
        self.ai_notice.pack(fill='x')

        # 中央ドロップエリア（伸縮領域）
        self.drop_area = tk.Frame(
            body, background=PANEL_LOCKED, highlightbackground=EDGE,
            highlightcolor=ACCENT, highlightthickness=1, padx=14, pady=6,
        )
        self.drop_area.pack(side='top', fill='both', expand=True, pady=(6, 0))

        self.clip_note = tk.Label(
            self.drop_area,
            text='.clip 入力（SVG・PSD・PNG保存）も OpenAI API 接続後に利用できます',
            font=('Yu Gothic UI', 8), background=PANEL_LOCKED, foreground=MUTED,
            justify='center', wraplength=560,
        )
        self.clip_note.pack(side='bottom', fill='x')
        self.format_spec_note = tk.Label(
            self.drop_area,
            text='TIFFは全ページ（AI解析時はページごとに課金）　アニメは先頭のみ　PSDは合成画像',
            font=('Yu Gothic UI', 8), background=PANEL_LOCKED, foreground=MUTED,
            justify='center', wraplength=560,
        )
        self.format_spec_note.pack(side='bottom', fill='x', pady=(0, 2))
        route_divider = tk.Frame(self.drop_area, background=EDGE, height=1)
        route_divider.pack(side='bottom', fill='x', pady=(6, 5))

        center = tk.Frame(self.drop_area, background=PANEL_LOCKED)


        self.drop_title = tk.Label(
            center, text='画像・.clip をここにドロップ',
            font=('Yu Gothic UI', 13, 'bold'), background=PANEL_LOCKED, foreground=MUTED,
        )


        self.drop_subtitle = tk.Label(
            center, text='',
            font=('Yu Gothic UI', 9), background=PANEL_LOCKED, foreground=MUTED,
            justify='center', wraplength=540,
        )


        self.select_btn = tk.Button(
            center, text='ファイルを選ぶ…', command=self.select,
            font=('Yu Gothic UI', 9, 'bold'), foreground=DISABLED_FG, background=DISABLED_BG,
            activebackground=ACCENT_SOFT, activeforeground=ACCENT_ACTIVE,
            disabledforeground=DISABLED_FG, relief='solid', bd=1,
            padx=14, pady=3, state='disabled',
        )
        self.select_btn.pack(side='right', padx=(8, 2))
        self.drop_title.pack()
        self.drop_subtitle.pack(pady=(1, 2))
        # Always reserve room for file selection, even with multiline status messages.
        center.pack(side='top', fill='x', expand=True, before=self.clip_note)
        self.drop_area.bind('<Configure>', self._fit_drop_notes)
        self.route_divider = route_divider

        self.drop_surface_widgets = (
            self.drop_area, center, self.drop_title, self.drop_subtitle,
            self.format_spec_note, self.clip_note,
        )
        self.drop_widgets = (
            body, header, header_left, title_row, title_label, version_badge,
            self.tagline, tools_row, self.drop_area, center, self.drop_title,
            self.drop_subtitle, self.select_btn, route_divider,
            self.format_spec_note, self.clip_note, footer, status_box, self.status,
        )
        for widget in self.drop_widgets:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind('<<DropEnter>>', self.hover)
            widget.dnd_bind('<<DropLeave>>', self.leave)
            widget.dnd_bind('<<Drop>>', self.drop)

        body.bind('<Configure>', self._update_wraplengths)

    def show_full_status(self, _event=None):
        messagebox.showinfo('処理状況', self.status.cget('text'), parent=self.root)

    def _fit_drop_notes(self, event):
        compact = event.height < self.select_btn.master.winfo_reqheight() + 90
        if compact == getattr(self, '_compact_drop', False):
            return
        self._compact_drop = compact
        if compact:
            self.clip_note.pack_forget()
            self.format_spec_note.pack_forget()
            self.route_divider.pack_forget()
        else:
            self.clip_note.pack(side='bottom', fill='x')
            self.format_spec_note.pack(side='bottom', fill='x', pady=(0, 2))
            self.route_divider.pack(side='bottom', fill='x', pady=(6, 5))

    def _update_wraplengths(self, event):
        compact = event.height < 645
        if compact != getattr(self, '_short_window', False):
            self._short_window = compact
            if compact:
                self.tagline.pack_forget()
            else:
                self.tagline.pack(fill='x', pady=(1, 0))
        body_w = max(300, event.width - 32)
        card_w = max(260, body_w - 28)
        drop_w = max(260, body_w - 32)
        self.tagline.configure(wraplength=max(200, body_w - 130))
        self.layout_hint.configure(wraplength=card_w - 10)
        self.ai_notice.configure(wraplength=max(220, card_w - 18))
        self.drop_subtitle.configure(wraplength=drop_w - 165)
        self.format_spec_note.configure(wraplength=drop_w)
        self.clip_note.configure(wraplength=drop_w)
        self.status.configure(wraplength=max(240, body_w - 90))

    def is_api_connected(self):
        return bool(self.verified_provider in VALID_PROVIDERS and self.verified_api_key)

    def next_verify_token(self):
        self._verify_seq += 1
        return self._verify_seq

    def selected_formats(self):
        """選択中の漫画画像出力形式を小文字タプルで返す。"""
        return tuple(key for key, _ in FORMAT_SPECS if self.format_vars[key].get())

    def on_format_toggle(self, toggled_key):
        """出力形式の未選択を防ぎ、ドロップ枠の説明を同期する（API接続後のみ有効）。"""
        if not self.is_api_connected():
            return
        empty_blocked = not self.selected_formats()
        if empty_blocked:
            self.format_vars[toggled_key].set(True)
        self.update_ai_state()
        if empty_blocked:
            self.format_hint.configure(text='出力形式は1つ以上選んでください', foreground=WARN_INK)
        else:
            self.format_hint.configure(text='1形式以上を選択', foreground=SUBTLE)
        self.update_format_summary()

    def update_layout_hint(self):
        hints = {
            'materials': 'そのまま画像を選ぶと、ページ全体の主線・黒ベタ・影などを分けて保存します。',
            'panels': '画像を選ぶと指定画面が開きます。送信前に読み順で1～8コマを囲みます。',
            'flat': '台詞だけ直すときに。絵を主線や色に分けず、吹き出し・台詞と分けて保存します。',
        }
        text = ('TIFF単独は原寸の統合画像です。レイヤーは作りません。'
                if self.selected_formats() == ('tiff',) else hints[self.layout_var.get()])
        self.layout_hint.configure(text=text)

    def update_format_summary(self):
        labels = format_labels(self.selected_formats())
        if not self.is_api_connected():
            self.drop_subtitle.configure(
                text='「APIキー設定…」から接続してください。'
            )
            return
        if self.selected_formats() == ('tiff',):
            mode = 'TIFF単独（原寸・API課金なし）で '
        else:
            mode = 'OpenAIで解析し、'
        review = ''
        if self.review_var.get():
            review = '（事前診断あり）' if self.selected_formats() == ('tiff',) else '\n送信前に吹き出し、解析後に台詞を確認'
        self.drop_subtitle.configure(text=f'{mode}{labels} を保存{review}')

    def stop_ai(self):
        self._stop_ai.set()
        self._stop_ai = Event()

    def open_api_dialog(self, initial_notice=''):
        """OpenAI APIキー設定ダイアログを1つだけ開く（既存なら前面へ）。"""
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
        """検証成功したOpenAI接続先とキーをメモリ上へ反映し、全機能を解放する（自動送信はしない）。"""
        if provider not in VALID_PROVIDERS or not api_key:
            return
        was_connected = self.is_api_connected()
        self.bridge.disconnect()
        self.stop_ai()
        self.verified_provider = provider
        self.verified_api_key = api_key
        self.update_ai_state()
        self.update_format_summary()
        if not was_connected and not self.active and not self.finished and not self.failed:
            self.status.configure(
                text='原稿の隣に保存。レイヤーは4,000万画素まで（CLIPは長辺8,192pxまで）。TIFFは原寸。',
                foreground=SUBTLE,
            )

    def on_api_dialog_closed(self, dialog):
        if self.key_dialog is dialog:
            self.key_dialog = None

    def close_difference(self):
        if self.diff_window is not None and self.diff_window.winfo_exists():
            self.diff_window.destroy()
        self.diff_window = None

    def disconnect_api(self):
        self.close_difference()
        """OpenAI API接続を解除し、待機中のAI送信を止めて全機能を再ロックする。"""
        self.bridge.disconnect()
        self.stop_ai()
        self.verified_provider = None
        self.verified_api_key = ''
        self.update_ai_state()
        self.update_format_summary()
        if not self.active:
            self.status.configure(
                text='接続を解除しました。再開するには「APIキー設定…」で接続してください。',
                foreground=WARN_INK,
            )

    def _set_button_style(self, button, enabled, bg_on, fg_on, bg_off=DISABLED_BG, fg_off=DISABLED_FG):
        if enabled:
            button.configure(state='normal', background=bg_on, foreground=fg_on, cursor='hand2')
        else:
            button.configure(state='disabled', background=bg_off, foreground=fg_off, cursor='')

    def update_ai_state(self):
        """OpenAI接続状態に応じて全機能のロック／解放と案内表示を更新する。"""
        connected = self.is_api_connected()
        tiff_only = self.selected_formats() == ('tiff',)

        # 全機能ロック制御（未接続時は APIキー設定… とウィンドウ閉じ以外すべて非活性）
        for cb in (*self.format_checks.values(), self.review_check):
            cb.configure(
                state='normal' if connected else 'disabled',
                cursor='hand2' if connected else '',
            )
        self.update_layout_hint()
        for btn in self.layout_buttons:
            btn.configure(state='normal' if connected and not tiff_only else 'disabled')
        self._set_button_style(self.manual_btn, connected, CARD, ACCENT)
        self._set_button_style(self.select_btn, connected, CARD, ACCENT)
        self._set_button_style(self.update_btn, connected and not getattr(self, 'updating', False), CARD, ACCENT)
        self._set_folder_enabled(connected and self.latest is not None)
        self._set_error_enabled(connected and bool(self.latest_error))

        if connected:
            if not self._tools_unlocked:
                # OpenAI接続直後の初期状態：MCP接続を有効、MCP切断を無効
                self._set_button_style(self.mcp_connect_btn, True, CARD, ACCENT)
                self._set_button_style(self.mcp_disconnect_btn, False, CARD, SUBTLE)
                self._tools_unlocked = True
        else:
            self._tools_unlocked = False
            self._set_button_style(self.mcp_connect_btn, False, CARD, ACCENT)
            self._set_button_style(self.mcp_disconnect_btn, False, CARD, SUBTLE)

        # ドロップエリアの見た目（ロック時／解放時）
        drop_bg = PANEL if connected else PANEL_LOCKED
        self.drop_area.configure(
            background=drop_bg,
            highlightbackground=DROP_EDGE if connected else EDGE,
            highlightthickness=1,
        )
        for widget in self.drop_surface_widgets:
            widget.configure(background=drop_bg)
        self.drop_title.configure(foreground=INK if connected else MUTED)
        self.drop_subtitle.configure(foreground=SUBTLE if connected else MUTED)
        self.format_spec_note.configure(foreground=SUBTLE if connected else MUTED)
        self.clip_note.configure(foreground=SUBTLE if connected else MUTED)

        if connected:
            self.format_hint.configure(text='1形式以上を選択', foreground=SUBTLE)
            self.connection_badge.configure(
                text='OpenAI（接続済み）', background=ACCENT_SOFT, foreground=ACCENT,
            )
            self.change_key_btn.configure(
                text='APIキー再設定…', background=PAPER, foreground=ACCENT,
                activebackground=ACCENT_SOFT, activeforeground=ACCENT_ACTIVE,
                relief='solid', bd=1, state='normal', cursor='hand2',
            )
            self.disconnect_btn.configure(
                state='normal', foreground=SUBTLE, background=CARD, cursor='hand2',
            )
            if tiff_only:
                self.ai_mode_badge.configure(
                    text='TIFF単独（API課金なし）', background=ACCENT_SOFT, foreground=ACCENT,
                )
                self.ai_notice_frame.configure(background=PANEL, highlightbackground=EDGE)
                self.ai_notice.configure(
                    text='OpenAI接続済み。TIFF単独は原寸の統合画像をローカルで保存します（この形式のみAPI送信・課金なし）。',
                    background=PANEL, foreground=SUBTLE,
                )
            else:
                dest = provider_destination_label(self.verified_provider)
                self.ai_mode_badge.configure(
                    text='外部送信・従量課金', background=WARN_BG, foreground=WARN_INK,
                )
                self.ai_notice_frame.configure(background=WARN_BG, highlightbackground=WARN_EDGE)
                self.ai_notice.configure(
                    text=(
                        f'原稿画像を{dest}へ送り、吹き出し・台詞・背景を分離します。'
                        'API利用料は従量制です（複数ページTIFFはページごと）。接続だけでは送信しません。'
                    ),
                    background=WARN_BG, foreground=WARN_INK,
                )
            return

        # 未接続ロック中
        self.format_hint.configure(text='API接続後に選択可能', foreground=MUTED)
        self.connection_badge.configure(
            text='未接続（ロック中）', background=WARN_BG, foreground=WARN_INK,
        )
        self.ai_mode_badge.configure(
            text='API未接続（全機能ロック）', background=WARN_BG, foreground=WARN_INK,
        )
        self.change_key_btn.configure(
            text='APIキー設定…', background=ACCENT, foreground='white',
            activebackground=ACCENT_ACTIVE, activeforeground='white',
            relief='flat', bd=0, state='normal', cursor='hand2',
        )
        self.disconnect_btn.configure(
            state='disabled', foreground=MUTED, background=CARD, cursor='',
        )
        self.ai_notice_frame.configure(background=WARN_BG, highlightbackground=WARN_EDGE)
        self.ai_notice.configure(
            text=(
                '画像の分離では原稿をOpenAIへ送信します。API利用料は従量制です（複数ページTIFFはページごと）。'
                '接続だけでは送信しません。'
            ),
            background=WARN_BG, foreground=WARN_INK,
        )

    def _set_folder_enabled(self, enabled):
        ready = enabled and self.is_api_connected() and self.latest
        available = ready and any(self.latest.directory.glob("*.diff.png"))
        self.difference.configure(state='normal' if available else 'disabled')
        if enabled and self.is_api_connected():
            self.folder.configure(
                state='normal', background=ACCENT, foreground='white', cursor='hand2',
            )
        else:
            self.folder.configure(
                state='disabled', background=DISABLED_BG, foreground=DISABLED_FG, cursor='',
            )

    def _set_error_enabled(self, enabled):
        if enabled and self.is_api_connected():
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

    def _notify_api_required(self, blocked_count=0):
        """OpenAI API未接続時にすべてのファイル処理・送信を止め、設定窓へ案内する。"""
        if blocked_count > 0:
            notice = f'未接続のため{blocked_count}件は未送信です。接続後にもう一度入れてください。'
        else:
            notice = '変換を始めるには「APIキー設定…」でOpenAIに接続してください。'
        self.ai_notice_frame.configure(background=WARN_BG, highlightbackground=WARN_EDGE)
        self.ai_notice.configure(text=notice, background=WARN_BG, foreground=WARN_INK)
        if not self.active:
            self.status.configure(text=notice, foreground=WARN_INK)
        self.open_api_dialog(initial_notice=notice)

    def hover(self, _event):
        if not self.is_api_connected():
            return 'none'
        self.drop_area.configure(highlightbackground=ACCENT, highlightthickness=2)
        for widget in self.drop_surface_widgets:
            widget.configure(background=PANEL_HOVER)
        return 'copy'

    def leave(self, _event=None):
        connected = self.is_api_connected()
        bg = PANEL if connected else PANEL_LOCKED
        self.drop_area.configure(
            highlightbackground=DROP_EDGE if connected else EDGE, highlightthickness=1,
        )
        for widget in self.drop_surface_widgets:
            widget.configure(background=bg)
        return 'copy' if connected else 'none'

    def drop(self, event):
        self.leave()
        paths = self.root.tk.splitlist(event.data)
        if not self.is_api_connected():
            self._notify_api_required(len([p for p in paths if p]))
            return 'none'
        self.enqueue(paths)
        return 'copy'

    def select(self):
        if not self.is_api_connected():
            self._notify_api_required(0)
            return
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

    def enqueue(self, paths, *, mcp_formats=None):
        """投入時点の設定をジョブへ固定して変換キューへ積む（未接続時は全形式ロック）。"""
        if getattr(self, 'updating', False):
            self.status.configure(text='更新処理が終わってから変換を開始してください。')
            return
        raw_paths = [raw for raw in paths if raw]
        if not raw_paths:
            return

        if not self.is_api_connected():
            # OpenAI未接続時は .clip・TIFF・漫画画像すべてを受け付けず、自動送信もしない
            self._notify_api_required(len(raw_paths))
            return

        formats = mcp_formats or self.selected_formats()
        use_ai = formats != ('tiff',)
        jobs = build_jobs(
            raw_paths,
            formats=formats,
            use_ai=use_ai,
            api_key=self.verified_api_key if use_ai else '',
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
            if mcp_formats is None and self.review_var.get():
                job = replace(job, review=self.review_page, cancelled=self._stop_ai)
            if job.kind == 'image' and job.formats != ('tiff',):
                layout = self.layout_var.get()
                job = replace(job, layout=layout, panel_picker=self.pick_panels if layout == 'panels' else None)
            self.pending.put(job)
            self.active += 1
        self._render_running_status()

    def pick_panels(self, image):
        return self.review_page(image, (), 'panels')

    def review_page(self, image, rows, stage):
        # Tk owns all dialogs. The worker only transfers immutable job state.
        answer = Queue(maxsize=1)
        self.events.put(('review', image, rows, stage, answer))
        return answer.get()

    def handle_review(self, event):
        _, image, rows, stage, answer = event
        result = None
        try:
            if self.is_api_connected():
                if stage == 'panels':
                    from panel_layout import choose_panels
                    result = choose_panels(self.root, image)
                elif stage == 'preflight':
                    from review_ui import confirm_plan
                    result = confirm_plan(self.root, self.current_job, rows)
                else:
                    from region_editor import edit_regions
                    result = edit_regions(self.root, image, rows, stage)
        finally:
            answer.put(result)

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
                    raise ValueError('API接続が解除または変更されたため、待機中の原稿は送信していません。')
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
                if state == 'review':
                    self.handle_review(event)
                    continue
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
                    elif meta.kind == 'image' and meta.formats == ('tiff',):
                        self.current_progress = 'TIFF単独（原寸）を保存中…'
                    elif meta.kind == 'image':
                        self.current_progress = 'OpenAIで吹き出し・台詞を分離中…'
                    else:
                        self.current_progress = 'ファイル形式を確認中…'
                    self._render_running_status()
                    continue
                if state == 'progress':
                    if self.current_job and self.current_job.path == meta.path:
                        self.current_progress = payload
                        self._render_running_status()
                    continue

                self.bridge.finished(meta, state == 'done', payload)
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
                        self.latest_summary = 'SVG・PSD・PNG と変換メモを保存しました。'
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
                    detail = '「エラーの詳細」で理由を確認できます。' if self.is_api_connected() else 'OpenAI APIキーを再接続すると詳細を確認できます。'
                    color = ERR_INK
                self.status.configure(text=f'{headline}\n{detail}', foreground=color)
        except Empty:
            pass

    def poll(self):
        self.drain_events()
        self.poll_timer = self.root.after(100, self.poll)

    def show_difference(self):
        if self.latest and self.is_api_connected():
            from review_ui import show_differences
            self.close_difference()
            self.diff_window = show_differences(self.root, self.latest.directory)

    def open_folder(self):
        if not self.is_api_connected():
            return
        if self.latest:
            try:
                os.startfile(self.latest.directory)
            except OSError as error:
                messagebox.showerror('CLIP Drop', str(error), parent=self.root)

    def open_manual(self):
        if not self.is_api_connected():
            return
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
        if not self.is_api_connected():
            return
        if self.latest_error:
            messagebox.showerror('CLIP Drop', self.latest_error, parent=self.root)


if __name__ == '__main__':
    if sys.argv[1:] == ['--install-update']:
        install(APP_VERSION)
        raise SystemExit
    app = DropWindow()
    if not acknowledge(app.root, sys.argv[1:]):
        app.enqueue(sys.argv[1:])
    app.root.mainloop()
