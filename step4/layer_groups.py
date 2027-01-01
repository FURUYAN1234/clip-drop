"""Group editable layers without flattening text or vector caches."""
import numpy as np
from clipvec.raster import layer_render
from panel_layout import validate_panels


def organize(doc, art_id, art, layout, panels, entries, bodies, lettering, materials, balloon_owners):
    if layout not in ("materials", "panels"):
        raise ValueError("invalid-layout")
    h, w = art.shape[:2]
    if layout == "panels":
        panels = validate_panels(panels, w, h)
    else:
        panels = ()
    root = doc.con.execute("SELECT CanvasRootFolder FROM Canvas").fetchone()[0]
    ids = [row["MainId"] for _, row, _ in doc.layer_tree()]
    if len(lettering) != len(entries) or len(bodies) != len(entries):
        raise ValueError("CLIPの台詞と吹き出しの対応を確認できません。")
    if panels and (len(balloon_owners) != len(entries) or
                   any(type(i) is not int or i not in (*range(len(panels)+1),9) for i in balloon_owners)):
        raise ValueError("吹き出しの所属先を照合できません。")
    parts = {}
    for idx, (entry, body, (ink, text, _)) in enumerate(zip(entries, bodies, lettering, strict=True)):
        for layer in (body, ink, text):
            parts[layer] = balloon_owners[idx] if panels else 0
    editing = [i for i in ids if i != art_id and i not in parts]
    folders = {}
    blank = np.zeros_like(art)

    def folder(name, children):
        lid = doc.add_raster_layer(name, blank, below=art_id)
        folders[lid] = (name, children)
        return lid

    top = []
    if editing:
        top.append(folder("編集用の線と下絵", editing))
    pieces = {}
    labels = ("用紙", "主線", "黒ベタ", "網点トーン", "ハッチング", "濃淡トーン",
              "保留・細部", "基本色", "1影", "2影", "ハイライト", "色トレス線", "影の境界線")
    if materials is None or not np.array_equal((materials & 127) > 0, art[:,:,3] > 0):
        raise ValueError("CLIPの素材分解を照合できません。")
    doc.set_layer_props(art_id, visible=False)
    top.insert(0, art_id)
    mask = np.zeros((h, w), dtype=np.uint8)
    for i,(x,y,r,b) in enumerate(panels,1):
        mask[y:b,x:r] = i
    owners = materials & 127
    for i in [0, *range(len(panels), 0, -1), 9]:
        children = []
        take = mask == i
        if take.any():
            for k, label in enumerate(labels,1):
                guide = k == 13
                region = take & ((materials >= 128) if guide else (owners == k))
                if not region.any():
                    continue
                blank[region] = (62,110,245,255) if guide else art[region]
                lid = doc.add_raster_layer(label, blank, below=art_id)
                blank[region] = 0
                doc.set_layer_props(lid, visible=not guide)
                pieces[lid] = (i,k)
                children.append(lid)
            if not children and i:
                children.append(doc.add_raster_layer("原稿", blank, below=art_id))
        if not panels:
            if children:
                top.append(folder("原稿の素材", children))
            if parts:
                top.append(folder("吹き出しと台詞", [lid for lid in ids if lid in parts]))
            break
        children.extend(lid for lid in ids if parts.get(lid) == i)
        if children:
            name = {0:"ページ共通", 9:"枠をまたぐ演出"}.get(i, f"{i:02d}コマ目")
            top.append(folder(name, children))
    selected = next((lid for lid,(i,k) in pieces.items() if i == (1 if panels else 0) and k != 13),
                    next(iter(pieces),art_id))
    # Finish creating siblings before changing any parent links.
    def chain(parent, children):
        doc.con.executemany("UPDATE Layer SET LayerNextIndex=? WHERE MainId=?",
                            zip(children[1:]+[0], children))
        doc.con.execute("UPDATE Layer SET LayerFirstChildIndex=? WHERE MainId=?", (children[0],parent))
        doc._invalidate_render_cache(parent)

    for lid, (_,children) in folders.items():
        doc.con.execute("UPDATE Layer SET LayerFolder=1,LayerType=0,LayerVisibility=1 WHERE MainId=?", (lid,))
        chain(lid, children)
    chain(root, top)
    doc.con.execute("UPDATE Canvas SET CanvasCurrentLayer=?", (selected,))
    doc.con.execute("UPDATE Layer SET LayerSelect=(MainId=?)", (selected,))
    return root, top, folders, pieces, panels


def verify(doc, proof, art, materials):
    root, top, folders, pieces, panels = proof
    rows = list(doc.layer_tree())
    expected = {root:top, **{lid:children for lid,(_,children) in folders.items()}}
    actual = {}
    for _,row,parent in rows:
        lid = row["MainId"]
        actual.setdefault(parent, []).append(lid)
        if lid in folders and (not row["LayerFolder"] or row["LayerName"] != folders[lid][0]):
            raise ValueError("CLIPのフォルダー名を確認できません。")
    if actual != expected or len({row["MainId"] for _,row,_ in rows}) != len(rows):
        raise ValueError("CLIPのレイヤー所属を確認できません。")
    if pieces:
        mask = np.zeros(art.shape[:2], dtype=np.uint8)
        for i,(x,y,r,b) in enumerate(panels,1):
            mask[y:b,x:r] = i
        for lid, (i,k) in pieces.items():
            rgba = layer_render(doc.clip,doc.db,lid)
            if rgba is None:
                raise ValueError("CLIPの原稿を復元できません。")
            for y in range(0,len(mask),128):
                band = slice(y,y+128)
                source = materials[band]
                region = (mask[band] == i) & ((source >= 128) if k == 13 else ((source & 127) == k))
                pixels = (62,110,245,255) if k == 13 else art[band]
                if not np.array_equal(rgba[band],np.where(region[:,:,None],pixels,0)):
                    raise ValueError("CLIPのコマ画像が一致しません。")
