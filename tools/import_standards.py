"""从《城市管道更换判定体检标准（四类整合版）》docx 里解析出四类标准 JSON。

只依赖标准库（zipfile + ElementTree），不引入 python-docx。
输出：backend/src/main/resources/standards/{building_water,gas,sewage,fire}.json

解析口径：
- 按文档顺序遍历段落/表格，用章节标题判断当前场景；
- 只取表头含「评判维度 / 细项 / 判定线」的细项表；
- 判定线按 "4=…；3=…；2=…；1=…" 拆成四档，**文案原样保留**（下拉就是这些文案）；
- 维度权重按文档第二章《评估维度与权重总览》的名称映射；
- 一票否决：细项 1 档文案里出现「否决」或「强制更换」→ vetoOnScore = 1；
- 缺失值策略：名称含 档案/资料/记录/报告/台账/许可/批件 → SCORE_2（疑罪从有），其余 EXCLUDE。
"""
import json
import os
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DOC = r"C:\Users\陆丝\Desktop\城市管道更换判定体检标准_四类整合.docx"
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "backend", "src", "main", "resources", "standards")
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

SCENARIOS = [
    {
        "key": "building_water", "category": "BUILDING_WATER", "categoryName": "建筑供水管",
        "versionNo": "V1.1.0", "versionName": "建筑供水管体检标准 V1.1",
        "match": ("建筑水管", "建筑供水"),
        "source": "城市管道更换判定体检标准（四类整合版）· 四、供水-建筑水管场景",
        "weights": {"管材与材质": 20, "结构与水压": 20, "水质": 15, "压力与分区": 15,
                    "漏损": 15, "在线监测与计量": 10, "法规与更新": 5},
        "dimCodes": ["B1", "B2", "B3", "B4", "B5", "B6", "B7"],
    },
    {
        "key": "gas", "category": "GAS", "categoryName": "燃气管道",
        "versionNo": "V1.1.0", "versionName": "燃气管道体检标准 V1.1",
        "match": ("燃气管道场景",),
        "source": "城市管道更换判定体检标准（四类整合版）· 五、燃气管道场景",
        "weights": {"管材与管龄": 20, "结构与腐蚀安全": 25, "运行与气密性安全": 20,
                    "附属设施安全": 15, "检测与运维管理": 10, "法规与应急保障": 10},
        "dimCodes": ["G1", "G2", "G3", "G4", "G5", "G6"],
    },
    {
        "key": "sewage", "category": "SEWAGE", "categoryName": "污水管道",
        "versionNo": "V1.1.0", "versionName": "污水管道体检标准 V1.1",
        "match": ("污水管道场景",),
        "source": "城市管道更换判定体检标准（四类整合版）· 六、污水管道场景",
        "weights": {"管材与基础状况": 15, "结构性缺陷": 35, "功能性缺陷": 25,
                    "管网配套与检查井": 15, "检测与运维管理": 10},
        "dimCodes": ["S1", "S2", "S3", "S4", "S5"],
    },
    {
        "key": "fire", "category": "FIRE", "categoryName": "消防管道",
        "versionNo": "V1.1.0", "versionName": "消防管道体检标准 V1.1",
        "match": ("消防管道场景",),
        "source": "城市管道更换判定体检标准（四类整合版）· 七、消防管道场景",
        "weights": {"管材与管龄": 15, "压力与水量保障": 30, "消防设施完好性": 25,
                    "管网完整性与防腐": 15, "检测与运维管理": 15},
        "dimCodes": ["F1", "F2", "F3", "F4", "F5"],
    },
]

ARCHIVE_HINT = re.compile(r"档案|资料|记录|报告|台账|许可|批件|竣工验收|预案")

