"""Only a user action can open the public releases page."""
import os

RELEASES_URL = 'https://github.com/FURUYAN1234/clip-drop/releases'


def check_update(app):
    if not app.is_api_connected():
        return
    try:
        os.startfile(RELEASES_URL)
    except OSError:
        app.status.configure(text=f'公式配布ページを開けませんでした。{RELEASES_URL}')
    else:
        app.status.configure(text='公式配布ページをブラウザーで開きました。更新は手動です。')
