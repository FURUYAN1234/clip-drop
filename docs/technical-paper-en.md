# Separating flattened manga and measuring two vector representations

> Distribution of v1.0.1 remains paused while Microsoft investigates a possible false positive (do not use v1.0.1, restore quarantined files or change security settings). Version 1.0.2 removes the outer launcher and startup update checks: for initial setup, extract the ZIP into a new empty folder, keep the CLIP Drop folder name unchanged and launch CLIP Drop.exe directly. After connecting to OpenAI, choosing “更新を確認” checks official GitHub stable releases and, after confirmation, automatically downloads, verifies and extracts a newer release, closes the old app and launches the new app in the same location (unavailable while converting; API keys are not saved or carried over, so reconnect). Because v1.0.4 is unsigned, Windows may display a blue “Windows protected your PC” screen or an unverified publisher warning on first launch (distinct from the v1.0.1 Defender detection; keep protection enabled).

CLIP Drop v1.0.4

## Layer layouts in v1.0.4

SVG, PSD and CLIP output from images gains three layouts: by material (default), by panel, and without material splitting. Layout processing is local. The content and structure of OpenAI requests are unchanged. TIFF output and existing .clip input are not affected.

Material classification adapts the local ink geometry and color votes of AI Tracer Nazori-kun 1.0.0 (MIT). Each pixel of the artwork without balloons is assigned to one of paper, main line, solid black, screentone, hatching, tonal shading, unclassified detail, base color, first shadow, second shadow, highlight or colored line; empty materials are omitted. Shadow boundaries are a hidden guide layer. The visible layers are recomposited, and saving stops if alpha differs or any RGB channel differs by more than eight levels. This check does not establish that the classification is meaningful.

For the panel layout, the user draws 1 to 8 non-overlapping rectangles before upload. Coordinates are output pixels with exclusive right and bottom edges. Artwork pixels are cut by rectangle, and pixels outside all rectangles are page-common. A balloon wholly inside a rectangle belongs to that panel; one crossing a rectangle edge goes to 「枠をまたぐ演出」. Panel borders are not detected automatically.

PSD, SVG and CLIP place estimated material layers in material or panel folders. After saving CLIP, the exporter checks folder membership and compares each material layer against the corresponding original pixels.

The measurements below are records from earlier versions and do not evaluate the v1.0.4 layouts.


## Update and conversion checks in v1.0.2

Only the update button checks for a newer stable release. After consent the app checks the ZIP against the official SHA-256 digest and verifies the extracted files. It refuses to switch while another window or the bundled MCP server is using the installation. The upgrade test used a simulated prior interface and release response with the candidate ZIP. Windows displayed publisher prompts. The prior interface exited and the new executable started at the same location.

The restarted executable converted one 1,080 × 755 px manga image through the bundled MCP server. Reading the outputs back yielded 12 CLIP layers, including three separate balloon shapes and three editable dialogue layers. PSD and SVG contained the same three dialogue strings. Ink IoU was 98.3% for all three formats. The TIFF matched every RGB pixel of the input. This is a single example, not a prediction for other pages.

## Method

