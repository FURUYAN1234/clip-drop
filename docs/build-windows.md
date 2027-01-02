# Build the Windows package

Use Windows 64-bit and CPython 3.13.12, Node.js 22.19.0 and npm. The v0.1.0 build used the standard GIL, MSVC x86-64 build of [Astral's 20261124 CPython distribution](https://github.com/astral-sh/python-build-standalone/releases/tag/20261124). Validate the downloaded runtime against the release asset hash first.

Run these commands from the repository root in PowerShell.

```powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --only-binary=:all: -r requirements.txt -r requirements-build.txt
npm ci --ignore-scripts
npm test
& $python -X utf8 -m unittest test_panel_layout test_converter test_ui test_manga test_mcp test_print_page test_partial_vectors test_region_editor test_review_safety test_manual_update
& $python -X utf8 tests/window_layout.py
& $python build_app.py
& $python package_windows.py CLIP-Drop-v1.0.4-win-x64.zip --app "dist/CLIP Drop" --readme README.md
& $python package_windows.py CLIP-Drop-v1.0.4-win-x64.zip
```

Extract the ZIP into a separate folder to test the included executable. The ZIP contains the user manual, three sample projects, runtime licenses and a SHA-256 manifest. To update the PDF, update `package.json` to the release version and run `python docs/build_manual.py` with ReportLab, Pillow, pypdf and the Windows BIZ UD Gothic fonts installed. CLIP samples copied from `samples` can be converted without changing the copies in the repository.

## Direct launch and in-app updates / 本体の直接起動とアプリ内更新

Start from a clean build folder. Extract the ZIP into a new empty folder without renaming the `CLIP Drop` folder (the outer launcher is removed). Scan the ZIP, the freshly extracted folder and `CLIP Drop/CLIP Drop.exe` with Microsoft Defender. Stop on a detection, skipped scan or error. Run `CLIP Drop/CLIP Drop.exe` only after these checks. Verify that startup makes no update network requests, controls stay locked until OpenAI is connected, and “更新を確認” checks official GitHub stable releases, prompts before downloading/verifying/extracting a newer stable build, closes the old app and launches the new app in the same location, rejects updates while converting, and requires reconnecting the API key afterward. / 空のビルド先を使用し、配布ZIPを新しい空のフォルダーへ全展開して `CLIP Drop` フォルダー名を変えずに確認します（外側ランチャーは廃止済み）。ZIP、新しいフォルダーへの全展開後の内容、`CLIP Drop/CLIP Drop.exe` 単体を Microsoft Defender で検査し、検出・スキップ・エラーの場合は中止してください。検査を終えてから本体を直接起動し、起動時に更新通信を行わないこと、OpenAI未接続時のロック、「更新を確認」で公式GitHub安定版の照合・確認後の自動取得・検証・展開・旧アプリ終了と同一場所での再起動・変換中の更新拒否・APIキー非引き継ぎと再接続を検証します。
