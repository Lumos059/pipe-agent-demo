"""扫描图自动提取：颜色叉检测 + 绿色管线中心线（numpy，无 OpenCV/OCR）。

颜色阈值是默认值，需按实际图纸微调；识别结果仍可被校准 JSON 覆盖。
"""
import pymupdf as fitz
import numpy as np


def render_rgb(content, dpi=150):
    doc = fitz.open(stream=content, filetype="pdf")
    page = doc[0]
    pix = page.get_pixmap(dpi=dpi)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    rgb = arr[:, :, :3].astype(np.int16)
    doc.close()
    return rgb


def _mask(rgb, r=None, g=None, b=None, rmax=None, gmax=None, bmax=None):
    m = np.ones(rgb.shape[:2], dtype=bool)
    if r is not None:
        m &= rgb[:, :, 0] >= r
    if g is not None:
        m &= rgb[:, :, 1] >= g
    if b is not None:
        m &= rgb[:, :, 2] >= b
    if rmax is not None:
        m &= rgb[:, :, 0] <= rmax
    if gmax is not None:
        m &= rgb[:, :, 1] <= gmax
    if bmax is not None:
        m &= rgb[:, :, 2] <= bmax
    return m


def _cluster(mask, cell=16, min_ratio=0.04):
    h, w = mask.shape
    pts = []
    for y0 in range(0, h, cell):
        for x0 in range(0, w, cell):
            y1, x1 = min(h, y0 + cell), min(w, x0 + cell)
            block = mask[y0:y1, x0:x1]
            if block.mean() < min_ratio:
                continue
            yy, xx = np.nonzero(block)
            pts.append((int(x0 + xx.mean()), int(y0 + yy.mean())))
    return _merge(pts, max(32, cell * 2))


