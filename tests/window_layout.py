"""Windows Tk integration test. Uses an isolated desktop and performs no API calls."""
import ctypes
import os
import runpy
import sys
from pathlib import Path

if __name__ == '__main__':
    user = ctypes.windll.user32
    user.SetProcessDPIAware()
    user.CreateDesktopW.restype = ctypes.c_void_p
    desktop = user.CreateDesktopW(f'ClipDropLayout{os.getpid()}', None, None, 0, 0x01ff, None)
    assert desktop and user.SetThreadDesktop(ctypes.c_void_p(desktop))
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    app = runpy.run_path(str(root / 'CLIP Drop.pyw'))['DropWindow']()
    app.key_dialog.close()
    app.root.geometry('600x600')
    def check(stage):
        app.root.update()
        for label in (app.select_btn, app.drop_subtitle, app.drop_title, app.layout_hint,
                      app.format_hint, app.review_check, *app.layout_buttons):
            assert label.winfo_ismapped(), (stage, label, 'missing')
            assert label.winfo_height() >= label.winfo_reqheight(), (stage, label, 'clipped vertically')
            assert label.winfo_width() >= label.winfo_reqwidth(), (stage, label, 'clipped horizontally')
        if stage in ('locked', 'connected', 'disconnected', 'blocked', 'required'):
            # A fixed two-line Label reports its constrained requested height even
            # when the actual text needs a third line. Measure the unconstrained text.
            label = app.status
            actual = label.winfo_height()
            lines = label.cget('height')
            try:
                label.configure(height=0)
                assert label.winfo_reqheight() <= actual, (stage, 'clipped status', label.winfo_reqheight(), actual)
            finally:
                label.configure(height=lines)
        print(stage, 'OK', flush=True)
    try:
        check('locked')
        app.on_api_connected('OpenAI', 'layout-fixture')
        check('connected')
        for key in ('tiff', 'svg'):
            app.format_checks[key].invoke()
        app.review_check.invoke()
        assert '送信前' in app.drop_subtitle.cget('text')
        app.status.configure(text='処理中の原稿名' * 32)
        for btn in app.layout_buttons:
            btn.invoke()
            check(btn.cget('value'))
        app.root.geometry('700x660')
        check('restored')
        app.root.geometry('600x600')
        app.disconnect_api()
        check('disconnected')
        app.enqueue(['not-sent.png', 'not-sent.clip'])
        check('blocked')
        assert app.active == 0 and '2' in app.status.cget('text')
        app.key_dialog.close()
        app._notify_api_required()
        check('required')
        app.key_dialog.close()
    finally:
        app.root.destroy()
