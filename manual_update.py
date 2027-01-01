"""Button-initiated updates from the official stable GitHub Release only."""
from dataclasses import dataclass
from hashlib import file_digest
import json
import os
from pathlib import Path
from ntpath import isreserved
from queue import Queue, Empty
import re
import secrets
import shutil
import sys
from threading import Thread
import time
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from zipfile import ZipFile

REPO = 'FURUYAN1234/clip-drop'
API = f'https://api.github.com/repos/{REPO}/releases/latest'
EXE = 'CLIP Drop.exe'
NAME = 'CLIP Drop'
LIMIT = 256 * 1024 * 1024


@dataclass(frozen=True)
class Release:
    tag: str
    url: str
    size: int
    digest: str


class AssetRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != 'https' or target.netloc != 'release-assets.githubusercontent.com':
            raise ValueError('Unexpected download destination')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    return build_opener(AssetRedirect()).open(
        Request(url, headers={'User-Agent': 'CLIP-Drop-Windows'}), timeout=30)


def parse_release(data, current):
    tag = data['tag_name']
    if (not re.fullmatch(r'v[0-9]\.[0-9]\.[0-9]', tag)
            or data['draft'] is not False or data['prerelease'] is not False):
        raise ValueError('Not a stable release')
    if tag <= current or tag <= 'v1.0.1':
        return None
    name = f'CLIP-Drop-{tag}-win-x64.zip'
    asset, = [item for item in data['assets'] if item['name'] == name]
    url = f'https://github.com/{REPO}/releases/download/{tag}/{name}'
    if (asset['browser_download_url'] != url or asset['state'] != 'uploaded'
            or not 0 < asset['size'] <= LIMIT
            or not re.fullmatch('sha256:[0-9a-f]{64}', asset['digest'])):
        raise ValueError('Invalid release metadata')
    return Release(tag, url, asset['size'], asset['digest'][7:])


def latest(current):
    with fetch(API) as response:
        if response.url != API:
            raise ValueError('Unexpected metadata destination')
        return parse_release(json.loads(response.read(1024 * 1024)), current)


def download(release, archive):
    with fetch(release.url) as response, archive.open('xb') as out:
        size = 0
        while block := response.read(1024 * 1024):
            size += len(block)
            if size > release.size:
                raise ValueError('Oversized download')
            out.write(block)
    if size != release.size:
        raise ValueError('Incomplete download')


def sha(path):
    with path.open('rb') as src:
        return file_digest(src, 'sha256').hexdigest()


def check_tree(root, tag):
    if (root / 'version.txt').read_text('ascii').strip() != tag:
        raise ValueError('Unexpected application version')
    entries = (root / 'SHA256SUMS.txt').read_text('utf8').splitlines()
    expected = {name: digest for digest, name in (e.split('  ', 1) for e in entries)}
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    if (len(expected) != len(entries) or actual != set(expected) | {'SHA256SUMS.txt'}
            or not {EXE, '_internal/node.exe', 'version.txt', 'mcp/server.mjs'} <= set(expected)
            or {n for n in actual if n.lower().endswith('.exe')} != {EXE, '_internal/node.exe'}):
        raise ValueError('Unexpected application contents')
    for name, digest in expected.items():
        if sha(root / name) != digest:
            raise ValueError('Invalid file digest')


def unpack(archive, release, stage):
    if archive.stat().st_size != release.size or sha(archive) != release.digest:
        raise ValueError('GitHub asset digest mismatch')
    with ZipFile(archive) as package:
        items = package.infolist()
        if len(items) > 10000 or sum(i.file_size for i in items) > 1024**3:
            raise ValueError('Excessive archive size')
        seen = set()
        for item in items:
            name = item.orig_filename
            parts = name.split('/')
            if (parts[0] != NAME or len(parts) < 2 or name.casefold() in seen
                    or any(c in name for c in '\\:*?"<>|\0')
                    or any(not p or p.endswith(('.', ' ')) or isreserved(p)
                           for p in parts) or (item.external_attr >> 28) == 10):
                raise ValueError('Unsafe archive member')
            seen.add(name.casefold())
        for item in items:
            path = stage / item.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            with package.open(item) as src, path.open('xb') as dst:
                shutil.copyfileobj(src, dst)
    check_tree(stage / NAME, release.tag)


def mark_web(path, url):
    # Keep Windows attachment / reputation checks on internet downloads.
    if os.name == 'nt':
        Path(str(path) + ':Zone.Identifier').write_text(
            f'[ZoneTransfer]\nZoneId=3\nHostUrl={url}\n', encoding='ascii')


