"""CAD（DXF）解析：把 CAD 实体抽成结构化几何，供前端建模。

实体映射：
- LINE / LWPOLYLINE / POLYLINE / ARC → 折线（管道中心线）
- CIRCLE → 圆（检查井 / 井盖）
- POINT → 点（阀门 / 节点）
- TEXT / MTEXT → 文字标注
"""
import io
import math

import ezdxf


def _load_doc(content):
    """把字节流/路径加载成 ezdxf 文档；字节流按 DXF 常见编码（UTF-8 → GBK → latin-1）解码。"""
    if not isinstance(content, (bytes, bytearray)):
        return ezdxf.readfile(content)
    data = bytes(content)
    last = None
    for enc in ("utf-8", "gbk"):
        try:
            text = data.decode(enc)
        except UnicodeDecodeError:
            continue
        try:
            return ezdxf.read(io.StringIO(text))
        except Exception as e:  # noqa: BLE001
            last = e
    try:
        return ezdxf.read(io.StringIO(data.decode("latin-1")))
    except Exception as e:  # noqa: BLE001
        raise last or e


def parse(content) -> dict:
    """解析 DXF 字节流/文件路径，返回结构化几何。"""
    doc = _load_doc(content)
    msp = doc.modelspace()

    polylines = []
    circles = []
    texts = []
    points = []
    layers = set()

    def add_layer(layer):
        if layer:
            layers.add(str(layer))

    for e in msp:
        try:
            t = e.dxftype()
            layer = str(e.dxf.layer) if e.dxf.hasattr("layer") else "0"
            add_layer(layer)

            if t == "LINE":
                s, en = e.dxf.start, e.dxf.end
                polylines.append({"layer": layer, "closed": False,
                                  "points": [[s.x, s.y, s.z], [en.x, en.y, en.z]]})
            elif t == "LWPOLYLINE":
                elev = e.dxf.elevation if e.dxf.hasattr("elevation") else 0.0
                polylines.append({"layer": layer, "closed": bool(e.closed),
                                  "points": [[float(p[0]), float(p[1]), float(elev)] for p in e.get_points("xy")]})
            elif t == "POLYLINE":
                pts = [[v.dxf.location.x, v.dxf.location.y, v.dxf.location.z] for v in e.vertices]
                if len(pts) >= 2:
                    polylines.append({"layer": layer, "closed": bool(e.is_closed), "points": pts})
            elif t == "ARC":
                c = e.dxf.center
                polylines.append({"layer": layer, "closed": False,
                                  "points": _arc_points(c.x, c.y, c.z, e.dxf.radius,
                                                        e.dxf.start_angle, e.dxf.end_angle)})
            elif t == "CIRCLE":
                c = e.dxf.center
                circles.append({"x": c.x, "y": c.y, "z": c.z, "r": e.dxf.radius, "layer": layer})
            elif t == "POINT":
                p = e.dxf.location
                points.append({"x": p.x, "y": p.y, "z": p.z, "layer": layer})
            elif t in ("TEXT", "MTEXT"):
                if not e.dxf.hasattr("insert"):
                    continue
                ins = e.dxf.insert
                content = e.dxf.text if t == "TEXT" else e.text
                if not content or not str(content).strip():
                    continue
                texts.append({"x": ins.x, "y": ins.y, "z": ins.z if hasattr(ins, "z") else 0.0,
                              "text": str(content).strip(), "layer": layer})
        except Exception:
            continue

    bounds = _bounds(polylines, circles, points, texts)
    return {"polylines": polylines, "circles": circles, "texts": texts, "points": points,
            "layers": sorted(layers), "bounds": bounds,
            "counts": {"polylines": len(polylines), "circles": len(circles),
                       "texts": len(texts), "points": len(points)}}


def _arc_points(cx, cy, cz, r, a0, a1, seg=24):
    if a1 < a0:
        a1 += 360
    out = []
    for i in range(seg + 1):
        a = math.radians(a0 + (a1 - a0) * i / seg)
        out.append([cx + r * math.cos(a), cy + r * math.sin(a), cz])
    return out


def _bounds(polylines, circles, points, texts):
    xs, ys, zs = [], [], []
    for pl in polylines:
        for p in pl["points"]:
            xs.append(p[0]); ys.append(p[1]); zs.append(p[2])
    for c in circles:
        xs += [c["x"] - c["r"], c["x"] + c["r"]]
        ys += [c["y"] - c["r"], c["y"] + c["r"]]
        zs.append(c["z"])
    for p in points:
        xs.append(p["x"]); ys.append(p["y"]); zs.append(p["z"])
    for t in texts:
        xs.append(t["x"]); ys.append(t["y"]); zs.append(t["z"])
    if not xs:
        return None
    return {"minX": float(min(xs)), "maxX": float(max(xs)), "minY": float(min(ys)),
            "maxY": float(max(ys)), "minZ": float(min(zs)), "maxZ": float(max(zs))}
