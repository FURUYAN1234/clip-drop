"""User-initiated stable update using the same verifier as the automatic launcher."""
from pathlib import Path
from queue import Empty, Queue
import re
import subprocess
import sys
from threading import Thread
from tkinter import messagebox


def check_update(app, version):
    if not app.is_api_connected() or getattr(app, 'checking', False):
        return
    exe = Path(sys.executable).with_name('CheckUpdate.exe')
    if not getattr(sys, 'frozen', False) or not exe.is_file():
        app.status.configure(text='手動更新はWindows配布版の「CLIP Drop.exe」で利用できます。')
        return
    app.checking = True
    app.update_btn.configure(state='disabled')
    app.status.configure(text='GitHubで正式版の更新を確認しています…')
    q = Queue()

    def run(target):
        try:
            p = subprocess.run([str(exe), target, version], capture_output=True, timeout=330,
                               creationflags=subprocess.CREATE_NO_WINDOW, check=True)
            rows = dict(line.split() for line in p.stdout.decode('ascii').splitlines())
            if not all(re.fullmatch(r'[0-9]\.[0-9]\.[0-9]', v) for v in rows.values()):
                raise ValueError
            q.put(rows)
        except (OSError, ValueError, subprocess.SubprocessError):
            q.put({})

    def done(text):
        app.checking = False
        if app.is_api_connected():
            app.update_btn.configure(state='normal')
            app.status.configure(text=text)

    def poll():
        try:
            data = q.get_nowait()
        except Empty:
            app.root.after(150, poll)
            return
        if not app.is_api_connected():
            done('')
        elif not data or 'active' not in data:
            done('更新できませんでした。通信、起動時の更新処理、更新停止設定を確認してください。')
        elif data['active'] != version or 'installed' in data:
            done('v' + data.get('installed', data['active']) + ' の準備ができました。次回起動時に切り替わります。')
        elif data.get('latest') == version:
            done(f'新しい正式版はありません。現在は v{version} です。')
        elif 'latest' in data and messagebox.askyesno('CLIP Drop ｜ 更新を確認',
                '正式版 v' + data['latest'] + ' をダウンロードして次回起動から使いますか？',
                parent=app.root, default='no') and app.is_api_connected():
            app.status.configure(text='正式版をダウンロードし、配布ファイルを検証しています…')
            Thread(target=run, args=(data['latest'],), daemon=True).start()
            app.root.after(150, poll)
        else:
            done('更新を見送りました。')

    Thread(target=run, args=('check',), daemon=True).start()
    app.root.after(150, poll)