A Windows port of [STEP4](https://github.com/FURUYAN1234/nano-banana-pro/tree/eb5c26fe) separates artwork, balloon bodies, printed lettering and hidden editable text. TIFF preserves a flat, orientation-corrected 8-bit page at source dimensions. Inputs are limited to 512 MiB, 16,384 px on the longest side, 105 MP, and up to 100 pages for multi-page TIFF. In v1.0.1, SVG, PSD and CLIP use a working image capped at 40 MP (longest side 16,384 px for SVG/PSD, and 8,192 px per side when CLIP is selected; raised from 32 MP and 16 MP with CLIP in v1.0.0). An A4 page at 600 dpi (4,961 × 7,016 px) fits at full size even with CLIP selected. CLIP output allows up to 32 balloons, 80 MP total record pixels (page plus twice the balloon regions), and up to 128 candidates. Conversion in the product requires an OpenAI connection. TIFF-only export and existing .clip conversion do not send artwork. They still require the connection. The existing .clip input path is documented below.

Transparent areas are composited over white for analysis. Connected components across luminance thresholds and a gap-closing pass identify candidates. Erosion isolates seeds on either side of a narrow neck. Flood filling restores the original interiors. Geometry remains local. OpenAI receives sheets of up to 12 crops. The model returns IDs, text and direction. The mask limits compositing of generated background pixels. Unmasked pixels are checked against the working image in 256 px horizontal bands.

Input DPI between 72 and 1,200 is preserved (otherwise defaulting to 600 dpi), scaled proportionally if layered output is downscaled (while TIFF keeps original dimensions and DPI), and written to TIFF, SVG (physical inch dimensions and `data-dpi`), PSD, and CLIP. To bound memory on large pages, detection analyzes a downscaled copy above 32 MP (16 MP when CLIP is selected) before mapping masks back to original pixels to refine rims and glyphs. Pen-stroke extraction above 16 MP processes horizontal bands at least 256 px tall with 96 px overlap, clipping strokes to half-open strips and joining only mutually unambiguous endpoints. Pen-stroke SVG output (`ink.xml`) stops above 96 MiB and asks the user to split pages.

Enabling the optional “事前診断・吹き出し確認” checkbox (GUI only; not used by MCP) inserts three local checkpoints: a preflight check before upload/conversion showing dimensions, scaling, estimated image buffer memory (11 bytes/px layered or 4 bytes/px TIFF-only, noting separate working memory) and available Windows RAM; a pre-upload region editor (exclude/reinstate including heuristic-rejected candidates, add/move/resize manual regions up to 8 MP, left-right/top-bottom split, vertical/horizontal toggle, up to 128 regions); and a post-recognition dialogue editor (up to 400 characters, 24 lines, no blank internal lines, vertical/horizontal toggle). Canceling or excluding all regions avoids sending artwork to OpenAI. Confirmed dialogue edits update editable text layers and `dialogue-recovery.json`.

After saving, each layered output (CLIP, PSD, and SVG rendered on its original pixel grid) is compared against the working image in 256 px bands to compute ink IoU (luminance below 128), changed pixels, and lost/added ink, writing `*.diff.png` (red = lost ink, blue = added ink, yellow = other color differences) and recording scores in `report.json`. Results can be inspected in the app via “差分を見る”.

The OpenAI models are gpt-6-luna and gpt-image-2.6-sunburst. [API setup and data flow](api-setup-en.md)

## Measurements

The empirical checks, tables, figures and [recorded data](vector-evidence.json) below are v1.0.0 measurements. CLIP Drop v1.0.1 was not re-verified on an actual CLIP STUDIO PAINT EX 4.1.4 installation; do not read these v1.0.0 records as new v1.0.1 EX 4.1.4 measurements.

In v1.0.0, on a [2240 by 3168 page](https://github.com/FURUYAN1234/nano-banana-pro/blob/eb5c26fe/docs/assets/furu-manga-production/page-1.png), the converter separated 14 balloons including two touching ones. Readback found 14 editable type layers in each of PSD and CLIP. One type layer was edited in Photoshop 2026 and the page was displayed in CLIP STUDIO PAINT EX 4.1.4. This single page is not a population estimate. Old color printing, small lettering, signs and overlaps can lead to missed or extra regions. Check transcription, reconstructed background and rim artifacts.

The following counts are v1.0.0 detector experiments, not a product procedure. On-device selection returned 14 regions at each of six heights (1200, 1600, 2000, 2600, 3168 and 4600 pixels). On the full-size scans of [Krazy Kat](https://commons.wikimedia.org/wiki/File:Krazy_Kat_1916-07-09.jpg) and [Little Nemo](https://commons.wikimedia.org/wiki/File:Little_Nemo_1905-10-15.jpg), on-device selection retained 1 of 24 and 3 of 32 candidates. Small balloons were missed. Selection counts are not accuracy scores.

![Original image, estimated background and moved SVG balloon](../assets/balloons.png)

In v1.0.0, we compared two renderings on three crops using the same centerlines and opacity. The control draws strokes at the median calibrated width in each crop. The fitted rendering fills an outline defined by the local calibrated widths. This comparison includes both width and rendering method. Rasterize at original size. Threshold luminance below 128, then divide the intersection of dark pixels by their union.

|Crop|Fixed width|Fitted|Outline only|
|---|---:|---:|---:|
|A|46.495%|55.355%|100%|
|B|37.385%|44.749%|100%|
|C|44.815%|53.406%|100%|

The SVG stores drawing widths calibrated from the estimated radius and ink density. One [hair path](../assets/pen-edit.png) has 148 width samples ranging from 2.26 to 5.88 px after calibration. Very fine tips can become thicker. Each path has one opacity value, weighted by painted area.

Calculated directly from the pixel counts and rounded at the end, the fitted strokes gained 7.363 to 8.859 percentage points of IoU. On crop B, the 95th percentile distance from a dark source pixel to the nearest predicted dark pixel rose from 18.028 to 18.111 pixels. On crop C, extra dark pixels increased from 6,918 to 7,050. Pen strokes can miss large fills. The separate outline path matched the three binary masks. These data do not measure color, screentone fidelity, smoothness or competitive rankings.

![Source, fixed, fitted and outline images for crop A](../assets/strokes.png)

Run python scripts/measure_ink.py page-1.png build/ink from the repository root. [Recorded data](vector-evidence.json) include crop bounds, median width, precision, recall and distance metrics.

For v1.0.1 additions—40 MP / 8,192 px limits, A4 600 dpi (4,961 × 7,016 px) roundtrip, banded stroke extraction and seam joining, preflight/region/dialogue review and cancel safety, and diff/IoU reporting—behavior is verified by local automated tests (`test_print_page.py`, `test_region_editor.py`, `test_review_safety.py`), without new CLIP STUDIO PAINT EX 4.1.4 machine verification.

The new launcher selects stable releases only. 更新を確認 looks for a newer stable release and can apply it if chosen. The change takes effect on the next launch.

## Layer-wise CLIP conversion and a line-art evaluation

Each of five conversion runs with v1.0.0 gave the same ink intersection and union counts. Vector yielded 30,164 and 32,719, raster 29,345 and 31,070, and mixed 37,361 and 39,705. The Windows package includes vector.clip, raster.clip and mixed.clip in app-1.0.1/samples (app-1.0.0/samples in v1.0.0). The following measurements concern saved .clip projects. The flattened-page benchmark above evaluates a separate conversion path.

## Abstract

CLIP Drop reads .clip projects from Clip Studio Paint and exports SVG paths, a layered PSD, and a composite PNG. The evaluation uses a vector drawing, its rasterized counterpart, and a mixed project with vector geometry over raster line art. All three were authored in Clip Studio Paint EX 4.1.4.

## Method

The reader maps stored strokes to CLIP layer IDs. A cubic SVG centerline segment is determined by endpoints $P_0,P_1$ and controls $C_0,C_1$.

$$
B(t)=(1-t)^3P_0+3(1-t)^2tC_0+3(1-t)t^2C_1+t^3P_1,\qquad 0\le t\le1
$$

The converter uses stored cubic controls when available and approximates spline tangents from adjacent points. It reduces a radius $r$ and pointwise width factors $w_i$ to a constant SVG width $W=2r\sum_{i=1}^n w_i/n$.

For raster layers, the converter decodes the portion within the canvas. When the minimum and maximum alpha are 0 and 255, it thresholds antialiased edges using $M(x,y)=\mathbf{1}[\alpha(x,y)\ge128]$. VTracer fits closed paths to the resulting outlines and color regions. SVG layer groups record the route.

The PSD stores raster layers and rendered vector layers as pixels. When the CLIP file contains a full-size composite, that composite supplies the PNG and the merged PSD image. Otherwise the application composites the decoded PSD layers. Resolution (DPI) is preserved in the exported PNG and conversion memo (`.txt`).

In v1.0.1, stroke parsing separates approximations (averaged width/opacity, spline-to-cubic Bezier) from structural omissions (unsupported stroke or curve records and unreadable stroke blocks). Supported strokes remain intact under `data-route="native"`. When omissions exist, the converter first diffs stored layer pixels (if present) against rendered native strokes (premultiplied RGBA diff > 32, connected components of at least 4 pixels outside a 3 px halo or non-adjacent) and adds a separate supplement layer `<name>（未対応ストローク補完）` to SVG (`data-route="supplement"`, preferring VTracer paths and embedding PNG only if tracing yields 0 paths) and PSD. If a visible omitted layer lacks stored layer pixels, it diffs the saved full-size composite against the pre-supplement PSD composite in 256 px bands (suppressed if visible adjustment/filter layers alter more than 25% of the canvas) and adds a separate `未対応ストローク補完` layer to SVG and PSD. If neither layer pixels nor a full-size composite is available—or the omitted layer is hidden without pixels—no supplement is fabricated and a priority warning is written to the memo and summary. Estimated supplements also emit a warning advising diff review.

When a full-size saved composite exists, v1.0.1 renders the exported SVG and composites the saved PSD to compare both against the full-size preview, recording ink IoU (or N/A when no ink is present) and changed pixels in the conversion memo and summary and writing `*.svg.diff.png` and `*.psd.diff.png`.

## Evaluation

All three projects are 1,600 × 1,200 pixels. In v1.0.0, we thresholded the reference composite and rendered SVG at luminance below 128 to obtain ink masks $A$ and $B$, then calculated $J=|A\cap B|/|A\cup B|$.

| Project | SVG conversion route | Ink IoU | Different RGBA pixels in PNG |
| --- | --- | ---: | ---: |
| Vector | Stored strokes | 92.2% | 0 |
| Raster | Outline trace | 94.4% | 0 |
| Mixed | Outline trace and stored strokes | 94.1% | 0 |

In v1.0.0, we reimported the mixed SVG into Clip Studio Paint and selected control points from both routes. We also opened the vector sample’s exported PSD in Photoshop 2026 and verified separate artwork and paper layers.

The table and Clip Studio Paint EX 4.1.4 / Photoshop 2026 checks above are historical v1.0.0 measurements; v1.0.1 was not re-verified on Clip Studio Paint EX 4.1.4. The v1.0.1 partial-vector estimation, non-fabrication guards, 40 MP limit, DPI preservation, and diff scoring are covered by automated regression tests (`test_partial_vectors.py`, `test_converter.py`, `test_review_safety.py`) using copies of `vector.clip` and `mixed.clip`.

## Scope

These measurements describe three line-art fixtures measured in v1.0.0. Compatibility is limited for variable width, Clip Studio brush rendering, adjustment layers, masks, and other application-specific editing features. Estimated supplements for unsupported vector strokes depend on stored layer pixels or a full-size composite and should be verified with the diff images and conversion memo. In v1.0.1, the .clip reader accepts still projects of up to 40 million pixels, 16,000 px on the longest side, and 250 layers (nesting depth up to 30) on 64-bit Windows (up from 24 million pixels in v1.0.0). It exports SVG for import into Illustrator.

## References

- [clipfile-rs](https://github.com/Aodaruma/clipfile-rs)
- [ClipParse](https://github.com/wamsoft/clipparse) and [PsdParse](https://github.com/wamsoft/psdparse)
- [VTracer](https://github.com/visioncortex/vtracer) and [resvg](https://github.com/linebender/resvg)