# 一票否决的显式映射（句子关键词 → 细项名关键词）。
# 自动语义匹配会错配（比如"管道严重变形"被配到"管材类型合规性"），
# 而否决会改变最终判定，所以这几条必须写死，可审计。
VETO_OVERRIDES = {
    "BUILDING_WATER": [
        ("冷镀锌", "淘汰类管材"), ("卫生安全性", "卫生安全性"),
        ("水压试验", "水压试验"), ("微生物", "水质检测项目完整性"),
    ],
    "GAS": [
        ("灰口铸铁", "淘汰类管材"), ("结构性隐患", "结构性隐患"),
        ("占压", "外部占压"), ("严重泄漏", "气密性"),
    ],
    "SEWAGE": [
        ("坍塌", "破裂（PL）"), ("严重变形", "变形（BX）"),
        ("淤积", "沉积（CJ）"), ("混接", "雨污混接"),
    ],
    "FIRE": [
        ("最不利点静压", "最不利点静压"), ("无消火栓", "消火栓/喷淋头"),
        ("关键阀门", "报警阀"), ("破裂持续漏水", "管道渗漏与破损"),
        ("水源", "稳压与水源"),
    ],
}


def match_veto(sentence, items, category):
    """先按显式映射，再退回语义匹配。"""
    for sent_kw, item_kw in VETO_OVERRIDES.get(category, []):
        if sent_kw in sentence:
            for it in items:
                if item_kw in it["name"]:
                    return it
    q = bigrams(sentence)
    best, score = None, 0
    for it in items:
        hay = bigrams(it["name"] + it["basis"])
        sc = len(q & hay)
        if sc > score:
            best, score = it, sc
    return best if score >= 2 else None


def text_of(el):
    return "".join(t.text or "" for t in el.findall(".//w:t", NS)).strip()


def body_children(part):
    root = ET.fromstring(part)
    body = root.find("w:body", NS)
    return list(body) if body is not None else []


def table_rows(tbl):
    out = []
    for tr in tbl.findall("w:tr", NS):
        cells = [text_of(tc) for tc in tr.findall("w:tc", NS)]
        out.append([c.replace("\n", " ").strip() for c in cells])
    return out


def parse_levels(rule_text: str):
    """把 "4=…；3=…；2=…；1=…" 拆成四个档位文案。"""
    text = rule_text.replace("；", ";").replace("，", ",")
    marks = list(re.finditer(r"(?<![0-9])([1-4])\s*[=＝]\s*", text))
    if len(marks) < 4:
        return None
    levels = []
    for i, m in enumerate(marks):
        score = int(m.group(1))
        start = m.end()
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        label = text[start:end].strip(" ;；,，")
        if label:
            levels.append({"score": score, "label": label})
    if {lv["score"] for lv in levels} != {1, 2, 3, 4}:
        return None
    return sorted(levels, key=lambda x: -x["score"])


DEGRADE = {
    "defaultNoDataPolicy": "EXCLUDE",
    "rules": [
        {"type": "ARCHIVE_MISSING", "policy": "SCORE_2",
         "desc": "无竣工资料/无历史检测报告 → 保守打 2 分（限期更换），不留空"},
        {"type": "MONITORING_MISSING", "policy": "EXCLUDE",
         "desc": "计量/监测覆盖不足 → 打“—”，从维度均分剔除并按剩余维度权重归一化"},
        {"type": "PLATFORM_ABSENT", "policy": "QUALITATIVE",
         "desc": "纯人工记录 → 降级为定性判断（好/中/差 → 4/2/1）"},
    ],
}


def bigrams(s):
    s = re.sub(r"[\s，。、；：（）()「」\"'？?！!]", "", s or "")
    return {s[i:i + 2] for i in range(len(s) - 1)}


