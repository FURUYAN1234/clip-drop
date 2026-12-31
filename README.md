# CLIP Drop v1.0.0 ｜ 統合した漫画から吹き出しと台詞を分離

**絵と台詞が一枚になった原稿でも、吹き出しを動かし、文字を打ち直せます。** Windows用の正式版です。コマ枠が入ったPNGやスキャン画像も、元の制作データや台本なしで扱えます。白地の吹き出しが主な対象です。変換の前にOpenAIへの接続が必要です。

Drop flattened manga pages to separate speech balloons, lettering and art. Choose TIFF, SVG, PSD and CLIP independently. Connect OpenAI before converting. Existing .clip conversion still writes SVG, PSD and PNG on this computer after that connection. MCP can queue image conversion after you confirm sending in the app.

[**Windows版ZIPをダウンロード**](https://github.com/FURUYAN1234/clip-drop/releases/download/v1.0.0/CLIP-Drop-v1.0.0-win-x64.zip) ・ [操作・API導入マニュアル（PDF）](https://furuyan1234.github.io/clip-drop/docs/CLIP-Drop-manual.pdf) ・ [正式版の更新内容](docs/v1.0.0.md)

![同一範囲の比較。左は入力、中央は吹き出しを隠して背景を補完した絵、右はSVGの吹き出しを移動した結果](assets/balloons.png)

[![YouTubeで使い方を見る。統合した漫画から吹き出しを分離し、ペン線をベクターにする（4分35秒）](assets/youtube.png)](https://youtu.be/eiG-JdE_9UU)

[1分44秒からベクター変換の仕組みを見る](https://youtu.be/eiG-JdE_9UU?t=104) ・ [2分59秒から髪の線を一本だけ動かす](https://youtu.be/eiG-JdE_9UU?t=179)

### どの形式を選ぶ？

|目的|チェックする形式|編集するとき|
|---|---|---|
|Photoshopで台詞を直す|PSD|フキダシのグループを開き「印刷字形」を隠し「編集用台詞（文字）」を表示。文字ツールで修正します。|
|クリスタで仕上げる|CLIP|同じ番号の形と台詞を選択して移動。元の字形と編集用文字を切り替えます。形は画像層、元の字形と絵のペン線はベクター層です。|
|吹き出しを移動、線を調整|SVG|フキダシごとのグループと文字、輪郭・ペン線のパス、原寸の絵を保持。最初は画像と印刷字形を表示します。|
|入力画像の控えを残す|TIFF|向きを補正した原寸の統合画像です。TIFFだけを選んだときは原稿を送信しません。接続は必要です。|

### 最初の１ページ

1. Windows版ZIPを別フォルダーへすべて展開し、**一番上の CLIP Drop.exe** を起動します。バッチやPythonの準備はいりません。
2. 初回はAPIキーの窓が開きます。OpenAIのキーを貼り、必要なモデルが一覧で確認できると窓だけが閉じます。接続するまで変換の操作は使えません。「APIキー設定…」から開き直し、キーを入れ直せます。
3. 保存形式を１つ以上選び、原稿を枠にドロップします。複数枚でも順に変換します。
4. 「結果フォルダーを開く」を押します。原稿の隣に「原稿名 - CLIP Drop」ができ、同名なら連番になります。SVG・PSD・CLIPのいずれかを選ぶと、report.json で寸法と吹き出し数を確認できます。TIFFだけを選んだときは、概要のみを記録します。

![正式版のWindows画面と保存形式のチェック欄](assets/app-screen.png)

**入力**　PNG、JPEG／JFIF、TIFF、GIF、WebP、BMP、AVIF、HEIC／HEIF、PSDの合成画像。アニメは先頭のみ、複数ページTIFFは100ページまで。512MiB、長辺16,384px、1億500万画素が上限。レイヤー形式は3,200万画素、CLIPを含むときは長辺8,192px・1,600万画素以内に縮小します。CLIPの吹き出しは32個までです。TIFFは８ビット出力です。12ビット、白黒反転16ビット、32ビット整数・浮動小数点などの特殊なTIFFは８ビットへ変換してから投入してください。元ファイルは保管してください。

### OpenAIへの接続

画像から吹き出しを分ける変換は、OpenAI接続のあとだけ使えます。台詞の読み取りと、隠れた背景の描き足しに使います。キー入力窓は必要なモデルを一覧で確認すると自動で閉じます。キーを入れ直すときは「APIキー再設定…」を押します。

SVG・PSD・CLIPを含む変換では、候補画像と背景補完用の縮小ページ・マスクをOpenAIへ送り、料金が発生します。権利と外部送信の可否を確認してください。TIFFだけの保存と既存.clipの変換では原稿を送りませんが、接続は必要です。[日本語の導入・料金ガイド](docs/api-setup-ja.md) ・ [English setup and privacy](docs/api-setup-en.md)

![吹き出しの検出、OpenAIでの台詞判定と背景補完、保存までの流れ](assets/steps.png)

### MCPで画像を変換する

通常起動の画面と、stdioのMCPを併用します。MCPで扱えるのは、画像入力のOpenAI分離だけです。既存の.clip変換とTIFFだけの保存は対象外です。APIキーはMCPに渡しません。

1. 一番上の CLIP Drop.exe を起動し、OpenAIに接続します。
2. 利用するAIのMCP設定に、次のstdioサーバーを登録します。パスは展開先に合わせて置き換えます。`C:/Manga` は、あらかじめ作った専用フォルダーの絶対パスです。

```json
{
  "command": "node",
  "args": ["C:/Tools/CLIP Drop/app-1.0.0/mcp/server.mjs", "--folder", "C:/Manga"]
}
```

`command` は Node.js 22以降の `node`、または同梱の `C:/Tools/CLIP Drop/app-1.0.0/_internal/node.exe` です。`--folder` には、変換する画像を置く既存フォルダーを指定します。

3. CLIP Dropの画面で「MCP接続」を押します。
4. ５分以内に、同じAIから引数なしで `clip_drop_status` を呼び、接続済みであることを確認します。
5. `clip_drop_convert` に、フォルダー直下の画像ファイル名だけ（例 `page.png`）と、`formats` を渡します。`formats` は小文字の `tiff` / `svg` / `psd` / `clip` を１個以上含む配列です。TIFF単独は指定できません。
6. アプリ画面で送信を許可するとキューに入ります。完了後、`clip_drop_status` で直近の結果を確認します。
7. 使い終わったら「MCP切断」で解除します。

`clip_drop_status` は接続状態、変換状態、直近の結果を返します。フォルダー外のパスや、ファイル名以外の指定は受け付けません。

登録したサーバーは起動時に有効な版を読みます。更新後はAI側でMCPを再起動してください。登録先の旧フォルダーを削除する場合は、先に設定の app-1.0.0 を新しいフォルダー名に変えます。

### 変換精度をどこまで確認したか

[Super FURU AI 4-koma SystemのSTEP4](https://github.com/FURUYAN1234/nano-banana-pro/tree/eb5c26fe)から、領域検出、ベクター化、PSD・CLIP出力を移植しました。明るさを変えて白い領域を探し、細くつながった吹き出しは内部に二つの起点があれば分割します。OpenAIの背景編集は選択領域の内側だけに合成し、外の画素を照合します。

[検証用の一枚絵](https://github.com/FURUYAN1234/nano-banana-pro/blob/eb5c26fe/docs/assets/furu-manga-production/page-1.png)は2240×3168pxです。右下のつながった２個を含む14個を分離しました。Photoshop 2026で文字14件を認識し、１件をテスト用の文字へ書き換えました。CLIP STUDIO PAINT EX 4.1.4でも原稿を開きました。これは１ページの実例です。

![CLIP STUDIO PAINT EXで開いた検証原稿。右は台詞と字形を分けたレイヤー欄](assets/clip-studio.png)

## 一枚の漫画から、髪の線を一本だけ動かす

手と髪のすき間を少し詰めたい。統合した画像のままでは、髪を囲んだときに隣の線まで拾ってしまいます。CLIP Dropは、吹き出しを分離したあとの絵から、**一本ずつ選べるペン線**と、**黒い面の形を保つ輪郭**を別々に作ります。

![実際のSVGで選択した髪の線、中心と幅の拡大、左へ15px動かした結果](assets/pen-edit.png)

左の赤い線が、書き出したSVGから選んだ一本です。SVGに記録した描画用の幅は **148点** で **2.26～5.88 px** でした。原稿から推定した幅に、線の細さや濃さに応じた補正を加えた値です。右の図ではこのパスだけを左へ15 px動かしました。赤は位置を示すための色です。

### 太い線と細い線をどう描き分けるか

1. **線の通り道を探す。** 明るさと透明度からインクの濃さを見積もり、黒い帯を細くして芯を取り出します。上図中央の緑がその芯です。
2. **交差した線をたどる。** 枝分かれでは、入ってきた線と出ていく線の向きや太さを比べます。自然に続く組み合わせを優先し、判断が難しい枝は分けて残します。
3. **芯に沿って幅を測る。** 芯から縁までの距離を使って、その場所の線幅を見積もります。橙の短い横線が幅の例です。SVGでは補正後の太さに合わせて縁を作り、内側を塗ります。不透明度は線の各部分が占める面積に応じて平均し、一本に一つの値を使います。極端に細い毛先は原稿より太くなることがあります。中心の座標と幅も `data-center` と `data-widths` に残します。
4. **広い黒ベタは面で持つ。** 細い線を動かせても、髪や制服のベタに白いすき間ができては困ります。黒い面の境界も別にたどり、輪郭で塗りつぶせるようにします。

画像から推定できるのは紙面に残った形です。元の筆圧や描き順は分かりません。交差部分やかすれが別の線につながっていないか、拡大して確認してください。

|やりたいこと|表示するレイヤーと操作|
|---|---|
|SVGで髪の線を動かす|Inkscapeで「絵（原寸）」を隠し「絵（ベクター）」を表示。その中の「輪郭・黒ベタ」を隠して「ペン線」を表示し、パスを一つ選んで移動します。太さを変えるときは塗りの輪郭を編集します。|
|SVGでベタの形を保つ|「絵（ベクター）」の中で「ペン線」を隠し「輪郭・黒ベタ」を表示します。|
|クリスタで線を調整する|原寸の絵を隠し、「編集用の下絵（抽出した線を除去）」と「編集用のペン線（ベクター）」を表示。オブジェクトツールで線を選びます。|

### 同じ線を一定の幅で描くと、どこが変わるか

下の比較では、同じ中心線と濃さを使いました。固定幅はその領域に書き出した補正後の線幅の中央値で線を引き、可変幅は場所ごとの補正後の太さに合わせて輪郭を作り、内側を塗っています。数値は描画方法を含む２通りの結果です。

![同じ場所を原稿・固定幅・可変幅・輪郭の順に比較](assets/strokes.png)

|同じ原稿の３領域|固定幅の黒画素IoU|可変幅の黒画素IoU|変化|
|---|---:|---:|---:|
|A|46.495%|55.355%|+8.859ポイント|
|B|37.385%|44.749%|+7.363ポイント|
|C|44.815%|53.406%|+8.592ポイント|

変化は画素数から直接計算し、最後に小数第３位まで丸めました。表の表示値を引いた結果とは最大0.001ポイント異なります。

たとえばＡでは、原稿で黒いのに出力で白くなった画素が13,732から9,159へ、**4,573画素減りました**。逆に白い所へ黒がはみ出した画素も15,481から15,004に減りました。Ｂでは黒の重なりが増えた一方、原稿の黒から出力の線までの距離の95パーセンタイルは18.028 pxから18.111 pxへわずかに悪化しました。Ｃでは、白い所にはみ出した黒も6,918から7,050画素へ増えています。

IoUは、両方が黒の画素数を、どちらかが黒の画素数で割った値です。輪郭専用パスは３領域で原寸・輝度128未満の二値マスクと一致しました。階調や編集のしやすさ、他製品との順位を示す値ではありません。[検証方法](docs/technical-paper-ja.md) ・ [English paper](docs/technical-paper-en.md) ・ [実測データ](docs/vector-evidence.json) ・ [測定コード](scripts/measure_ink.py)

**苦手な原稿**　小さい文字、白抜き、開いた輪郭、看板、密な網点や絵に重なる枠では未検出や誤検出、輪郭への線の巻き込みがあります。コマ枠は絵に残ります。背景は推定で、原画の復元は保証できません。読み取った台詞は必ず校正してください。

## 既存の.clipを変換する場合 ／ Original .clip workflow



Drop a .clip file on Windows to extract editable SVG paths from its stored vector strokes. CLIP Drop also traces raster layers into outline paths, and saves a layered PSD and a reference PNG in the same conversion. / クリスタの原稿（.clip）をドロップすると、ベクターレイヤーに保存された線を編集できるSVGパスとして取り出せます。ラスター層の輪郭もSVGに加え、レイヤー付きPSDと照合用PNGを同時に保存します。

<p>
  <a href="https://github.com/FURUYAN1234/clip-drop/archive/refs/heads/main.zip"><img src="assets/buttons/download-source.svg" alt="Download the source ZIP / ソースZIPを取得" width="260"></a>
  <a href="https://furuyan1234.github.io/clip-drop/"><img src="assets/buttons/download-stable.svg" alt="Get the Windows app / 正式版を入手" width="260"></a>
  <a href="https://note.com/happy_duck780/n/n8a38199a75db"><img src="assets/buttons/read-note.png" alt="Read the note introduction / noteで紹介記事を読む" width="260"></a>
</p>

<a href="https://furuyan1234.github.io/clip-drop/docs/CLIP-Drop-manual.pdf"><img src="assets/buttons/get-manual-pdf.png" alt="Get the PDF manual / マニュアルを取得（PDF）" width="260"></a>

[Watch a conversion / 実際の変換を見る](https://youtu.be/R_xONDHl3Jo) · [Download the three test projects / 検証原稿３点を入手](https://github.com/FURUYAN1234/clip-drop/releases/download/v0.1.0/CLIP-Drop-v0.1.0-samples.zip)

**Existing .clip files.** This may help when you receive a .clip file on a Windows computer without Clip Studio Paint. Converter tests cover three line-art samples. / **既存の.clip用です。** クリスタのないWindows PCで .clip を受け取ったとき、中身の確認や別アプリでの作業に使えるかもしれません。変換は線画３原稿で検証しました。

[v1.0.0 release notes / v1.0.0 更新履歴](https://github.com/FURUYAN1234/clip-drop/releases/tag/v1.0.0) · [Git tags / タグ一覧](https://github.com/FURUYAN1234/clip-drop/tags)

## Startup updates / 起動時の自動更新

v0.1.2の起動用EXEはベータ版も探します。正式版の更新だけを受け取るには新しいZIPを別フォルダーへ展開し、一番上のEXEから起動します。旧版の変換本体はそのまま残せます。

Extract the entire v1.0.0 package once. Start the top-level CLIP Drop.exe. It checks GitHub for newer releases, excluding beta builds, while the converter runs. It verifies the archive and payload hashes and switches versions on the next launch. Use 更新を確認 to look for a newer stable release and apply it if you choose. The update check never sends drawings. Previous versions remain on disk. Create an empty disable-auto-update.txt beside the launcher to opt out, and remove it to resume.

最初に v1.0.0 のフォルダーを丸ごと展開します。一番上の CLIP Drop.exe から起動すると、変換を始めながら GitHub で新版を確認します。今回の起動用EXEではベータ版を除きます。配布ZIPと展開したファイルの SHA-256 を照合し、次回の起動から新版を使います。「更新を確認」では新しい正式版を探し、任意で適用できます。反映は次回起動です。更新確認で原稿は送信しません。旧版も残ります。更新を止めたいときは起動ファイルの隣に空の disable-auto-update.txt を作ります。再開時はこのファイルを取り除いてください。

## Get started / 使い方

1. Download and extract the [source ZIP / ソースZIP](https://github.com/FURUYAN1234/clip-drop/archive/refs/heads/main.zip). In the extracted folder, open `releases/CLIP-Drop-v1.0.0-win-x64.zip` and extract its entire contents into a new folder. / ソースZIPを取得して展開します。展開先の `releases/CLIP-Drop-v1.0.0-win-x64.zip` を開き、中身を新しいフォルダーへすべて展開します。
2. Run **CLIP Drop.exe**, connect OpenAI, then drop one or more .clip files in the window. You can also use the file picker. / **CLIP Drop.exe** を起動し、OpenAIに接続してから .clip を枠へドロップします。ファイル選択にも対応しています。
3. Open the result folder next to the original. The app adds a number when the output name already exists. / 元原稿の隣にできる結果フォルダーを開きます。同名の結果がある場合は連番を付けます。

The included PDF opens from **マニュアル取得** in the app. The ZIP also includes the three test projects in its samples folder. / アプリの「マニュアル取得」から同梱PDFを開けます。配布ZIPのsamplesフォルダーには検証原稿３点を収めています。

Existing .clip files are converted on this computer after OpenAI is connected. The conversion does not send the project. It reads your source project and puts the exported files in a separate folder. / .clip入力の変換は、OpenAI接続のあとこのPCで行います。原稿は送信しません。原稿を読み取り、書き出しは別フォルダーに保存します。

![CLIP Drop v0.1.0 running on Windows, showing the .clip drop area / Windowsで起動したCLIP Drop v0.1.0のドロップ画面](assets/legacy-screen.png)

The original drop-to-convert screen. In v0.1.1, the manual button is in the upper right. / 初版のドロップ画面です。v0.1.1では右上から操作マニュアルを開けます。

## Existing .clip input / 既存.clipからの出力

| File / 形式 | What you get / 内容 |
| --- | --- |
| SVG | Centerline paths from CLIP vector strokes and outline paths traced from raster layers. / ベクター層から作る中心線と、ラスター層からトレースする輪郭パス。 |
| PSD | Separate pixel layers for paper and artwork, with layer names, visibility and supported groups. Vector strokes are redrawn as pixels. / 用紙と絵を別々の画像レイヤーにし、レイヤー名・表示状態・対応するグループを引き継ぎます。ベクター線はピクセルとして描画します。 |
| PNG | The full-sized composite stored by Clip Studio Paint when available. / クリスタが保存した原寸合成画像があれば、その画素を使用します。 |
| TXT | Layer processing, fallbacks and approximation warnings. / 層ごとの処理と、代替処理・近似の記録。 |

## Conversion / 変換の仕組み

Technical papers in Google Docs / 日英技術論文

[日本語](https://docs.google.com/document/d/1eLC6hea-XPE8cK4vGVkaEVGPsWmY5HNjGVvHz6ArfVs/edit) · [English](https://docs.google.com/document/d/1RPXuJuqT8KXVtLmCRAsfeOj8eGOYv85a47nrpN44DEM/edit)

A cubic segment uses start and end positions $P_0,P_1$ and control points $C_0,C_1$. Stored cubic controls are used when available. For Clip Studio spline records the tangents are approximated from neighboring positions. / ３次ベジェ区間は端点 $P_0,P_1$ と制御点 $C_0,C_1$ で表します。３次ベジェレコードにある制御点はその座標を使い、クリスタのスプラインでは前後の点から接線を近似します。

$$
B(t)=(1-t)^3P_0+3(1-t)^2tC_0+3(1-t)t^2C_1+t^3P_1,\quad 0\le t\le1
$$

For a stroke with a stored radius $r$ and per-point width factors $w_i$, the prototype exports one SVG stroke width $W=2r\,\sum_i w_i/n$. Pressure-shaped width and brush texture can look different. / 保存された半径を $r$、各点の幅係数を $w_i$ とし、SVGの線幅を $W=2r\,\sum_i w_i/n$ とします。可変線幅やブラシの質感には差が出ます。

For raster layers whose alpha spans 0–255, tracing uses the binary silhouette $M(x,y)=\mathbf{1}[\alpha(x,y)\ge128]$. VTracer fits closed vector paths to the pixel boundaries and color regions. / 透明度が0〜255のラスター層では $M(x,y)=\mathbf{1}[\alpha(x,y)\ge128]$ の輪郭を使います。VTracerでピクセルの境界と色の領域を閉じたパスに近似します。

## Verification / 検証

![The vector and raster source images, SVG renders, and PSD outputs / ベクター・ラスターそれぞれの元原稿、SVG描画、PSD書き出しの比較](assets/comparison.png)

These are results for three 1,600 × 1,200 CLIP files authored in CLIP STUDIO PAINT EX 4.1.4. The pair has the same artwork. The mixed file adds vector shapes over the raster drawing. / クリスタEX 4.1.4で作った1,600 × 1,200原稿３件の結果です。ベクター版とラスター版は同じ絵で、混在版にはベクターの図形を追加しました。

We rendered the SVG at the original dimensions. Ink pixels were defined as grayscale values below 128. For input ink set $A$ and output ink set $B$, the overlap is $|A\cap B|/|A\cup B|$. / SVGを原寸に描画し、グレースケール値128未満を線として、入力の領域 $A$ と出力の領域 $B$ の重なり $|A\cap B|/|A\cup B|$ を測りました。

| Sample / 原稿 | SVG ink IoU / 線の重なり | PNG composite mismatch / 異なる画素 |
| --- | ---: | ---: |
| Vector / ベクター | 92.2% | 0 |
| Raster / ラスター | 94.5% | 0 |
| Mixed / 混在 | 94.1% | 0 |

Photoshop 2026 opened the PSD exported from the vector sample with separate paper and artwork layers. CLIP STUDIO PAINT displayed editable points for both routes in the re-imported mixed SVG. / ベクター原稿のPSDをPhotoshop 2026で開き、用紙と線画を別レイヤーで確認しました。混在SVGをクリスタに読み戻し、両経路で制御点を選択できました。

In the mixed sample the PSD retained the paper, raster line art and rendered vector art as separate pixel layers. The empty source layer was omitted. / 混在原稿では元の用紙、ラスター線画、ベクター線画がPSDの別画像レイヤーとして残り、空レイヤー１枚は省かれました。

## Limits / 制約

This first release focuses on still artwork within 24 million pixels and 250 layers. CLIP-specific brush texture, live effects, masks, text, frame borders, and animation have limited interchange. / 初版は2,400万画素・250レイヤー以内の静止画が対象です。クリスタ固有のブラシ、効果、マスク、テキスト、コマ枠、アニメーションの編集互換には制限があります。

Illustrator can open the SVG. You can save as AI in Illustrator after opening the SVG. This version exports SVG, PSD and PNG. / SVGをIllustratorで開いたあと、Illustratorから .ai として保存できます。この版はSVG・PSD・PNGを書き出します。

The following notes describe reading existing .clip files. The new image path also creates separate .clip documents using clipvec. / 以下の記載は既存.clipの読み込みについてです。画像入力時にはclipvecを利用して別の.clip文書も作成できます。

## How CLIP Drop handles files and how that relates to the Celsys EULA / CLIPファイルの扱いとセルシスの使用許諾契約

**What v1.0.0 does.** CLIP Drop is an unofficial Windows tool. It reads the saved `.clip` file on the user's computer, leaves the original intact, and creates SVG, PSD, PNG and a conversion report in a separate folder. The conversion runs entirely on the user's computer, independently of the Celsys application, libraries and license authentication. / **v1.0.0の動作。** CLIP Dropは非公式のWindows用ツールです。PC上の `.clip` を読み取り、原稿をそのまま残して、SVG・PSD・PNGと変換レポートを別フォルダーに保存します。変換はユーザーのPC内で完結し、セルシスのアプリ本体・ライブラリ・ライセンス認証から独立しています。 [Conversion code / 変換処理](https://github.com/FURUYAN1234/clip-drop/blob/v1.0.0/conversion.py) · [Vector reader / ベクター線の読み取り](https://github.com/FURUYAN1234/clip-drop/blob/v1.0.0/clip_vectors.py)

**Third-party libraries in v1.0.0.** CLIP Drop uses clipparse 0.2.0 to read layers and pixels from saved `.clip` files. The clipparse maintainers describe their format analysis as based on saved files. CLIP Drop uses the library's read API and creates a separate PSD with psdparse 0.13.0. / **v1.0.0で使う第三者ライブラリ。** 保存済みの `.clip` からレイヤーと画素を読む処理にclipparse 0.2.0を使います。clipparseの作者は、実際の保存ファイルを調べて形式を解析したと説明しています。CLIP Dropが呼ぶのは読み取り用のAPIで、PSDはpsdparse 0.13.0を使って別ファイルとして作成します。 [clipparse 0.2.0](https://pypi.org/project/clipparse/0.2.0/) · [psdparse 0.13.0](https://pypi.org/project/psdparse/0.13.0/) · [Conversion code / 変換コード](https://github.com/FURUYAN1234/clip-drop/blob/v1.0.0/conversion.py)

**Vector stroke reader.** CLIP Drop's Python reader uses the public clipfile-rs documentation to interpret the saved stroke data. The Windows ZIP ships the Python implementation. clipfile-rs serves as a reference. / **ベクター線の読み取り。** 保存されたペンの軌跡や制御点を読む処理は、clipfile-rsの公開資料を参照し、CLIP Drop側でPythonに実装しています。Windows版ZIPに入っているのは、このPython実装です。 [clipfile-rs](https://github.com/Aodaruma/clipfile-rs) · [Vector reader / ベクター線の読み取りコード](https://github.com/FURUYAN1234/clip-drop/blob/v1.0.0/clip_vectors.py)

**What the MIT license covers.** The clipparse and psdparse authors grant permission to use and redistribute their software under the MIT license, including its requirement to preserve the copyright and permission notices. The Windows ZIP includes both libraries' notices. Whether Celsys's product agreement applies to a particular use, and what rights apply to the artwork and its assets, are separate questions. / **MITライセンスの範囲。** clipparseとpsdparseの作者は、著作権表示と許諾文の保持を条件に、それぞれのライブラリの利用・再配布をMITライセンスで許諾しています。Windows版ZIPには両方の著作権表示と許諾文を同梱しています。セルシスの製品使用許諾契約の適用や、原稿・素材の利用条件は別に確認が必要です。 [MIT license / MITライセンス原文](https://opensource.org/license/mit)

**What the published EULA says.** Section 1(1) defines the Product to include CLIP STUDIO PAINT, CLIP STUDIO, and materials, samples, documentation and updates supplied with the software or by Celsys as described there. Section 5(4) prohibits modifying included programs and analyzing the Product by methods such as reverse engineering. Sections 5(5) and 5(10) address providing third parties with the Product or its functions over a network and disabling technical restrictions on the Product. We found no provision in the published text that expressly prohibits reading a user-created project file and converting it locally as described above. This is our reading of the published text and implementation as of November 27, 2026. Celsys's position on this tool has not been verified. / **公開契約の記載。** 第1条(1)の「本製品」にはCLIP STUDIO PAINTとCLIP STUDIOのほか、同条に定める付属素材、サンプル、資料、更新データなども含まれます。第5条(4)は、本製品に含まれるプログラムの改変や、リバースエンジニアリングなどによる本製品の解析を禁止しています。第5条(5)は製品やその機能のネットワーク経由での第三者提供、第5条(10)は製品の技術的な制限の解除などに関する条項です。ユーザーが作成した原稿を読み取り、PC内で別形式に変換する上記の処理を明示的に禁じる規定は確認できませんでした。2026年11月27日時点の公開契約と実装を照合した見解で、CLIP Dropに対するセルシスの個別見解は未確認です。 [Celsys EULA / セルシス製品使用許諾契約書](https://www.celsys.com/information/csp/)

**Copyright and artwork permissions.** Article 10(3) of Japan's Copyright Act excludes programming languages, conventions governing their use and algorithms from the scope of a program's copyright protection. It does not resolve how a particular file format or license agreement should be treated. Article 30-4 can apply to the use of a program for investigation and analysis, subject to the statutory conditions. Contract compliance is a separate question. For artwork containing Celsys-provided materials, EULA section 12(2) restricts distributing the materials separately or distributing artwork in a form from which the materials can clearly be extracted. Before sharing layered output, check the applicable permissions for the artwork and any assets it contains. / **著作権法と原稿内の素材。** 著作権法第10条第3項は、プログラム言語、その用法に関する規約、解法をプログラムの著作権保護の範囲から除いています。個別のファイル形式や使用許諾契約の扱いは、この条項だけでは判断できません。第30条の4は、法定の条件を満たす場合にプログラムの調査・解析目的の利用にも適用され得ます。使用許諾契約への適合は別に判断する必要があります。また、契約第12条第2項は、セルシスが提供する「本素材」を分離して配布することや、作品から明らかに抽出できる状態で作品を配布することなどを制限しています。レイヤー付きの出力を共有する前に、原稿や素材に適用される利用条件を確認してください。 [Article 10 / 著作権法第10条](https://laws.e-gov.go.jp/law/345AC0000000048#Mp-At_10) · [Article 30-4 / 著作権法第30条の4](https://laws.e-gov.go.jp/law/345AC0000000048#Mp-At_30_4) · [Agency for Cultural Affairs / 文化庁の解説](https://www.bunka.go.jp/seisaku/chosakuken/hokaisei/h30_hokaisei/)

**Removal requests.** If Celsys submits a formal removal request, we will verify its scope and reasons and suspend public access to the affected content. / **削除要請への対応。** セルシスから正式な削除要請を受けた場合は、対象と理由を確認のうえ、該当する内容の公開を停止します。

## Credits / 参照

Image input uses STEP4, clipvec, ag-psd, VTracer, resvg and pi-heif. [Licenses](licenses) · [clipvec provenance](step4/clipvec/UPSTREAM.md). The HEIF decoder includes LGPL libraries in separate DLLs. See the runtime notices and source links in licenses/pi-heif in the Windows package. Users may replace the LGPL libraries with compatible modified builds.

The CLIP vector layout follows the documented [clipfile-rs](https://github.com/Aodaruma/clipfile-rs) work. Layers and PSD output use [clipparse](https://github.com/wamsoft/clipparse) and [psdparse](https://github.com/wamsoft/psdparse). / CLIPのベクター形式はclipfile-rsの公開資料を参照し、画素読込とPSD出力にclipparseとpsdparseを使っています。

## Related apps and workflows / 関連アプリ・ワークフロー

| Name / 名称 | Source / ソース | Article / 紹介記事 |
| --- | --- | --- |
| Super FURU AI 4-koma System | [GitHub](https://github.com/FURUYAN1234/nano-banana-pro) | [note](https://note.com/happy_duck780/n/ndf063558c1f5) |
| AI Story Maker | [GitHub](https://github.com/FURUYAN1234/story-maker) | [note](https://note.com/happy_duck780/n/nd3d972922868) |
| AI Character Sheet Maker | [GitHub](https://github.com/FURUYAN1234/character-sheet-maker) | [note](https://note.com/happy_duck780/n/neccbebd7d957) |
| AI漫画翻訳ツール | [GitHub](https://github.com/FURUYAN1234/comic-translation) | [note](https://note.com/happy_duck780/n/ne462dfc55ec8) |
| PanoForge | [GitHub](https://github.com/FURUYAN1234/panoforge) | [note](https://note.com/happy_duck780/n/nb53b121fef88) |
| AI Voice Comic Maker | [GitHub](https://github.com/FURUYAN1234/ai-voice-comic-maker) | [note](https://note.com/happy_duck780/n/ndc6533c1512f) |
| 物語バズメーカー | [GitHub](https://github.com/FURUYAN1234/viral-radar) | [note](https://note.com/happy_duck780/n/ncc593101d77f) |
| ナレーション動画メーカー | [GitHub](https://github.com/FURUYAN1234/gemini-narration-studio) | [note](https://note.com/happy_duck780/n/n97d49c1c98b1) |
| FURU Animation Studio / 漫画のアニメ制作 | [GitHub](https://github.com/FURUYAN1234/furu-animation-studio) | [note](https://note.com/happy_duck780/n/nf9a11835069c) |
| FURU Voice Lens | Two-model speaker comparison / 2モデルによる声紋照合 | [GitHub](https://github.com/FURUYAN1234/furu-voice-lens) · [Guide / 解説](https://note.com/happy_duck780/n/n500688eb2cb5) |
| AI Image Bridge | [GitHub](https://github.com/FURUYAN1234/ai-image-bridge) | [note](https://note.com/happy_duck780/n/n6747a089fce7) |
| AIトレーサー なぞり君 | [GitHub](https://github.com/FURUYAN1234/ai-tracer-nazori-kun) | [note](https://note.com/happy_duck780/n/n75301de9493a) |
| MiniMax H3 Video | [GitHub](https://github.com/FURUYAN1234/comfyui-h3-workflows) | [note](https://note.com/happy_duck780/n/n15e732b3147b) |
| MiniMax H3 MV | [GitHub](https://github.com/FURUYAN1234/comfyui-h3-workflows) | [note](https://note.com/happy_duck780/n/ne8a84cb6db37) |
| KomaOrbit | [GitHub](https://github.com/FURUYAN1234/comfyui-h3-workflows) | [note](https://note.com/happy_duck780/n/n3f68482d5edd) |
| 長尺動画AnimeSharpアップスケーラー | [GitHub](https://github.com/FURUYAN1234/comfyui-long-video-upscaler) | [note](https://note.com/happy_duck780/n/n0f190160e307) |
| 日本語おまかせ作曲 | [GitHub](https://github.com/FURUYAN1234/ComfyUI-YuE2-Japanese) | [note](https://note.com/happy_duck780/n/n57df44cf7fd2) |
| 日本語おまかせナレーション | [GitHub](https://github.com/FURUYAN1234/ComfyUI-Local-Narration-Japanese) | [note](https://note.com/happy_duck780/n/nda7ed302d544) |
| MangaScreen JP | [GitHub](https://github.com/FURUYAN1234/ComfyUI-MangaScreen-JP) | [note](https://note.com/happy_duck780/n/n5c89a250fb82) |
| Local Handoff MCP | [GitHub](https://github.com/FURUYAN1234/local-handoff-mcp) | [note](https://note.com/happy_duck780/n/n806c7bc6de94) |
| AI Usage / 残量（旧：Codex Usage） | [GitHub](https://github.com/FURUYAN1234/codex-usage-overlay) | [note](https://note.com/happy_duck780/n/n98e53f17d74a) |

[Suite overview / アプリ・ワークフロー総合案内](https://note.com/happy_duck780/n/nbdf826604ce7)

[Three .clip samples / 検証用原稿３件ZIP](https://github.com/FURUYAN1234/clip-drop/releases/download/v0.1.0/CLIP-Drop-v0.1.0-samples.zip)

[GitHub repository / GitHubリポジトリ](https://github.com/FURUYAN1234/clip-drop)


### FURU Terminal Tidy / Windowsの補助窓を整理

Keep quiet helper consoles in the notification area while jobs continue. / 実行中の処理を止めずに、静かな補助窓を通知領域に収納できます。

[GitHub](https://github.com/FURUYAN1234/furu-terminal-tidy) · [Guide and experiment / 使い方と実験](https://note.com/happy_duck780/n/n77bd4ec04e70)
