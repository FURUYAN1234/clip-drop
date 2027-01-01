import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw,ImageFont
import cloud,manga
from clipvec.document import ClipDocument


class PageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.page=self.root/"朝の原稿.png"
        img=Image.new("RGB",(580,750),"white")
        pen=ImageDraw.Draw(img)
        pen.rectangle((11,12,567,369),width=3,outline="black")
        pen.rectangle((11,386,567,737),width=3,outline="black")
        font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf",24)
        for y in (105,485):
            pen.ellipse((270,y,504,y+112),outline='black',width=3)
            pen.text((307,y+38),"A NEW DAY",fill="black",font=font)
        img.save(self.page)

    def test_local_layers(self):
        with patch("cloud.call",side_effect=AssertionError("network")):
            result=manga.convert_page(self.page,("clip","svg","psd","tiff"))
        report=json.loads((result.directory/"report.json").read_bytes())["pages"][0]
        self.assertEqual(report["balloons"],2)
        for ext in manga.FORMATS:
            self.assertTrue((result.directory/self.page.with_suffix("."+ext).name).is_file())
        doc=ClipDocument.load(str(next(result.directory.glob("*.clip"))))
        self.addCleanup(doc.db.close)
        self.assertEqual([r["TextLayerString"] for _,r,_ in doc.layer_tree() if r["TextLayerString"]],["要確認".encode()]*2)
        self.assertEqual(next(result.directory.glob("*.psd")).read_bytes().count(b"8BIMTySh"),2)

        psd=next(result.directory.glob("*.psd"))
        output=manga.convert_page(psd,("tiff",)).directory
        with Image.open(next(output.glob("*.tiff"))) as merged, Image.open(psd) as src:
            self.assertEqual(merged.convert("RGB").tobytes()==src.convert("RGB").tobytes(),True)

    def test_no_charge_for_flat_tiff(self):
        source=self.root/"multi.tif"
        with Image.open(self.page) as im:
            im.save(source,save_all=True,append_images=[im.copy()])
        with patch("cloud.call",side_effect=AssertionError("network")):
            dest=manga.convert_page(source,("tiff",),True,"").directory
        self.assertEqual(len(list(dest.glob("*.tiff"))),2)
        self.assertFalse(list(dest.glob("*.clip")))
        again=manga.convert_page(source,("tiff",)).directory
        self.assertNotEqual(again,dest)

    def test_formats(self):
        with Image.open(self.page) as img:
            for ext in ("jpeg","jpg","gif","avif","webp","bmp","png","jfif"):
                with self.subTest(ext=ext):
                    f=self.root/("image."+ext)
                    img.save(f)
                    res=manga.convert_page(f,("tiff",))
                    with Image.open(next(res.directory.glob("*.tiff"))) as out:
                        self.assertEqual(img.size,out.size)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            manga.convert_page(self.page,())
        with self.assertRaises(ValueError):
            manga.convert_page(self.page,("unknown",))
        bad=self.root/"broken.png"
        bad.write_bytes(b"this is not an image")
        with self.assertRaises(OSError):
            manga.convert_page(bad,("psd",))
        self.assertEqual(len(list(self.root.glob("*CLIP Drop*"))),0)

    def test_reject_unknown_key_and_wrong_host(self):
        self.assertFalse(hasattr(cloud, "GEMINI"))
        self.assertFalse(hasattr(cloud, "gemini"))
        self.assertEqual(tuple(cloud.MODELS.keys()), ("OpenAI",))
        self.assertEqual(cloud.HOSTS, {"OpenAI": "api.openai.com"})

        class FakeGeminiClient:
            provider = "Gemini"

            def request(self, *_args):
                raise AssertionError("non-OpenAI client must not send")

        with patch('cloud.http.client.HTTPSConnection') as net:
            for rejected in (
                "unsupported",
                "AIza" + "x" * 35,
                "AQ." + "x" * 35,
                "sk-ant-" + "x" * 35,
                "sk-or-" + "x" * 35,
                " sk-" + "x" * 35,
                FakeGeminiClient(),
            ):
                with self.subTest(rejected=rejected):
                    with self.assertRaises(ValueError):
                        cloud.verify_key(rejected)
            net.assert_not_called()
        with patch("cloud.call", return_value={"data": [{"id": "gpt-6-luna"}, {"id": "gpt-image-2.6-sunburst"}]}) as api:
            self.assertEqual(cloud.verify_key("sk-" + "x" * 40), "OpenAI")
            self.assertEqual(api.call_args.args[1], "/v1/models")

    def test_cloud_analyze_and_restore_openai_only(self):
        import base64
        import io
        import numpy as np

        page = Image.new("RGBA", (120, 120), "white")
        rows = [{"id": 1, "x": 10, "y": 10, "w": 40, "h": 40, "vertical": True}]
        mask = np.zeros((120, 120), dtype=bool)
        mask[10:50, 10:50] = True

        with patch("cloud.http.client.HTTPSConnection") as net:
            with self.assertRaises(ValueError):
                cloud.analyze("AIza" + "x" * 35, page, rows)
            with self.assertRaises(ValueError):
                cloud.restore("AQ." + "x" * 35, page, mask)
            net.assert_not_called()

        reply_json = {"output": [{"content": [{"type": "output_text", "text": json.dumps({"bubbles": [{"id": 1, "vertical": True, "text": "おはよう"}]})}]}]}
        with patch("cloud.call", return_value=reply_json) as api:
            result = cloud.analyze("sk-" + "x" * 40, page, rows)
            self.assertEqual(api.call_args.args[1], "/v1/responses")
            self.assertEqual(result[0]["text"], "おはよう")

        buf = io.BytesIO()
        Image.new("RGBA", (1024, 1024), "white").save(buf, "PNG")
        b64_img = base64.b64encode(buf.getvalue()).decode("ascii")
        with patch("cloud.call", return_value={"data": [{"b64_json": b64_img}]}) as api:
            restored = cloud.restore("sk-" + "x" * 40, page, mask)
            self.assertEqual(api.call_args.args[1], "/v1/images/edits")
            self.assertEqual(restored.size, page.size)

    def test_16bit_and_transparent(self):
        import numpy as np
        gray=np.arange(256,dtype=np.uint16).reshape((16,16))*257
        for ext in ("png","tiff"):
            f=self.root/("ramp."+ext)
            Image.fromarray(gray).save(f)
            dest=manga.convert_page(f,("tiff",)).directory
            with Image.open(next(dest.glob("*.tiff"))) as result:
                self.assertEqual(list(result.convert("L").get_flattened_data()),list(range(256)))
        with Image.open(self.page) as image:
            rgba=image.convert("RGBA")
            rgba.putalpha(image.convert("L").point(lambda x:255-x))
            rgba.save(self.page)
        out=manga.convert_page(self.page,("svg",))
        self.assertIn("吹き出し 2個",out.summary)

    def test_early_rejection(self):
        with patch("cloud.http.client.HTTPSConnection") as conn:
            for prefix in ("sk-ant-","sk-or-"):
                with self.assertRaises(ValueError):
                    cloud.verify_key(prefix+"x"*35)
            guard=cloud.cancelled.set(lambda:True)
            try:
                with self.assertRaises(ValueError):
                    cloud.call("sk-"+"x"*35,"/v1/responses",{})
            finally:
                cloud.cancelled.reset(guard)
            conn.assert_not_called()
        with patch("cloud.call",return_value={"data":[{"id":"gpt-6-luna"}]}):
            with self.assertRaisesRegex(ValueError,"gpt-image"):
                cloud.verify_key("sk-"+"x"*35)

    def test_preserve_completed_pages(self):
        f=self.root/"pages.tif"
        with Image.open(self.page) as image:
            image.save(f,save_all=True,append_images=[image.copy()])
        with patch("manga.analyze",side_effect=[[],ValueError("429")]):
            with self.assertRaisesRegex(ValueError,"2ページ目"):
                manga.convert_page(f,("tiff","svg"),True,"mock")
        dest=self.root/"pages - CLIP Drop"
        self.assertTrue((dest/"pages-001.svg").is_file())
        self.assertFalse((dest/"pages-002.tiff").exists())
        self.assertEqual(json.loads((dest/"report.json").read_bytes())["completed"],1)

    def test_short_dialogue_sent_for_recognition(self):
        folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        fonts = [folder / name for name in ("yumin.ttf", "msgothic.ttc", "YuGothR.ttc")
                 if (folder / name).is_file()]
        self.assertTrue(fonts, "Install the Windows Japanese supplemental fonts")
        for path in fonts:
            with self.subTest(font=path.name):
                font = ImageFont.truetype(path, 24)
                for words in ("え？","No!","WHAT? NOW?","ミク、そっち！"):
                    im=Image.new("RGB",(660,830),"white")
                    draw=ImageDraw.Draw(im)
                    draw.ellipse((150,240,510,480),outline="black",width=4)
                    draw.text((330,360),words,anchor="mm",font=font,fill="black")
                    im.save(self.page)
                    with patch("manga.analyze",return_value=[]) as check:
                        manga.convert_page(self.page,("svg",),True,"stub")
                        self.assertTrue(check.called and check.call_args.args[2],words)

    def test_background_failure_recovers_text(self):
        def sample(api,page,rows):
            return [dict(r,text="HELLO") for r in rows]
        with patch("manga.analyze",side_effect=sample),patch("manga.restore",side_effect=ValueError("429")):
            with self.assertRaisesRegex(ValueError,"429"):
                manga.convert_page(self.page,("tiff","svg"),True,"stub")
        self.assertEqual(len(list(self.root.rglob("dialogue-recovery.json"))),1)
        self.assertEqual(len(list(self.root.rglob("*.tiff"))),1)

    def test_overlapping_candidates_do_not_steal_pixels(self):
        import numpy as np
        a=dict(id=1,x=0,y=1,w=6,h=4)
        b=dict(id=2,x=4,y=0,w=4,h=6)
        for row in (a,b):
            Image.new("L",(row["w"],row["h"]),1).save(self.root/f"region-{row['id']}.png")
        selected=manga.selected_mask(self.root,(8,6),[a])
        self.assertEqual(int(selected.sum()),24)
        self.assertTrue(selected[1:5,4:6].all())
        self.assertEqual(int(manga.selected_mask(self.root,(8,6),[a,b]).sum()),40)

    def test_recover_completed_ocr_batches(self):
        def scan(tmp,mode):
            (tmp/"regions.json").write_text(json.dumps([dict(id=i) for i in range(30)]))
        with patch("manga.worker",side_effect=scan),patch("manga.likely_type",return_value=True),patch(
                "manga.analyze",side_effect=[[dict(id=1,text="A")],[dict(id=14,text="B")],ValueError("429")]):
            with self.assertRaisesRegex(ValueError,"429"):
                manga.convert_page(self.page,("tiff","svg"),True,"mock")
        data=json.loads(next(self.root.rglob("dialogue-recovery.json")).read_bytes())
        self.assertEqual([r["text"] for r in data],["A","B"])
        self.assertEqual(len(list(self.root.rglob("*.tiff"))),1)

    def test_12bit_grayscale_stops_before_conversion(self):
        import struct
        f=self.root/"packed.tif"
        tags=[(256,4,2),(257,4,2),(258,3,12),(259,3,1),(262,3,1),
              (273,4,8+2+9*12+4),(277,3,1),(278,4,2),(279,4,6)]
        f.write_bytes(struct.pack("<2sHIH",b"II",42,8,len(tags))+
                      b"".join(struct.pack("<HHII",tag,kind,1,value) for tag,kind,value in tags)+
                      bytes(4)+bytes.fromhex("000fff800fff"))
        with self.assertRaisesRegex(ValueError,"ビット深度"):
            manga.convert_page(f,("tiff",))
        self.assertFalse(list(self.root.glob("packed - CLIP*")))

    def test_worker_writes_independent_tiles(self):
        dest=self.root/"masks"
        dest.mkdir()
        with Image.open(self.page) as im:
            im.convert("RGBA").save(dest/"page.png")
        manga.worker(dest,"scan")
        rows=json.loads((dest/"regions.json").read_bytes())
        self.assertGreaterEqual(len(rows),2)
        for r in rows:
            tile=manga.region_tile(dest,r)
            self.assertEqual(tile.shape,(r["h"],r["w"]))
            self.assertTrue((tile==2).any())
            mask=manga.selected_mask(dest,(580,750),[r])
            self.assertEqual(int(mask.sum()),int((tile>0).sum()))

    def test_white_page(self):
        Image.new("RGB",(200,300),"white").save(self.page)
        result=manga.convert_page(self.page,("svg","psd","clip"))
        self.assertIn("未検出",result.summary)


if __name__=="__main__":
    unittest.main()
