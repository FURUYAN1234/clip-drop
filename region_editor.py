"""CLIP Drop 向けの吹き出し候補・台詞手動確認ダイアログ。

API送信前の候補確認（stage='regions'）と、認識後の台詞確認（stage='text'）の
両方を単一モジュールで提供する。元データ破壊・通信・ファイル保存は行わない。
"""
from __future__ import annotations

import math
import tkinter as tk
from PIL import Image, ImageTk


from region_model import (
    STAGE_REGIONS, STAGE_TEXT, VALID_STAGES, MIN_REGION_SIZE,
    RegionEditorModel, clamp_rect, rect_from_points, resize_rect_by_handle,
    handle_positions, normalize_text, is_valid_box, compute_default_box,
)

MODE_TOGGLE = 'toggle'
MODE_SELECT = 'select'
MODE_ADD = 'add'

# CLIP Drop.pyw と共通の和紙・深緑ベース高コントラスト配色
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
DISABLED_BG = '#D3DBD6'
DISABLED_FG = '#66756F'
WARN_BG = '#FAF1E1'
WARN_EDGE = '#D5B073'
WARN_INK = '#6F3F08'
ERR_INK = '#9A2E25'
ERR_BG = '#F9ECEA'

# キャンバス上の枠色（白紙・黒ベタの両方で視認しやすい色）
COLOR_AUTO = '#1E7A56'
COLOR_MANUAL = '#1B5E8A'
COLOR_SELECTED = '#D95F02'
COLOR_EXCLUDED = '#9A2E25'
COLOR_DRAG = '#1B5E8A'
COLOR_HALO = '#FFFFFF'

ZOOM_STEPS = (0.1, 0.15, 0.2, 0.25, 0.33, 0.5, 0.67, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0)
HANDLE_NAMES = ('nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w')
HANDLE_CURSORS = {
    'nw': 'top_left_corner',
    'n': 'sb_v_double_arrow',
    'ne': 'top_right_corner',
    'e': 'sb_h_double_arrow',
    'se': 'bottom_right_corner',
    's': 'sb_v_double_arrow',
    'sw': 'bottom_left_corner',
    'w': 'sb_h_double_arrow',
}
MIN_DRAG_SCREEN_PX = 6


