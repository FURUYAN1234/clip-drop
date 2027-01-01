"""Exercise the real stdio connector against a temporary GUI session."""
from pathlib import Path
import json
import os
import runpy
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from PIL import Image


class Client:
    def __init__(self, folder, server='mcp/server.mjs', node='node'):
        self.proc = subprocess.Popen([node, server, '--folder', str(folder)], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, encoding='utf8', creationflags=subprocess.CREATE_NO_WINDOW)
        self.seq = 0
        v = self.call('initialize', dict(protocolVersion='2025-11-25', capabilities={},
                                        clientInfo=dict(name='CLIP Drop QA', version='1')))
        assert v['result']['protocolVersion'] == '2025-11-25'
        self.version = v['result']['serverInfo']['version']
        self.call('notifications/initialized')

    def call(self, method, params=None):
        r = dict(jsonrpc='2.0', method=method, params=params or {})
        if not method.startswith('notifications/'):
            self.seq += 1
            r['id'] = self.seq
        self.proc.stdin.write(json.dumps(r)+'\n')
        self.proc.stdin.flush()
        if 'id' in r:
            response = json.loads(self.proc.stdout.readline())
            assert response['id'] == self.seq
            return response

    def tool(self, name='status', **args):
        return self.call('tools/call', dict(name='clip_drop_'+name, arguments=args))

    def result(self, name='status', **args):
        r = self.tool(name, **args)
        if r.get('error') or r['result']['isError']:
            raise ValueError(r)
        return json.loads(r['result']['content'][0]['text'])

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(6)
        self.proc.stdout.close()


def pump(app, fn, *args, **kwargs):
    buf = []
    def worker():
        try:
            buf.append(fn(*args, **kwargs))
        except Exception as exc:
            buf.append(exc)
    t = threading.Thread(target=worker, daemon=True)
    t.start()
    end = time.monotonic() + 12
    while t.is_alive():
        app.root.update()
        time.sleep(.01)
        if time.monotonic() > end:
            raise TimeoutError
    if isinstance(buf[0], Exception):
        raise buf[0]
    return buf[0]


