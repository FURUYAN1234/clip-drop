"""Wrap a verified CLIP Drop payload with the automatic Windows launcher."""
from pathlib import Path
import os, subprocess, tempfile, zipfile, re, hashlib
from package_windows import verify_zip

def wrap(source, target):
    source, target = Path(source), Path(target)
    version = re.fullmatch(r'CLIP-Drop-v(\d+\.\d+\.\d+)-win-x64.zip', source.name)[1]
    verify_zip(source)
    csc = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    with tempfile.TemporaryDirectory() as d:
        launcher = Path(d) / 'CLIP Drop.exe'
        subprocess.run([csc, '/nologo','/target:winexe','/platform:x64','/optimize+','/nowarn:0649',
            '/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll',
            '/r:System.Web.Extensions.dll','/r:System.Windows.Forms.dll','/out:'+str(launcher),
            Path(__file__).with_name('StartupUpdate.cs')],check=True)
        with zipfile.ZipFile(source) as original, zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as out:
            out.write(launcher,'CLIP Drop/CLIP Drop.exe')
            out.writestr('CLIP Drop/active-version.txt',version)
            out.writestr('CLIP Drop/README-Update.txt',
                '「CLIP Drop.exe」を起動してください。起動後にGitHubの公式配布先で新版を確認します。検証済みの新版は次回から使います。'
                '停止するにはこのフォルダーに disable-auto-update.txt を作成してください。旧版は app-版番号 に残ります。\r\n'
                'Run CLIP Drop.exe. Verified updates take effect on next launch. Create disable-auto-update.txt here to opt out.')
            for n in original.namelist():
                out.writestr('CLIP Drop/app-'+version+'/'+n[len('CLIP Drop/'):],original.read(n))
        with zipfile.ZipFile(target) as check:
            if check.testzip() or check.read('CLIP Drop/CLIP Drop.exe') != launcher.read_bytes():
                raise ValueError('Launcher ZIP verification failed')
    print('Verified',target.name,hashlib.sha256(target.read_bytes()).hexdigest())

if __name__=='__main__':
    import sys
    wrap(*sys.argv[1:])
