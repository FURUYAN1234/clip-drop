"""One local MCP client per user-authorized session. All Tk calls run on the GUI thread."""
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import secrets
import socket
import select
import stat
from threading import Thread, Event
import time
from tkinter import messagebox


def image_path(folder, name, suffixes):
    if (not isinstance(name, str) or not name or len(name) > 240 or name != name.strip()
            or re.search(r'[\\/:*?"<>|\x00-\x1f\u202a-\u202e\u2066-\u2069]', name)
            or os.path.isreserved(name) or Path(name).suffix.lower() not in suffixes):
        raise ValueError
    path = folder / name
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
            info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or
            path.resolve(strict=True).parent != folder):
        raise ValueError
    return path


def alive(session):
    """During a modal approval, a remote EOF or a second request cancels the pending one."""
    if session.is_set():
        return False
    try:
        readable, _, failed = select.select([session.connection], [], [session.connection], 0)
        return not (readable or failed)
    except (ValueError, OSError):
        return False


def serve(listener, token, work, stopped):
    """The permission file is retired after the first authenticated connection."""
    listener.settimeout(.5)
    def dispatch(data):
        answer = Queue(1)
        work.put((stopped, data, answer, time.monotonic()))
        while not stopped.is_set():
            try:
                return answer.get(timeout=.4)
            except Empty:
                if not alive(stopped):
                    raise ConnectionAbortedError
        raise ConnectionAbortedError

    def read(stream):
        line = stream.readline(8193)
        if not line or len(line) > 8192 or not line.endswith(b'\n'):
            raise ValueError
        data = json.loads(line)
        if not isinstance(data, dict):
            raise ValueError
        return data

    try:
        while not stopped.is_set():
            try:
                conn, _ = listener.accept()
            except socket.timeout:
                continue
            claimed = False
            try:
                with conn, conn.makefile('rb') as stream:
                    conn.settimeout(3)
                    hello = read(stream)
                    if not secrets.compare_digest(token, hello.pop('token', '')):
                        continue
                    claimed = True
                    stopped.connection = conn
                    conn.settimeout(None)
                    result = dispatch({'folder': hello['folder']})
                    while not stopped.is_set():
                        conn.sendall(json.dumps(result, ensure_ascii=False).encode() + b'\n')
                        result = dispatch(read(stream))
            except (OSError, KeyError, ValueError, TypeError, RecursionError):
                pass
            if claimed:
                return
    except OSError:
        pass
    finally:
        listener.close()
        stopped.set()


