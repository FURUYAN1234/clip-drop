"""User edits persist through export errors. Isolated adjacent marks survive."""
from io import BytesIO
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image, ImageDraw
import manga
from conversion import _extract_composite_missing
from export_page import read_page
from print_page import checked_review


class ReviewSafetyTests(TestCase):
    def test_recovery_contains_only_confirmed_edits(self):
        with TemporaryDirectory() as folder:
            p = Path(folder)/"page.png"
            page = Image.new("RGB",(160,120),"white")
            ImageDraw.Draw(page).rectangle((30,30,40,40),fill="black")
            page.save(p)
            def review(image, rows, stage):
                region = dict(x=10,y=10,w=70,h=70,box=[5,5,60,60],manual=True,vertical=False)
                if stage=="regions":
                    return [dict(region,id=1),dict(region,id=2)]
                return [dict(region,id=1,text="訂正",vertical=True),dict(region,id=3,text="追加")]
            def recognize(_,image,rows):
                return [dict(r,text="未修正") for r in rows]
            with patch("manga.analyze",recognize),patch("manga.restore",side_effect=ValueError("failure")):
                with self.assertRaisesRegex(ValueError,"failure"):
                    manga.convert_page(p,("svg",),True,"mock",review=review)
            saved = json.loads(next(Path(folder).rglob("dialogue-recovery.json")).read_bytes())
            self.assertEqual([(r["id"],r["text"],r["vertical"]) for r in saved],
                             [(1,"訂正",True),(3,"追加",False)])

    def test_manual_area_precedes_ocr(self):
        class Page:
            width = height = 4000
        with self.assertRaisesRegex(ValueError,"800万"):
            checked_review(lambda *_:[dict(x=0,y=0,w=3000,h=3000,id=1,manual=True)],Page(),[],"regions")

    def test_adjacent_parallel_line(self):
        base = Image.new("RGBA",(80,100),"white")
        known = Image.new("L",base.size)
        for img,color in ((base,"black"),(known,255)):
            ImageDraw.Draw(img).line((40,10,40,90),fill=color,width=3)
        ref = base.copy()
        for x in (44,60):
            ImageDraw.Draw(ref).line((x,10,x,90),fill="black")
        result,_,x,y = _extract_composite_missing(ref,base,known)
        self.assertLessEqual(x,44)
        for i in (44,60):
            self.assertEqual(result.getpixel((i-x,30-y)),(0,0,0,255))

    def test_filter_cast_is_not_a_missing_stroke(self):
        base = Image.new("RGBA",(80,100),"white")
        ref = base.copy()
        ImageDraw.Draw(ref).rectangle((0,0,79,47),fill="gray")
        self.assertIsNone(_extract_composite_missing(ref,base,None,guard_full_canvas=True)[0])

    def test_large_dialogue_header(self):
        image = Image.new("RGBA",(10,10),"white")
        data = BytesIO()
        image.save(data,"PNG")
        pixels = data.getvalue()
        layer = dict(name="字形",left=0,top=0,bytes=len(pixels))
        records = [layer]+[dict(layer,dialogue=dict(text="漫"*400,vertical=True)) for _ in range(32)]
        manifest = json.dumps(dict(width=10,height=10,records=records,productionBytes=0),ensure_ascii=False).encode()
        self.assertGreater(len(manifest),32768)
        stream = BytesIO(struct.pack("<I",len(manifest))+manifest+pixels*33)
        self.assertEqual(len(list(read_page(stream))),33)
        with self.assertRaisesRegex(ValueError,"invalid-image"):
            next(read_page(BytesIO(struct.pack("<I",99999999))))