def _merge(pts, tol):
    out = []
    for p in pts:
        if not any((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < tol * tol for q in out):
            out.append(p)
    return out


def _dilate(mask, radius):
    out = mask.copy()
    for _ in range(radius):
        p = np.pad(out, 1, mode="constant")
        out = (
            p[1:-1, 1:-1]
            | p[:-2, 1:-1]
            | p[2:, 1:-1]
            | p[1:-1, :-2]
            | p[1:-1, 2:]
        )
    return out


def _add_disks(mask, points, radius):
    out = mask.copy()
    h, w = out.shape
    for cx, cy in points:
        x0, x1 = max(0, int(cx - radius)), min(w, int(cx + radius) + 1)
        y0, y1 = max(0, int(cy - radius)), min(h, int(cy + radius) + 1)
        yy, xx = np.ogrid[y0:y1, x0:x1]
        out[y0:y1, x0:x1] |= (xx - cx) ** 2 + (yy - cy) ** 2 <= radius * radius
    return out


def _thin_zhang_suen(mask, max_iterations=80):
    """Zhang-Suen thinning using numpy only, suitable for thin colored lines."""
    img = np.pad(mask.astype(np.uint8), 1, mode="constant")
    changed = True
    iterations = 0
    while changed and iterations < max_iterations:
        changed = False
        iterations += 1
        for step in (0, 1):
            p = img
            p2, p3, p4 = p[:-2, 1:-1], p[:-2, 2:], p[1:-1, 2:]
            p5, p6, p7 = p[2:, 2:], p[2:, 1:-1], p[2:, :-2]
            p8, p9 = p[1:-1, :-2], p[:-2, :-2]
            c = p[1:-1, 1:-1]
            b = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
            a = (
                ((p2 == 0) & (p3 == 1)).astype(np.uint8)
                + ((p3 == 0) & (p4 == 1)).astype(np.uint8)
                + ((p4 == 0) & (p5 == 1)).astype(np.uint8)
                + ((p5 == 0) & (p6 == 1)).astype(np.uint8)
                + ((p6 == 0) & (p7 == 1)).astype(np.uint8)
                + ((p7 == 0) & (p8 == 1)).astype(np.uint8)
                + ((p8 == 0) & (p9 == 1)).astype(np.uint8)
                + ((p9 == 0) & (p2 == 1)).astype(np.uint8)
            )
            if step == 0:
                cond = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                cond = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            remove = (c == 1) & (b >= 2) & (b <= 6) & (a == 1) & cond
            if remove.any():
                c[remove] = 0
                changed = True
    return img[1:-1, 1:-1].astype(bool)


def _skeleton_neighbors(point, points):
    y, x = point
    out = []
    for dy, dx in (
        (-1, 0), (1, 0), (0, -1), (0, 1),
        (-1, -1), (-1, 1), (1, -1), (1, 1),
    ):
        nxt = (y + dy, x + dx)
        if nxt not in points:
            continue
        # Avoid triangle edges on diagonal pixel staircases.
        if dy and dx and ((y + dy, x) in points or (y, x + dx) in points):
            continue
        out.append(nxt)
    return out


def _rdp(points, epsilon):
    if len(points) <= 2:
        return points
    a, b = points[0], points[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    denom = dx * dx + dy * dy
    best_i, best_d = 0, -1.0
    for i, point in enumerate(points[1:-1], start=1):
        px, py = point[0] - a[0], point[1] - a[1]
        if denom:
            t = max(0.0, min(1.0, (px * dx + py * dy) / denom))
        else:
            t = 0.0
        qx, qy = a[0] + t * dx, a[1] + t * dy
        d = (point[0] - qx) ** 2 + (point[1] - qy) ** 2
        if d > best_d:
            best_i, best_d = i, d
    if best_d > epsilon * epsilon:
        left = _rdp(points[: best_i + 1], epsilon)
        right = _rdp(points[best_i:], epsilon)
        return left[:-1] + right
    return [a, b]


def trace_skeleton(skeleton, epsilon=1.6, min_length=10.0):
    """Trace a one-pixel skeleton into ordered polylines (pixel coordinates)."""
    points = {(int(y), int(x)) for y, x in np.argwhere(skeleton)}
    if not points:
        return []
    neighbors = {p: _skeleton_neighbors(p, points) for p in points}
    graph_nodes = {p for p in points if len(neighbors[p]) != 2}
    visited_edges = set()
    paths = []

    def edge_key(a, b):
        return (a, b) if a <= b else (b, a)

    def walk(start, nxt):
        path = [start, nxt]
        visited_edges.add(edge_key(start, nxt))
        prev, cur = start, nxt
        while cur not in graph_nodes:
            options = [p for p in neighbors[cur] if p != prev]
            if not options:
                break
            following = options[0]
            key = edge_key(cur, following)
            if key in visited_edges:
                break
            visited_edges.add(key)
            path.append(following)
            prev, cur = cur, following
        return path

    for node in graph_nodes:
        for nxt in neighbors[node]:
            if edge_key(node, nxt) not in visited_edges:
                paths.append(walk(node, nxt))

    # Closed loops have no graph node; trace the remainder from any pixel.
    for start in points:
        for nxt in neighbors[start]:
            if edge_key(start, nxt) not in visited_edges:
                paths.append(walk(start, nxt))

    result = []
    for path in paths:
        if len(path) < 2:
            continue
        xy = [(float(x), float(y)) for y, x in path]
        simplified = _rdp(xy, epsilon)
        length = sum(
            np.hypot(simplified[i + 1][0] - simplified[i][0],
                     simplified[i + 1][1] - simplified[i][1])
            for i in range(len(simplified) - 1)
        )
        if length >= min_length:
            result.append(simplified)
    return result


def extract_network(mask, node_points=None, marker_points=None):
    """Bridge colored markers covering the pipe, skeletonize, and trace paths."""
    closed = _dilate(mask, 8)
    if node_points:
        closed = _add_disks(closed, node_points, 34)
    if marker_points:
        closed = _add_disks(closed, marker_points, 22)
    skeleton = _thin_zhang_suen(closed)
    return trace_skeleton(skeleton)


def component_centers(mask, min_area=30, max_extent=140):
    """Return connected components of a color mask as (cx, cy, area, bbox)."""
    h, w = mask.shape
    visited = np.zeros_like(mask, dtype=bool)
    components = []
    for y0, x0 in np.argwhere(mask):
        y0, x0 = int(y0), int(x0)
        if visited[y0, x0]:
            continue
        stack = [(y0, x0)]
        visited[y0, x0] = True
        count = 0
        sx = sy = 0.0
        minx = maxx = x0
        miny = maxy = y0
        while stack:
            y, x = stack.pop()
            count += 1
            sx += x
            sy += y
            minx, maxx = min(minx, x), max(maxx, x)
            miny, maxy = min(miny, y), max(maxy, y)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if not (dx or dy):
                        continue
                    ny, nx = y + dy, x + dx
                    if (
                        0 <= ny < h
                        and 0 <= nx < w
                        and mask[ny, nx]
                        and not visited[ny, nx]
                    ):
                        visited[ny, nx] = True
                        stack.append((ny, nx))
        if count < min_area:
            continue
        if max(maxx - minx, maxy - miny) > max_extent:
            continue
        components.append((sx / count, sy / count, count, (minx, miny, maxx, maxy)))
    return components


def detect(rgb):
    """返回 {magenta, red, blue, green_mask}：叉号像素坐标 + 绿色掩码。"""
    magenta = _cluster(_mask(rgb, r=120, b=120, gmax=110))
    red = _cluster(_mask(rgb, r=130, gmax=90, bmax=90))
    blue = _cluster(_mask(rgb, b=120, gmax=120, rmax=100))
    # 绿色需占主导：g 明显高于 r、b，排除黑/灰文字与抗锯齿噪声
    g = rgb[:, :, 1]
    green = (g >= 90) & (g > rgb[:, :, 0] + 20) & (g > rgb[:, :, 2] + 20)
    return {"magenta": magenta, "red": red, "blue": blue, "green_mask": green}


def detect_buildings(rgb, cell=40, min_ratio=0.5):
    """检测建筑/设施填充区域（浅灰/浅色、低饱和），返回矩形多边形（像素坐标）。

    示意级：粗网格 + 连通块合并，把成片浅色区域当建筑白模；阈值需按实际图纸微调。
    """
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    brightness = (r + g + b) / 3
    sat = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    mask = (brightness >= 110) & (brightness <= 235) & (sat <= 45)
    h, w = mask.shape
    gh, gw = h // cell, w // cell
    grid = np.zeros((gh, gw), dtype=bool)
    for gy in range(gh):
        for gx in range(gw):
            grid[gy, gx] = mask[gy * cell:(gy + 1) * cell, gx * cell:(gx + 1) * cell].mean() >= min_ratio
    seen = np.zeros((gh, gw), dtype=bool)
    rects = []
    for gy in range(gh):
        for gx in range(gw):
            if not grid[gy, gx] or seen[gy, gx]:
                continue
            stack = [(gy, gx)]
            seen[gy, gx] = True
            miny = maxy = gy
            minx = maxx = gx
            while stack:
                cy, cx = stack.pop()
                miny, maxy = min(miny, cy), max(maxy, cy)
                minx, maxx = min(minx, cx), max(maxx, cx)
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < gh and 0 <= nx < gw and grid[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            rects.append([minx * cell, miny * cell, (maxx + 1) * cell, (maxy + 1) * cell])
    return [[[m[0], m[1]], [m[2], m[1]], [m[2], m[3]], [m[0], m[3]]] for m in rects
            if (m[2] - m[0]) >= cell and (m[3] - m[1]) >= cell]


def green_centerline(green_mask, step=3):
    """扫描线质心提取绿色中心线，最近邻串成折线（像素坐标）。"""
    h, w = green_mask.shape
    pts = []
    for y in range(0, h, step):
        xs = np.nonzero(green_mask[y])[0]
        if len(xs):
            pts.append((int(xs.mean()), y))
    for x in range(0, w, step):
        ys = np.nonzero(green_mask[:, x])[0]
        if len(ys):
            pts.append((x, int(ys.mean())))
    if not pts:
        return []
    pts = list(dict.fromkeys((int(p[0]), int(p[1])) for p in pts))
    ordered = [pts[0]]
    remaining = set(range(1, len(pts)))
    while remaining:
        last = ordered[-1]
        best = None
        bestd = 1e18
        for i in remaining:
            d = (pts[i][0] - last[0]) ** 2 + (pts[i][1] - last[1]) ** 2
            if d < bestd:
                bestd = d
                best = i
        if best is None or bestd > 500:
            break
        ordered.append(pts[best])
        remaining.remove(best)
    return ordered
