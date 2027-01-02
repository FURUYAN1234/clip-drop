"""Generate the Japanese CLIP Drop manual using ReportLab on Windows."""
import json
from pathlib import Path
import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / 'package.json').read_text(encoding='utf-8'))['version']
FONTS = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
pdfmetrics.registerFont(TTFont('BIZ', FONTS / 'BIZ-UDGothicR.ttc', subfontIndex=0))
pdfmetrics.registerFont(TTFont('BIZBold', FONTS / 'BIZ-UDGothicB.ttc', subfontIndex=0))

PAGE_W, PAGE_H = A4
PAGE_COUNT = 20
MARGIN = 46
WIDTH = PAGE_W - MARGIN * 2
INK = colors.HexColor('#1D302A')
SUBTLE = colors.HexColor('#45554F')
ACCENT = colors.HexColor('#295B48')
PANEL = colors.HexColor('#EDE9E0')
PAPER = colors.HexColor('#F6F3ED')
BODY = ParagraphStyle('body', fontName='BIZ', fontSize=11.3, leading=18.5,
                      textColor=INK, wordWrap='CJK', alignment=TA_LEFT)
SMALL = ParagraphStyle('small', parent=BODY, fontSize=9, leading=14, textColor=SUBTLE)


def paragraph(pdf, text, top, style=BODY, inset=0):
    element = Paragraph(escape(text), style)
    _, height = element.wrap(WIDTH - inset * 2, PAGE_H)
    bottom = top - height
    if bottom < 57:
        raise ValueError('Text exceeds the page margin')
    element.drawOn(pdf, MARGIN + inset, bottom)
    return bottom


def section(pdf, title, text, top):
    pdf.setFont('BIZBold', 13)
    pdf.setFillColor(ACCENT)
    pdf.drawString(MARGIN, top - 13, title)
    return paragraph(pdf, text, top - 22) - 19


def header(pdf, title, page):
    pdf.setFillColor(PAPER)
    pdf.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
    pdf.setFillColor(ACCENT)
    pdf.rect(0, PAGE_H - 6, PAGE_W, 6, stroke=0, fill=1)
    pdf.setFont('BIZBold', 10)
    pdf.drawString(MARGIN, PAGE_H - 49, 'CLIP Drop   /   操作・API導入マニュアル')
    pdf.setFont('BIZBold', 26)
    pdf.setFillColor(INK)
    pdf.drawString(MARGIN, PAGE_H - 86, title)
    pdf.setFont('BIZ', 9)
    pdf.setFillColor(SUBTLE)
    pdf.drawString(MARGIN, 31, f'CLIP Drop v{VERSION}   /   Windows x64')
    pdf.drawRightString(PAGE_W - MARGIN, 31, f'{page} / {PAGE_COUNT}')
    return PAGE_H - 110


