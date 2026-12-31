"""Freeze the Windows payload, including the private JS worker and resources."""
from pathlib import Path
import subprocess
import sys
import shutil

root=Path(__file__).resolve().parent
node=Path(shutil.which("node")).resolve()
bundle=root/"build"/"step4"/"convert.mjs"
bundle.parent.mkdir(parents=True,exist_ok=True)
subprocess.run([node,"node_modules/esbuild/bin/esbuild","step4/convert.mjs","--bundle","--platform=node",
                "--format=esm","--target=node22","--outfile="+str(bundle),
                "--banner:js=import {createRequire} from 'node:module'; const require=createRequire(import.meta.url);"],
               check=True,cwd=root)
args=[sys.executable,"-m","PyInstaller","--noconfirm","--noupx","--onedir","--windowed",
      "--name","CLIP Drop","--collect-data","tkinterdnd2","--collect-submodules","skimage._shared","--hidden-import","skimage.morphology._skeletonize","--hidden-import","skimage.util.dtype","--paths","step4","--paths","step4/clipvec",
      "--add-data","step4/clipvec/clipvec/templates:clipvec/templates","--add-data","build/step4/convert.mjs:step4",
      "--add-data","node_modules/@resvg/resvg-wasm/index_bg.wasm:node_modules/@resvg/resvg-wasm",
      "--add-data",str(node)+":.","--exclude-module","matplotlib","--exclude-module","IPython"]
args+=["--collect-submodules","skimage.morphology","--collect-submodules","skimage.filters","--collect-submodules","skimage.measure","--collect-submodules","skimage.util"]
# The image engine uses ndimage and spatial. Avoid shipping unrelated solvers and test datasets.
for package in ("optimize","stats","interpolate","integrate","signal","fft","cluster","io"):
    args.extend(["--exclude-module","scipy."+package])
for package in ("filters","morphology","measure","util","_shared"):
    args.extend(["--exclude-module","skimage."+package+".tests"])
import skimage
for stub in Path(skimage.__file__).parent.rglob("*.pyi"):
    args.extend(["--add-data",str(stub)+":"+stub.parent.relative_to(Path(skimage.__file__).parent.parent).as_posix()])
subprocess.run(args+["CLIP Drop.pyw"],cwd=root,check=True)

import os
compiler = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
subprocess.run([compiler, '/nologo','/platform:x64','/optimize+','/nowarn:0649','/define:MANUAL',
    '/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll',
    '/r:System.Web.Extensions.dll','/out:dist/CLIP Drop/CheckUpdate.exe',
    'StartupUpdate.cs'],cwd=root,check=True)
