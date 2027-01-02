"""Create and check a Windows distribution ZIP from a PyInstaller onedir build."""
import json
import re
from argparse import ArgumentParser
from hashlib import sha256
from importlib.metadata import distribution
from pathlib import Path, PurePosixPath
from sys import base_prefix
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

MANUAL_NAME = 'CLIP-Drop-manual.pdf'
SAMPLE_NAMES = ('vector.clip', 'raster.clip', 'mixed.clip')


def digest(content):
    return sha256(content).hexdigest()


def runtime_licenses():
    libs = ('clipparse', 'psdparse', 'tkinterdnd2', 'vtracer', 'Pillow', 'PyInstaller', 'numpy', 'scipy', 'scikit-image', 'pi-heif',
            'networkx','imageio','tifffile','packaging','lazy-loader')
    for library in libs:
        package = distribution(library)
        matches = [
            f for f in package.files
            if '.dist-info' in f.as_posix().lower()
            and f.name.upper().startswith(('LICENSE', 'COPYING', 'NOTICE'))
        ]
        if not matches:
            raise ValueError(f'Missing license for {library}')
        for file in matches:
            yield f'licenses/{library}/{file.name}', file.locate().read_bytes()

    root = Path(__file__).resolve().parent
    for f in (root/'licenses').rglob('*'):
        if f.is_file():
            yield f.relative_to(root).as_posix(), f.read_bytes()
    for name in ('NAZORI-LICENSE','clipvec/LICENSE','clipvec/UPSTREAM.md'):
        yield 'licenses/step4/'+name, (root/'step4'/name).read_bytes()
    runtime = Path(base_prefix)
    yield 'licenses/Python/LICENSE.txt', (runtime / 'LICENSE.txt').read_bytes()
    terms = sorted((runtime / 'tcl').glob('*/license.terms'))
    for file in terms:
        yield f'licenses/{file.parent.name}/license.terms', file.read_bytes()


def validate_layout(names):
    names = set(names)
    executables = {n for n in names if n.lower().endswith(
        ('.exe', '.bat', '.cmd', '.com', '.ps1', '.vbs', '.scr', '.msi', '.lnk',
        '.hta', '.wsf', '.jar', '.jse', '.vbe', '.wsh', '.pif', '.cpl'))}
    if executables != {'CLIP Drop.exe', '_internal/node.exe'}:
        raise ValueError('Unexpected Windows executables or missing direct entry point')
    if any(n.lower() in {'active-version.txt', 'readme-update.txt'}
           or n.lower().startswith('app-') for n in names):
        raise ValueError('Legacy update layout is forbidden')


def readme_files(markdown):
    """Include only local images and documentation referenced by the shipped README."""
    links = re.findall(r'(?:\]\(|src=")((?:assets|docs)/[^)"]+)', markdown)
    if {'docs/api-setup-ja.md', 'docs/api-setup-en.md'}.intersection(links):
        links.extend(['assets/api.png', 'docs/' + MANUAL_NAME])
    for name in sorted(set(links)):
        path = PurePosixPath(name)
        if ('..' in path.parts or ':' in name or '\\' in name or path.as_posix() != name
                or path.suffix.lower() not in {'.png', '.jpg', '.svg', '.md', '.json', '.pdf'}):
            raise ValueError(f'Unexpected README file: {name}')
        yield name


def build_zip(app, archive, readme):
    entries = {
        path.relative_to(app).as_posix(): path.read_bytes()
        for path in app.rglob('*') if path.is_file()
    }
    if 'CLIP Drop.exe' not in entries:
        raise ValueError('A PyInstaller CLIP Drop onedir output is required')
    entries.update(runtime_licenses())
    entries["LICENSE"] = (readme.parent/"LICENSE").read_bytes()
    entries['mcp/server.mjs'] = (readme.parent / 'mcp/server.mjs').read_bytes()
    validate_layout(entries)
    entries['README.md'] = readme.read_bytes()
    for name in readme_files(entries['README.md'].decode('utf8')):
        source = (readme.parent / name).resolve(strict=True)
        if not source.is_relative_to(readme.parent.resolve()):
            raise ValueError(f'Non-local README file: {name}')
        entries[name] = source.read_bytes()
    version = json.loads((readme.parent / 'package.json').read_text('utf8'))['version']
    entries['version.txt'] = ('v' + version + '\n').encode('ascii')
    entries[MANUAL_NAME] = (readme.parent / 'docs' / MANUAL_NAME).read_bytes()
    for sample in SAMPLE_NAMES:
        entries[f'samples/{sample}'] = (readme.parent / 'samples' / sample).read_bytes()
    entries['SHA256SUMS.txt'] = ''.join(
        f'{digest(content)}  {name}\n' for name, content in sorted(entries.items())
    ).encode('utf-8')
    with ZipFile(archive, 'x') as output:
        for name, content in sorted(entries.items()):
            member = ZipInfo(f'CLIP Drop/{name}', date_time=(1980, 1, 1, 0, 0, 0))
            output.writestr(member, content, compress_type=ZIP_DEFLATED, compresslevel=9)


def verify_zip(archive):
    with ZipFile(archive) as package:
        prefix = 'CLIP Drop/'
        listed = package.namelist()
        if package.testzip() or len(set(listed)) != len(listed):
            raise ValueError('ZIP integrity error')
        for name in listed:
            path = PurePosixPath(name)
            if not name.startswith(prefix) or '..' in path.parts or '\\' in name or ':' in name:
                raise ValueError(f'Malformed ZIP entry {name}')
        manifest = prefix + 'SHA256SUMS.txt'
        sums = dict(
            line.split('  ', 1)[::-1]
            for line in package.read(manifest).decode('utf-8').splitlines()
        )
        if {prefix + item for item in sums} | {manifest} != set(listed):
            raise ValueError('Manifest file set differs from ZIP')
        required = {'version.txt', 'LICENSE', 'CLIP Drop.exe', 'mcp/server.mjs', 'README.md', MANUAL_NAME, *(f'samples/{name}' for name in SAMPLE_NAMES)}
        required.update(readme_files(package.read(prefix + 'README.md').decode('utf8')))
        validate_layout(sums)
        if not required.issubset(sums):
            raise ValueError('Expected application files are missing')
        manual = package.read(prefix + MANUAL_NAME)
        if not manual.startswith(b'%PDF-') or b'%%EOF' not in manual[-1024:]:
            raise ValueError('Invalid manual PDF')
        for name, expected in sums.items():
            if digest(package.read(prefix + name)) != expected:
                raise ValueError(f'SHA256 mismatch for {name}')
    print(f'{len(listed)} files verified, SHA256 {digest(archive.read_bytes())}')


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('--app', type=Path)
    parser.add_argument('--readme', type=Path)
    args = parser.parse_args()
    if args.app or args.readme:
        if not (args.app and args.readme):
            parser.error('--app and --readme are both required to build')
        build_zip(args.app, args.archive, args.readme)
    verify_zip(args.archive)