class TestMCP(unittest.TestCase):
    def test_disconnect_before_approval(self):
        self._disconnect('terminate')

    def test_eof_before_approval(self):
        self._disconnect('eof')

    def test_cancel_before_approval(self):
        self._disconnect('cancel')

    def test_never_import_a_sibling_from_a_legacy_pointer(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for version in ('1.0.0', '1.0.1'):
                target = root/('app-'+version)/'mcp/server.mjs'
                target.parent.mkdir(parents=True)
                target.write_text(Path('mcp/server.mjs').read_text('utf8').replace(
                    "version:'1.0.2'", "version:'"+version+"'"), 'utf8')
            (root/'active-version.txt').write_text('1.0.1', 'utf8')
            c = Client(folder, str(root/'app-1.0.0/mcp/server.mjs'))
            try:
                self.assertEqual(c.version, '1.0.0')
            finally:
                c.close()

    def _disconnect(self, mode):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, LOCALAPPDATA=d):
            page = Path(d)/'cancel.png'
            Image.new('RGB', (320, 440), 'white').save(page)
            app = runpy.run_path('CLIP Drop.pyw')['DropWindow']()
            app.root.geometry('+5000+5000')
            app.key_dialog.close()
            app.on_api_connected('OpenAI', 'never-sent')
            c = Client(d)
            try:
                app.mcp_connect_btn.invoke()
                self.assertTrue(pump(app, c.result)['connected'])
                def delayed_yes(*args, **kwargs):
                    if mode == 'cancel':
                        c.call('notifications/cancelled', {'requestId': c.seq})
                        # An unrelated ping must complete without a response to the cancelled call.
                        c.proc.stdin.write(json.dumps(dict(jsonrpc='2.0', id=500, method='ping'))+'\n')
                        c.proc.stdin.flush()
                    else:
                        if mode == 'eof':
                            c.proc.stdin.close()
                        else:
                            c.proc.terminate()
                        c.proc.wait(5)
                    time.sleep(.45)
                    return True
                app.bridge.ask = delayed_yes
                with patch.object(app, 'enqueue') as enqueue:
                    def start():
                        if mode != 'cancel':
                            return c.result('convert', file=page.name, formats=['psd'])
                        c.seq += 1
                        c.proc.stdin.write(json.dumps(dict(jsonrpc='2.0', method='tools/call',
                            id=c.seq, params=dict(name='clip_drop_convert',
                            arguments=dict(file=page.name, formats=['psd']))))+'\n')
                        c.proc.stdin.flush()
                        return json.loads(c.proc.stdout.readline())
                    if mode == 'cancel':
                        self.assertEqual(pump(app, start), {'jsonrpc':'2.0', 'id':500, 'result':{}})
                    else:
                        with self.assertRaises((ValueError, BrokenPipeError)):
                            pump(app, start)
                        self.assertIsNotNone(c.proc.poll())
                    enqueue.assert_not_called()
                    self.assertEqual(app.active, 0)
            finally:
                app.root.destroy()
                c.close()

    def test_bridge(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, LOCALAPPDATA=d):
            page = Path(d)/'白い原稿.png'
            Image.new('RGB', (320, 440), 'white').save(page)
            app = runpy.run_path('CLIP Drop.pyw')['DropWindow']()
            app.root.geometry('+5000+5000')
            app.key_dialog.close()
            app.root.update()
            c = Client(d)
            try:
                self.assertEqual(len(c.call('tools/list')['result']['tools']), 2)
                app.bridge.allow()
                self.assertFalse(app.bridge.path.exists())
                self.assertTrue(c.tool()['result']['isError'])
                app.on_api_connected('OpenAI', 'fake-local-value')
                app.mcp_connect_btn.invoke()
                self.assertTrue(pump(app, c.result)['connected'])
                self.assertFalse(app.bridge.path.exists())
                self.assertTrue(c.tool('convert', file='../secret.png', formats=['svg'])['error'])
                self.assertTrue(c.tool('convert', file=page.name, formats=['tiff'])['error'])
                self.assertTrue(c.tool('convert', file=page.name, formats=['svg'], apiKey='invalid')['error'])
                app.bridge.ask = lambda *a, **kw: False
                self.assertTrue(pump(app, c.tool, 'convert', file=page.name, formats=['psd'])['result']['isError'])
                self.assertEqual(app.active, 0)
                app.bridge.ask = lambda *a, **kw: True
                with patch('cloud.call', side_effect=AssertionError('No paid request allowed')):
                    self.assertEqual(pump(app, c.result, 'convert', file=page.name, formats=['svg'])['state'], 'running')
                    end = time.monotonic()+30
                    while app.active and time.monotonic()<end:
                        app.root.update()
                        time.sleep(.02)
                    self.assertEqual(app.finished, 1, app.latest_error)
                    result = pump(app, c.result)
                    self.assertNotIn('fake-local-value', json.dumps(result))
                    self.assertTrue((Path(d)/result['result']['folder']/'白い原稿.svg').is_file())
                app.mcp_disconnect_btn.invoke()
                self.assertTrue(pump(app, c.tool)['result']['isError'])
                app.mcp_connect_btn.invoke()
                app.bridge.deadline = 0
                for _ in range(15):
                    app.root.update()
                    time.sleep(.015)
                self.assertFalse(app.bridge.path.exists())
                app.mcp_connect_btn.invoke()
                self.assertTrue(pump(app, c.result)['connected'])
                app.on_api_connected('OpenAI', 'replacement-local-value')
                self.assertIsNone(app.bridge.stop)
                self.assertTrue(pump(app, c.tool)['result']['isError'])
                app.disconnect_api()
                self.assertEqual(app.mcp_connect_btn['state'], 'disabled')
            finally:
                app.root.destroy()
                c.close()