def mark_install(folder, url):
    for item in folder.rglob('*'):
        if item.is_file():
            mark_web(item, url)


def signal_exit(stage):
    temp = stage / 'proceed.tmp'
    with temp.open('x', encoding='ascii') as out:
        out.write(str(os.getpid()))
    temp.rename(stage / 'proceed')


def other_users(root):
    """Ask Windows Restart Manager for users of this installation. Never close other apps."""
    import ctypes as c
    from ctypes import wintypes as w

    class Process(c.Structure):
        _fields_ = [('pid', w.DWORD), ('started', w.FILETIME)]

    class Info(c.Structure):
        _fields_ = [('process', Process), ('name', w.WCHAR * 256), ('service', w.WCHAR * 64),
                    ('type', c.c_int), ('status', w.ULONG), ('session', w.DWORD), ('restart', w.BOOL)]

    manager = c.WinDLL('Rstrtmgr')
    handle = w.DWORD()
    paths = (w.LPCWSTR * 3)(str(root / EXE), str(root / '_internal/node.exe'),
                             str(root / 'mcp/server.mjs'))
    if manager.RmStartSession(c.byref(handle), 0, c.create_unicode_buffer(33)):
        return True
    try:
        if manager.RmRegisterResources(handle, len(paths), paths, 0, None, 0, None):
            return True
        info = (Info * 64)()
        count, need, reasons = w.UINT(len(info)), w.UINT(), w.DWORD()
        if manager.RmGetList(handle, c.byref(need), c.byref(count), info, c.byref(reasons)):
            return True
        return any(item.process.pid != os.getpid() for item in info[:count.value])
    except OSError:
        return True
    finally:
        manager.RmEndSession(handle)


def valid_install(root):
    return (root.name == NAME and root.resolve() == root and
            (root / EXE).is_file() and (root / 'SHA256SUMS.txt').is_file()
            and (root / '_internal' / 'node.exe').is_file())


def prepare(root, release):
    if not valid_install(root):
        raise ValueError('Invalid installation directory')
    stage = root.parent / ('CLIP-Drop-update-' + secrets.token_hex(12))
    stage.mkdir()
    try:
        archive = stage / 'release.zip'
        download(release, archive)
        mark_web(archive, release.url)
        unpack(archive, release, stage)
        mark_install(stage / NAME, release.url)
        return stage
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def wait_for(test, timeout):
    end = time.monotonic() + timeout
    while not test():
        if time.monotonic() >= end:
            raise TimeoutError
        time.sleep(.2)


def open_app(root, args):
    os.startfile(str(root / EXE), 'open', args, str(root))


def switch(root, stage, tag):
    """Only rename intact directories. Never overwrite or delete the old installation."""
    backup = stage / 'previous'
    candidate = stage / 'install'
    if not valid_install(root) or backup.exists():
        raise ValueError('Invalid or already replaced installation')
    check_tree(candidate, tag)
    if (stage / NAME).exists() and sha(candidate / 'SHA256SUMS.txt') != sha(stage / NAME / 'SHA256SUMS.txt'):
        raise ValueError('Staged files changed')
    root.rename(backup)
    try:
        candidate.rename(root)
        open_app(root, '--updated ' + stage.name)
        wait_for(lambda: (stage / 'started').is_file(), 90)
    except Exception:
        if root.exists() and not candidate.exists():
            root.rename(stage / 'failed')
        backup.rename(root)
        raise


