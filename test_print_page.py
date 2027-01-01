import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import manga
from clipvec.document import ClipDocument
from diagnostics import compare_images, output_size, preflight
from print_page import clip_line, join_bands, checked_review


class PrintTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_blank_and_changed_ink(self):
        blank = Image.new("RGBA",(4,260),"white")
        path = self.root/"diff.png"
        self.assertIsNone(compare_images(blank,blank,path)["ink_iou"])
        actual = blank.copy()
        blank.putpixel((0,255),(0,0,0,255))
        actual.putpixel((1,256),(0,0,0,255))
        actual.putpixel((2,256),(210,210,210,255))
        q = compare_images(blank,actual,path)
        self.assertEqual((q["ink_iou"],q["lost_ink"],q["added_ink"],q["changed_pixels"]),(0,1,1,3))
        with Image.open(path) as proof:
            self.assertEqual(proof.getpixel((0,255)),(212,32,38))
            self.assertEqual(proof.getpixel((1,256)),(22,92,221))

    def test_join_slanted_stroke_at_boundary(self):
        line = np.array([[100.,30.,2.,1.],[140.,70.,3.,.8]])
        first = list(clip_line(line,0,50))
        last = list(clip_line(line,50,100))
        join_bands(first,last,50)
        self.assertEqual(len(first),1)
        np.testing.assert_allclose(first[0][1],[120.,50.,2.5,.9])
        np.testing.assert_allclose(first[0][[0,-1]],line)
        # Do not join a neighbouring line.
        left = list(clip_line(line,0,50))
        join_bands(left,[last[0]+[4,0,0,0]],50)
        self.assertEqual(len(left),2)

    def test_limits_and_preflight(self):
        self.assertEqual(output_size((5000,8000),["clip"]),((5000,8000),1))
        self.assertLess(output_size((5001,8000),["clip"])[1],1)
        self.assertLess(output_size((20,8193),["clip"])[1],1)
        self.assertEqual(output_size((20,8193),["tiff"])[1],1)
        self.assertIn("原寸",preflight("samples/vector.clip",())[0])
        p = self.root/"tall.png"
        Image.new("L",(20,8193)).save(p)
        self.assertIn("縮小",preflight(p,["clip"])[0])
        self.assertNotIn("縮小",preflight(p,["tiff"])[0])

    def test_memory_estimate_and_unsupported_tiff(self):
        with patch("diagnostics.available_memory", return_value=1024):
            self.assertIn("空きメモリ不足", preflight("samples/vector.clip", ())[1])
        path = self.root/"floating.tif"
        Image.new("F", (70, 95)).save(path)
        with self.assertRaisesRegex(ValueError, "ビット深度は未対応"):
            preflight(path, ("clip",))

    def test_oriented_input_matches_saved_page(self):
        for ext in ("tiff", "jpeg", "png"):
            for rot in (6, 8):
                with self.subTest(ext=ext, rot=rot):
                    path = self.root/f"rotated-{rot}.{ext}"
                    image = Image.new("RGB", (50, 80), "white")
                    orientation = image.getexif()
                    orientation[274] = rot
                    image.save(path, exif=orientation)
                    self.assertIn("80×50 px", preflight(path, ("tiff",))[0])
                    result = manga.convert_page(path, ("tiff",))
                    with Image.open(next(result.directory.glob("*.tif*"))) as out:
                        self.assertEqual(out.size, (80, 50))

    def test_manual_correction_and_cancel(self):
        p = self.root/"dialogue.png"
        im = Image.new("RGB",(580,750),"white")
        draw = ImageDraw.Draw(im)
        draw.ellipse((100,100,400,300),outline="black",width=3)
        draw.text((155,180),"EDIT ME",font=ImageFont.truetype("arial.ttf",30),fill="black")
        im.save(p)
        with patch("cloud.call",side_effect=AssertionError("unexpected request")):
            with self.assertRaisesRegex(ValueError,"中止"):
                manga.convert_page(p,("clip",),True,"mock",review=lambda *_:None)
        def edit(image, rows, stage):
            if stage=="regions":
                return [dict(x=90,y=90,w=320,h=220,id=200,box=[0,0,320,220],vertical=False,manual=True)]
            return [dict(rows[0],text="修正済み",vertical=True)]
        out = manga.convert_page(p,("clip","psd","svg"),review=edit).directory
        doc = ClipDocument.load(str(out/"dialogue.clip"))
        self.addCleanup(doc.db.close)
        self.assertEqual([r["TextLayerString"] for _,r,_ in doc.layer_tree() if r["TextLayerString"]],["修正済み".encode()])
        self.assertIn("修正済み",(out/"dialogue.svg").read_text("utf8"))
        self.assertEqual((out/"dialogue.psd").read_bytes().count(b"8BIMTySh"),1)
        for bad in ("a"*401, "b\x00"):
            with self.assertRaises(ValueError):
                checked_review(lambda *_:[dict(x=0,y=0,w=40,h=20,id=1,text=bad)],im,[],"text")

    def test_a4_600dpi_roundtrip(self):
        p = self.root/"a4.png"
        size = (4961,7016)
        page = Image.new("RGB",size,"white")
        pen = ImageDraw.Draw(page)
        pen.rectangle((100,120,4800,3230),outline="black",width=15)
        pen.ellipse((1100,570,3300,1770),outline="black",width=14)
        pen.text((1500,1010),"A NEW DAY",font=ImageFont.truetype("arial.ttf",235),fill="black")
        pen.line((450,520,670,3120),fill="black",width=12)
        page.save(p,dpi=(600,600))
        with patch("cloud.call",side_effect=AssertionError("network")):
            dest = manga.convert_page(p,("clip","svg","psd","tiff")).directory
        doc = ClipDocument.load(str(dest/"a4.clip"))
        self.addCleanup(doc.db.close)
        self.assertEqual((doc.canvas["width"],doc.canvas["height"],doc.canvas["dpi"]),(*size,600))
        self.assertEqual(len([r for _,r,_ in doc.layer_tree() if r["TextLayerString"]]),1)
        svg = ET.parse(dest/"a4.svg").getroot()
        self.assertEqual(svg.get("viewBox"),"0 0 4961 7016")
        self.assertAlmostEqual(float(svg.get("width").removesuffix("in"))*600,4961)
        for ext in ("tiff","psd"):
            with Image.open(dest/("a4."+ext)) as out:
                self.assertEqual(out.size,size)
                if ext=="tiff":
                    self.assertAlmostEqual(out.info["dpi"][0],600)
        stats = json.loads((dest/"report.json").read_bytes())["pages"][0]
        self.assertEqual(stats["layer_size"],list(size))
        self.assertEqual(stats["dpi"],600)
        self.assertEqual(set(stats["comparisons"]),{"clip","svg","psd"})
        for score in stats["comparisons"].values():
            self.assertGreater(score["ink_iou"],.95)
            self.assertTrue((dest/score["difference"]).is_file())
