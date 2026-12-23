"""PDF 里的 CAD 矢量线提取（PyMuPDF）：把 PDF 的矢量绘制抽成结构化几何。

说明：PDF 一般已丢失 CAD 图层语义，且是二维线（z=0），这里统一抽成折线 + 文字。
"""
import pymupdf as fitz


def parse(content) -> dict:
    doc = fitz.open(stream=content, filetype="pdf")
    polylines = []
    texts = []
    circles = []
    points = []

    for page in doc:
        # 矢量绘制：line / bezier / rect / quad
        for d in page.get_drawings():
            for item in d.get("items", []):
                kind = item[0]
                if kind == "l":
                    p1, p2 = item[1], item[2]
                    polylines.append({"layer": "drawing", "closed": False,
                                      "points": [[p1.x, p1.y, 0.0], [p2.x, p2.y, 0.0]]})
                elif kind == "c":
                    p1, p2, p3, p4 = item[1], item[2], item[3], item[4]
                    polylines.append({"layer": "drawing", "closed": False,
                                      "points": _bezier_points(p1, p2, p3, p4)})
                elif kind == "re":
                    r = item[1]
                    polylines.append({"layer": "drawing", "closed": True, "points": [
                        [r.x0, r.y0, 0.0], [r.x1, r.y0, 0.0], [r.x1, r.y1, 0.0],
                        [r.x0, r.y1, 0.0], [r.x0, r.y0, 0.0]]})
                elif kind == "qu":
                    q = item[1]
                    polylines.append({"layer": "drawing", "closed": True, "points": [
                        [q.ul.x, q.ul.y, 0.0], [q.ur.x, q.ur.y, 0.0],
                        [q.lr.x, q.lr.y, 0.0], [q.ll.x, q.ll.y, 0.0], [q.ul.x, q.ul.y, 0.0]]})

        # 文字
        for block in page.get_text("dict").get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    t = (span.get("text") or "").strip()
                    if not t:
                        continue
                    bbox = span.get("bbox")
                    texts.append({"x": bbox[0], "y": bbox[1], "z": 0.0, "text": t, "layer": "text"})

    bounds = _bounds(polylines, texts, page)
    doc.close()
    return {"polylines": polylines, "circles": circles, "texts": texts, "points": points,
            "layers": ["drawing", "text"], "bounds": bounds,
            "counts": {"polylines": len(polylines), "circles": len(circles),
                       "texts": len(texts), "points": len(points)}}


def _bezier_points(p1, p2, p3, p4, seg=16):
    out = []
    for i in range(seg + 1):
        t = i / seg
        mt = 1 - t
        x = mt ** 3 * p1.x + 3 * mt ** 2 * t * p2.x + 3 * mt * t ** 2 * p3.x + t ** 3 * p4.x
        y = mt ** 3 * p1.y + 3 * mt ** 2 * t * p2.y + 3 * mt * t ** 2 * p3.y + t ** 3 * p4.y
        out.append([float(x), float(y), 0.0])
    return out


def _bounds(polylines, texts, page):
    xs, ys = [], []
    for pl in polylines:
        for p in pl["points"]:
            xs.append(p[0]); ys.append(p[1])
    for t in texts:
        xs.append(t["x"]); ys.append(t["y"])
    if not xs:
        r = page.rect
        xs = [r.x0, r.x1]; ys = [r.y0, r.y1]
    return {"minX": float(min(xs)), "maxX": float(max(xs)),
            "minY": float(min(ys)), "maxY": float(max(ys)),
            "minZ": 0.0, "maxZ": 0.0}
