import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image
import test_manga
from clipvec.document import ClipDocument
from panel_layout import validate_panels
import manga


class PanelLayoutTests(unittest.TestCase):
    setUp = test_manga.PageTests.setUp
    boxes = [(0, 0, 580, 375), (0, 375, 580, 740)]

    def test_edges(self):
        self.assertEqual(validate_panels(self.boxes, 580, 750), tuple(self.boxes))
        for bad in ([], [[0,0,581,700]], [[0,0,1,True]], [[0,0,3,3],[2,2,8,8]],
                    [[i,0,i+1,1] for i in range(9)]):
            with self.assertRaises(ValueError):
                validate_panels(bad, 580, 750)

    def test_cancel_before_analysis(self):
        with patch("manga.worker", side_effect=AssertionError("unexpected analysis")), self.assertRaisesRegex(ValueError,"コマ指定"):
            manga.convert_page(self.page, ("clip",), layout="panels", panel_picker=lambda _: None)

    def test_clip_tree_and_pixels(self):
        def export(layout):
            result = manga.convert_page(self.page, ("clip",), layout=layout, panel_picker=self.boxes)
            path = next(result.directory.glob("*.clip"))
            doc = ClipDocument.load(str(path))
            self.addCleanup(doc.db.close)
            tree = list(doc.layer_tree())
            names = {r["MainId"]:r["LayerName"] for _,r,_ in tree if r["LayerFolder"]}
            text = [names.get(parent) for _,r,parent in tree if r["TextLayerString"]]
            self.assertEqual(len(text), 2)
            if layout == "panels":
                self.assertEqual(sorted(text),["01コマ目","02コマ目"])
                self.assertEqual([r["LayerName"] for _, r, parent in tree
                                  if r["LayerFolder"] and parent not in names],
                                 ["編集用の線と下絵", "ページ共通", "02コマ目", "01コマ目"])
                for fid,name in names.items():
                    if name.endswith("コマ目"):
                        group = [r["LayerName"] for _,r,parent in tree if parent==fid]
                        self.assertIn("用紙",group)
                        self.assertTrue(set(group) & {"主線","黒ベタ","保留・細部"})
                        self.assertTrue(any("｜形" in k for k in group))
            elif layout == "materials":
                self.assertEqual(text,["吹き出しと台詞"]*2)
            else:
                self.assertFalse(names)
            with Image.frombytes("RGBA", (580,750), self.merged(path),"raw","BGRA") as img:
                return np.array(img)
        base = export("flat")
        for layout in ["materials", "panels"]:
            with self.subTest(layout=layout):
                self.assertTrue(np.array_equal(base,export(layout)))

    def merged(self,path):
        import clipparse
        doc=clipparse.ClipFile()
        self.assertTrue(doc.load(str(path)))
        return doc.merged_image()

    def test_color_pixels_and_hidden_layers(self):
        from clipvec.raster import layer_render
        from PIL import ImageDraw
        source = Image.new('RGB',(300,200),(254,201,125))
        draw = ImageDraw.Draw(source)
        draw.rectangle((120,0,138,199), fill=(185,146,91))
        draw.rectangle((10,30,80,160),fill='black')
        draw.line((10,15,160,15),fill='black',width=2)
        source.save(self.page)
        result=manga.convert_page(self.page, ('clip',), layout='materials')
        doc=ClipDocument.load(str(next(result.directory.glob('*.clip'))))
        self.addCleanup(doc.db.close)
        rows={r['LayerName']:r for _,r,_ in doc.layer_tree()}
        self.assertEqual(rows['絵（フキダシなし・原寸）']['LayerVisibility'],0)
        self.assertEqual(rows['影の境界線']['LayerVisibility'],0)
        self.assertEqual(rows['主線']['LayerVisibility'],1)
        def pixel(name,y,x):
            return layer_render(doc.clip,doc.db,rows[name]['MainId'])[y,x,3]
        self.assertEqual(pixel('黒ベタ',70,40),255)
        self.assertEqual(pixel('主線',15,60),255)

    def test_readback_rejects_change(self):
        import layer_groups
        verify=layer_groups.verify
        def damage(doc,proof,*rest):
            folder=next(iter(proof[2]))
            doc.con.execute("UPDATE Layer SET LayerName='wrong' WHERE MainId=?", (folder,))
            verify(doc,proof,*rest)
        with patch.object(layer_groups,'verify',side_effect=damage), self.assertRaisesRegex(ValueError,'フォルダー名'):
            manga.convert_page(self.page, ('clip',),layout='materials')
