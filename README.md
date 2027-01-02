# CLIP Drop v1.0.4 ｜ Separate speech balloons and text from flattened manga / 統合した漫画から吹き出しと台詞を分離

> **Windows v1.0.1 remains paused / 【重要】CLIP Drop v1.0.1 引き続き利用停止のお知らせ**
>
> Microsoft Defender flagged the v1.0.1 Windows launcher. We have asked Microsoft to investigate a possible false positive. v1.0.1 remains suspended; please do not use v1.0.1, restore quarantined files or change your security settings. Please use v1.0.4 instead. / v1.0.1 の Windows 版起動ファイルが Microsoft Defender で検出されたため、v1.0.1 は引き続き利用・配布を停止しています。誤検知の可能性について Microsoft に調査を依頼済みです。v1.0.1 の使用、検疫からの復元、保護設定の変更はしないでください。今後は v1.0.4 をご利用ください。

> **Windows warnings on first launch / 【Windows 起動時の警告について】**
>
> CLIP Drop v1.0.4 is unsigned. On first launch after downloading, Windows may show a blue “Windows protected your PC” screen or a warning that the publisher could not be verified. The message can vary by device. / CLIP Drop v1.0.4 はコード署名がないため、ダウンロード後の初回起動時などに、青い「Windows によって PC が保護されました」という画面や、「発行元を確認できませんでした」という警告が出ることがあります。表示は環境によって異なります。
>
> These warnings differ from the Microsoft Defender detection and quarantine of v1.0.1. Do not disable Windows protection settings, add security exclusions or restore quarantined v1.0.1 files. If you are unsure when a warning appears, cancel and do not proceed. / これらは、v1.0.1 で起きた Microsoft Defender の検出・検疫とは別の警告です。Windows の保護設定の無効化、除外設定の追加、v1.0.1 の検疫ファイル復元はしないでください。警告が出て不安な場合はキャンセルしてください。
>
> Windows may ask again after an update. Check the ZIP checksum and source. / 初回に許可した後でも、更新時などに警告が再び出る場合があります。配布元とZIPの照合値を確認してください。

Before upgrading, close other CLIP Drop windows and stop your MCP server. The prior folder, including any extra files, stays in the adjacent `CLIP-Drop-update-…/previous` directory. / 更新前に別の CLIP Drop と AI 側の MCP サーバーを終了してください。元のフォルダーに保存した変換結果などは、隣の `CLIP-Drop-update-…/previous` に旧版とともに残ります。

**Move balloons and edit dialogue on a flattened page.** The Windows release accepts scans and PNGs with panel borders. You do not need the original project or script. It works best with white balloons. Connect to OpenAI before converting. / **絵と台詞が一枚になった原稿でも、吹き出しを動かし、文字を打ち直せます。** Windows用の正式版です。コマ枠が入ったPNGやスキャン画像も、元の制作データや台本なしで扱えます。白地の吹き出しが主な対象です。変換の前にOpenAIへの接続が必要です。

Drop flattened manga pages to separate speech balloons, lettering and art. Choose TIFF, SVG, PSD and CLIP independently. Connect OpenAI before converting. Existing .clip conversion still writes SVG, PSD and PNG on this computer after that connection. MCP can queue image conversion after you confirm sending in the app. / 統合した漫画をドロップすると、吹き出し・文字・絵を分離します。TIFF・SVG・PSD・CLIPを個別に選べます。OpenAI接続後も既存の.clipはPC内でSVG・PSD・PNGに変換します。MCPからの画像変換はアプリ内で送信を許可すると始まります。