class Bridge:
    def __init__(self, app, suffixes):
        self.app = app
        self.suffixes = suffixes
        self.work = Queue()
        self.path = Path(os.environ['LOCALAPPDATA']) / 'CLIPDrop' / 'mcp.json'
        self.stop = self.folder = self.listener = self.current = None
        self.last = None
        self.ask = messagebox.askyesno
        app.mcp_connect_btn.configure(command=self.allow)
        app.mcp_disconnect_btn.configure(command=self.disconnect)
        app.root.bind('<Destroy>', self.on_close, add='+')
        self.timer = app.root.after(80, self.tick)

    def on_close(self, event):
        if event.widget is self.app.root:
            self.app.root.after_cancel(self.timer)
            self.app.root.after_cancel(self.app.poll_timer)
            self.disconnect(False)

    def buttons(self):
        a = self.app
        waiting = self.stop is not None
        connected = bool(self.folder)
        a.mcp_connect_btn.configure(text='MCP接続済み' if connected else 'MCP接続待ち' if waiting else 'MCP接続')
        a._set_button_style(a.mcp_connect_btn, not waiting and a.is_api_connected(), '#ffffff', '#15664f')
        a._set_button_style(a.mcp_disconnect_btn, waiting and a.is_api_connected(), '#ffffff', '#9a2e25')

    def allow(self):
        if self.stop or not self.app.is_api_connected():
            return
        self.stop = Event()
        self.deadline = time.monotonic() + 300
        self.token = secrets.token_hex(32)
        self.listener = socket.socket()
        try:
            self.listener.bind(('127.0.0.1', 0))
            self.listener.listen(1)
            self.path.parent.mkdir(exist_ok=True, parents=True)
            tmp = self.path.with_name(secrets.token_hex(16) + '.tmp')
            with tmp.open('x', encoding='utf8') as out:
                json.dump(dict(port=self.listener.getsockname()[1], token=self.token), out)
            tmp.replace(self.path)
        except OSError:
            self.disconnect()
            self.app.status.configure(text='MCPの接続準備に失敗しました。保存先を確認してください。')
            return
        Thread(target=serve, args=(self.listener, self.token, self.work, self.stop), daemon=True).start()
        self.buttons()
        self.app.status.configure(text='5分以内に、AIから clip_drop_status を呼び出してください。')

    def retire(self):
        try:
            if json.loads(self.path.read_text('utf8')).get('token') == self.token:
                self.path.unlink()
        except (OSError, ValueError, AttributeError):
            pass

    def disconnect(self, redraw=True):
        if self.stop:
            self.stop.set()
            self.listener.close()
            if hasattr(self.stop, 'connection'):
                try:
                    self.stop.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            self.retire()
            self.stop = self.folder = self.current = self.last = None
            if redraw:
                self.buttons()
                if not self.app.active:
                    self.app.status.configure(text='MCP未接続。再接続するには「MCP接続」を押してください。')

    def tick(self):
        if self.stop and (self.stop.is_set() or not self.app.is_api_connected() or
                          (not self.folder and time.monotonic() >= self.deadline)):
            self.disconnect()
        try:
            session, data, answer, received = self.work.get_nowait()
        except Empty:
            pass
        else:
            try:
                if session is not self.stop or session.is_set():
                    raise ValueError
                answer.put(self.handle(data, received))
            except (OSError, ValueError, TypeError, KeyError, RuntimeError):
                answer.put(dict(ok=False, message='フォルダー、画像ファイル名、形式、接続状態を確認してください。'))
        self.timer = self.app.root.after(80, self.tick)

    def handle(self, data, received):
        a = self.app
        if not a.is_api_connected() or not self.stop or self.stop.is_set():
            raise ValueError
        if not self.folder:
            folder = Path(data['folder'])
            if not folder.is_absolute() or not re.fullmatch('[a-zA-Z]:', folder.drive) or not folder.is_dir():
                raise ValueError
            self.folder = folder.resolve(strict=True)
            self.retire()
            self.buttons()
            a.status.configure(text='MCP 接続済み。変換の前に原稿と保存形式を確認します。')
        elif data.get('name') == 'clip_drop_convert':
            if a.active or a.key_dialog or self.current or getattr(a, 'updating', False):
                return dict(ok=False, message='処理中または設定中です。')
            args = data['args']
            path = image_path(self.folder, args['file'], self.suffixes)
            fmt = args['formats']
            if (not isinstance(fmt, list) or len(set(fmt)) != len(fmt) or
                    not set(fmt) <= set(a.format_vars) or not set(fmt) & {'clip','psd','svg'}):
                raise ValueError
            session = self.stop
            if not self.ask('CLIP Drop ｜ MCPからの変換依頼',
                            f'原稿　{path}\n保存　{"・".join(fmt).upper()}\n\n'
                            'OpenAIへ画像を送信し、API料金が発生します。\n原稿の隣に結果を保存します。続けますか？',
                            parent=a.root, default='no'):
                return dict(ok=False, message='送信を取り消しました。')
            if (session is not self.stop or not alive(session) or time.monotonic() - received >= 110
                    or not a.is_api_connected() or a.active or getattr(a, 'updating', False)
                    or image_path(self.folder, path.name, self.suffixes) != path):
                a.status.configure(text='MCPの確認が期限切れ、または切断されました。送信していません。')
                raise ValueError
            self.current = path
            self.last = None
            a.enqueue([str(path)], mcp_formats=tuple(fmt))
            if not a.active:
                self.current = None
                raise ValueError
        elif data.get('name') != 'clip_drop_status':
            raise ValueError
        return dict(ok=True, connected=True, busy=bool(a.active),
                    state='running' if self.current else 'idle', result=self.last)

    def finished(self, meta, success, result):
        if self.current == meta.path:
            self.last = (dict(success=True, folder=result.directory.name, summary=result.summary)
                         if success else dict(success=False, message='CLIP Dropのエラー表示を確認してください。'))
            self.current = None