def render():
    target = ROOT / 'docs' / 'CLIP-Drop-manual.pdf'
    pdf = canvas.Canvas(str(target), pagesize=A4, invariant=True)
    pdf.setTitle(f'CLIP Drop v{VERSION} 操作マニュアル')
    pdf.setAuthor('FURU')
    def picture(name, top, width):
        fig=ImageReader(str(ROOT/'assets'/name))
        w,h=fig.getSize()
        height=h*width/w
        pdf.drawImage(fig,(PAGE_W-width)/2,top-height,width=width,height=height,mask='auto')
        return top-height-20
    def link(label,url,top):
        pdf.setFillColor(ACCENT)
        pdf.setFont('BIZBold',10)
        pdf.drawString(MARGIN,top-11,label)
        pdf.linkURL(url,(MARGIN,top-16,MARGIN+WIDTH,top+3),relative=0,thickness=0)
        return top-34
    def mono(text, top):
        pdf.setFillColor(PANEL)
        lines = text.split('\n')
        box_h = 12 + 13 * len(lines)
        pdf.roundRect(MARGIN, top - box_h, WIDTH, box_h, 4, stroke=0, fill=1)
        pdf.setFillColor(INK)
        pdf.setFont('BIZ', 8.4)
        y_line = top - 16
        for line in lines:
            pdf.drawString(MARGIN + 10, y_line, line)
            y_line -= 13
        return top - box_h - 14
    y=header(pdf,'一枚の漫画から吹き出しを動かす',1)
    y=paragraph(pdf,'v1.0.1は利用停止中（誤検知の可能性をMicrosoftへ調査依頼済み）。v1.0.4は未署名のため初回起動時に青い警告等が出ることがあります。',y)-12
    y=paragraph(pdf,'PNGやスキャン画像しか残っていないときも、吹き出しを絵から分けて、位置や台詞を直せます。変換の前にOpenAIへ接続します。まずは元原稿を残したまま、１ページで仕上がりを確かめてください。',y)-19
    y=picture('balloons.png',y,WIDTH)
    y=section(pdf,'左から順に見てください','左は統合済みの漫画です。中央は吹き出しを隠し、その下に窓や髪を推定して描き足した絵です。右では書き出したSVGの吹き出しを一つ左へ動かしました。隠れていた部分は推定なので、拡大して描き直しが必要な箇所を確かめます。',y)
    y=section(pdf,'どのページを読む？','OpenAIの準備は２ページ、接続は３ページ、最初の変換は４ページ、吹き出しの編集は５ページ、MCPは６ページです。７～８ページは変換の仕組みと実測結果、９～10ページは従来の.clip入力、11～12ページは更新とMCPの設定例、13ページはクリスタの実画面、14～16ページは吹き出しの確認・台詞校正・保存後の比較、17～20ページはレイヤー整理の操作と保存例です。',y)
    y=link('公式配布ページを開く  ／  Windows 64ビット','https://furuyan1234.github.io/clip-drop/',y)
    pdf.showPage()
    y=header(pdf,'OpenAI APIを準備する',2)
    y=section(pdf,'１　送信してよい原稿か確認','SVG・PSD・CLIPを含む変換では、候補部分の一覧画像と、背景補完時には縮小したページ全体とマスクが外部に送信されます。未公開原稿や預かり原稿は許可と契約を確認してください。TIFFだけ、または既存の.clip変換では原稿を送りませんが、接続は必要です。',y)
    y=section(pdf,'２　請求先と利用状況を確認','OpenAI Platformにログインし、対象の組織とプロジェクトを選びます。ChatGPTの契約とAPI利用料は別です。請求設定、残高、利用枠、通知を確認します。予算通知だけで利用が止まるとは限りません。',y)
    y=link('OpenAI Platform  ／  APIの請求先と残高','https://platform.openai.com/settings/organization/billing/overview',y)
    y=section(pdf,'３　専用のキーを作成','API Keysで「Create new secret key」を選び、用途を識別できる名前を付けます。モデル一覧の読み取り、Responsesと画像編集の実行、次ページの両モデルの利用が必要です。キーはパスワード管理アプリ等に保管します。メールやSNS、質問欄、画面写真に載せないでください。',y)
    y=link('OpenAI Platform  ／  API Keys','https://platform.openai.com/api-keys',y)
    y=section(pdf,'４　少ない枚数で料金を確認','候補を12個ずつまとめて判定し、吹き出しがあれば原則１ページにつき背景補完を１回行います。原稿の構成で料金は変わります。１枚で使用量を確認してから、複数ページを投入してください。',y)
    y=link('使用量を開く  ／  Usage','https://platform.openai.com/usage',y)
    y=link('最新の料金表を開く  ／  OpenAI API pricing','https://developers.openai.com/api/docs/pricing',y)
    pdf.showPage()
    y=header(pdf,'OpenAIに接続する',3)
    y=picture('api.png',y,312)
    y=section(pdf,'１　空フォルダーへ展開して直接起動','初回はWindows版ZIPを新しい空のフォルダーへ全展開し、CLIP Dropフォルダー名を変えずに CLIP Drop/CLIP Drop.exe を直接開きます。起動のたびにAPIキーの窓が開き、接続するまで変換や更新確認は使えません。',y)
    y=section(pdf,'２　キーを貼る','OpenAIのキーを貼ります。必要なモデルを一覧で確認できると、この窓だけが閉じます。入れ直すときは「APIキー再設定…」を押します。台詞の判定は gpt-6-luna、背景の補完は gpt-image-2.6-sunburst です。',y)
    y=section(pdf,'接続を解除する','キーはアプリ内のメモリでだけ使います。「解除」で待機中の送信と以後の送信を止めます。すでに送信したリクエストは取り消せません。有料処理の自動再送はしません。',y)
    y=section(pdf,'窓が閉じない・変換が止まる','401はキー、403は権限、429は残高や利用上限を確認します。途中で止まったTIFFは完了分を残します。判定済みの台詞は救出フォルダーも確認します。',y)
    pdf.showPage()
    y=header(pdf,'保存形式を選んでドロップ',4)
    y=picture('app-screen.png',y,338)
    y=section(pdf,'１　形式を選ぶ','接続したあと、保存形式を１つ以上選びます。初期設定はPSDとCLIPです。TIFFとSVGも同時に選べます。TIFFだけなら原寸の統合画像を保存し、原稿は送りません。',y)
    y=section(pdf,'２　原稿を枠の中に入れる','PNG、JPEG、TIFF、GIF、WebP、BMP、AVIF、HEIC／HEIF、PSDの合成画像が対象です。アニメは先頭、複数ページTIFFは全ページ。複数ファイルも順に処理します。',y)
    y=section(pdf,'３　結果フォルダーを開く','原稿の隣の「原稿名 - CLIP Drop」に保存。再実行では連番を付けます。report.json に吹き出し数と寸法を記録します。ボタンで最後の成功先が開きます。TIFFだけなら概要のみです。',y)
    pdf.showPage()
    y=header(pdf,'台詞を打ち直すときの順番',5)
    for t,d in [
      ('最初は元の字形が見えます','元の見た目を残すため、印刷された字形を表示して、編集用文字を非表示にしています。文字を直すときは片方を隠して、もう片方を表示します。二重に見えたら両方が表示されていないか確かめます。'),
      ('PSD  ／  Photoshopの文字レイヤー','「フキダシ（ベクター）」で対象の番号を開きます。「印刷字形」を隠し「編集用台詞（文字）」を表示。文字ツールで打ち直します。位置の変更はフキダシのグループごと行います。フォント置換や文字送り、縦書きの句読点を確認してください。'),
      ('CLIP  ／  同じ番号の層を使う','「台詞 n｜元の字形（ベクター）」を隠し「台詞 n｜編集用文字」を表示します。動かすときは「フキダシ n｜形」と同じ番号の台詞をまとめて選びます。ペン線は原寸の絵を隠し、編集用の下絵とペン線を表示して使います。'),
      ('SVG  ／  パスと文字','フキダシの中にある「台詞」で印刷字形と編集用テキストを切り替えます。絵は原寸画像と非表示のベクターを持ちます。黒ベタを含む輪郭とペン線は別々に表示できます。読み込み先によってグループや縦書きの扱いが違います。'),
      ('TIFF  ／  統合原稿の控え','入力を向き補正した原寸の８ビット画像です。16ビットグレーは階調を換算。12ビットなど特殊なTIFFは先に８ビットへ変換します。TIFFだけなら原稿は送りません。原本の色空間、レイヤー、メタデータまで保存する用途には原本を保管してください。'),
      ('v1.0.0での読み取りと動作確認の範囲','読み取った台詞は誤ることがあります。Photoshop 2026で文字レイヤー14件と１件の書き換え、CLIP STUDIO PAINT EX 4.1.4で原稿の表示を確認しました。')]:
        y=section(pdf,t,d,y)
    pdf.showPage()
    y=header(pdf,'MCPで画像を変換する',6)
    y=picture('mcp.png',y,248)
    y=section(pdf,'通常起動の画面とstdio','MCPで扱えるのは画像入力のOpenAI分離だけです。既存の.clip変換とTIFFだけの保存は対象外です。APIキーはMCPに渡しません。先に CLIP Drop/CLIP Drop.exe を起動し、OpenAIに接続します。',y)
    y=section(pdf,'１　MCP接続を押す','画面の「MCP接続」を押します。５分以内に、同じAIから引数なしで clip_drop_status を呼び、接続済みであることを確認します。',y)
    y=section(pdf,'２　ファイル名と形式を渡す','clip_drop_convert には、専用フォルダー直下の画像ファイル名だけ（例 page.png）と formats を渡します。formats は小文字の tiff / svg / psd / clip を１個以上含む配列です。TIFF単独は指定できません。',y)
    y=section(pdf,'３　画面で送信を許可する','アプリ画面で送信を許可するとキューに入ります。完了後、clip_drop_status で直近の結果を確認します。使い終わったら「MCP切断」で解除します。',y)
    y=section(pdf,'設定の場所','command と args の例は12ページです。展開先のパスに合わせて置き換えてください。',y)
    pdf.showPage()
    y=header(pdf,'吹き出しを絵から分ける仕組み',7)
    y=picture('steps.png',y,WIDTH)
    y=section(pdf,'白い領域の中から文字らしい並びを探す','STEP4の検出器で、明るさの違う候補や小さな切れ目を補った候補を照合します。細いつなぎ目の両側に十分な広さと印字があれば、内側をいったん縮めて二つの起点を見つけ、元の面積へ広げ直します。',y)
    y=section(pdf,'吹き出しの外を保護','形・しっぽ・印刷字形を抽出します。背景は選んだマスクの内側だけに合成し、外側は処理用原稿と画素照合します。コマ枠は原画に残り、独立したコマ枠フォルダーにはなりません。',y)
    y=section(pdf,'うまくいかない原稿','文字が極端に少ないもの、縁が開いたもの、黒地に白文字、枠や人物と重なる絵、低解像度、網点の多い原稿は、見落としや輪郭への巻き込みがあります。未検出の場合は該当箇所が絵に残ります。',y)
    y=section(pdf,'大判の扱い','最大512MiB、長辺16,384px、１億500万画素、TIFFは100ページ。レイヤーは4,000万画素まで。CLIPを含む場合は長辺8,192pxまで。上限を超えると縮小します。CLIPは吹き出し32個まで。超えた場合はページを分割します。',y)
    pdf.showPage()
    y=header(pdf,'ベクターの線を実測する（v1.0.0）',8)
    y=picture('strokes.png',y,WIDTH)
    y=section(pdf,'同じ中心線で、太さだけを比較','１枚の原稿の３領域で、中心線と濃さを共通にし、固定幅と、線に沿って太さを変えた線を描き戻しました。原寸で輝度128未満を黒とし、共通する黒画素数を、どちらかが黒の画素数で割ります。これがIoUです。',y)
    y=section(pdf,'黒画素の一致度  ／  固定幅 → 可変幅','Ａ　46.495％ → 55.355％　　　Ｂ　37.385％ → 44.749％　　　Ｃ　44.815％ → 53.406％。改善は7.363～8.859ポイント。輪郭専用パスでは同じ条件の二値マスクが３領域とも一致しました。',y)
    y=section(pdf,'使い分け','太線や黒ベタの見た目を保つなら輪郭、線を一本ずつ手直しするならペン線。網点や色、見た目の評価は別です。この原稿内の比較から、他製品との順位や全原稿での精度は判断できません。',y)
    y=link('測定範囲・再現方法と検証結果を読む','https://github.com/FURUYAN1234/clip-drop/blob/main/docs/technical-paper-ja.md',y)
    pdf.showPage()

    y = header(pdf, '従来の.clip原稿を受け取ったら', 9)
    y = paragraph(pdf, 'クリスタが入っていないWindows PCで .clip を受け取ったとき、OpenAIに接続したあと、このPCで変換できます。原稿は送りません。元データは残し、SVG・PSD・PNGと変換メモを読み書き可能な別フォルダーに保存します。', y) - 23
    y = section(pdf, '1  ZIPを展開する',
                'Windows 64ビット用の配布ZIPを保存し、新しい空のフォルダーへ「すべて展開」します。CLIP Dropフォルダー名を変えずに、展開先の「CLIP Drop/CLIP Drop.exe」を直接開きます。ZIPの中から直接実行せず、同梱の部品を同じフォルダーに置いてください。', y)
    y = section(pdf, '2  OpenAIに接続する',
                '起動時の窓、または「APIキー設定…」でキーを入れます。接続するまで .clip の変換も使えません。', y)
    y = section(pdf, '3  原稿をドロップする',
                'エクスプローラーから .clip ファイルをアプリの枠内へドロップすると、変換が始まります。「ファイルを選ぶ…」から操作することもできます。複数のファイルを渡した場合は順番に変換します。', y)
    y = section(pdf, '4  結果フォルダーを開く',
                '完了したら「結果フォルダーを開く」を押します。元の原稿と同じ場所に「ファイル名 - 変換結果」フォルダーができます。同名のフォルダーがあれば連番が付き、前の結果は残ります。複数の変換では最後に成功したフォルダーが開きます。', y)
    y = section(pdf, '検証原稿で試す',
                '展開した CLIP Drop/samples に、vector.clip、raster.clip、mixed.clip が入っています。混在原稿で試すなら mixed.clip をドロップしてください。結果フォルダーには変換メモも入ります。', y)
    y = section(pdf, 'ファイルを入れても変換できないとき',
                '「エラーの詳細」を開き、対象ファイルと理由を確認します。原稿の場所に保存できない場合は、書き込み可能な場所へ原稿のコピーを置いて試してください。画面上部の「マニュアル取得」からこのPDFを開けます。', y)
    pdf.showPage()

    y = header(pdf, '.clipからの出力を確認する', 10)
    y = section(pdf, 'SVG  編集できる線と輪郭',
                'ベクターレイヤーに保存された線から中心線のパスを作ります。ラスター層は画素の輪郭をトレースします。両方を含む原稿では同じSVGに収めます。Illustratorで .ai が必要な場合は、SVGを開いて「別名で保存」からAdobe Illustrator（.ai）を選びます。', y)
    y = section(pdf, 'PSD  レイヤーを分けて保存',
                '用紙や描画内容を対応するピクセルレイヤーに分けます。クリスタのベクター線もPSDではピクセルになります。空のレイヤーは省く場合があります。', y)
    y = section(pdf, 'PNGと変換メモ  見た目を照合する',
                'クリスタが保存した原寸の合成画像があれば、その画素をPNGに使います。変換メモ（TXT）には、レイヤーごとの処理と近似・代替処理が記録されます。ブラシの質感や可変線幅などはPNGと照合してください。', y)
    figure = ImageReader(str(ROOT / 'assets' / 'comparison.png'))
    image_width, image_height = figure.getSize()
    scaled_height = WIDTH * image_height / image_width
    top = y - 2
    actual_height = min(scaled_height, 204)
    actual_width = WIDTH * actual_height / scaled_height
    pdf.drawImage(figure, MARGIN, top - actual_height, width=actual_width, height=actual_height)
    y = paragraph(pdf, 'ベクター原稿とラスター原稿の比較。各段の左がクリスタ原本、中央がSVG、右がPSDです。', top - actual_height - 7, SMALL) - 16
    pdf.setFillColor(PANEL)
    pdf.roundRect(MARGIN, y - 56, WIDTH, 56, 6, stroke=0, fill=1)
    paragraph(pdf, '対応範囲はWindows x64、長辺16,000px、4,000万画素、250レイヤーまでの静止画です。クリスタ固有のブラシ、調整レイヤー、文字やマスクなどの再現には差が出ます。元の .clip は保管してください。', y - 9, SMALL, 12)
    pdf.showPage()
    y = header(pdf, '更新の確認と本体の入れ替え', 11)
    y = section(pdf, '起動時の更新通信なし・外側ランチャー廃止', 'v1.0.2以降は外側ランチャー、app-版番号フォルダー、CheckUpdate.exe、active-version.txtがなく、起動時に更新通信を行いません。初回は空のフォルダーへ全展開し、CLIP Dropフォルダー名を変えずに CLIP Drop/CLIP Drop.exe を直接起動します。', y)
    y = section(pdf, '「更新を確認」で自動取得・検証・展開', 'OpenAI接続後に「更新を確認」を押すと、公式GitHubの安定版を照合します。新しい安定版があれば、確認のうえ自動で取得・検証・展開します。原稿は送信しません。', y)
    y = section(pdf, '同じ場所で新しい本体を起動', '別の CLIP Drop と AI 側の MCP は事前に終了してください。旧版と追加ファイルは隣の CLIP-Drop-update-…/previous に残ります。展開後は旧アプリを終了し、新しい本体を同じ場所で起動します。変換中は更新できません。APIキーは保存・引き継ぎしないため、新しい本体の起動後に再接続してください。', y)
    y = section(pdf, '初回起動時のWindowsの警告について', 'v1.0.4はコード署名がないため、ダウンロード後の初回起動時などに青い「Windows によって PC が保護されました」画面や発行元未確認の警告が出ることがあります。v1.0.1のDefender検出とは別の警告です。保護設定の変更や検疫ファイルの復元はしないでください。', y)
    y = section(pdf, 'MCPを使っている場合', '更新で同じ CLIP Drop フォルダーに本体が切り替わったあとは、新しい本体でOpenAIへ再接続し、AI側でMCPサーバーを再起動してください。別の空フォルダーへ手動展開した場合だけ、MCP設定のパスを新しい展開先へ変更します。', y)
    pdf.showPage()
    y=header(pdf,'MCPの設定例',12)
    y=section(pdf,'stdioサーバー','利用するAIのMCP設定に、次の command と args を登録します。パスは展開先に合わせて置き換えます。C:/Manga は、あらかじめ作った専用フォルダーの絶対パスです。',y)
    y=mono('command: node\nargs: ["C:/Tools/CLIP Drop/mcp/server.mjs",\n       "--folder", "C:/Manga"]', y)
    y=section(pdf,'Node.js','command は Node.js 22以降の node、または同梱の C:/Tools/CLIP Drop/_internal/node.exe です。通常起動の画面を開いたまま使います。',y)
    y=section(pdf,'接続の確認','OpenAIに接続して「MCP接続」を押したあと、５分以内に同じAIから clip_drop_status を呼びます。切断は「MCP切断」です。アプリ内更新後は新しい本体でOpenAIへ再接続し、AI側でMCPを再起動します。',y)
    y=section(pdf,'変換の依頼','clip_drop_convert にファイル名と formats を渡し、画面で送信を許可します。完了後は clip_drop_status で結果を確認します。キーは渡しません。',y)
    pdf.showPage()
    y=header(pdf,'クリスタで開いた分離原稿',13)
    y=picture('clip-studio.png',y,WIDTH)
    y=section(pdf,'右側のレイヤー欄を見てください','v1.0.0で2240×3168pxの１枚絵から書き出したCLIPを、CLIP STUDIO PAINT EX 4.1.4で開いた画面です。14個の吹き出しのうち、右下の２個にも別々の台詞が入っています。元の字形を隠し、同じ番号の編集用文字を表示して校正します。',y)
    pdf.showPage()
    y=header(pdf,'送信前に吹き出しを選び直す',14)
    y=picture('review-regions.png',y,WIDTH)
    y=section(pdf,'１　「事前診断・吹き出し確認」をオンに','OpenAIに接続し、保存形式を選んでからオンにします。原稿をドロップすると、寸法、縮小の有無、画像用メモリの目安が出ます。自動で進めたいときはオフのままにします。',y)
    y=section(pdf,'２　緑の枠と赤い点線を見る','「候補を確認」で緑の採用枠を見ます。顔などを拾ったら「クリック除外/復帰」でその枠をクリック。赤い点線の枠をもう一度クリックすると採用に戻せます。',y)
    y=section(pdf,'３　見落としには「ドラッグ追加」','枠がないときは囲んで追加。つながった２つは「選択・調整」で選び、左右か上下に分割します。「確定して次へ」で選んだ範囲の台詞認識に進みます。ここからAPI利用料がかかります。',y)
    pdf.showPage()
    y=header(pdf,'読み取った台詞を直す',15)
    y=picture('review-text.png',y,WIDTH)
    y=section(pdf,'１　直したい台詞を選ぶ','右上の一覧から番号を選び、対応する枠と「台詞テキスト」を照合します。例では「あっ、」の次を改行して「展示用！」としています。縦書きと横書きもここで切り替えます。',y)
    y=section(pdf,'２　元の字形と編集用の文字を使い分ける','１件400文字、24行以内で入力し、途中の空行を除きます。「確定して反映」のあと、背景補完と保存に進みます。すでに行った認識には料金がかかります。',y)
    y=section(pdf,'３　保存後に修正内容を見る','元の字形は原稿の見た目を保ちます。入力した文字は編集用のレイヤーに入るので、５ページの手順で切り替えてください。途中で止まったときは、救出フォルダーの台詞を確認します。',y)
    pdf.showPage()
    y=header(pdf,'書き出したページを見比べる',16)
    y=picture('review-diff.png',y,390)
    y=section(pdf,'「差分を見る」で確認','保存後に一覧で比べたいファイルを選びます。赤は消えた黒、青は増えた黒、黄はそのほかの色の変化です。「原寸」にしてドラッグすると細い線を追えます。',y)
    y=section(pdf,'数値と色の読み方','黒画素の一致度（IoU）は、どちらかで黒い範囲のうち、両方で黒い部分の割合です。台詞の正しさや背景の自然さは目で確認します。比較元や黒画素がないときは数値を出せません。',y)
    y=section(pdf,'既存の.clipで読めない線があるとき','読めた線を残し、保存済みのレイヤーや原寸の合成画像を手掛かりに不足分を推定します。補完できない場合もあります。変換メモと差分を確認してください。',y)
    pdf.showPage()
    y=header(pdf,'レイヤーを素材別・コマ別に整理',17)
    y=section(pdf,'ドロップする前に選ぶ','「画像のレイヤー整理」で素材別（初期設定）、コマ別、素材分解なしを選びます。SVG・PSD・CLIPに反映します。TIFFは1枚の統合画像のままで、.clip入力の変換も変わりません。MCPの変換もこの選択に従います。',y)
    y=section(pdf,'素材別','PSD・SVG・CLIPは絵を主線、黒ベタ、網点トーン、ハッチング、影などに推定で分けます。CLIPは「編集用の線と下絵」「原稿の素材」「吹き出しと台詞」のフォルダーに整理します。',y)
    y=section(pdf,'コマ別  ／  変換前に囲む','ページごとに指定窓が開きます。読み順に、重ならない矩形を1～8個ドラッグします。「1つ戻す」で直前を取り消し、「この範囲で変換」で進みます。「中止」やEscでは、そのページを送信しません。',y)
    y=section(pdf,'フォルダーの分かれ方','矩形内は「01コマ目」などの番号、外側は「ページ共通」です。矩形の外にはみ出す吹き出しは「枠をまたぐ演出」に入ります。絵の画素は矩形の境界で切り分けます。中身のないフォルダーは作りません。',y)
    y=section(pdf,'CLIPのコマ別','各コマのフォルダーには、その範囲の素材レイヤーと吹き出しを収めます。分ける前の絵は非表示で残ります。',y)
    y=section(pdf,'仕上がりを確認','台詞だけを直すときは「素材分解なし」で絵を主線や影に分けずに保存できます。素材の分類は推定です。元原稿は保管してください。',y)
    pdf.showPage()
    y=header(pdf,'コマを囲んで変換する',18)
    y=section(pdf,'１　コマ別を選んで画像をドロップ','「コマ別（変換前に囲む）」を選ぶと、画像を入れた後に下の画面が開きます。読み順に対角の角までドラッグします。右を先に、左を次に囲むと、右が01、左が02です。',y)
    y=picture('panel-selection.png',y,WIDTH)
    y=section(pdf,'２　青い番号を確認','順番や枠が違ったら「1つ戻す」で最後の枠を取り消し、囲み直します。重なった枠は追加されません。番号が合ったら「この範囲で変換」を押します。',y)
    y=section(pdf,'３　吹き出しや台詞も確認するとき','「事前診断・吹き出し確認」をオンにすると、変換前に診断が開き、送信前に吹き出し、解析後に台詞を確認できます。オフでもコマ別ではコマの指定が必要です。',y)
    pdf.showPage()
    y=header(pdf,'保存したPSDでコマを隠す',19)
    y=section(pdf,'１　原稿の隣にできたフォルダーを開く','「結果フォルダーを開く」を押し、保存したPSDをレイヤーに対応した編集ソフトで開きます。Photoshopで文字レイヤーの更新を聞かれたら、まず「いいえ」で開きます。下の左のように両方のコマが見えます。文字を編集するときはコピーを使ってください。',y)
    y=picture('panel-output.png',y,WIDTH)
    y=section(pdf,'２　「02コマ目」の目の印を消す','右は「02コマ目」を隠し、白地に重ねた例です。左側のコマの絵と台詞がまとめて消えます。もう一度目の印を押すと戻ります。透明部分はソフトによって市松模様に見えます。',y)
    y=section(pdf,'３　コマの外に残った部分を確認','枠から外れた絵は「ページ共通」に残ります。境界を越えた吹き出しは「枠をまたぐ演出」に入ります。空のフォルダーは作りません。',y)
    y=section(pdf,'ページ全体の線を直したいとき','「素材別」のまま変換します。PSDの「絵の分解（原寸）」やCLIPの「原稿の素材」で「主線」などの表示を切り替えます。コマを囲む必要はありません。',y)
    pdf.showPage()
    y=header(pdf,'素材別のPSDで主線を隠す',20)
    y=section(pdf,'１　初期設定からそのまま変換','「素材別」で画像をドロップします。コマを囲む画面は開きません。原稿の隣にある結果フォルダーでPSDを開き、「絵の分解（原寸）」を展開します。',y)
    y=picture('material-output.png',y,WIDTH)
    y=section(pdf,'２　「主線」の目の印を切り替える','左は保存した状態、右は「主線」だけを隠して白地に重ねた状態です。両方のコマで人物の輪郭などが消え、別の層にある吹き出しと台詞は見えたままです。',y)
    y=section(pdf,'３　消したい線が残ったとき','黒ベタやトーンなど別の層に分類された部分は残ります。目の印を戻し、ほかの層も１つずつ切り替えて確かめます。CLIPでは「原稿の素材」を開きます。',y)
    y=section(pdf,'どちらを選ぶか','１コマの絵と台詞を一緒に隠すなら18～19ページの「コマ別」を、ページ全体の線や影を直すならこのページの「素材別」を選んでください。',y)
    pdf.save()
    from pypdf import PdfReader
    from PIL import Image
    pages = PdfReader(target).pages
    if len(pages) != PAGE_COUNT:
        raise ValueError('Unexpected manual page count')
    for number, name in [(4, 'app-screen'), (18, 'panel-selection'), (19, 'panel-output'), (20, 'material-output')]:
        with Image.open(ROOT / 'assets' / (name + '.png')) as original:
            images = pages[number - 1].images
            if (len(images) != 1 or images[0].image.size != original.size or
                    images[0].image.convert('RGB').tobytes() != original.convert('RGB').tobytes()):
                raise ValueError(f'Manual page {number} differs from {name}.png')


if __name__ == '__main__':
    render()
