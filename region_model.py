"""Geometry, selection, undo and redo for speech balloons."""
from __future__ import annotations

import copy
import math

MIN_REGION_SIZE = 4
STAGE_REGIONS = 'regions'
STAGE_TEXT = 'text'
VALID_STAGES = (STAGE_REGIONS, STAGE_TEXT)

def _is_positive_int(value) -> bool:
    return type(value) is int and value > 0


def normalize_text(text) -> str:
    """改行コードを LF に統一して文字列化する。"""
    if text is None:
        return ''
    return str(text).replace('\r\n', '\n').replace('\r', '\n')


def compute_default_box(w: int, h: int) -> list[int]:
    """矩形サイズ (w, h) に対して妥当な相対文字枠 [bx, by, bw, bh] を計算する。"""
    w = max(1, int(w))
    h = max(1, int(h))
    pad_x = min(max(1, round(w * 0.12)), (w - 1) // 2) if w >= 6 else 0
    pad_y = min(max(1, round(h * 0.12)), (h - 1) // 2) if h >= 6 else 0
    bw = max(1, w - 2 * pad_x)
    bh = max(1, h - 2 * pad_y)
    return [pad_x, pad_y, bw, bh]


def is_valid_box(box, w: int, h: int) -> bool:
    """box が矩形 (w, h) 内の有効な相対文字枠 [bx, by, bw, bh] か確認する。"""
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return False
    try:
        bx, by, bw, bh = (int(v) for v in box)
    except (TypeError, ValueError):
        return False
    return bx >= 0 and by >= 0 and bw >= 1 and bh >= 1 and bx + bw <= w and by + bh <= h


def clamp_rect(
    x: int,
    y: int,
    w: int,
    h: int,
    img_w: int,
    img_h: int,
    min_size: int = 1,
) -> tuple[int, int, int, int]:
    """矩形 (x, y, w, h) を画像サイズ [0..img_w] x [0..img_h] 内に収める。"""
    if img_w <= 0 or img_h <= 0:
        raise ValueError('画像サイズが不正です。')
    min_w = min(max(1, int(min_size)), img_w)
    min_h = min(max(1, int(min_size)), img_h)

    x0 = int(round(x))
    y0 = int(round(y))
    rw = max(min_w, min(int(round(w)), img_w))
    rh = max(min_h, min(int(round(h)), img_h))

    x0 = max(0, min(x0, img_w - rw))
    y0 = max(0, min(y0, img_h - rh))
    return x0, y0, rw, rh


def rect_from_points(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    img_w: int,
    img_h: int,
) -> tuple[int, int, int, int] | None:
    """ドラッグ開始点と終了点から画像内の原寸矩形を計算する。"""
    left = max(0, min(img_w, math.floor(min(x0, x1))))
    top = max(0, min(img_h, math.floor(min(y0, y1))))
    right = max(0, min(img_w, math.ceil(max(x0, x1))))
    bottom = max(0, min(img_h, math.ceil(max(y0, y1))))
    if right <= left or bottom <= top:
        return None
    return left, top, right - left, bottom - top


def resize_rect_by_handle(
    rect: tuple[int, int, int, int],
    handle: str,
    dx: float,
    dy: float,
    img_w: int,
    img_h: int,
    min_size: int = MIN_REGION_SIZE,
) -> tuple[int, int, int, int]:
    """ハンドルドラッグの移動量 (dx, dy) から新しい原寸矩形を計算する。"""
    ox, oy, ow, oh = rect
    x0, y0, x1, y1 = ox, oy, ox + ow, oy + oh
    min_w = min(max(1, int(min_size)), img_w)
    min_h = min(max(1, int(min_size)), img_h)

    idx = int(round(dx))
    idy = int(round(dy))

    if 'w' in handle:
        x0 = max(0, min(x1 - min_w, ox + idx))
    if 'e' in handle:
        x1 = min(img_w, max(x0 + min_w, ox + ow + idx))
    if 'n' in handle:
        y0 = max(0, min(y1 - min_h, oy + idy))
    if 's' in handle:
        y1 = min(img_h, max(y0 + min_h, oy + oh + idy))

    return x0, y0, x1 - x0, y1 - y0


def handle_positions(rect: tuple[int, int, int, int]) -> dict[str, tuple[float, float]]:
    """矩形 (x, y, w, h) に対する 8 方向のハンドル中心座標（原寸）を返す。"""
    x, y, w, h = rect
    cx = x + w / 2.0
    cy = y + h / 2.0
    x1 = x + w
    y1 = y + h
    return {
        'nw': (x, y),
        'n': (cx, y),
        'ne': (x1, y),
        'e': (x1, cy),
        'se': (x1, y1),
        's': (cx, y1),
        'sw': (x, y1),
        'w': (x, cy),
    }


class RegionEditorModel:
    """GUIから独立して検証可能な吹き出し候補・台詞編集状態モデル。"""

    def __init__(self, image_size: tuple[int, int], rows, stage: str = STAGE_REGIONS):
        if stage not in VALID_STAGES:
            raise ValueError(f'未対応の stage です: {stage!r}')
        if not isinstance(image_size, (tuple, list)) or len(image_size) != 2:
            raise ValueError('画像サイズが不正です。')
        img_w, img_h = int(image_size[0]), int(image_size[1])
        if img_w <= 0 or img_h <= 0:
            raise ValueError('画像サイズは正の整数である必要があります。')
        if rows is None:
            rows = []
        if not isinstance(rows, (list, tuple)):
            raise ValueError('rows はリストで指定してください。')

        self.image_width = img_w
        self.image_height = img_h
        self.stage = stage
        self.items: list[dict] = []
        self._used_ids: set[int] = set()

        # 既存IDの最大値を先に把握し、新規IDが既存IDと絶対に衝突しないようにする
        for row in rows:
            if isinstance(row, dict) and _is_positive_int(row.get('id')):
                self._used_ids.add(row['id'])
        self._next_id = max(self._used_ids, default=0) + 1

        seen_ids: set[int] = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError('rows の各要素は dict である必要があります。')
            copied = copy.deepcopy(row)
            raw_id = copied.get('id')
            if _is_positive_int(raw_id) and raw_id not in seen_ids:
                region_id = raw_id
            else:
                region_id = self._allocate_id()
            seen_ids.add(region_id)
            self._used_ids.add(region_id)
            copied['id'] = region_id

            rx, ry, rw, rh = clamp_rect(
                copied.get('x', 0),
                copied.get('y', 0),
                copied.get('w', 1),
                copied.get('h', 1),
                self.image_width,
                self.image_height,
                min_size=1,
            )
            copied['x'] = rx
            copied['y'] = ry
            copied['w'] = rw
            copied['h'] = rh

            if is_valid_box(copied.get('box'), rw, rh):
                copied['box'] = [int(v) for v in copied['box']]
            else:
                copied['box'] = compute_default_box(rw, rh)

            copied['vertical'] = bool(copied.get('vertical', rh >= rw))
            if 'text' in copied and copied['text'] is not None:
                copied['text'] = normalize_text(copied['text'])

            self.items.append({
                'data': copied,
                'excluded': copied.pop('excluded', False),
                'is_original': True,
            })

        self.selected_index: int | None = 0 if self.items else None
        self._initial_items = copy.deepcopy(self.items)
        self._undo_stack: list[tuple[list[dict], int | None]] = []
        self._redo_stack: list[tuple[list[dict], int | None]] = []

    def _allocate_id(self) -> int:
        while self._next_id in self._used_ids:
            self._next_id += 1
        allocated = self._next_id
        self._used_ids.add(allocated)
        self._next_id += 1
        return allocated

    def _push_undo(self) -> None:
        self._undo_stack.append((copy.deepcopy(self.items), self.selected_index))
        if len(self._undo_stack) > 100:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def _valid_index(self, index: int | None) -> bool:
        return index is not None and 0 <= index < len(self.items)

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    @property
    def active_count(self) -> int:
        return sum(1 for item in self.items if not item['excluded'])

    @property
    def excluded_count(self) -> int:
        return sum(1 for item in self.items if item['excluded'])

    @property
    def manual_count(self) -> int:
        return sum(1 for item in self.items if not item['excluded'] and item['data'].get('manual'))

    @property
    def selected_item(self) -> dict | None:
        if self._valid_index(self.selected_index):
            return self.items[self.selected_index]
        return None

    def select(self, index: int | None) -> int | None:
        if index is None:
            self.selected_index = None
        elif self._valid_index(index):
            self.selected_index = index
        return self.selected_index

    def select_neighbor(self, delta: int) -> int | None:
        if not self.items:
            self.selected_index = None
            return None
        if self.selected_index is None:
            self.selected_index = 0 if delta >= 0 else len(self.items) - 1
        else:
            self.selected_index = (self.selected_index + delta) % len(self.items)
        return self.selected_index

    def hit_test(self, img_x: float, img_y: float) -> int | None:
        """原寸座標 (img_x, img_y) を含む領域のうち、最も面積の小さい候補を返す。"""
        matches = []
        for idx, item in enumerate(self.items):
            d = item['data']
            if d['x'] <= img_x <= d['x'] + d['w'] and d['y'] <= img_y <= d['y'] + d['h']:
                area = d['w'] * d['h']
                # 面積が小さいものを優先し、同面積なら後に追加された要素を優先する
                matches.append((area, -idx, idx))
        if not matches:
            return None
        matches.sort()
        return matches[0][2]

    def hit_test_handle(
        self,
        img_x: float,
        img_y: float,
        zoom: float,
        tolerance_px: float = 8.0,
    ) -> str | None:
        """選択中領域の8方向リサイズハンドルにヒットしたかを判定する。"""
        item = self.selected_item
        if item is None or zoom <= 0:
            return None
        d = item['data']
        tol_img = tolerance_px / zoom
        best_name = None
        best_dist = float('inf')
        for name, (hx, hy) in handle_positions((d['x'], d['y'], d['w'], d['h'])).items():
            if abs(img_x - hx) <= tol_img and abs(img_y - hy) <= tol_img:
                dist = (img_x - hx) ** 2 + (img_y - hy) ** 2
                if dist < best_dist:
                    best_dist = dist
                    best_name = name
        return best_name

    def toggle_exclude(self, index: int) -> bool:
        if not self._valid_index(index):
            raise IndexError('領域インデックスが範囲外です。')
        self._push_undo()
        self.items[index]['excluded'] = not self.items[index]['excluded']
        self.selected_index = index
        return self.items[index]['excluded']

    def set_excluded(self, index: int, excluded: bool) -> bool:
        if not self._valid_index(index):
            raise IndexError('領域インデックスが範囲外です。')
        flag = bool(excluded)
        if self.items[index]['excluded'] == flag:
            return False
        self._push_undo()
        self.items[index]['excluded'] = flag
        self.selected_index = index
        return True

    def add_region(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        vertical: bool | None = None,
        text: str | None = None,
    ) -> int:
        """新しい手動領域を追加し、一意な正整数id・manual=True・適正boxを付与する。"""
        rx, ry, rw, rh = clamp_rect(
            x, y, w, h, self.image_width, self.image_height, min_size=1,
        )
        self._push_undo()
        new_id = self._allocate_id()
        data = {
            'id': new_id,
            'x': rx,
            'y': ry,
            'w': rw,
            'h': rh,
            'box': compute_default_box(rw, rh),
            'vertical': (rh >= rw) if vertical is None else bool(vertical),
            'manual': True,
        }
        if self.stage == STAGE_TEXT or text is not None:
            data['text'] = normalize_text(text)
        self.items.append({
            'data': data,
            'excluded': False,
            'is_original': False,
        })
        self.selected_index = len(self.items) - 1
        return self.selected_index

    def update_rect(self, index: int, x: int, y: int, w: int, h: int) -> bool:
        """領域の矩形を変更する。形変更時は新しい一意ID・manual=True・適正boxを付与する。"""
        if not self._valid_index(index):
            raise IndexError('領域インデックスが範囲外です。')
        rx, ry, rw, rh = clamp_rect(
            x, y, w, h, self.image_width, self.image_height, min_size=1,
        )
        data = self.items[index]['data']
        if (rx, ry, rw, rh) == (data['x'], data['y'], data['w'], data['h']):
            return False
        self._push_undo()
        data = self.items[index]['data']
        data['id'] = self._allocate_id()
        data['x'] = rx
        data['y'] = ry
        data['w'] = rw
        data['h'] = rh
        data['box'] = compute_default_box(rw, rh)
        data['manual'] = True
        self.selected_index = index
        return True

    def split_region(
        self,
        index: int,
        direction: str = 'lr',
        ratio: float = 0.5,
    ) -> tuple[int, int]:
        """選択領域を左右（'lr'）または上下（'tb'）に2分割する。"""
        if not self._valid_index(index):
            raise IndexError('領域インデックスが範囲外です。')
        if direction not in ('lr', 'tb'):
            raise ValueError(f'未対応の分割方向です: {direction!r}')
        ratio = max(0.15, min(0.85, float(ratio)))
        src_item = self.items[index]
        d = src_item['data']
        x, y, w, h = d['x'], d['y'], d['w'], d['h']

        if direction == 'lr':
            if w < MIN_REGION_SIZE:
                raise ValueError('幅が狭すぎるため左右に分割できません。')
            left_w = max(2, min(w - 2, round(w * ratio)))
            right_w = w - left_w
            left_rect = (x, y, left_w, h)
            right_rect = (x + left_w, y, right_w, h)
            # 縦書き漫画は右→左の読み順を優先する
            rects = (right_rect, left_rect) if d['vertical'] else (left_rect, right_rect)
        else:
            if h < MIN_REGION_SIZE:
                raise ValueError('高さが低すぎるため上下に分割できません。')
            top_h = max(2, min(h - 2, round(h * ratio)))
            bottom_h = h - top_h
            rects = ((x, y, w, top_h), (x, y + top_h, w, bottom_h))

        self._push_undo()
        has_text = 'text' in d
        orig_text = normalize_text(d.get('text', '')) if has_text else ''
        new_items = []
        for pos, (rx, ry, rw, rh) in enumerate(rects):
            part_data = {
                'id': self._allocate_id(),
                'x': rx,
                'y': ry,
                'w': rw,
                'h': rh,
                'box': compute_default_box(rw, rh),
                'vertical': bool(d['vertical']),
                'manual': True,
            }
            if has_text or self.stage == STAGE_TEXT:
                part_data['text'] = orig_text if pos == 0 else ''
            new_items.append({
                'data': part_data,
                'excluded': False,
                'is_original': False,
            })

        self.items[index:index + 1] = new_items
        self.selected_index = index
        return index, index + 1

    def set_vertical(self, index: int, vertical: bool) -> bool:
        """縦書き・横書きフラグを変更する（形状は変わらないため id/box/manual は維持）。"""
        if not self._valid_index(index):
            raise IndexError('領域インデックスが範囲外です。')
        flag = bool(vertical)
        if self.items[index]['data']['vertical'] == flag:
            return False
        self._push_undo()
        self.items[index]['data']['vertical'] = flag
        self.selected_index = index
        return True

    def set_text(self, index: int, text: str) -> bool:
        """台詞テキストを更新する（形状は変わらないため id/box/manual は維持）。"""
        if not self._valid_index(index):
            raise IndexError('領域インデックスが範囲外です。')
        normalized = normalize_text(text)
        current = self.items[index]['data'].get('text')
        if current == normalized and 'text' in self.items[index]['data']:
            return False
        self._push_undo()
        self.items[index]['data']['text'] = normalized
        self.selected_index = index
        return True

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        self._redo_stack.append((copy.deepcopy(self.items), self.selected_index))
        self.items, self.selected_index = self._undo_stack.pop()
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        self._undo_stack.append((copy.deepcopy(self.items), self.selected_index))
        self.items, self.selected_index = self._redo_stack.pop()
        return True

    def reset(self) -> bool:
        if self.items == self._initial_items:
            return False
        self._push_undo()
        self.items = copy.deepcopy(self._initial_items)
        self.selected_index = 0 if self.items else None
        return True

    def export_rows(self) -> list[dict]:
        """除外されていない確定済みの rows をディープコピーで返す。"""
        return [copy.deepcopy(item['data']) for item in self.items if not item['excluded']]