[**Download the Windows ZIP (v1.0.4) / Windows版ZIPをダウンロード（v1.0.4）**](https://github.com/FURUYAN1234/clip-drop/releases/download/v1.0.4/CLIP-Drop-v1.0.4-win-x64.zip) ・ [GitHub repository / 配布元（GitHubトップ）](https://github.com/FURUYAN1234/clip-drop) ・ [User and API guide (PDF) / 操作・API導入マニュアル（PDF）](https://github.com/FURUYAN1234/clip-drop/releases/download/v1.0.4/CLIP-Drop-manual.pdf) ・ [v1.0.4 release notes / v1.0.4の更新内容](docs/v1.0.4.md)

**Distribution format / 配布形式について:** CLIP Drop v1.0.4 is distributed only as a Windows x64 ZIP package (there is no standalone `.exe` release). Right-click `CLIP-Drop-v1.0.4-win-x64.zip`, choose **Extract All** into a new empty folder, keep the `CLIP Drop` folder name unchanged, and launch `CLIP Drop/CLIP Drop.exe`. The bundled `CLIP Drop/_internal/node.exe` is an internal runtime for MCP and is not the app launcher. ZIP SHA-256: `b9808ced328e905e92a971c479b3facaae42efc30327acb8126d697c778de382`. / CLIP Drop v1.0.4 の配布は Windows x64 版 ZIP のみで、単体 EXE 配布はありません。`CLIP-Drop-v1.0.4-win-x64.zip` を右クリックして「すべて展開」で新しい空のフォルダーへ展開し、`CLIP Drop` フォルダー名を変えずに `CLIP Drop/CLIP Drop.exe` を起動してください。同梱の `CLIP Drop/_internal/node.exe` は MCP 用の補助ランタイムであり、アプリ起動用ではありません。

> **New in v1.0.4 / v1.0.4 の変更点**
>
> The file picker stays visible at 600 × 600. Each layout explains what to do next. / 600×600の小さい画面でも「ファイルを選ぶ」が見えるようにし、整理方法の下に次の操作を表示します。[Layer layouts / レイヤー整理の詳細](#layer-layouts--レイヤーの整理方法)

> **Added in v1.0.2 / v1.0.2 での主な変更点**
>
> Windows v1.0.2 removes the outer launcher and replaces startup update checks with on-demand in-app updates. / Windows v1.0.2 では外側ランチャーを廃止し、起動時の更新通信をやめて「更新を確認」によるアプリ内更新へ切り替えました。
>
> - **Direct launch layout / 直接起動の構成** — Removed the outer launcher, `app-<version>` folders, `CheckUpdate.exe` and `active-version.txt`. For initial setup, extract the entire ZIP into a new empty folder, keep the `CLIP Drop` folder name unchanged and launch `CLIP Drop/CLIP Drop.exe` directly. / 従来の外側ランチャー、`app-版番号` フォルダー、`CheckUpdate.exe`、`active-version.txt` を廃止しました。初回は新しい空のフォルダーへすべて展開し、`CLIP Drop` フォルダー名を変えずに `CLIP Drop/CLIP Drop.exe` を直接起動します。
> - **On-demand in-app updates / 起動時通信なしのアプリ内更新** — CLIP Drop does not check for updates on startup. After connecting to OpenAI, choosing “更新を確認” checks official GitHub stable releases; if a newer stable release is found, after your confirmation it automatically downloads, verifies and extracts the update, closes the old app and launches the new app in the same location. Updates cannot run during conversion. API keys are neither saved nor carried over, so reconnect after the update. / 起動時に更新通信は行いません。OpenAI接続後に「更新を確認」を押すと公式GitHubの安定版を照合し、新しい安定版があれば確認後に自動で取得・検証・展開します。旧アプリを終了して新しい本体を同じ場所で起動します。変換中は更新できません。APIキーは保存・引き継ぎしないため、更新後に再接続してください。
> - **Flat MCP and sample paths / MCPと検証原稿を直下へ配置** — Register `CLIP Drop/mcp/server.mjs` and, when using the bundled runtime, `CLIP Drop/_internal/node.exe`. Sample `.clip` files are placed directly under `CLIP Drop/samples`. / MCP登録は `CLIP Drop/mcp/server.mjs`、同梱ランタイムを使う場合は `CLIP Drop/_internal/node.exe` を指定します。検証用 `.clip` 原稿も直下の `CLIP Drop/samples` に配置します。

> **Added in v1.0.1 / v1.0.1 での主な変更点**
>
> The Windows ZIP includes these features. Connect to OpenAI first. Review is optional and is off by default. / Windows版ZIPに次の機能を追加しました。OpenAIに接続して使います。確認画面は必要なときだけオンにできます。
>
> - **Review before sending / 送信前の確認** — Enable “事前診断・吹き出し確認” to check dimensions, estimate image buffer memory and edit detected regions before uploading. After recognition, correct the dialogue and writing direction before export. Edits affect the editable text layer. / 「事前診断・吹き出し確認」をオンにすると、送信前に寸法と画像用メモリの目安を確認し、吹き出し領域を修正できます。読み取り後に台詞や縦書き・横書きを直すと、編集用の文字レイヤーに反映されます。
> - **Print sizes / 印刷サイズ** — Layered image exports support up to 40 million pixels. With CLIP selected, each side must also fit within 8,192 px. An A4 page at 600 dpi (4,961 × 7,016 px) fits at full size. / レイヤー付きの画像出力は4,000万画素まで、CLIPを含む場合は長辺8,192pxまでです。A4・600dpi（4,961 × 7,016px）なら原寸を保てます。
> - **Check the result / 仕上がりの確認** — Choose “差分を見る” to compare the saved result with its reference. Red marks lost ink, blue marks added ink and yellow marks other color differences. Ink IoU is available when a reference exists. / 「差分を見る」で保存結果を比較できます。消えた黒線は赤、増えた黒線は青、その他の色差は黄色です。比較元がある場合に黒画素の一致度（IoU）を計測します。
> - **Incomplete strokes / 一部の線が読めない場合** — For existing .clip files, CLIP Drop keeps supported strokes and uses layer pixels or the saved full-size composite to estimate missing artwork where possible. Check the report for approximations and missing data. / 既存の.clipでは、読めた線を残し、欠けた部分を保存済みのレイヤー画像や原寸の合成画像から可能な範囲で推定して補います。近似やデータ不足は変換レポートで確認してください。

![The same crop before separation, after background repair and after moving a balloon in the SVG / 同一範囲の比較。左は入力、中央は吹き出しを隠して背景を補完した絵、右はSVGの吹き出しを移動した結果](assets/balloons.png)

[![Watch the 4:35 guide to separating balloons and turning ink into vectors on YouTube / YouTubeで使い方を見る。統合した漫画から吹き出しを分離し、ペン線をベクターにする（4分35秒）](assets/youtube.png)](https://youtu.be/eiG-JdE_9UU)

[How vector conversion works at 1:44 / 1分44秒からベクター変換の仕組みを見る](https://youtu.be/eiG-JdE_9UU?t=104) ・ [Move one hair stroke at 2:59 / 2分59秒から髪の線を一本だけ動かす](https://youtu.be/eiG-JdE_9UU?t=179)

<p>
  <a href="https://github.com/FURUYAN1234/clip-drop/releases/download/v1.0.4/CLIP-Drop-v1.0.4-win-x64.zip"><img src="assets/buttons/download-stable.svg" alt="Windows ZIP (v1.0.4) / Windows版 ZIP（v1.0.4）" width="260"></a>
  <a href="https://github.com/FURUYAN1234/clip-drop/releases/download/v1.0.4/CLIP-Drop-manual.pdf"><img src="assets/buttons/get-manual-pdf.png" alt="User and API guide (PDF) / 操作とAPI導入マニュアル（PDF）" width="260"></a>
  <a href="https://note.com/happy_duck780/n/n8a38199a75db"><img src="assets/buttons/read-note.png" alt="Read the introduction on note / noteで紹介記事を読む" width="260"></a>
</p>

[Download Windows ZIP (v1.0.4) / Windows版ZIP（v1.0.4）](https://github.com/FURUYAN1234/clip-drop/releases/download/v1.0.4/CLIP-Drop-v1.0.4-win-x64.zip) · [GitHub repository / 配布元（GitHubトップ）](https://github.com/FURUYAN1234/clip-drop) · [Open the PDF guide / PDFマニュアル](https://github.com/FURUYAN1234/clip-drop/releases/download/v1.0.4/CLIP-Drop-manual.pdf) · [Read the introduction on note / noteで紹介記事を読む](https://note.com/happy_duck780/n/n8a38199a75db)

![Check balloon regions before uploading / API送信前に吹き出しの範囲を確認](assets/review-regions.png)

[Correct the dialogue / 台詞を校正する](assets/review-text.png) · [Compare the exported page / 書き出した原稿との差分を見る](assets/review-diff.png)

### Which format should I choose? / どの形式を選ぶ？

| Goal / 目的 | Format / チェックする形式 | How to edit / 編集するとき |
|---|---|---|
| Edit dialogue in Photoshop / Photoshopで台詞を直す | PSD | Open the balloon group, hide the printed glyphs, show the editable dialogue layer and use the Type tool. / フキダシのグループを開き「印刷字形」を隠し「編集用台詞（文字）」を表示。文字ツールで修正します。 |
| Finish in Clip Studio Paint / クリスタで仕上げる | CLIP | Move the shape and dialogue with the same number together. Switch between original glyphs and editable text. Shapes are raster layers. Glyphs and pen strokes use vector layers. / 同じ番号の形と台詞を選択して移動。元の字形と編集用文字を切り替えます。形は画像層、元の字形と絵のペン線はベクター層です。 |
| Move balloons or adjust strokes / 吹き出しを移動、線を調整 | SVG | Each balloon has its own group and text. The file includes outline paths, pen paths and the full-size artwork. The image and printed glyphs are visible initially. / フキダシごとのグループと文字、輪郭・ペン線のパス、原寸の絵を保持。最初は画像と印刷字形を表示します。 |
| Keep a flat copy / 入力画像の控えを残す | TIFF | Save the full-size page with its orientation corrected. TIFF-only export requires a connection but does not upload the page. / 向きを補正した原寸の統合画像です。TIFFだけを選んだときは原稿を送信しません。接続は必要です。 |

### Convert your first page / 最初の１ページ

1. For initial setup, extract the entire Windows ZIP into a new empty folder, keep the `CLIP Drop` folder name unchanged, and open **CLIP Drop/CLIP Drop.exe** directly. No outer launcher, batch file or Python setup is required. / 初回はWindows版ZIPを新しい空のフォルダーへすべて展開し、`CLIP Drop` フォルダー名を変えずに **CLIP Drop/CLIP Drop.exe** を直接起動します。外側ランチャーやバッチ、Pythonの準備はいりません。
2. Paste your OpenAI key into the startup dialog. It closes when the required models appear in the list. Until then, conversion, the update check button and MCP controls are locked. The key stays in memory for this session. Use the API key settings to enter it again. / 起動時にAPIキーの窓が開きます。キーはファイルに保存されないため、起動ごとに接続します。OpenAIのキーを貼り、必要なモデルが一覧で確認できると窓だけが閉じます。接続するまで変換・「更新を確認」・MCPの操作は使えません。「APIキー設定…」から開き直し、キーを入れ直せます。
3. Choose one or more formats and a layer layout, then drop pages onto the window. Multiple pages run in order. With **コマ別**, outline the panels before each page is converted. / 保存形式を１つ以上と「画像のレイヤー整理」を選び、原稿を枠にドロップします。複数枚でも順に変換します。「コマ別」では、ページごとに変換の前にコマを囲みます。
4. Open the results folder next to your original. Its name ends in “- CLIP Drop” with a number added if necessary. For SVG, PSD or CLIP, `report.json` lists dimensions and balloon counts. TIFF alone records a summary. / 「結果フォルダーを開く」を押します。原稿の隣に「原稿名 - CLIP Drop」ができ、同名なら連番になります。SVG・PSD・CLIPのいずれかを選ぶと、report.json で寸法と吹き出し数を確認できます。TIFFだけを選んだときは、概要のみを記録します。

![Default settings after connection / 接続後の初期画面。PSD・CLIPと素材別を選択済み](assets/app-screen.png)

**Start with the defaults.** Drop an image to save PSD and CLIP. / **迷ったら「素材別」のまま画像をドロップします。** PSDとCLIPが保存されます。吹き出しの範囲や台詞を確認してから仕上げるときは「事前診断・吹き出し確認」をオンにします。オフならその確認を省きます。「コマ別」ではオフでもコマを囲む画面が開きます。

**Release inputs** include PNG, JPEG/JFIF, TIFF, GIF, WebP, BMP, AVIF, HEIC/HEIF and flattened PSD previews. Animations use the first frame and TIFF supports up to 100 pages. Limits are 512 MiB, 16,384 px on the longest side and 105 MP. Layered exports are scaled to fit 40 MP and, with CLIP selected, 8,192 px per side. CLIP allows 32 balloons. TIFF output is 8-bit. Convert 12-bit, inverted 16-bit and 32-bit integer or floating-point TIFFs to 8-bit first. Keep your originals. / **v1.0.4の入力**　PNG、JPEG／JFIF、TIFF、GIF、WebP、BMP、AVIF、HEIC／HEIF、PSDの合成画像。アニメは先頭のみ、複数ページTIFFは100ページまで。512MiB、長辺16,384px、1億500万画素が上限。レイヤー形式は4,000万画素まで、CLIPを含むときは長辺8,192pxまでです。上限を超えると縮小します。CLIPの吹き出しは32個までです。TIFFは８ビット出力です。12ビット、白黒反転16ビット、32ビット整数・浮動小数点などの特殊なTIFFは８ビットへ変換してから投入してください。元ファイルは保管してください。

### Layer layouts / レイヤーの整理方法

Choose **画像のレイヤー整理** before dropping an image. The default is **素材別**. The choice applies to SVG, PSD and CLIP. TIFF stays a single flat image, and .clip input is converted as before. / 画像をドロップする前に「画像のレイヤー整理」を選びます。初期設定は「素材別」です。SVG・PSD・CLIPに反映します。TIFFは従来どおり1枚の統合画像で、.clip入力の変換も変わりません。

| Layout / 整理方法 | PSD・SVG | CLIP |
| --- | --- | --- |
| By material / **素材別** | The artwork is split into estimated materials such as main lines, solid black, screentone, hatching and shading, and shown in place of the flat art. Balloons and dialogue stay in their own groups. / 絵を主線・黒ベタ・網点トーン・ハッチング・影などの素材に推定で分け、1枚絵の代わりに表示します。吹き出しと台詞は別のグループです。 | The same estimated material layers are in 「原稿の素材」. Editing aids and dialogue have separate folders. / 「原稿の素材」で主線や黒ベタなどを個別に表示できます。「編集用の線と下絵」「吹き出しと台詞」は別のフォルダーです。 |
| By panel / **コマ別** | Folders 「ページ共通」「01コマ目」…「枠をまたぐ演出」, each holding material layers and balloons. An undivided material group is kept hidden. / 「ページ共通」「01コマ目」…「枠をまたぐ演出」のフォルダーに、素材レイヤーと吹き出しを収めます。分ける前の素材一式は非表示で残します。 | The same panel folders, each holding the material layers in that area plus its balloons. Editing lines stay in 「編集用の線と下絵」, and the undivided artwork is hidden. / 同じコマ別フォルダーに、その範囲の素材レイヤーと吹き出しを収めます。編集用の線は「編集用の線と下絵」に置き、分ける前の絵は非表示です。 |
| Without material splitting / **素材分解なし** | Keep the original-size artwork separate from the balloons without splitting ink and tones. / 主線やトーンに分けず、原寸の絵と吹き出しを別々に扱います。 | Keeps the artwork, editing aids and dialogue without material folders. / 素材別フォルダーを作らず、絵・編集用の線・台詞を残します。 |

**With the default PSD settings / 初期設定のPSD**　Hide 主線 in 絵の分解（原寸） to check the line work across the page. / 「絵の分解（原寸）」の「主線」を隠すと両方のコマで人物の輪郭が消えます。別の層にあるトーンや黒ベタ、吹き出しと台詞は残ります。右は白地に重ねた例です。

![Saved PSD with main lines on and off / 素材別で保存したPSD。左は主線あり、右は主線なし](assets/material-output.png)

**Outlining panels / コマの囲み方** — With **コマ別**, a window opens for each page before anything from that page is sent. Drag 1 to 8 non-overlapping rectangles in reading order. Use 「1つ戻す」 to remove the last one, then 「この範囲で変換」. Choosing 「中止」 or pressing Esc stops the conversion without sending that page. / 「コマ別」では、ページを送信する前に指定窓が開きます。読み順に、重ならない矩形を1～8個ドラッグします。直前の矩形は「1つ戻す」で取り消し、「この範囲で変換」で進みます。「中止」またはEscを押すと、そのページは送信せずに停止します。

![Before conversion, drag from corner to corner in reading order / 送信前の指定画面。右を01、左を02の順に囲んだ例](assets/panel-selection.png)

**Opening the PSD in Photoshop / PhotoshopでPSDを開くとき**　If Photoshop asks whether to update text layers, choose **No** to inspect the saved appearance first. Keep a copy before editing text. / 「これらのレイヤーを更新しますか？」と聞かれたら、まず「いいえ」で開いて元の字形を確認します。文字を編集するときはコピーを使い、フォントや改行が変わっていないか見比べてください。

**Check the saved PSD / 保存したPSDで確認**　Open the PSD and turn off the eye next to 02コマ目. Turn it on to restore the panel. / 下の左が保存したPSD、右は「02コマ目」の目の印を消して白地に重ねた状態です。左側のコマの絵と台詞が一緒に消えます。もう一度押すと戻ります。

![The same PSD with panel 02 visible and hidden / 左は全コマ表示、右は02コマ目だけ非表示](assets/panel-output.png)

- Artwork outside every rectangle goes to 「ページ共通」. Artwork pixels are cut at rectangle edges. / どの矩形にも入らない絵は「ページ共通」に入ります。絵の画素は矩形の境界で切り分けます。
- A balloon entirely inside one rectangle goes to that panel. A balloon crossing a rectangle edge goes to 「枠をまたぐ演出」. / 矩形の内側に収まる吹き出しはそのコマ、輪郭が矩形の外にはみ出す吹き出しは「枠をまたぐ演出」に入ります。
- Folders with nothing in them are omitted. / 中身のないフォルダーは作りません。
- Materials are estimates from brightness, color and shape, adapted from [AI Tracer Nazori-kun](https://github.com/FURUYAN1234/ai-tracer-nazori-kun). Check each layer. Layout processing runs on your computer. / 素材の分類は明るさ・色・形からの推定で、[AIトレーサー なぞり君](https://github.com/FURUYAN1234/ai-tracer-nazori-kun)の処理を移植しています。各レイヤーを確認してください。整理の処理はPC内で行います。

### Connect to OpenAI / OpenAIへの接続

Connect before separating balloons. OpenAI reads dialogue and fills the hidden background. The dialog closes once it finds the required models. Use the API key reset button to enter another key. / 画像から吹き出しを分ける変換は、OpenAI接続のあとだけ使えます。台詞の読み取りと、隠れた背景の描き足しに使います。キー入力窓は必要なモデルを一覧で確認すると自動で閉じます。キーを入れ直すときは「APIキー再設定…」を押します。

For SVG, PSD or CLIP, candidate crops, a reduced page and a mask may be sent to OpenAI for paid processing. Check permission to upload the work first. TIFF-only saves and existing .clip conversions require a connection but keep the manuscript local. / SVG・PSD・CLIPを含む変換では、候補画像と背景補完用の縮小ページ・マスクをOpenAIへ送り、料金が発生します。権利と外部送信の可否を確認してください。TIFFだけの保存と既存.clipの変換では原稿を送りませんが、接続は必要です。[Setup and fees in Japanese / 日本語の導入・料金ガイド](docs/api-setup-ja.md) ・ [English setup and privacy / 英語の導入・プライバシーガイド](docs/api-setup-en.md)

![Detection, OpenAI dialogue recognition, background repair and export / 吹き出しの検出、OpenAIでの台詞判定と背景補完、保存までの流れ](assets/steps.png)

### Convert images with MCP / MCPで画像を変換する

Keep the desktop app open alongside the stdio MCP server. MCP supports OpenAI separation of image inputs only. It does not receive the API key or support existing .clip input or TIFF-only export. / 通常起動の画面と、stdioのMCPを併用します。MCPで扱えるのは、画像入力のOpenAI分離だけです。既存の.clip変換とTIFFだけの保存は対象外です。APIキーはMCPに渡しません。

1. Launch CLIP Drop/CLIP Drop.exe and connect to OpenAI. / CLIP Drop/CLIP Drop.exe を起動し、OpenAIに接続します。
2. Add this stdio server to your AI client. Adjust paths to your installation. Replace `C:/Manga` with the absolute path of an existing dedicated folder. / 利用するAIのMCP設定に、次のstdioサーバーを登録します。パスは展開先に合わせて置き換えます。`C:/Manga` は、あらかじめ作った専用フォルダーの絶対パスです。

```json
{
  "command": "node",
  "args": ["C:/Tools/CLIP Drop/mcp/server.mjs", "--folder", "C:/Manga"]
}
```

Set `command` to Node.js 22 or later, or use the bundled `C:/Tools/CLIP Drop/_internal/node.exe`. Set `--folder` to the existing folder containing your images. / `command` は Node.js 22以降の `node`、または同梱の `C:/Tools/CLIP Drop/_internal/node.exe` です。`--folder` には、変換する画像を置く既存フォルダーを指定します。

3. Choose Connect MCP in the CLIP Drop window. / CLIP Dropの画面で「MCP接続」を押します。
4. Within five minutes, call `clip_drop_status` without arguments from the same AI client and confirm the connection. / ５分以内に、同じAIから引数なしで `clip_drop_status` を呼び、接続済みであることを確認します。
5. Pass only a direct child filename such as `page.png` and a `formats` array to `clip_drop_convert`. Include one or more lowercase values from `tiff`, `svg`, `psd` and `clip`. TIFF alone is unavailable. / `clip_drop_convert` に、フォルダー直下の画像ファイル名だけ（例 `page.png`）と、`formats` を渡します。`formats` は小文字の `tiff` / `svg` / `psd` / `clip` を１個以上含む配列です。TIFF単独は指定できません。
6. Approve the upload in the app to queue the job. The layer layout selected in the app applies, and **コマ別** opens the panel window there. Check the latest result with `clip_drop_status` after it finishes. / アプリ画面で送信を許可するとキューに入ります。レイヤー整理はアプリ画面の選択に従い、「コマ別」ではアプリ側でコマの指定窓が開きます。完了後、`clip_drop_status` で直近の結果を確認します。
7. Choose Disconnect MCP when finished. / 使い終わったら「MCP切断」で解除します。

The status tool returns the connection state, conversion state and latest result. The converter accepts filenames only, within the configured folder. / `clip_drop_status` は接続状態、変換状態、直近の結果を返します。フォルダー外のパスや、ファイル名以外の指定は受け付けません。

After updating in place with “更新を確認”, reconnect to OpenAI in the new app and restart MCP in your AI client. If you manually extract a copy into a different empty folder, update the MCP paths in your client to the new `CLIP Drop/mcp/server.mjs` (and `CLIP Drop/_internal/node.exe` if used) and restart MCP before removing the old folder. / 「更新を確認」で同じ場所へ更新したあとは、新しい本体でOpenAIへ再接続し、AI側でMCPサーバーを再起動してください。手動で別の空フォルダーへ展開して切り替える場合は、古いフォルダーを削除する前にAI側のMCP設定を新しい `CLIP Drop/mcp/server.mjs`（同梱ランタイムを使う場合は `CLIP Drop/_internal/node.exe`）へ更新し、MCPを再起動してください。

### Tests and examples from v1.0.0 / v1.0.0での変換精度と作例

Region detection, vectorization and PSD/CLIP export come from STEP4 in Super FURU AI 4-koma System. Multiple brightness thresholds locate white interiors. Two distinct cores can separate balloons joined by a narrow bridge. Background edits are applied only inside selected masks. Pixels outside are checked against the input. / [STEP4 in Super FURU AI 4-koma System / Super FURU AI 4-koma SystemのSTEP4](https://github.com/FURUYAN1234/nano-banana-pro/tree/eb5c26fe)から、領域検出、ベクター化、PSD・CLIP出力を移植しました。明るさを変えて白い領域を探し、細くつながった吹き出しは内部に二つの起点があれば分割します。OpenAIの背景編集は選択領域の内側だけに合成し、外の画素を照合します。

On the linked 2,240 × 3,168 test page we separated 14 balloons, including a connected pair at lower right. Photoshop 2026 recognized 14 text layers and we edited one. We also opened the page in Clip Studio Paint EX 4.1.4. This is a single example. / [Test page / 検証用の一枚絵](https://github.com/FURUYAN1234/nano-banana-pro/blob/eb5c26fe/docs/assets/furu-manga-production/page-1.png)は2240×3168pxです。右下のつながった２個を含む14個を分離しました。Photoshop 2026で文字14件を認識し、１件をテスト用の文字へ書き換えました。CLIP STUDIO PAINT EX 4.1.4でも原稿を開きました。これは１ページの実例です。

![The test page in Clip Studio Paint EX with separate dialogue and glyph layers on the right / CLIP STUDIO PAINT EXで開いた検証原稿。右は台詞と字形を分けたレイヤー欄](assets/clip-studio.png)

## Move a single hair stroke on a flattened page / 一枚の漫画から、髪の線を一本だけ動かす

To close a gap between a hand and a strand of hair, you need to select the strand without picking up nearby lines. After separating balloons, CLIP Drop creates **individually selectable pen strokes** and **outlines for solid black shapes**. / 手と髪のすき間を少し詰めたい。統合した画像のままでは、髪を囲んだときに隣の線まで拾ってしまいます。CLIP Dropは、吹き出しを分離したあとの絵から、**一本ずつ選べるペン線**と、**黒い面の形を保つ輪郭**を別々に作ります。

![Selected SVG hair stroke, enlarged centerline and widths, and the result after shifting it 15 px left / 実際のSVGで選択した髪の線、中心と幅の拡大、左へ15px動かした結果](assets/pen-edit.png)

The red highlight identifies one exported path. Its corrected drawing width varies from **2.26 to 5.88 px at 148 points**, accounting for thinness and ink density. Only that path moved 15 px to the left in the right-hand image. / 左の赤い線が、書き出したSVGから選んだ一本です。SVGに記録した描画用の幅は **148点** で **2.26～5.88 px** でした。原稿から推定した幅に、線の細さや濃さに応じた補正を加えた値です。右の図ではこのパスだけを左へ15 px動かしました。赤は位置を示すための色です。

### How variable-width strokes work / 太い線と細い線をどう描き分けるか

1. **Locate the centerline.** Brightness and opacity estimate ink density. Thinning the ink reveals the centerline marked in green above. / **線の通り道を探す。** 明るさと透明度からインクの濃さを見積もり、黒い帯を細くして芯を取り出します。上図中央の緑がその芯です。
2. **Follow intersections.** At a branch, compare incoming and outgoing directions and widths. Prefer smooth continuations and keep uncertain branches separate. / **交差した線をたどる。** 枝分かれでは、入ってきた線と出ていく線の向きや太さを比べます。自然に続く組み合わせを優先し、判断が難しい枝は分けて残します。
3. **Measure width along the line.** The distance to each edge gives the local width, shown in orange. SVG fills the corrected outline. Each path uses one area-weighted opacity. Fine tips can become thicker. The center and widths are stored in `data-center` and `data-widths`. / **芯に沿って幅を測る。** 芯から縁までの距離を使って、その場所の線幅を見積もります。橙の短い横線が幅の例です。SVGでは補正後の太さに合わせて縁を作り、内側を塗ります。不透明度は線の各部分が占める面積に応じて平均し、一本に一つの値を使います。極端に細い毛先は原稿より太くなることがあります。中心の座標と幅も `data-center` と `data-widths` に残します。
4. **Keep fills separate.** Trace the boundary of solid areas such as hair or uniforms so moving one line need not leave a white gap. / **広い黒ベタは面で持つ。** 細い線を動かせても、髪や制服のベタに白いすき間ができては困ります。黒い面の境界も別にたどり、輪郭で塗りつぶせるようにします。

Only the visible shape survives in the image. Pen pressure and drawing order cannot be recovered. Zoom in to check intersections and broken lines for unwanted joins. / 画像から推定できるのは紙面に残った形です。元の筆圧や描き順は分かりません。交差部分やかすれが別の線につながっていないか、拡大して確認してください。

| Goal / やりたいこと | Layers and controls / 表示するレイヤーと操作 |
|---|---|
| Move a hair stroke in SVG / SVGで髪の線を動かす | In Inkscape, hide the full-size image and show the vector artwork. Hide outlines and fills, show pen strokes, then select and move a path. Edit its filled outline to change its width. / Inkscapeで「絵（原寸）」を隠し「絵（ベクター）」を表示。その中の「輪郭・黒ベタ」を隠して「ペン線」を表示し、パスを一つ選んで移動します。太さを変えるときは塗りの輪郭を編集します。 |
| Preserve solid fills in SVG / SVGでベタの形を保つ | In the vector artwork group, hide pen strokes and show outlines and fills. / 「絵（ベクター）」の中で「ペン線」を隠し「輪郭・黒ベタ」を表示します。 |
| Adjust lines in Clip Studio Paint / クリスタで線を調整する | Hide the full-size artwork. Show the editing underlay and vector pen layers, then select a stroke with the Object tool. / 原寸の絵を隠し、「編集用の下絵（抽出した線を除去）」と「編集用のペン線（ベクター）」を表示。オブジェクトツールで線を選びます。 |

### How does a fixed width change the same stroke? / 同じ線を一定の幅で描くと、どこが変わるか

The v1.0.0 comparison uses the same centerlines and opacity. The fixed-width version uses the median corrected width for each region. The variable-width version fills a contour built from local corrected widths. The scores reflect both the widths and the rendering methods. / 下のv1.0.0での比較では、同じ中心線と濃さを使いました。固定幅はその領域に書き出した補正後の線幅の中央値で線を引き、可変幅は場所ごとの補正後の太さに合わせて輪郭を作り、内側を塗っています。数値は描画方法を含む２通りの結果です。

![The same area in the original, fixed-width, variable-width and outline renderings / 同じ場所を原稿・固定幅・可変幅・輪郭の順に比較](assets/strokes.png)

| Three regions on one page / 同じ原稿の３領域 | Fixed-width ink IoU / 固定幅の黒画素IoU | Variable-width ink IoU / 可変幅の黒画素IoU | Change / 変化 |
|---|---:|---:|---:|
|A|46.495%|55.355%|+8.859 pp / +8.859ポイント|
|B|37.385%|44.749%|+7.363 pp / +7.363ポイント|
|C|44.815%|53.406%|+8.592 pp / +8.592ポイント|

We calculated changes from pixel counts before rounding to three decimal places. Subtracting the displayed values can give a difference of 0.001 percentage points. / 変化は画素数から直接計算し、最後に小数第３位まで丸めました。表の表示値を引いた結果とは最大0.001ポイント異なります。

In A, missed ink fell from 13,732 to 9,159 pixels, **4,573 fewer**. Extra ink fell from 15,481 to 15,004 pixels. In B, overlap improved, but the 95th percentile distance from original ink to output strokes rose slightly from 18.028 to 18.111 px. In C, extra ink increased from 6,918 to 7,050 pixels. / たとえばＡでは、原稿で黒いのに出力で白くなった画素が13,732から9,159へ、**4,573画素減りました**。逆に白い所へ黒がはみ出した画素も15,481から15,004に減りました。Ｂでは黒の重なりが増えた一方、原稿の黒から出力の線までの距離の95パーセンタイルは18.028 pxから18.111 pxへわずかに悪化しました。Ｃでは、白い所にはみ出した黒も6,918から7,050画素へ増えています。

Ink IoU divides the number of pixels black in both images by the number black in either. In all three regions the outline-only paths matched the original-size binary mask at luminance below 128. This metric does not measure tonal fidelity or ease of editing, or rank other products. / IoUは、両方が黒の画素数を、どちらかが黒の画素数で割った値です。輪郭専用パスは３領域で原寸・輝度128未満の二値マスクと一致しました。階調や編集のしやすさ、他製品との順位を示す値ではありません。[Methods in Japanese / 検証方法](docs/technical-paper-ja.md) ・ [English paper / 英語版論文](docs/technical-paper-en.md) ・ [Measurements / 実測データ](docs/vector-evidence.json) ・ [Measurement code / 測定コード](https://github.com/FURUYAN1234/clip-drop/blob/v1.0.4/scripts/measure_ink.py)

**Difficult pages.** Small or reversed lettering, open contours, signs, dense screentones and borders crossing artwork may cause missed or false detections or pull nearby strokes into outlines. Panel borders remain in the artwork. Reconstructed backgrounds are estimates. Always proofread the dialogue. / **苦手な原稿**　小さい文字、白抜き、開いた輪郭、看板、密な網点や絵に重なる枠では未検出や誤検出、輪郭への線の巻き込みがあります。コマ枠は絵に残ります。背景は推定で、原画の復元は保証できません。読み取った台詞は必ず校正してください。

## Updates / 更新の確認

Since v1.0.2, CLIP Drop has no outer launcher, `app-<version>` folders, `CheckUpdate.exe` or `active-version.txt`, and does not communicate over the network to check for updates on startup. For initial setup, extract the entire ZIP into a new empty folder, keep the `CLIP Drop` folder name unchanged and launch **CLIP Drop/CLIP Drop.exe** directly. / CLIP Drop は v1.0.2 以降、外側ランチャー、`app-版番号` フォルダー、`CheckUpdate.exe`、`active-version.txt` がなく、起動時に更新通信を行いません。初回は新しい空のフォルダーへすべて展開し、`CLIP Drop` フォルダー名を変えずに **CLIP Drop/CLIP Drop.exe** を直接起動します。

After connecting to OpenAI, choosing **更新を確認** checks official GitHub stable releases without sending your pages. If a newer stable release is available, after your confirmation CLIP Drop automatically downloads, verifies and extracts the update, closes the old app and launches the new app in the same location. Updates cannot run while a conversion is in progress. API keys are not saved or carried over, so reconnect to OpenAI after the new app starts. If you use MCP, restart MCP in your AI client after updating. / OpenAIに接続したあと「更新を確認」を押すと、原稿を送信せずに公式GitHubの安定版を照合します。新しい安定版があれば、確認のうえ自動で取得・検証・展開し、旧アプリを終了して新しい本体を同じ場所で起動します。変換中は更新できません。APIキーは保存・引き継ぎしないため、新しい本体の起動後に再接続してください。MCPを使っている場合は、更新後にAI側でMCPを再起動してください。

## Opening a .clip file / クリスタの .clip を受け取ったら

After connecting to OpenAI, drop a .clip file for local conversion. The project stays on your computer. All four files below are written to a new folder next to the original regardless of the image checkboxes. Clip Studio Paint is optional. / OpenAIに接続してから .clip をドロップすると、このPCで変換します。原稿を外部に送信することはありません。画像入力のチェック欄にかかわらず、SVG・PSD・PNGと変換レポートを原稿の隣の新しいフォルダーに保存します。クリスタが入っていないWindows PCでも使えます。

The Windows ZIP includes three test projects in `CLIP Drop/samples`. Drop **mixed.clip** to compare vector and raster lines in one drawing. Choose **マニュアル取得** to open the bundled PDF. / Windows版ZIPの `CLIP Drop/samples` に検証原稿が３点あります。**mixed.clip** をドロップすると、同じ絵の中でベクターとラスターの違いを確かめられます。「マニュアル取得」で同梱PDFを開けます。

### Output files / .clipからの出力

| File / 形式 | What you get / 内容 |
| --- | --- |
| SVG | Centerline paths from CLIP vector strokes and outline paths traced from raster layers. / ベクター層から作る中心線と、ラスター層からトレースする輪郭パス。 |
| PSD | Separate pixel layers for paper and artwork, with layer names, visibility and supported groups. Vector strokes are redrawn as pixels. / 用紙と絵を別々の画像レイヤーにし、レイヤー名・表示状態・対応するグループを引き継ぎます。ベクター線はピクセルとして描画します。 |
| PNG | The full-sized composite stored by Clip Studio Paint when available. / クリスタが保存した原寸合成画像があれば、その画素を使用します。 |
| TXT | Layer processing, fallbacks and approximation warnings. / 層ごとの処理と、代替処理・近似の記録。 |

### Converting strokes and pixels / .clipの線をどう変換するか

A cubic segment uses start and end positions $P_0,P_1$ and control points $C_0,C_1$. Stored cubic controls are used when available. For Clip Studio spline records the tangents are approximated from neighboring positions. / ３次ベジェ区間は端点 $P_0,P_1$ と制御点 $C_0,C_1$ で表します。３次ベジェレコードにある制御点はその座標を使い、クリスタのスプラインでは前後の点から接線を近似します。

$$
B(t)=(1-t)^3P_0+3(1-t)^2tC_0+3(1-t)t^2C_1+t^3P_1,\quad 0\le t\le1
$$

For a stroke with a stored radius $r$ and per-point width factors $w_i$, CLIP Drop exports one SVG stroke width $W=2r\,\sum_i w_i/n$. Pressure-shaped width and brush texture can look different. / 保存された半径を $r$、各点の幅係数を $w_i$ とし、SVGの線幅を $W=2r\,\sum_i w_i/n$ とします。可変線幅やブラシの質感には差が出ます。

For raster layers whose alpha spans 0–255, tracing uses the binary silhouette $M(x,y)=\mathbf{1}[\alpha(x,y)\ge128]$. VTracer fits closed vector paths to the pixel boundaries and color regions. / 透明度が0〜255のラスター層では $M(x,y)=\mathbf{1}[\alpha(x,y)\ge128]$ の輪郭を使います。VTracerでピクセルの境界と色の領域を閉じたパスに近似します。

### Results for three .clip samples / .clip検証原稿３点の結果

![The vector and raster source images, SVG renders, and PSD outputs / ベクター・ラスターそれぞれの元原稿、SVG描画、PSD書き出しの比較](assets/comparison.png)

These are results for three 1,600 × 1,200 CLIP files authored in CLIP STUDIO PAINT EX 4.1.4. Each file gave identical results across five runs of v1.0.0. The vector and raster pair has the same artwork. The mixed file adds vector shapes over the raster drawing. / クリスタEX 4.1.4で作った1,600 × 1,200原稿３件の結果です。v1.0.0の変換処理で各原稿を５回ずつ測定し、同じ結果を得ました。ベクター版とラスター版は同じ絵で、混在版にはベクターの図形を追加しました。

We rendered the SVG at the original dimensions. Ink pixels were defined as grayscale values below 128. For input ink set $A$ and output ink set $B$, the overlap is $|A\cap B|/|A\cup B|$. / SVGを原寸に描画し、グレースケール値128未満を線として、入力の領域 $A$ と出力の領域 $B$ の重なり $|A\cap B|/|A\cup B|$ を測りました。

| Sample / 原稿 | SVG ink IoU / 線の重なり | PNG composite mismatch / 異なる画素 |
| --- | ---: | ---: |
| Vector / ベクター | 92.2% | 0 |
| Raster / ラスター | 94.4% | 0 |
| Mixed / 混在 | 94.1% | 0 |

Photoshop 2026 opened the PSD exported from the vector sample with separate paper and artwork layers. CLIP STUDIO PAINT displayed editable points for both routes in the re-imported mixed SVG. / ベクター原稿のPSDをPhotoshop 2026で開き、用紙と線画を別レイヤーで確認しました。混在SVGをクリスタに読み戻し、両経路で制御点を選択できました。

In the mixed sample the PSD retained the paper, raster line art and rendered vector art as separate pixel layers. The empty source layer was omitted. / 混在原稿では元の用紙、ラスター線画、ベクター線画がPSDの別画像レイヤーとして残り、空レイヤー１枚は省かれました。

### Limits on .clip input / .clip入力の制約

CLIP Drop v1.0.4 accepts still .clip files up to 40 million pixels, 16,000 px per side and 250 layers. CLIP-specific brush texture, live effects, masks, text, frame borders, and animation have limited interchange. / v1.0.4の.clip入力は4,000万画素・長辺16,000px・250レイヤー以内の静止画が対象です。クリスタ固有のブラシ、効果、マスク、テキスト、コマ枠、アニメーションの編集互換には制限があります。

Illustrator can open the SVG. You can save as AI in Illustrator after opening the SVG. Converting a .clip creates SVG, PSD and PNG. / SVGをIllustratorで開いたあと、Illustratorから .ai として保存できます。.clip原稿からはSVG・PSD・PNGを書き出します。

The following notes describe reading existing .clip files. Image input also creates separate .clip documents using clipvec. / 以下の記載は既存.clipの読み込みについてです。画像入力時にはclipvecを利用して別の.clip文書も作成できます。

## How CLIP Drop handles files and how that relates to the Celsys EULA / CLIPファイルの扱いとセルシスの使用許諾契約

**What v1.0.4 does.** CLIP Drop is an unofficial Windows tool. It reads the saved `.clip` file on the user's computer, leaves the original intact, and creates SVG, PSD, PNG and a conversion report in a separate folder. The conversion runs entirely on the user's computer, independently of the Celsys application, libraries and license authentication. / **v1.0.4の動作。** CLIP Dropは非公式のWindows用ツールです。PC上の `.clip` を読み取り、原稿をそのまま残して、SVG・PSD・PNGと変換レポートを別フォルダーに保存します。変換はユーザーのPC内で完結し、セルシスのアプリ本体・ライブラリ・ライセンス認証から独立しています。 [Conversion code / 変換処理](https://github.com/FURUYAN1234/clip-drop/blob/main/conversion.py) · [Vector reader / ベクター線の読み取り](https://github.com/FURUYAN1234/clip-drop/blob/main/clip_vectors.py)

**Third-party libraries in v1.0.4.** CLIP Drop uses clipparse 0.2.0 to read layers and pixels from saved `.clip` files. The clipparse maintainers describe their format analysis as based on saved files. CLIP Drop uses the library's read API and creates a separate PSD with psdparse 0.13.0. / **v1.0.4で使う第三者ライブラリ。** 保存済みの `.clip` からレイヤーと画素を読む処理にclipparse 0.2.0を使います。clipparseの作者は、実際の保存ファイルを調べて形式を解析したと説明しています。CLIP Dropが呼ぶのは読み取り用のAPIで、PSDはpsdparse 0.13.0を使って別ファイルとして作成します。 [clipparse 0.2.0](https://pypi.org/project/clipparse/0.2.0/) · [psdparse 0.13.0](https://pypi.org/project/psdparse/0.13.0/) · [Conversion code / 変換コード](https://github.com/FURUYAN1234/clip-drop/blob/main/conversion.py)

**Vector stroke reader.** CLIP Drop's Python reader uses the public clipfile-rs documentation to interpret the saved stroke data. The Windows ZIP ships the Python implementation. clipfile-rs serves as a reference. / **ベクター線の読み取り。** 保存されたペンの軌跡や制御点を読む処理は、clipfile-rsの公開資料を参照し、CLIP Drop側でPythonに実装しています。Windows版ZIPに入っているのは、このPython実装です。 [clipfile-rs](https://github.com/Aodaruma/clipfile-rs) · [Vector reader / ベクター線の読み取りコード](https://github.com/FURUYAN1234/clip-drop/blob/main/clip_vectors.py)

**What the MIT license covers.** The clipparse and psdparse authors grant permission to use and redistribute their software under the MIT license, including its requirement to preserve the copyright and permission notices. The Windows ZIP includes both libraries' notices. Whether Celsys's product agreement applies to a particular use, and what rights apply to the artwork and its assets, are separate questions. / **MITライセンスの範囲。** clipparseとpsdparseの作者は、著作権表示と許諾文の保持を条件に、それぞれのライブラリの利用・再配布をMITライセンスで許諾しています。Windows版ZIPには両方の著作権表示と許諾文を同梱しています。セルシスの製品使用許諾契約の適用や、原稿・素材の利用条件は別に確認が必要です。 [MIT license / MITライセンス原文](https://opensource.org/license/mit)

**What the published EULA says.** Section 1(1) defines the Product to include CLIP STUDIO PAINT, CLIP STUDIO, and materials, samples, documentation and updates supplied with the software or by Celsys as described there. Section 5(4) prohibits modifying included programs and analyzing the Product by methods such as reverse engineering. Sections 5(5) and 5(10) address providing third parties with the Product or its functions over a network and disabling technical restrictions on the Product. We found no provision in the published text that expressly prohibits reading a user-created project file and converting it locally as described above. This is our reading of the published text and implementation as of November 27, 2026. Celsys's position on this tool has not been verified. / **公開契約の記載。** 第1条(1)の「本製品」にはCLIP STUDIO PAINTとCLIP STUDIOのほか、同条に定める付属素材、サンプル、資料、更新データなども含まれます。第5条(4)は、本製品に含まれるプログラムの改変や、リバースエンジニアリングなどによる本製品の解析を禁止しています。第5条(5)は製品やその機能のネットワーク経由での第三者提供、第5条(10)は製品の技術的な制限の解除などに関する条項です。ユーザーが作成した原稿を読み取り、PC内で別形式に変換する上記の処理を明示的に禁じる規定は確認できませんでした。2026年11月27日時点の公開契約と実装を照合した見解で、CLIP Dropに対するセルシスの個別見解は未確認です。 [Celsys EULA / セルシス製品使用許諾契約書](https://www.celsys.com/information/csp/)

**Copyright and artwork permissions.** Article 10(3) of Japan's Copyright Act excludes programming languages, conventions governing their use and algorithms from the scope of a program's copyright protection. It does not resolve how a particular file format or license agreement should be treated. Article 30-4 can apply to the use of a program for investigation and analysis, subject to the statutory conditions. Contract compliance is a separate question. For artwork containing Celsys-provided materials, EULA section 12(2) restricts distributing the materials separately or distributing artwork in a form from which the materials can clearly be extracted. Before sharing layered output, check the applicable permissions for the artwork and any assets it contains. / **著作権法と原稿内の素材。** 著作権法第10条第3項は、プログラム言語、その用法に関する規約、解法をプログラムの著作権保護の範囲から除いています。個別のファイル形式や使用許諾契約の扱いは、この条項だけでは判断できません。第30条の4は、法定の条件を満たす場合にプログラムの調査・解析目的の利用にも適用され得ます。使用許諾契約への適合は別に判断する必要があります。また、契約第12条第2項は、セルシスが提供する「本素材」を分離して配布することや、作品から明らかに抽出できる状態で作品を配布することなどを制限しています。レイヤー付きの出力を共有する前に、原稿や素材に適用される利用条件を確認してください。 [Article 10 / 著作権法第10条](https://laws.e-gov.go.jp/law/345AC0000000048#Mp-At_10) · [Article 30-4 / 著作権法第30条の4](https://laws.e-gov.go.jp/law/345AC0000000048#Mp-At_30_4) · [Agency for Cultural Affairs / 文化庁の解説](https://www.bunka.go.jp/seisaku/chosakuken/hokaisei/h30_hokaisei/)

**Removal requests.** If Celsys submits a formal removal request, we will verify its scope and reasons and suspend public access to the affected content. / **削除要請への対応。** セルシスから正式な削除要請を受けた場合は、対象と理由を確認のうえ、該当する内容の公開を停止します。

## License / ライセンス

CLIP Drop’s own code is available under the [MIT License / MITライセンス](LICENSE). Third-party components retain their respective licenses. / CLIP Drop本体のコードにはMITライセンスを適用します。第三者製のライブラリや同梱物にはそれぞれの利用条件が適用されます。

## Credits / 参照

Image input uses STEP4, clipvec, ag-psd, VTracer, resvg and pi-heif. [Licenses / ライセンス](licenses) · [clipvec provenance / clipvecの出典](https://github.com/FURUYAN1234/clip-drop/blob/v1.0.4/step4/clipvec/UPSTREAM.md). The HEIF decoder includes LGPL libraries in separate DLLs. See the runtime notices and source links in licenses/pi-heif in the Windows package. Users may replace the LGPL libraries with compatible modified builds. / 画像入力にはSTEP4、clipvec、ag-psd、VTracer、resvg、pi-heifを使います。HEIFデコーダーはLGPLのライブラリを独立したDLLとして同梱しています。Windows版の licenses/pi-heif に利用条件とソースへのリンクがあります。互換性のある改変版に差し替えられます。

The CLIP vector layout follows the documented [clipfile-rs](https://github.com/Aodaruma/clipfile-rs) work. Layers and PSD output use [clipparse](https://github.com/wamsoft/clipparse) and [psdparse](https://github.com/wamsoft/psdparse). / CLIPのベクター形式はclipfile-rsの公開資料を参照し、画素読込とPSD出力にclipparseとpsdparseを使っています。

## Related apps and workflows / 関連アプリ・ワークフロー

| Name / 名称 | Source / ソース | Article / 紹介記事 |
| --- | --- | --- |
| Super FURU AI 4-koma System | [GitHub](https://github.com/FURUYAN1234/nano-banana-pro) | [note](https://note.com/happy_duck780/n/ndf063558c1f5) |
| AI Story Maker | [GitHub](https://github.com/FURUYAN1234/story-maker) | [note](https://note.com/happy_duck780/n/nd3d972922868) |
| AI Character Sheet Maker | [GitHub](https://github.com/FURUYAN1234/character-sheet-maker) | [note](https://note.com/happy_duck780/n/neccbebd7d957) |
| AI Manga Translation Tool / AI漫画翻訳ツール | [GitHub](https://github.com/FURUYAN1234/comic-translation) | [note](https://note.com/happy_duck780/n/ne462dfc55ec8) |
| PanoForge | [GitHub](https://github.com/FURUYAN1234/panoforge) | [note](https://note.com/happy_duck780/n/nb53b121fef88) |
| AI Voice Comic Maker | [GitHub](https://github.com/FURUYAN1234/ai-voice-comic-maker) | [note](https://note.com/happy_duck780/n/ndc6533c1512f) |
| Story Buzz Maker / 物語バズメーカー | [GitHub](https://github.com/FURUYAN1234/viral-radar) | [note](https://note.com/happy_duck780/n/ncc593101d77f) |
| Narrated Video Maker / ナレーション動画メーカー | [GitHub](https://github.com/FURUYAN1234/gemini-narration-studio) | [note](https://note.com/happy_duck780/n/n97d49c1c98b1) |
| FURU Animation Studio · Animate manga / 漫画のアニメ制作 | [GitHub](https://github.com/FURUYAN1234/furu-animation-studio) | [note](https://note.com/happy_duck780/n/nf9a11835069c) |
| FURU Voice Lens · Two-model speaker comparison / 2モデルによる声紋照合 | [GitHub](https://github.com/FURUYAN1234/furu-voice-lens) | [Guide on note / noteの解説](https://note.com/happy_duck780/n/n500688eb2cb5) |
| AI Image Bridge | [GitHub](https://github.com/FURUYAN1234/ai-image-bridge) | [note](https://note.com/happy_duck780/n/n6747a089fce7) |
| AI Tracer Nazori-kun / AIトレーサー なぞり君 | [GitHub](https://github.com/FURUYAN1234/ai-tracer-nazori-kun) | [note](https://note.com/happy_duck780/n/n75301de9493a) |
| MiniMax H3 Video | [GitHub](https://github.com/FURUYAN1234/comfyui-h3-workflows) | [note](https://note.com/happy_duck780/n/n15e732b3147b) |
| MiniMax H3 MV | [GitHub](https://github.com/FURUYAN1234/comfyui-h3-workflows) | [note](https://note.com/happy_duck780/n/ne8a84cb6db37) |
| KomaOrbit | [GitHub](https://github.com/FURUYAN1234/comfyui-h3-workflows) | [note](https://note.com/happy_duck780/n/n3f68482d5edd) |
| AnimeSharp Long Video Upscaler / 長尺動画AnimeSharpアップスケーラー | [GitHub](https://github.com/FURUYAN1234/comfyui-long-video-upscaler) | [note](https://note.com/happy_duck780/n/n0f190160e307) |
| Automatic Japanese Music Composition / 日本語おまかせ作曲 | [GitHub](https://github.com/FURUYAN1234/ComfyUI-YuE2-Japanese) | [note](https://note.com/happy_duck780/n/n57df44cf7fd2) |
| Automatic Japanese Narration / 日本語おまかせナレーション | [GitHub](https://github.com/FURUYAN1234/ComfyUI-Local-Narration-Japanese) | [note](https://note.com/happy_duck780/n/nda7ed302d544) |
| MangaScreen JP | [GitHub](https://github.com/FURUYAN1234/ComfyUI-MangaScreen-JP) | [note](https://note.com/happy_duck780/n/n5c89a250fb82) |
| Local Handoff MCP | [GitHub](https://github.com/FURUYAN1234/local-handoff-mcp) | [note](https://note.com/happy_duck780/n/n806c7bc6de94) |
| AI Usage · Remaining quota / 残量 | [GitHub](https://github.com/FURUYAN1234/codex-usage-overlay) | [note](https://note.com/happy_duck780/n/n75393114c6c7) |

[Suite overview / アプリ・ワークフロー総合案内](https://note.com/happy_duck780/n/nbdf826604ce7)

[GitHub repository / GitHubリポジトリ](https://github.com/FURUYAN1234/clip-drop)

### FURU Terminal Tidy · Organize Windows helper consoles / Windowsの補助窓を整理

Keep quiet helper consoles in the notification area while jobs continue. / 実行中の処理を止めずに、静かな補助窓を通知領域に収納できます。

[GitHub](https://github.com/FURUYAN1234/furu-terminal-tidy) · [Guide and experiment / 使い方と実験](https://note.com/happy_duck780/n/n77bd4ec04e70)
