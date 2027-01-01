# Build the Windows package

Use Windows 64-bit and CPython 3.13.12, Node.js 22.19.0 and npm. The v0.1.0 build used the standard GIL, MSVC x86-64 build of [Astral's 20261124 CPython distribution](https://github.com/astral-sh/python-build-standalone/releases/tag/20261124). Validate the downloaded runtime against the release asset hash first.

Run these commands from the repository root in PowerShell.

```powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --only-binary=:all: -r requirements.txt -r requirements-build.txt
npm ci --ignore-scripts
npm test
& $python -X utf8 -m unittest test_converter test_ui test_manga test_mcp test_print_page test_partial_vectors test_region_editor test_review_safety test_manual_update
& $python build_app.py
& $python package_windows.py CLIP-Drop-v1.0.2-win-x64.zip --app "dist/CLIP Drop" --readme README.md
& $python package_windows.py CLIP-Drop-v1.0.2-win-x64.zip
```

Extract the ZIP into a separate folder to test the included executable. The ZIP contains the user manual, three sample projects, runtime licenses and a SHA-256 manifest. To update the PDF, update `package.json` to the release version and run `python docs/build_manual.py` with ReportLab and the Windows BIZ UD Gothic fonts installed. CLIP samples copied from `samples` can be converted without changing the copies in the repository.

## Direct launch / 本体の直接起動

Version 1.0.2 is in development. Start from a clean build folder. Scan the ZIP, the freshly extracted folder and CLIP Drop.exe with Microsoft Defender. Stop on a detection, skipped scan or error. Run the app only after these checks. Test the OpenAI connection lock and the manual link to GitHub Releases. / v1.0.2 は開発中です。空のビルド先を使用し、ZIP、新しいフォルダーへの全展開後の内容、CLIP Drop.exe 単体を Microsoft Defender で検査します。検出・スキップ・エラーの場合は中止してください。検査を終えてから本体を起動し、OpenAI 未接続時のロックと「更新を確認」のリンクを検証します。
