"""Immutable conversion settings shared by the UI and its queue."""
from dataclasses import dataclass, field
from pathlib import Path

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

    review: object = field(default=None, repr=False)
    layout: str = "flat"
    panel_picker: object = field(default=None, repr=False)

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


def build_jobs(paths, formats, use_ai=True, api_key=''):
    """投入時点の設定をスナップショットしてジョブ一覧を作る。"""
    normalized_formats = tuple(item for item, _ in FORMAT_SPECS if item in formats)
    if not normalized_formats:
        normalized_formats = DEFAULT_FORMATS
    # 漫画画像の分離は常にOpenAI専用（TIFF単独の原寸保存のみAI解析不要）
    effective_ai = normalized_formats != ('tiff',)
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