def install(tag):
    """The new, verified EXE coordinates the swap outside the locked install directory."""
    payload = Path(sys.executable).resolve().parent
    stage = payload.parent
    root = stage.parent / NAME
    if (not getattr(sys, 'frozen', False) or not valid_install(payload)
            or not re.fullmatch('CLIP-Drop-update-[0-9a-f]{24}', stage.name)
            or not valid_install(root)):
        return
    try:
        current = (root / 'version.txt').read_text('ascii').strip()
        if not re.fullmatch(r'v[0-9]\.[0-9]\.[0-9]', current) or current >= tag:
            raise ValueError('Invalid upgrade')
        check_tree(payload, tag)
        target = stage / 'install'
        shutil.copytree(payload, target)
        check_tree(target, tag)
        if sha(target / 'SHA256SUMS.txt') != sha(payload / 'SHA256SUMS.txt'):
            raise ValueError('Package changed during installation')
        mark_install(target, f'https://github.com/{REPO}/releases/tag/{tag}')
        (stage / 'release.zip').unlink()
        (stage / 'ready').touch(exist_ok=False)
        wait_for(lambda: (stage / 'proceed').is_file(), 30)
        # Windows releases the DLLs and its current directory only once the GUI exits.
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        pid = int((stage / 'proceed').read_text('ascii'))
        handle = kernel.OpenProcess(0x100000, False, pid)
        if handle:
            try:
                if kernel.WaitForSingleObject(wintypes.HANDLE(handle), 30000) != 0:
                    raise TimeoutError
            finally:
                kernel.CloseHandle(wintypes.HANDLE(handle))
        elif ctypes.get_last_error() != 87:  # PID has already exited
            raise OSError
        switch(root, stage, tag)
    except Exception:
        (stage / 'error').touch()
        if (stage / 'proceed').exists():
            from tkinter import messagebox
            previous = stage / 'previous'
            place = previous if previous.exists() else root
            if place == root and valid_install(root):
                try:
                    open_app(root, '')
                except OSError:
                    pass
            messagebox.showerror(NAME, f'更新の完了を確認できませんでした。\n旧版の保存先：{place}\n'
                                 'Windows の保護警告が表示された場合は実行を中止してください。')


def acknowledge(root, args):
    if (len(args) == 2 and args[0] == '--updated'
            and re.fullmatch('CLIP-Drop-update-[0-9a-f]{24}', args[1])):
        stage = Path(sys.executable).resolve().parent.parent / args[1]
        if (stage / 'previous' / EXE).is_file() and (stage / 'proceed').is_file():
            def started():
                (stage / 'started').touch()

            root.after_idle(started)
        return True
    return False


def check_update(app, current):
    from tkinter import messagebox
    if not app.is_api_connected() or getattr(app, 'updating', False):
        return
    if app.active:
        app.status.configure(text='変換が終わってから更新を確認してください。')
        return
    app.updating = True
    app.update_btn.configure(state='disabled')
    app.status.configure(text='公式の最新バージョンを確認中…')

    def finish(text):
        app.updating = False
        app.update_ai_state()
        if not app.active:
            app.status.configure(text=text)

    def idle():
        return app.is_api_connected() and not app.active and not app.key_dialog

    def run(task, done, error):
        result = Queue()

        def work():
            try:
                result.put((True, task()))
            except Exception:
                result.put((False, None))

        def poll():
            try:
                ok, value = result.get_nowait()
            except Empty:
                app.root.after(100, poll)
                return
            if ok:
                done(value)
            else:
                finish(error)
        Thread(target=work, daemon=True).start()
        app.root.after(100, poll)

    def handoff(stage):
        if other_users(stage.parent / NAME):
            finish('別の CLIP Drop と AI 側の MCP を終了してから更新してください。')
            return
        if not idle() or (stage / 'error').exists():
            finish('更新を中止しました。現在の版を引き続き使えます。')
            return
        try:
            signal_exit(stage)
        except OSError:
            finish('更新を中止しました。保存先を確認してください。')
            return
        app.root.destroy()

    def found(release):
        if not release:
            finish(f'現在は {current} です。新しい正式版はありません。')
            return
        if not idle() or not messagebox.askyesno(
                NAME, f'{current} から {release.tag} にアップデートしますか？\n\n'
                '公式版をダウンロードして検証・展開後、アプリを終了して新版を起動します。\n'
                'API キーは引き継がれません。再起動後に接続してください。\n旧版とフォルダー内のファイルは隣の CLIP-Drop-update-…/previous に残ります。',
                parent=app.root, default='no') or not idle():
            finish('更新を見送りました。現在の版を引き続き使えます。')
            return
        root = Path(sys.executable).resolve().parent
        if not getattr(sys, 'frozen', False) or not valid_install(root):
            finish('配布版を「CLIP Drop」フォルダーのまま展開してからお試しください。')
            return
        if other_users(root):
            finish('別の CLIP Drop と AI 側の MCP を終了してから更新してください。')
            return
        app.status.configure(text=f'{release.tag} を取得し、内容を検証・展開中…')

        def update():
            stage = prepare(root, release)
            open_app(stage / NAME, '--install-update')
            wait_for(lambda: (stage / 'ready').exists() or (stage / 'error').exists(), 120)
            return stage

        run(update, handoff, '更新を中止しました。通信・空き容量・Windows の保護履歴を確認してください。')

    run(lambda: latest(current), found, '公式の配布情報を確認できませんでした。時間をおいてお試しください。')
