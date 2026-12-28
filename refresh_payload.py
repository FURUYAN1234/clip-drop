from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import TemporaryDirectory
from package_windows import verify_zip
from wrap_windows import wrap

def refresh():
    old = Path('releases/CLIP-Drop-v0.1.1-win-x64.zip')
    if sha256(old.read_bytes()).hexdigest() != '7f87ad397f90e5611d8daefd9d5288f827e5a1a2198a45d52f0372c2b6e52360':
        raise ValueError('Unexpected CLIP Drop 0.1.1 payload')
    verify_zip(old)
    with TemporaryDirectory() as stage:
        archive = Path(stage) / 'CLIP-Drop-v0.1.2-win-x64.zip'
        with ZipFile(old) as src, ZipFile(archive, 'x', compression=ZIP_DEFLATED) as out:
            sums = []
            for name in sorted(src.namelist()):
                short = name[len('CLIP Drop/'):]
                if short == 'SHA256SUMS.txt':
                    continue
                if short in ('CLIP-Drop-manual.pdf', 'README.md'):
                    data = (Path('docs' if short.endswith('.pdf') else '.') / short).read_bytes()
                else:
                    data = src.read(name)
                out.writestr(name, data)
                sums.append(sha256(data).hexdigest()+'  '+short+'\n')
            out.writestr('CLIP Drop/SHA256SUMS.txt', ''.join(sums).encode('utf-8'))
        wrap(archive, Path('releases') / archive.name)

if __name__ == '__main__':
    refresh()
