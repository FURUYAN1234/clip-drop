# Build the Windows package

Use Windows 64-bit and CPython 3.13.12, Node.js 22.19.0 and npm. The v0.1.0 build used the standard GIL, MSVC x86-64 build of [Astral's 20261124 CPython distribution](https://github.com/astral-sh/python-build-standalone/releases/tag/20261124). Validate the downloaded runtime against the release asset hash first.

Run these commands from the repository root in PowerShell.

```powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --only-binary=:all: -r requirements.txt -r requirements-build.txt
npm ci
npm test
& $python -X utf8 -m unittest test_converter test_ui test_manga test_mcp test_print_page test_partial_vectors test_region_editor test_review_safety
& $python build_app.py
& $python package_windows.py CLIP-Drop-v1.0.1-win-x64.zip --app "dist/CLIP Drop" --readme README.md
& $python package_windows.py CLIP-Drop-v1.0.1-win-x64.zip
```

Extract the ZIP into a separate folder to test the included executable. The ZIP contains the user manual, three sample projects, runtime licenses and a SHA-256 manifest. To update the PDF, update `package.json` to the release version and run `python docs/build_manual.py` with ReportLab and the Windows BIZ UD Gothic fonts installed. CLIP samples copied from `samples` can be converted without changing the copies in the repository.

## Launcher / 自動更新付き配布版

Run the following after producing the plain payload ZIP. The Windows .NET Framework compiler builds the launcher. / 上記の変換プログラムを梱包した後、次のコマンドでWindows標準の.NET Frameworkコンパイラを使い、起動用ファイルを含む配布版を作ります。

```powershell
& $python wrap_windows.py CLIP-Drop-v1.0.1-win-x64.zip releases/CLIP-Drop-v1.0.1-win-x64.zip
```

The v1.0.1 payload must be rebuilt. Verify the top-level executable after extraction. Older v0.x payloads do not contain the image worker, MCP server or their libraries, and v1.0.0 payloads do not include the v1.0.1 print-size, preflight/review, difference inspection or partial-vector estimation modules.