class RegionEditorDialog:
    """CLIP Drop 向けの吹き出し・台詞手動確認モーダルダイアログ。"""

    def __init__(self, parent, image: Image.Image, rows, stage: str = STAGE_REGIONS):
        if not isinstance(image, Image.Image):
            raise TypeError('image には PIL.Image.Image を指定してください。')

        self.parent = parent
        self.stage = stage
        self.model = RegionEditorModel(image.size, rows, stage=stage)
        self.result: list[dict] | None = None
        self.closed = False

        # 元画像を壊さず表示用RGBコピーのみ保持する
        self._rgb_image = self._prepare_display_image(image)
        self.zoom = 1.0
        self._auto_fit_pending = True
        self._photo = None
        self._image_item = None
        self._cached_view_key = None

        self.mode = MODE_TOGGLE if stage == STAGE_REGIONS else MODE_SELECT
        self._drag_state: dict | None = None
        self._drag_rect_item = None
        self._syncing_controls = False

        self.window = tk.Toplevel(parent)
        title_text = (
            '吹き出し候補の確認・編集 · CLIP Drop'
            if stage == STAGE_REGIONS
            else '台詞・縦横の確認と修正 · CLIP Drop'
        )
        self.window.title(title_text)
        self.window.configure(background=PAPER)
        self.window.resizable(True, True)
        self._configure_geometry()

        try:
            if parent is not None and parent.state() != 'withdrawn':
                self.window.transient(parent)
        except tk.TclError:
            pass
        self.window.protocol('WM_DELETE_WINDOW', self.cancel)

        self.vertical_var = tk.BooleanVar(value=True)
        self.x_var = tk.StringVar(value='')
        self.y_var = tk.StringVar(value='')
        self.w_var = tk.StringVar(value='')
        self.h_var = tk.StringVar(value='')
        self.zoom_var = tk.StringVar(value='100%')
        self.summary_var = tk.StringVar(value='')
        self.status_var = tk.StringVar(value='')

        self._build_ui()
        self._bind_shortcuts()
        self._refresh_all()

        try:
            self.window.grab_set()
        except tk.TclError:
            pass
        try:
            self.window.lift()
            self.window.focus_set()
        except tk.TclError:
            pass

    @staticmethod
    def _prepare_display_image(image: Image.Image) -> Image.Image:
        if 'A' in image.getbands():
            rgba = image.convert('RGBA')
            bg = Image.new('RGBA', rgba.size, 'white')
            bg.alpha_composite(rgba)
            return bg.convert('RGB')
        return image.convert('RGB')

    def _configure_geometry(self) -> None:
        try:
            screen_w = self.window.winfo_screenwidth()
            screen_h = self.window.winfo_screenheight()
        except tk.TclError:
            screen_w, screen_h = 1280, 720
        if screen_w <= 0:
            screen_w = 1280
        if screen_h <= 0:
            screen_h = 720

        margin_w = 48 if screen_w >= 900 else 20
        margin_h = 84 if screen_h >= 700 else 36
        init_w = min(1160, max(640, screen_w - margin_w))
        init_h = min(780, max(460, screen_h - margin_h))
        min_w = min(660, init_w)
        min_h = min(440, init_h)
        pos_x = max(0, (screen_w - init_w) // 2)
        pos_y = max(0, (screen_h - init_h) // 2)
        self.window.geometry(f'{init_w}x{init_h}+{pos_x}+{pos_y}')
        self.window.minsize(min_w, min_h)

    def _build_ui(self) -> None:
        outer = tk.Frame(self.window, background=PAPER, padx=10, pady=8)
        outer.pack(fill='both', expand=True)

        # 下部フッターを先に固定配置し、Windows小画面でも確定・中止ボタンが隠れないようにする
        footer = tk.Frame(outer, background=PAPER)
        footer.pack(side='bottom', fill='x', pady=(8, 0))

        self.status_label = tk.Label(
            footer, textvariable=self.status_var,
            font=('Yu Gothic UI', 8), background=CARD, foreground=SUBTLE,
            highlightbackground=EDGE, highlightthickness=1,
            anchor='w', padx=8, pady=4,
        )
        self.status_label.pack(side='left', fill='x', expand=True, padx=(0, 8))

        self.cancel_btn = tk.Button(
            footer, text='中止', command=self.cancel,
            font=('Yu Gothic UI', 9), background=CARD, foreground=INK,
            activebackground=PANEL, relief='groove', padx=14, pady=4,
        )
        self.cancel_btn.pack(side='right')

        confirm_label = '確定して次へ' if self.stage == STAGE_REGIONS else '確定して反映'
        self.confirm_btn = tk.Button(
            footer, text=confirm_label, command=self.confirm,
            font=('Yu Gothic UI', 9, 'bold'), background=ACCENT, foreground='white',
            activebackground=ACCENT_ACTIVE, activeforeground='white',
            relief='flat', padx=16, pady=4, cursor='hand2',
        )
        self.confirm_btn.pack(side='right', padx=(0, 6))

        # 上部ヘッダー
        header = tk.Frame(outer, background=PAPER)
        header.pack(side='top', fill='x', pady=(0, 6))

        title_text = '吹き出し候補の確認・編集' if self.stage == STAGE_REGIONS else '台詞と縦横の確認・修正'
        stage_badge_text = 'API送信前' if self.stage == STAGE_REGIONS else '認識後'

        tk.Label(
            header, text=title_text,
            font=('Yu Gothic UI', 12, 'bold'), background=PAPER, foreground=INK,
        ).pack(side='left')
        tk.Label(
            header, text=stage_badge_text,
            font=('Yu Gothic UI', 8, 'bold'), background=ACCENT_SOFT, foreground=ACCENT,
            padx=7, pady=1,
        ).pack(side='left', padx=(8, 10))
        tk.Label(
            header, textvariable=self.summary_var,
            font=('Yu Gothic UI', 9, 'bold'), background=PAPER, foreground=SUBTLE,
        ).pack(side='right')

        # メイン領域：左に原稿キャンバス、右に一覧と詳細編集パネル
        self.paned = tk.PanedWindow(
            outer, orient='horizontal', background=EDGE,
            sashwidth=5, sashrelief='flat', bd=0,
        )
        self.paned.pack(side='top', fill='both', expand=True)

        left_pane = tk.Frame(self.paned, background=CARD, highlightbackground=EDGE, highlightthickness=1)
        right_pane = tk.Frame(self.paned, background=PAPER)
        self.paned.add(left_pane, minsize=340, stretch='always')
        self.paned.add(right_pane, minsize=270, stretch='never')

        self._build_canvas_pane(left_pane)
        self._build_inspector_pane(right_pane)

    def _build_canvas_pane(self, parent: tk.Frame) -> None:
        toolbar_wrap = tk.Frame(parent, background=PANEL, padx=6, pady=4)
        toolbar_wrap.pack(side='top', fill='x')

        mode_row = tk.Frame(toolbar_wrap, background=PANEL)
        mode_row.pack(side='top', fill='x')

        # 操作モード切替ボタン（小画面でも見切れないようモード行と倍率行を分ける）
        self.mode_buttons: dict[str, tk.Button] = {}
        mode_defs = (
            (MODE_TOGGLE, 'クリック除外/復帰'),
            (MODE_SELECT, '選択・調整'),
            (MODE_ADD, 'ドラッグ追加'),
        )
        for key, label in mode_defs:
            btn = tk.Button(
                mode_row, text=label, command=lambda m=key: self.set_mode(m),
                font=('Yu Gothic UI', 8, 'bold'), relief='solid', bd=1,
                padx=8, pady=2, cursor='hand2',
            )
            btn.pack(side='left', padx=(0, 4))
            self.mode_buttons[key] = btn

        # ズーム操作ボタン
        zoom_row = tk.Frame(toolbar_wrap, background=PANEL)
        zoom_row.pack(side='top', fill='x', pady=(4, 0))
        tk.Label(
            zoom_row, text='表示倍率：',
            font=('Yu Gothic UI', 8), background=PANEL, foreground=SUBTLE,
        ).pack(side='left')
        tk.Button(
            zoom_row, text='−', command=self.zoom_out,
            font=('Segoe UI', 9, 'bold'), background=CARD, foreground=INK,
            activebackground=PANEL_HOVER, relief='groove', width=2, pady=1,
        ).pack(side='left')
        tk.Label(
            zoom_row, textvariable=self.zoom_var,
            font=('Consolas', 9, 'bold'), background=PANEL, foreground=INK,
            width=5, anchor='center',
        ).pack(side='left', padx=2)
        tk.Button(
            zoom_row, text='＋', command=self.zoom_in,
            font=('Segoe UI', 9, 'bold'), background=CARD, foreground=INK,
            activebackground=PANEL_HOVER, relief='groove', width=2, pady=1,
        ).pack(side='left')
        tk.Button(
            zoom_row, text='全体表示', command=self.fit_to_view,
            font=('Yu Gothic UI', 8), background=CARD, foreground=INK,
            activebackground=PANEL_HOVER, relief='groove', padx=6, pady=1,
        ).pack(side='left', padx=(6, 3))
        tk.Button(
            zoom_row, text='100%', command=lambda: self.set_zoom(1.0),
            font=('Yu Gothic UI', 8), background=CARD, foreground=INK,
            activebackground=PANEL_HOVER, relief='groove', padx=6, pady=1,
        ).pack(side='left')

        # スクロール可能な原稿キャンバス
        canvas_wrap = tk.Frame(parent, background=PANEL)
        canvas_wrap.pack(side='top', fill='both', expand=True)
        canvas_wrap.rowconfigure(0, weight=1)
        canvas_wrap.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            canvas_wrap, background='#DDD8CE', highlightthickness=0,
            cursor='crosshair',
        )
        self.vbar = tk.Scrollbar(canvas_wrap, orient='vertical', command=self._on_yview)
        self.hbar = tk.Scrollbar(canvas_wrap, orient='horizontal', command=self._on_xview)
        self.canvas.configure(
            xscrollcommand=self._on_canvas_xscroll,
            yscrollcommand=self._on_canvas_yscroll,
        )

        self.canvas.grid(row=0, column=0, sticky='nsew')
        self.vbar.grid(row=0, column=1, sticky='ns')
        self.hbar.grid(row=1, column=0, sticky='ew')

        self.canvas.bind('<Configure>', self._on_canvas_configure)
        self.canvas.bind('<ButtonPress-1>', self._on_canvas_press)
        self.canvas.bind('<B1-Motion>', self._on_canvas_drag)
        self.canvas.bind('<ButtonRelease-1>', self._on_canvas_release)
        self.canvas.bind('<ButtonPress-3>', self._on_canvas_right_click)
        self.canvas.bind('<Double-Button-1>', self._on_canvas_double_click)
        self.canvas.bind('<Motion>', self._on_canvas_motion)
        self.canvas.bind('<ButtonPress-2>', self._on_pan_start)
        self.canvas.bind('<B2-Motion>', self._on_pan_move)
        self.canvas.bind('<MouseWheel>', self._on_mouse_wheel)
        self.canvas.bind('<Control-MouseWheel>', self._on_ctrl_mouse_wheel)
        self.canvas.bind('<Shift-MouseWheel>', self._on_shift_mouse_wheel)

    def _build_inspector_pane(self, parent: tk.Frame) -> None:
        # 履歴ボタン（常に上部固定）
        history_bar = tk.Frame(parent, background=PAPER)
        history_bar.pack(side='top', fill='x', pady=(0, 6))

        self.undo_btn = tk.Button(
            history_bar, text='戻す', command=self.undo,
            font=('Yu Gothic UI', 8, 'bold'), background=CARD, foreground=INK,
            activebackground=PANEL_HOVER, disabledforeground=DISABLED_FG,
            relief='groove', padx=9, pady=2,
        )
        self.undo_btn.pack(side='left')
        self.redo_btn = tk.Button(
            history_bar, text='やり直し', command=self.redo,
            font=('Yu Gothic UI', 8), background=CARD, foreground=INK,
            activebackground=PANEL_HOVER, disabledforeground=DISABLED_FG,
            relief='groove', padx=9, pady=2,
        )
        self.redo_btn.pack(side='left', padx=(4, 0))
        self.reset_btn = tk.Button(
            history_bar, text='初期に戻す', command=self.reset_all,
            font=('Yu Gothic UI', 8), background=CARD, foreground=SUBTLE,
            activebackground=WARN_BG, disabledforeground=DISABLED_FG,
            relief='groove', padx=8, pady=2,
        )
        self.reset_btn.pack(side='right')

        # 候補一覧カード
        list_card = tk.Frame(
            parent, background=CARD, highlightbackground=EDGE,
            highlightthickness=1, padx=8, pady=6,
        )
        list_card.pack(side='top', fill='x', pady=(0, 6))

        list_header = tk.Frame(list_card, background=CARD)
        list_header.pack(fill='x', pady=(0, 4))
        tk.Label(
            list_header, text='候補一覧',
            font=('Yu Gothic UI', 9, 'bold'), background=CARD, foreground=INK,
        ).pack(side='left')
        tk.Button(
            list_header, text='次へ ▶', command=lambda: self._step_selection(1),
            font=('Yu Gothic UI', 8), background=PANEL, foreground=INK,
            relief='flat', padx=6, pady=1,
        ).pack(side='right')
        tk.Button(
            list_header, text='◀ 前へ', command=lambda: self._step_selection(-1),
            font=('Yu Gothic UI', 8), background=PANEL, foreground=INK,
            relief='flat', padx=6, pady=1,
        ).pack(side='right', padx=(0, 4))

        list_box_wrap = tk.Frame(list_card, background=CARD)
        list_box_wrap.pack(fill='x')
        self.listbox = tk.Listbox(
            list_box_wrap, height=6, exportselection=False,
            font=('Yu Gothic UI', 9), background='#FFFFFF', foreground=INK,
            selectbackground=ACCENT, selectforeground='white',
            relief='solid', bd=1, activestyle='none',
        )
        list_scroll = tk.Scrollbar(list_box_wrap, orient='vertical', command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=list_scroll.set)
        self.listbox.pack(side='left', fill='x', expand=True)
        list_scroll.pack(side='right', fill='y')
        self.listbox.bind('<<ListboxSelect>>', self._on_list_select)

        # 詳細編集エリア（小画面でも見切れないよう縦スクロール対応）
        detail_outer = tk.Frame(
            parent, background=CARD, highlightbackground=EDGE, highlightthickness=1,
        )
        detail_outer.pack(side='top', fill='both', expand=True)

        self.detail_canvas = tk.Canvas(
            detail_outer, background=CARD, highlightthickness=0, width=270,
        )
        detail_scroll = tk.Scrollbar(detail_outer, orient='vertical', command=self.detail_canvas.yview)
        self.detail_canvas.configure(yscrollcommand=detail_scroll.set)
        self.detail_canvas.pack(side='left', fill='both', expand=True)
        detail_scroll.pack(side='right', fill='y')

        self.detail_frame = tk.Frame(self.detail_canvas, background=CARD, padx=10, pady=8)
        self._detail_window_id = self.detail_canvas.create_window(
            (0, 0), window=self.detail_frame, anchor='nw',
        )
        self.detail_frame.bind(
            '<Configure>',
            lambda _e: self.detail_canvas.configure(scrollregion=self.detail_canvas.bbox('all')),
        )
        self.detail_canvas.bind(
            '<Configure>',
            lambda e: self.detail_canvas.itemconfigure(self._detail_window_id, width=e.width),
        )
        self.detail_canvas.bind(
            '<MouseWheel>',
            lambda e: self.detail_canvas.yview_scroll(-1 if e.delta > 0 else 1, 'units') if e.delta else None,
        )
        self.detail_frame.bind(
            '<MouseWheel>',
            lambda e: self.detail_canvas.yview_scroll(-1 if e.delta > 0 else 1, 'units') if e.delta else None,
        )

        # 選択中領域ヘッダー
        sel_row = tk.Frame(self.detail_frame, background=CARD)
        sel_row.pack(fill='x', pady=(0, 6))
        self.sel_title_label = tk.Label(
            sel_row, text='選択なし',
            font=('Yu Gothic UI', 10, 'bold'), background=CARD, foreground=INK,
        )
        self.sel_title_label.pack(side='left')
        self.sel_state_badge = tk.Label(
            sel_row, text='',
            font=('Yu Gothic UI', 8, 'bold'), background=PANEL, foreground=SUBTLE,
            padx=6, pady=1,
        )
        self.sel_state_badge.pack(side='left', padx=(6, 0))

        self.toggle_exclude_btn = tk.Button(
            self.detail_frame, text='この領域を除外', command=self.toggle_selected_exclude,
            font=('Yu Gothic UI', 9, 'bold'), background=WARN_BG, foreground=WARN_INK,
            activebackground=ERR_BG, activeforeground=ERR_INK,
            disabledforeground=DISABLED_FG, relief='solid', bd=1, pady=3,
        )
        self.toggle_exclude_btn.pack(fill='x', pady=(0, 8))

        # 縦書き / 横書き
        dir_row = tk.Frame(self.detail_frame, background=CARD)
        dir_row.pack(fill='x', pady=(0, 8))
        tk.Label(
            dir_row, text='文字方向：',
            font=('Yu Gothic UI', 9, 'bold'), background=CARD, foreground=INK,
        ).pack(side='left')
        self.vert_radio = tk.Radiobutton(
            dir_row, text='縦書き', variable=self.vertical_var, value=True,
            command=self._on_vertical_changed,
            font=('Yu Gothic UI', 9), background=CARD, activebackground=CARD,
            foreground=INK, selectcolor='#FFFFFF',
        )
        self.vert_radio.pack(side='left', padx=(4, 8))
        self.horiz_radio = tk.Radiobutton(
            dir_row, text='横書き', variable=self.vertical_var, value=False,
            command=self._on_vertical_changed,
            font=('Yu Gothic UI', 9), background=CARD, activebackground=CARD,
            foreground=INK, selectcolor='#FFFFFF',
        )
        self.horiz_radio.pack(side='left')

        # stage='text' では台詞入力を最上段寄りに配置
        self.text_widget: tk.Text | None = None
        if self.stage == STAGE_TEXT:
            self._build_text_section(self.detail_frame)

        # 分割ボタン（stage='regions' で主機能、stage='text' でも補助として利用可能）
        split_box = tk.Frame(self.detail_frame, background=CARD)
        split_box.pack(fill='x', pady=(0, 8))
        tk.Label(
            split_box, text='選択領域の分割',
            font=('Yu Gothic UI', 9, 'bold'), background=CARD, foreground=INK, anchor='w',
        ).pack(fill='x', pady=(0, 3))
        split_btns = tk.Frame(split_box, background=CARD)
        split_btns.pack(fill='x')
        self.split_lr_btn = tk.Button(
            split_btns, text='左右に分割', command=lambda: self.split_selected('lr'),
            font=('Yu Gothic UI', 8, 'bold'), background=PANEL, foreground=INK,
            activebackground=PANEL_HOVER, disabledforeground=DISABLED_FG,
            relief='groove', padx=8, pady=3,
        )
        self.split_lr_btn.pack(side='left', fill='x', expand=True, padx=(0, 4))
        self.split_tb_btn = tk.Button(
            split_btns, text='上下に分割', command=lambda: self.split_selected('tb'),
            font=('Yu Gothic UI', 8, 'bold'), background=PANEL, foreground=INK,
            activebackground=PANEL_HOVER, disabledforeground=DISABLED_FG,
            relief='groove', padx=8, pady=3,
        )
        self.split_tb_btn.pack(side='left', fill='x', expand=True)

        # 位置・サイズの数値調整
        rect_box = tk.Frame(self.detail_frame, background=CARD)
        rect_box.pack(fill='x', pady=(0, 6))
        tk.Label(
            rect_box, text='矩形の調整（原寸 px）',
            font=('Yu Gothic UI', 9, 'bold'), background=CARD, foreground=INK, anchor='w',
        ).pack(fill='x', pady=(0, 3))

        grid = tk.Frame(rect_box, background=CARD)
        grid.pack(fill='x')
        self.rect_entries: dict[str, tk.Entry] = {}
        fields = (('X', self.x_var, 0, 0), ('Y', self.y_var, 0, 2), ('幅', self.w_var, 1, 0), ('高さ', self.h_var, 1, 2))
        for label, var, row, col in fields:
            tk.Label(
                grid, text=label, font=('Yu Gothic UI', 8),
                background=CARD, foreground=SUBTLE, width=3, anchor='e',
            ).grid(row=row, column=col, padx=(0, 3), pady=2, sticky='e')
            ent = tk.Entry(
                grid, textvariable=var, width=7, font=('Consolas', 9),
                background='#FFFFFF', foreground=INK, relief='solid', bd=1,
            )
            ent.grid(row=row, column=col + 1, padx=(0, 6), pady=2, sticky='ew')
            ent.bind('<Return>', lambda _e: self.apply_rect_inputs())
            self.rect_entries[label] = ent
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(3, weight=1)

        self.apply_rect_btn = tk.Button(
            rect_box, text='座標・サイズを反映', command=self.apply_rect_inputs,
            font=('Yu Gothic UI', 8, 'bold'), background=ACCENT_SOFT, foreground=ACCENT,
            activebackground=PANEL_HOVER, disabledforeground=DISABLED_FG,
            relief='solid', bd=1, pady=2,
        )
        self.apply_rect_btn.pack(fill='x', pady=(4, 0))

        # 凡例と操作ヒント
        legend = tk.Frame(self.detail_frame, background=PANEL, padx=7, pady=5)
        legend.pack(fill='x', pady=(6, 0))
        hint_text = (
            '緑枠：自動候補　青枠：手動/調整済\n'
            '橙枠：選択中　赤点線：除外中\n'
            '右クリックで切替、Ctrl+ホイールで拡縮'
        )
        tk.Label(
            legend, text=hint_text,
            font=('Yu Gothic UI', 8), background=PANEL, foreground=SUBTLE,
            justify='left', anchor='w',
        ).pack(fill='x')

    def _build_text_section(self, parent: tk.Frame) -> None:
        text_box = tk.Frame(parent, background=CARD)
        text_box.pack(fill='x', pady=(0, 8))

        tk.Label(
            text_box, text='台詞テキスト',
            font=('Yu Gothic UI', 9, 'bold'), background=CARD, foreground=INK, anchor='w',
        ).pack(fill='x', pady=(0, 3))

        wrap = tk.Frame(text_box, background=CARD)
        wrap.pack(fill='x')
        self.text_widget = tk.Text(
            wrap, height=5, width=24, wrap='word',
            font=('Yu Gothic UI', 10), background='#FFFFFF', foreground=INK,
            relief='solid', bd=1, undo=True,
        )
        t_scroll = tk.Scrollbar(wrap, orient='vertical', command=self.text_widget.yview)
        self.text_widget.configure(yscrollcommand=t_scroll.set)
        self.text_widget.pack(side='left', fill='both', expand=True)
        t_scroll.pack(side='right', fill='y')
        self.text_widget.bind('<FocusOut>', lambda _e: self._flush_text_edit())

        tk.Label(
            text_box, text='400文字・24行まで。途中の空行は削除してください。追加した枠にも入力できます。',
            font=('Yu Gothic UI', 7), background=CARD, foreground=MUTED,
            anchor='w', justify='left', wraplength=213,
        ).pack(fill='x', pady=(2, 0))

    def _bind_shortcuts(self) -> None:
        self.window.bind('<Escape>', self._on_escape)
        self.window.bind('<Control-z>', self._on_ctrl_z)
        self.window.bind('<Control-y>', self._on_ctrl_y)
        self.window.bind('<Control-plus>', lambda _e: self.zoom_in())
        self.window.bind('<Control-equal>', lambda _e: self.zoom_in())
        self.window.bind('<Control-minus>', lambda _e: self.zoom_out())
        self.window.bind('<Control-0>', lambda _e: self.fit_to_view())

    def _is_text_input_focused(self) -> bool:
        try:
            focused = self.window.focus_get()
        except tk.TclError:
            return False
        return isinstance(focused, (tk.Entry, tk.Text))

    def _on_escape(self, _event=None) -> None:
        if self._drag_state is not None:
            self._cancel_drag()
            return
        self.cancel()

    def _on_ctrl_z(self, _event=None):
        if self._is_text_input_focused():
            return None
        self.undo()
        return 'break'

    def _on_ctrl_y(self, _event=None):
        if self._is_text_input_focused():
            return None
        self.redo()
        return 'break'

    def _flush_text_edit(self) -> None:
        if self.text_widget is None or self._syncing_controls:
            return
        idx = self.model.selected_index
        if idx is None:
            return
        if str(self.text_widget.cget('state')) == 'disabled':
            return
        value = self.text_widget.get('1.0', 'end-1c')
        if self.model.set_text(idx, value):
            self._refresh_list_and_summary()

    def set_mode(self, mode: str) -> None:
        if mode not in (MODE_TOGGLE, MODE_SELECT, MODE_ADD):
            return
        self._flush_text_edit()
        self.mode = mode
        self._update_mode_buttons()
        hints = {
            MODE_TOGGLE: '枠をクリックで除外/復帰、余白ドラッグで新規追加、角ドラッグでサイズ調整',
            MODE_SELECT: '枠をクリックで選択、枠内ドラッグで移動、角ドラッグでサイズ調整、余白ドラッグで追加',
            MODE_ADD: '画像上の任意の位置をドラッグして新しい吹き出し枠を追加します',
        }
        self.status_var.set(hints[mode])

    def _update_mode_buttons(self) -> None:
        for key, btn in self.mode_buttons.items():
            if key == self.mode:
                btn.configure(background=ACCENT, foreground='white', activebackground=ACCENT_ACTIVE)
            else:
                btn.configure(background=CARD, foreground=INK, activebackground=PANEL_HOVER)

    # ── ズーム・スクロール処理 ──────────────────────────────────

    def _on_xview(self, *args) -> None:
        self.canvas.xview(*args)
        self._render_visible_image()

    def _on_yview(self, *args) -> None:
        self.canvas.yview(*args)
        self._render_visible_image()

    def _on_canvas_xscroll(self, first, last) -> None:
        self.hbar.set(first, last)

    def _on_canvas_yscroll(self, first, last) -> None:
        self.vbar.set(first, last)

    def _on_canvas_configure(self, _event=None) -> None:
        if self._auto_fit_pending and self.canvas.winfo_width() > 20 and self.canvas.winfo_height() > 20:
            self._auto_fit_pending = False
            self.fit_to_view()
        else:
            self._render_visible_image()

    def set_zoom(self, new_zoom: float, anchor_canvas_xy: tuple[float, float] | None = None) -> None:
        clamped = max(ZOOM_STEPS[0], min(ZOOM_STEPS[-1], float(new_zoom)))
        old_zoom = self.zoom
        if abs(clamped - old_zoom) < 1e-6 and self._image_item is not None:
            return

        # 拡大縮小時に現在の視点を保つ
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        if anchor_canvas_xy is not None:
            ax, ay = anchor_canvas_xy
        else:
            ax, ay = cw / 2.0, ch / 2.0
        img_ax = self.canvas.canvasx(ax) / old_zoom
        img_ay = self.canvas.canvasy(ay) / old_zoom

        self.zoom = clamped
        self._cached_view_key = None
        self.zoom_var.set(f'{round(self.zoom * 100)}%')

        scaled_w = max(1, round(self.model.image_width * self.zoom))
        scaled_h = max(1, round(self.model.image_height * self.zoom))
        self.canvas.configure(scrollregion=(0, 0, scaled_w, scaled_h))

        if scaled_w > cw:
            frac_x = max(0.0, min(1.0, (img_ax * self.zoom - ax) / scaled_w))
            self.canvas.xview_moveto(frac_x)
        else:
            self.canvas.xview_moveto(0.0)
        if scaled_h > ch:
            frac_y = max(0.0, min(1.0, (img_ay * self.zoom - ay) / scaled_h))
            self.canvas.yview_moveto(frac_y)
        else:
            self.canvas.yview_moveto(0.0)

        self._render_visible_image(force=True)
        self._redraw_overlays()

    def zoom_in(self, anchor=None) -> None:
        for step in ZOOM_STEPS:
            if step > self.zoom + 1e-4:
                self.set_zoom(step, anchor_canvas_xy=anchor)
                return
        self.set_zoom(ZOOM_STEPS[-1], anchor_canvas_xy=anchor)

    def zoom_out(self, anchor=None) -> None:
        for step in reversed(ZOOM_STEPS):
            if step < self.zoom - 1e-4:
                self.set_zoom(step, anchor_canvas_xy=anchor)
                return
        self.set_zoom(ZOOM_STEPS[0], anchor_canvas_xy=anchor)

    def fit_to_view(self) -> None:
        cw = max(1, self.canvas.winfo_width() - 8)
        ch = max(1, self.canvas.winfo_height() - 8)
        if cw <= 10 or ch <= 10:
            self.set_zoom(1.0)
            return
        ratio = min(cw / self.model.image_width, ch / self.model.image_height, 1.0)
        self.set_zoom(max(ZOOM_STEPS[0], ratio))

    def _scroll_to_region(self, index: int) -> None:
        if not (0 <= index < len(self.model.items)):
            return
        d = self.model.items[index]['data']
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw <= 1 or ch <= 1:
            return
        scaled_w = max(1, round(self.model.image_width * self.zoom))
        scaled_h = max(1, round(self.model.image_height * self.zoom))
        vx0 = self.canvas.canvasx(0)
        vy0 = self.canvas.canvasy(0)
        vx1 = vx0 + cw
        vy1 = vy0 + ch
        cx = (d['x'] + d['w'] / 2.0) * self.zoom
        cy = (d['y'] + d['h'] / 2.0) * self.zoom
        moved = False
        if not (vx0 <= cx <= vx1) and scaled_w > cw:
            self.canvas.xview_moveto(max(0.0, min(1.0, (cx - cw / 2.0) / scaled_w)))
            moved = True
        if not (vy0 <= cy <= vy1) and scaled_h > ch:
            self.canvas.yview_moveto(max(0.0, min(1.0, (cy - ch / 2.0) / scaled_h)))
            moved = True
        if moved:
            self._render_visible_image()

    def _render_visible_image(self, force: bool = False) -> None:
        """表示中ビューポートのみを切り出してリサイズ描画し、高倍率でも軽快に保つ。"""
        img_w = self.model.image_width
        img_h = self.model.image_height
        scaled_w = max(1, round(img_w * self.zoom))
        scaled_h = max(1, round(img_h * self.zoom))
        self.canvas.configure(scrollregion=(0, 0, scaled_w, scaled_h))

        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        if cw <= 2 or ch <= 2:
            cw, ch = min(scaled_w, 600), min(scaled_h, 600)

        vx0 = max(0.0, self.canvas.canvasx(0) - 48)
        vy0 = max(0.0, self.canvas.canvasy(0) - 48)
        vx1 = min(float(scaled_w), self.canvas.canvasx(cw) + 48)
        vy1 = min(float(scaled_h), self.canvas.canvasy(ch) + 48)

        sx0 = max(0, min(img_w - 1, math.floor(vx0 / self.zoom)))
        sy0 = max(0, min(img_h - 1, math.floor(vy0 / self.zoom)))
        sx1 = max(sx0 + 1, min(img_w, math.ceil(vx1 / self.zoom)))
        sy1 = max(sy0 + 1, min(img_h, math.ceil(vy1 / self.zoom)))

        view_key = (round(self.zoom, 5), sx0, sy0, sx1, sy1)
        if not force and view_key == self._cached_view_key and self._image_item is not None:
            return
        self._cached_view_key = view_key

        dw = max(1, round((sx1 - sx0) * self.zoom))
        dh = max(1, round((sy1 - sy0) * self.zoom))
        resample = Image.Resampling.NEAREST if self.zoom >= 2.5 else Image.Resampling.BILINEAR
        patch = self._rgb_image.crop((sx0, sy0, sx1, sy1))
        if patch.size != (dw, dh):
            patch = patch.resize((dw, dh), resample)
        self._photo = ImageTk.PhotoImage(patch, master=self.window)

        px = round(sx0 * self.zoom)
        py = round(sy0 * self.zoom)
        if self._image_item is None:
            self._image_item = self.canvas.create_image(px, py, anchor='nw', image=self._photo, tags=('bg',))
            self.canvas.tag_lower('bg')
        else:
            self.canvas.coords(self._image_item, px, py)
            self.canvas.itemconfigure(self._image_item, image=self._photo)

    def _on_mouse_wheel(self, event) -> None:
        if event.delta:
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')
            self._render_visible_image()

    def _on_shift_mouse_wheel(self, event) -> None:
        if event.delta:
            self.canvas.xview_scroll(-1 if event.delta > 0 else 1, 'units')
            self._render_visible_image()

    def _on_ctrl_mouse_wheel(self, event) -> None:
        if event.delta > 0:
            self.zoom_in(anchor=(event.x, event.y))
        elif event.delta < 0:
            self.zoom_out(anchor=(event.x, event.y))

    def _on_pan_start(self, event) -> None:
        self.canvas.scan_mark(event.x, event.y)

    def _on_pan_move(self, event) -> None:
        self.canvas.scan_dragto(event.x, event.y, gain=1)
        self._render_visible_image()

    # ── キャンバス描画・操作 ──────────────────────────────────

    def _redraw_overlays(self) -> None:
        self.canvas.delete('overlay')
        z = self.zoom
        selected_idx = self.model.selected_index

        # 非選択を先に、選択中を最前面に描画する
        order = [i for i in range(len(self.model.items)) if i != selected_idx]
        if selected_idx is not None and 0 <= selected_idx < len(self.model.items):
            order.append(selected_idx)

        for idx in order:
            item = self.model.items[idx]
            d = item['data']
            excluded = item['excluded']
            is_selected = idx == selected_idx

            x0 = d['x'] * z
            y0 = d['y'] * z
            x1 = (d['x'] + d['w']) * z
            y1 = (d['y'] + d['h']) * z

            if excluded:
                color = COLOR_EXCLUDED
                dash = (5, 4)
                width = 2 if is_selected else 1.5
            elif is_selected:
                color = COLOR_SELECTED
                dash = ()
                width = 3
            elif d.get('manual'):
                color = COLOR_MANUAL
                dash = ()
                width = 2
            else:
                color = COLOR_AUTO
                dash = ()
                width = 2

            # 背景が黒でも白でも枠が見えるように白ハローを敷く
            self.canvas.create_rectangle(
                x0, y0, x1, y1,
                outline=COLOR_HALO, width=width + 2,
                tags=('overlay',),
            )
            self.canvas.create_rectangle(
                x0, y0, x1, y1,
                outline=color, width=width, dash=dash,
                tags=('overlay',),
            )

            # 選択中領域は内部の相対文字枠 box も薄く可視化する
            if is_selected and not excluded:
                bx, by, bw, bh = d['box']
                self.canvas.create_rectangle(
                    (d['x'] + bx) * z,
                    (d['y'] + by) * z,
                    (d['x'] + bx + bw) * z,
                    (d['y'] + by + bh) * z,
                    outline=COLOR_SELECTED, width=1, dash=(3, 3),
                    tags=('overlay',),
                )

            # IDラベルバッジ
            prefix = '×' if excluded else ('*' if d.get('manual') else '')
            badge_text = f'#{d["id"]}{prefix}'
            badge_w = max(24, len(badge_text) * 7 + 8)
            badge_h = 16
            by0 = max(0, y0 - badge_h) if y0 >= badge_h else y0
            self.canvas.create_rectangle(
                x0, by0, x0 + badge_w, by0 + badge_h,
                fill=color, outline=COLOR_HALO, width=1,
                tags=('overlay',),
            )
            self.canvas.create_text(
                x0 + badge_w / 2.0, by0 + badge_h / 2.0,
                text=badge_text, fill='white', font=('Consolas', 8, 'bold'),
                tags=('overlay',),
            )

            # 選択中領域に 8 方向リサイズハンドルを描画する
            if is_selected:
                r = 4
                for _name, (hx, hy) in handle_positions((d['x'], d['y'], d['w'], d['h'])).items():
                    cx, cy = hx * z, hy * z
                    self.canvas.create_rectangle(
                        cx - r, cy - r, cx + r, cy + r,
                        fill=COLOR_HALO, outline=color, width=2,
                        tags=('overlay',),
                    )

    def _event_img_coords(self, event) -> tuple[float, float]:
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        return cx / self.zoom, cy / self.zoom

    def _on_canvas_motion(self, event) -> None:
        if self._drag_state is not None:
            return
        ix, iy = self._event_img_coords(event)
        if self.mode != MODE_ADD:
            handle = self.model.hit_test_handle(ix, iy, self.zoom)
            if handle is not None:
                self.canvas.configure(cursor=HANDLE_CURSORS[handle])
                return
            hit = self.model.hit_test(ix, iy)
            if hit is not None:
                self.canvas.configure(cursor='hand2' if self.mode == MODE_TOGGLE else 'fleur')
                return
        self.canvas.configure(cursor='crosshair')

    def _on_canvas_press(self, event) -> None:
        self._flush_text_edit()
        self.canvas.focus_set()
        ix, iy = self._event_img_coords(event)
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)

        if self.mode == MODE_ADD:
            self._drag_state = {'kind': 'add', 'start_img': (ix, iy), 'start_canvas': (cx, cy)}
            return

        # 選択中領域のハンドルを優先してリサイズ開始
        handle = self.model.hit_test_handle(ix, iy, self.zoom)
        if handle is not None and self.model.selected_item is not None:
            d = self.model.selected_item['data']
            self._drag_state = {
                'kind': 'resize',
                'index': self.model.selected_index,
                'handle': handle,
                'start_img': (ix, iy),
                'orig_rect': (d['x'], d['y'], d['w'], d['h']),
                'moved': False,
            }
            return

        hit = self.model.hit_test(ix, iy)
        if hit is not None:
            d = self.model.items[hit]['data']
            self._drag_state = {
                'kind': 'toggle_click' if self.mode == MODE_TOGGLE else 'move_or_select',
                'index': hit,
                'start_img': (ix, iy),
                'start_canvas': (cx, cy),
                'orig_rect': (d['x'], d['y'], d['w'], d['h']),
                'moved': False,
            }
            if self.mode == MODE_SELECT:
                self.model.select(hit)
                self._refresh_all()
            return

        # 候補外の余白ドラッグはどのモードでも新規追加として扱う
        self._drag_state = {'kind': 'add', 'start_img': (ix, iy), 'start_canvas': (cx, cy)}

    def _on_canvas_drag(self, event) -> None:
        state = self._drag_state
        if state is None:
            return
        ix, iy = self._event_img_coords(event)
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        kind = state['kind']

        if kind == 'add':
            sx, sy = state['start_canvas']
            self._draw_rubberband(sx, sy, cx, cy, COLOR_DRAG)
        elif kind == 'resize':
            sx, sy = state['start_img']
            rect = resize_rect_by_handle(
                state['orig_rect'], state['handle'],
                ix - sx, iy - sy,
                self.model.image_width, self.model.image_height,
            )
            state['preview_rect'] = rect
            state['moved'] = True
            self._draw_rubberband(
                rect[0] * self.zoom, rect[1] * self.zoom,
                (rect[0] + rect[2]) * self.zoom, (rect[1] + rect[3]) * self.zoom,
                COLOR_SELECTED,
            )
        elif kind == 'move_or_select':
            sx, sy = state['start_canvas']
            if not state['moved'] and math.hypot(cx - sx, cy - sy) < 4:
                return
            state['moved'] = True
            ox, oy, ow, oh = state['orig_rect']
            dx = ix - state['start_img'][0]
            dy = iy - state['start_img'][1]
            nx, ny, nw, nh = clamp_rect(
                ox + dx, oy + dy, ow, oh,
                self.model.image_width, self.model.image_height,
            )
            state['preview_rect'] = (nx, ny, nw, nh)
            self._draw_rubberband(
                nx * self.zoom, ny * self.zoom,
                (nx + nw) * self.zoom, (ny + nh) * self.zoom,
                COLOR_SELECTED,
            )

    def _on_canvas_release(self, event) -> None:
        state = self._drag_state
        self._drag_state = None
        self._clear_rubberband()
        if state is None:
            return

        ix, iy = self._event_img_coords(event)
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        kind = state['kind']

        if kind == 'add':
            sx, sy = state['start_canvas']
            if abs(cx - sx) < MIN_DRAG_SCREEN_PX or abs(cy - sy) < MIN_DRAG_SCREEN_PX:
                return
            rect = rect_from_points(
                state['start_img'][0], state['start_img'][1],
                ix, iy,
                self.model.image_width, self.model.image_height,
            )
            if rect is None or rect[2] < MIN_REGION_SIZE or rect[3] < MIN_REGION_SIZE:
                self.status_var.set('範囲が小さすぎるため追加しませんでした。もう少し大きくドラッグしてください。')
                return
            idx = self.model.add_region(*rect)
            new_id = self.model.items[idx]['data']['id']
            self._refresh_all()
            self.status_var.set(f'手動領域 #{new_id} を追加しました（{rect[2]}×{rect[3]} px）。')
            if self.stage == STAGE_TEXT and self.text_widget is not None:
                self.text_widget.focus_set()

        elif kind == 'toggle_click':
            sx, sy = state['start_canvas']
            if math.hypot(cx - sx, cy - sy) > 10:
                return
            idx = state['index']
            excluded = self.model.toggle_exclude(idx)
            rid = self.model.items[idx]['data']['id']
            self._refresh_all()
            self.status_var.set(f'#{rid} を{"除外" if excluded else "復帰"}しました。')

        elif kind in ('resize', 'move_or_select'):
            if state.get('moved') and 'preview_rect' in state:
                idx = state['index']
                old_id = self.model.items[idx]['data']['id']
                rect = state['preview_rect']
                if self.model.update_rect(idx, *rect):
                    new_id = self.model.items[idx]['data']['id']
                    self._refresh_all()
                    self.status_var.set(
                        f'#{old_id} を調整し、手動領域 #{new_id}（{rect[2]}×{rect[3]} px）として更新しました。'
                    )

    def _on_canvas_right_click(self, event) -> None:
        self._flush_text_edit()
        ix, iy = self._event_img_coords(event)
        hit = self.model.hit_test(ix, iy)
        if hit is None:
            return
        excluded = self.model.toggle_exclude(hit)
        rid = self.model.items[hit]['data']['id']
        self._refresh_all()
        self.status_var.set(f'#{rid} を{"除外" if excluded else "復帰"}しました。')

    def _on_canvas_double_click(self, event) -> None:
        if self.mode != MODE_SELECT:
            return
        self._flush_text_edit()
        ix, iy = self._event_img_coords(event)
        hit = self.model.hit_test(ix, iy)
        if hit is None:
            return
        if self.stage == STAGE_REGIONS:
            excluded = self.model.toggle_exclude(hit)
            rid = self.model.items[hit]['data']['id']
            self._refresh_all()
            self.status_var.set(f'#{rid} を{"除外" if excluded else "復帰"}しました。')
        elif self.text_widget is not None:
            self.model.select(hit)
            self._refresh_all()
            self.text_widget.focus_set()

    def _draw_rubberband(self, x0: float, y0: float, x1: float, y1: float, color: str) -> None:
        self._clear_rubberband()
        self._drag_rect_item = self.canvas.create_rectangle(
            x0, y0, x1, y1,
            outline=color, width=2, dash=(5, 3),
            tags=('rubberband',),
        )

    def _clear_rubberband(self) -> None:
        if self._drag_rect_item is not None:
            self.canvas.delete(self._drag_rect_item)
            self._drag_rect_item = None

    def _cancel_drag(self) -> None:
        self._drag_state = None
        self._clear_rubberband()
        self.status_var.set('ドラッグ操作をキャンセルしました。')

    # ── 右パネル・アクション処理 ────────────────────────────────

    def _on_list_select(self, _event=None) -> None:
        if self._syncing_controls:
            return
        self._flush_text_edit()
        sel = self.listbox.curselection()
        if not sel:
            return
        idx = int(sel[0])
        self.model.select(idx)
        self._scroll_to_region(idx)
        self._refresh_inspector()
        self._redraw_overlays()

    def _step_selection(self, delta: int) -> None:
        self._flush_text_edit()
        idx = self.model.select_neighbor(delta)
        if idx is not None:
            self._scroll_to_region(idx)
        self._refresh_all()

    def _on_vertical_changed(self) -> None:
        if self._syncing_controls:
            return
        self._flush_text_edit()
        idx = self.model.selected_index
        if idx is None:
            return
        if self.model.set_vertical(idx, self.vertical_var.get()):
            rid = self.model.items[idx]['data']['id']
            self._refresh_all()
            label = '縦書き' if self.vertical_var.get() else '横書き'
            self.status_var.set(f'#{rid} を{label}に変更しました。')

    def toggle_selected_exclude(self) -> None:
        self._flush_text_edit()
        idx = self.model.selected_index
        if idx is None:
            return
        excluded = self.model.toggle_exclude(idx)
        rid = self.model.items[idx]['data']['id']
        self._refresh_all()
        self.status_var.set(f'#{rid} を{"除外" if excluded else "復帰"}しました。')

    def split_selected(self, direction: str) -> None:
        self._flush_text_edit()
        idx = self.model.selected_index
        if idx is None:
            return
        old_id = self.model.items[idx]['data']['id']
        try:
            first, second = self.model.split_region(idx, direction=direction)
        except ValueError as error:
            self.status_var.set(str(error))
            return
        id1 = self.model.items[first]['data']['id']
        id2 = self.model.items[second]['data']['id']
        self._refresh_all()
        dir_label = '左右' if direction == 'lr' else '上下'
        self.status_var.set(f'#{old_id} を{dir_label}に分割しました（#{id1}・#{id2}）。')

    def apply_rect_inputs(self) -> None:
        self._flush_text_edit()
        idx = self.model.selected_index
        if idx is None:
            return
        try:
            nx = int(self.x_var.get().strip())
            ny = int(self.y_var.get().strip())
            nw = int(self.w_var.get().strip())
            nh = int(self.h_var.get().strip())
        except ValueError:
            self.status_var.set('X・Y・幅・高さには整数を入力してください。')
            return
        if nw <= 0 or nh <= 0:
            self.status_var.set('幅と高さは 1 以上の整数を入力してください。')
            return
        old_id = self.model.items[idx]['data']['id']
        if self.model.update_rect(idx, nx, ny, nw, nh):
            new_id = self.model.items[idx]['data']['id']
            d = self.model.items[idx]['data']
            self._refresh_all()
            self.status_var.set(
                f'#{old_id} を手動領域 #{new_id}（{d["x"]},{d["y"]} {d["w"]}×{d["h"]}）に更新しました。'
            )
        else:
            self.status_var.set('座標・サイズに変更はありませんでした。')

    def undo(self) -> None:
        self._flush_text_edit()
        if self.model.undo():
            self._refresh_all()
            self.status_var.set('直前の操作を元に戻しました。')

    def redo(self) -> None:
        self._flush_text_edit()
        if self.model.redo():
            self._refresh_all()
            self.status_var.set('元に戻した操作をやり直しました。')

    def reset_all(self) -> None:
        self._flush_text_edit()
        if self.model.reset():
            self._refresh_all()
            self.status_var.set('すべての候補を初期状態に戻しました。')

    def _refresh_list_and_summary(self) -> None:
        self.summary_var.set(
            f'採用 {self.model.active_count}件 / 除外 {self.model.excluded_count}件'
            f'（手動 {self.model.manual_count}件）'
        )
        self._syncing_controls = True
        try:
            self.listbox.delete(0, 'end')
            for idx, item in enumerate(self.model.items):
                d = item['data']
                state_mark = '除外' if item['excluded'] else '採用'
                manual_mark = ' 手動' if d.get('manual') else ''
                dir_mark = '縦' if d['vertical'] else '横'
                line = f'#{d["id"]} [{state_mark}{manual_mark}] {dir_mark}'
                if self.stage == STAGE_TEXT:
                    preview = normalize_text(d.get('text', '')).replace('\n', ' / ')
                    if len(preview) > 14:
                        preview = preview[:14] + '…'
                    line += f' {preview or "（未入力）"}'
                else:
                    line += f' {d["w"]}×{d["h"]}'
                self.listbox.insert('end', line)
                if item['excluded']:
                    try:
                        self.listbox.itemconfigure(idx, foreground=ERR_INK)
                    except tk.TclError:
                        pass
            if self.model.selected_index is not None:
                self.listbox.selection_clear(0, 'end')
                self.listbox.selection_set(self.model.selected_index)
                self.listbox.see(self.model.selected_index)
        finally:
            self._syncing_controls = False

    def _refresh_inspector(self) -> None:
        self._syncing_controls = True
        try:
            self.undo_btn.configure(state='normal' if self.model.can_undo else 'disabled')
            self.redo_btn.configure(state='normal' if self.model.can_redo else 'disabled')

            item = self.model.selected_item
            has_sel = item is not None
            widget_state = 'normal' if has_sel else 'disabled'

            self.toggle_exclude_btn.configure(state=widget_state)
            self.vert_radio.configure(state=widget_state)
            self.horiz_radio.configure(state=widget_state)
            self.split_lr_btn.configure(state=widget_state)
            self.split_tb_btn.configure(state=widget_state)
            self.apply_rect_btn.configure(state=widget_state)
            for ent in self.rect_entries.values():
                ent.configure(state=widget_state)

            if not has_sel:
                self.sel_title_label.configure(text='選択なし')
                self.sel_state_badge.configure(text='', background=CARD, foreground=SUBTLE)
                self.x_var.set('')
                self.y_var.set('')
                self.w_var.set('')
                self.h_var.set('')
                if self.text_widget is not None:
                    self.text_widget.configure(state='normal')
                    self.text_widget.delete('1.0', 'end')
                    self.text_widget.configure(state='disabled')
                return

            d = item['data']
            excluded = item['excluded']
            self.sel_title_label.configure(text=f'候補 #{d["id"]}')
            if excluded:
                self.sel_state_badge.configure(text='除外中', background=ERR_BG, foreground=ERR_INK)
                self.toggle_exclude_btn.configure(
                    text='この領域を復帰', background=ACCENT_SOFT, foreground=ACCENT,
                )
            elif d.get('manual'):
                self.sel_state_badge.configure(text='手動・採用', background='#E2EEF5', foreground=COLOR_MANUAL)
                self.toggle_exclude_btn.configure(
                    text='この領域を除外', background=WARN_BG, foreground=WARN_INK,
                )
            else:
                self.sel_state_badge.configure(text='採用中', background=ACCENT_SOFT, foreground=ACCENT)
                self.toggle_exclude_btn.configure(
                    text='この領域を除外', background=WARN_BG, foreground=WARN_INK,
                )

            self.vertical_var.set(bool(d['vertical']))
            self.x_var.set(str(d['x']))
            self.y_var.set(str(d['y']))
            self.w_var.set(str(d['w']))
            self.h_var.set(str(d['h']))

            if self.text_widget is not None:
                self.text_widget.configure(state='normal')
                self.text_widget.delete('1.0', 'end')
                self.text_widget.insert('1.0', normalize_text(d.get('text', '')))
        finally:
            self._syncing_controls = False

    def _refresh_all(self) -> None:
        self._update_mode_buttons()
        self._refresh_list_and_summary()
        self._refresh_inspector()
        self._render_visible_image()
        self._redraw_overlays()
        if not self.status_var.get():
            self.set_mode(self.mode)

    def confirm(self) -> None:
        if self.closed:
            return
        self._flush_text_edit()
        from print_page import checked_review
        try:
            checked_review(lambda *_: self.model.export_rows(), self._rgb_image, [], self.stage)
            self.result = self.model.export_rows()
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        self._close_window()

    def cancel(self) -> None:
        if self.closed:
            return
        self.result = None
        self._close_window()

    def _close_window(self) -> None:
        self.closed = True
        try:
            self.window.grab_release()
        except tk.TclError:
            pass
        try:
            self.window.destroy()
        except tk.TclError:
            pass


def edit_regions(parent, image: Image.Image, rows, stage: str = STAGE_REGIONS):
    """吹き出し候補・台詞を手動確認するモーダルダイアログを開く。

    Args:
        parent: 親の tkinter ウィンドウ（None の場合は一時ウィンドウを使用）。
        image: 原寸の PIL.Image.Image。
        rows: 候補 dict のリスト（元データは破壊しない）。
        stage: 'regions'（API送信前の領域編集）または 'text'（認識後の台詞編集）。

    Returns:
        確定時は採用された rows（list[dict]）、中止時は None。
    """
    if stage not in VALID_STAGES:
        raise ValueError(f'未対応の stage です: {stage!r}')
    if not isinstance(image, Image.Image):
        raise TypeError('image には PIL.Image.Image を指定してください。')

    owned_root = None
    owner = parent
    if owner is None:
        owned_root = tk.Tk()
        owned_root.withdraw()
        owner = owned_root

    try:
        dialog = RegionEditorDialog(owner, image, rows, stage=stage)
        owner.wait_window(dialog.window)
        return dialog.result
    finally:
        if owned_root is not None:
            try:
                owned_root.destroy()
            except tk.TclError:
                pass
