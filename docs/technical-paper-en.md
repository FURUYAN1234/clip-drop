# Separating flattened manga and measuring two vector representations

CLIP Drop v1.0.0 · Stable release · December 31, 2026

## Method

A Windows port of [STEP4](https://github.com/FURUYAN1234/nano-banana-pro/tree/eb5c26fe) separates artwork, balloon bodies, printed lettering and hidden editable text. TIFF preserves a flat, orientation-corrected 8-bit page at source dimensions. SVG, PSD and CLIP use a working image capped at 32 MP or 16 MP if CLIP is selected. Conversion in the product requires an OpenAI connection. TIFF-only export and existing .clip conversion do not send artwork. They still require the connection. The existing .clip input path is documented below.

Transparent areas are composited over white for analysis. Connected components across luminance thresholds and a gap-closing pass identify candidates. Erosion isolates seeds on either side of a narrow neck. Flood filling restores the original interiors. Geometry remains local. OpenAI receives sheets of up to 12 crops. The model returns IDs, text and direction. The mask limits compositing of generated background pixels. Unmasked pixels are checked against the working image.

The OpenAI models are gpt-6-luna and gpt-image-2.6-sunburst. [API setup and data flow](api-setup-en.md)



## Measurements

On a [2240 by 3168 page](https://github.com/FURUYAN1234/nano-banana-pro/blob/eb5c26fe/docs/assets/furu-manga-production/page-1.png), the converter separated 14 balloons including two touching ones. Readback found 14 editable type layers in each of PSD and CLIP. One type layer was edited in Photoshop 2026 and the page was displayed in CLIP STUDIO PAINT EX 4.1.4. This single page is not a population estimate. Old color printing, small lettering, signs and overlaps can lead to missed or extra regions. Check transcription, reconstructed background and rim artifacts.

The following counts are detector experiments, not a product procedure. On-device selection returned 14 regions at each of six heights (1200, 1600, 2000, 2600, 3168 and 4600 pixels). On the full-size scans of [Krazy Kat](https://commons.wikimedia.org/wiki/File:Krazy_Kat_1916-07-09.jpg) and [Little Nemo](https://commons.wikimedia.org/wiki/File:Little_Nemo_1905-10-15.jpg), on-device selection retained 1 of 24 and 3 of 32 candidates. Small balloons were missed. Selection counts are not accuracy scores.

![Original image, estimated background and moved SVG balloon](../assets/balloons.png)

We compared two renderings on three crops using the same centerlines and opacity. The control draws strokes at the median calibrated width in each crop. The fitted rendering fills an outline defined by the local calibrated widths. This comparison includes both width and rendering method. Rasterize at original size. Threshold luminance below 128, then divide the intersection of dark pixels by their union.

|Crop|Fixed width|Fitted|Outline only|
|---|---:|---:|---:|
|A|46.495%|55.355%|100%|
|B|37.385%|44.749%|100%|
|C|44.815%|53.406%|100%|

The SVG stores drawing widths calibrated from the estimated radius and ink density. One [hair path](../assets/pen-edit.png) has 148 width samples ranging from 2.26 to 5.88 px after calibration. Very fine tips can become thicker. Each path has one opacity value, weighted by painted area.

Calculated directly from the pixel counts and rounded at the end, the fitted strokes gained 7.363 to 8.859 percentage points of IoU. On crop B, the 95th percentile distance from a dark source pixel to the nearest predicted dark pixel rose from 18.028 to 18.111 pixels. On crop C, extra dark pixels increased from 6,918 to 7,050. Pen strokes can miss large fills. The separate outline path matched the three binary masks. These data do not measure color, screentone fidelity, smoothness or competitive rankings.

![Source, fixed, fitted and outline images for crop A](../assets/strokes.png)

Run python scripts/measure_ink.py page-1.png build/ink from the repository root. [Recorded data](vector-evidence.json) include crop bounds, median width, precision, recall and distance metrics. The new launcher selects stable releases only. Extract the new package separately to replace a beta-channel launcher. 更新を確認 looks for a newer stable release and can apply it if chosen. The change takes effect on the next launch.



## Layer-wise CLIP conversion and a line-art evaluation

CLIP Drop v0.1.0 · Experimental beta technical paper

Version 0.1.1 adds the PDF manual and includes the test projects in the Windows ZIP. The conversion measurements below were collected with the v0.1.0 setup described in this paper.

## Abstract

CLIP Drop reads .clip projects from Clip Studio Paint and exports SVG paths, a layered PSD, and a composite PNG. The evaluation uses a vector drawing, its rasterized counterpart, and a mixed project with vector geometry over raster line art. All three were authored in Clip Studio Paint EX 4.1.4.

## Method

The reader maps stored strokes to CLIP layer IDs. A cubic SVG centerline segment is determined by endpoints $P_0,P_1$ and controls $C_0,C_1$.

$$
B(t)=(1-t)^3P_0+3(1-t)^2tC_0+3(1-t)t^2C_1+t^3P_1,\qquad 0\le t\le1
$$

The converter uses stored cubic controls when available and approximates spline tangents from adjacent points. It reduces a radius $r$ and pointwise width factors $w_i$ to a constant SVG width $W=2r\sum_{i=1}^n w_i/n$.

For raster layers, the converter decodes the portion within the canvas. When the minimum and maximum alpha are 0 and 255, it thresholds antialiased edges using $M(x,y)=\mathbf{1}[\alpha(x,y)\ge128]$. VTracer fits closed paths to the resulting outlines and color regions. SVG layer groups record the route.

The PSD stores raster layers and rendered vector layers as pixels. When the CLIP file contains a full-size composite, that composite supplies the PNG and the merged PSD image. Otherwise the application composites the decoded PSD layers.

## Evaluation

All three projects are 1,600 × 1,200 pixels. We thresholded the reference composite and rendered SVG at luminance below 128 to obtain ink masks $A$ and $B$, then calculated $J=|A\cap B|/|A\cup B|$.

| Project | SVG conversion route | Ink IoU | Different RGBA pixels in PNG |
| --- | --- | ---: | ---: |
| Vector | Stored strokes | 92.2% | 0 |
| Raster | Outline trace | 94.5% | 0 |
| Mixed | Outline trace and stored strokes | 94.1% | 0 |

We reimported the mixed SVG into Clip Studio Paint and selected control points from both routes. We also opened the vector sample’s exported PSD in Photoshop 2026 and verified separate artwork and paper layers.

## Scope

These measurements describe three line-art fixtures. Compatibility is limited for variable width, Clip Studio brush rendering, adjustment layers, masks, and other application-specific editing features. The first release targets still projects of up to 24 million pixels and 250 layers on 64-bit Windows. It exports SVG for import into Illustrator.

## References

- [clipfile-rs](https://github.com/Aodaruma/clipfile-rs)
- [ClipParse](https://github.com/wamsoft/clipparse) and [PsdParse](https://github.com/wamsoft/psdparse)
- [VTracer](https://github.com/visioncortex/vtracer) and [resvg](https://github.com/linebender/resvg)

## Historical beta launcher behavior (superseded)

Extract the entire v0.1.2 package once. Start the top-level CLIP Drop.exe. It checks GitHub for newer releases, including beta builds, while the converter runs. It verifies the archive and payload hashes and switches versions on the next launch. Your drawings stay local. Previous versions remain on disk. Create an empty disable-auto-update.txt beside the launcher to opt out, and remove it to resume.

The launcher forwards arguments to the converter selected by active-version.txt. It checks the repository and asset name, limits expansion, verifies each manifest entry and stages the payload beside the existing version before replacing the version pointer. The conversion algorithm is unchanged.