def build_json(s, items, veto_sentences):
    dims_order = list(s["weights"].keys())
    codes = s["dimCodes"]
    dim_map = {name: {"code": codes[i], "name": name, "weight": s["weights"][name], "items": []}
               for i, name in enumerate(dims_order)}
    prefix = {"BUILDING_WATER": "BW", "GAS": "GS", "SEWAGE": "SW", "FIRE": "FR"}[s["category"]]
    n = 0
    for it in sorted(items, key=lambda x: x["no"]):
        dim_name = it["dim"]
        if dim_name not in dim_map:
            for k in dim_map:
                if dim_name in k or k in dim_name:
                    dim_name = k
                    break
        if dim_name not in dim_map:
            print("   !! 未知维度:", dim_name, "→", it["name"][:20])
            continue
        levels = parse_levels(it["rule"])
        if levels is None:
            continue
        n += 1
        code = f"{prefix}-{n:02d}"
        it["code"] = code
        dim_map[dim_name]["items"].append({
            "code": code,
            "name": it["name"],
            "ruleType": "QUALITATIVE",
            "levels": levels,
            "vetoOnScore": None,
            "noDataPolicy": "SCORE_2" if ARCHIVE_HINT.search(it["name"]) else "EXCLUDE",
            "basis": it["basis"],
            "online": it["online"],
            "offline": it["offline"],
            "sources": ["MANUAL", "API"],
            "defaultSource": "MANUAL",
        })

    # 一票否决：按文档条款匹配细项，命中才置 1
    veto_items = set()
    vetoes = []
    for sent in veto_sentences:
        hit = match_veto(sent, items, s["category"])
        if not hit:
            print("   !! 否决条款未匹配到细项:", sent[:40])
            continue
        veto_items.add(hit["code"])
        vetoes.append({"code": f"{prefix}-V{len(vetoes) + 1}", "itemCode": hit["code"],
                       "text": sent})
        print(f"   否决→{hit['code']} {hit['name'][:18]} ⟵ {sent[:34]}")

    all_items = [i for d in dim_map.values() for i in d["items"]]
    for i in all_items:
        if i["code"] in veto_items:
            i["vetoOnScore"] = 1

    dimensions = [d for d in dim_map.values() if d["items"]]
    return {
        "category": s["category"],
        "categoryName": s["categoryName"],
        "versionNo": s["versionNo"],
        "versionName": s["versionName"],
        "effectiveDate": "2026-01-01",
        "source": s["source"],
        "thresholds": {"level4": 90, "level3": 80, "level2": 70},
        "degrade": DEGRADE,
        "dimensions": dimensions,
        "vetoClauses": vetoes,
    }


def main():
    with zipfile.ZipFile(DOC) as z:
        children = body_children(z.read("word/document.xml"))

    current = None
    buckets = {s["key"]: [] for s in SCENARIOS}
    veto_sents = {s["key"]: [] for s in SCENARIOS}
    in_veto = False
    for el in children:
        tag = el.tag.split("}")[-1]
        if tag == "p":
            t = text_of(el).replace(" ", "")
            if not t:
                continue
            if "一票否决情形" in t:
                in_veto = True
                continue
            if in_veto:
                # 遇到下一节（（三）/四、/五、… 或 场景标题）就结束
                if re.match(r"^（[一二三四五六]）", t) or re.match(r"^[一二三四五六七八九十]+、", t):
                    in_veto = False
                elif current and re.match(r"^\d+[\.、]", t):
                    veto_sents[current].append(re.sub(r"^\d+[\.、]\s*", "", t))
                    continue
            for s in SCENARIOS:
                if any(k in t for k in s["match"]) and ("场景" in t or "供水" in t):
                    current = s["key"]
            if "评估维度与权重总览" in t or "标准依据清单" in t or "数据缺失与降级" in t:
                current = None
        elif tag == "tbl" and current:
            in_veto = False
            rows = table_rows(el)
            if not rows or not any("细项" in c for c in rows[0]):
                continue
            for r in rows[1:]:
                if len(r) < 7 or not r[0].isdigit():
                    continue
                buckets[current].append({
                    "no": int(r[0]), "dim": r[1], "name": r[2],
                    "online": r[3], "offline": r[4], "rule": r[5], "basis": r[6],
                })

    os.makedirs(OUT_DIR, exist_ok=True)
    for s in SCENARIOS:
        data = build_json(s, buckets[s["key"]], veto_sents[s["key"]])
        item_n = sum(len(d["items"]) for d in data["dimensions"])
        w = sum(d["weight"] for d in data["dimensions"])
        path = os.path.join(OUT_DIR, f"{s['key']}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"✅ {s['categoryName']}: {len(data['dimensions'])} 维 {item_n} 项，权重合计 {w}%，"
              f"否决 {len(data['vetoClauses'])} 条 -> {os.path.basename(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
