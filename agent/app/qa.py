"""标准问答（RAG 的轻量版）。

当前实现：在**已结构化**的标准上做字符二元组检索 + 模板作答，好处是：
- 离线可用、零延迟、结果可复现；
- 答案一定带「判定线 + 依据条款 + 是否否决」，不会编数字；
- 换成向量检索时，只要替换 `_rank` 一个函数，答案模板与引用格式不用动。
"""
import re

from . import nlu

UNIT_HINTS = {"%": "%", "mg/L": "mg/L", "NTU": "NTU", "MPa": "MPa"}

# 现场口语与标准术语对不上（"余氯" vs "末梢水游离氯余量"），这里做一张小别名表兜住高频提问。
SYNONYMS = {
    "余氯": "MW-10", "游离氯": "MW-10", "氯": "MW-10",
    "浑浊": "MW-11", "浊度": "MW-11",
    "漏损率": "MW-07", "漏失": "MW-08",
    "水压": "MW-14", "末梢压力": "MW-14", "服务压力": "MW-13", "压力合格": "MW-13",
    "管龄": "MW-02", "年限": "MW-02", "老旧": "MW-03",
    "防腐": "MW-05", "腐蚀": "MW-05",
    "淘汰": "MW-01", "管材": "MW-01",
    "结构": "MW-04", "裂缝": "MW-04", "破损": "MW-04",
    "测压点": "MW-13", "水量": "MW-17", "法规": "MW-18",
    "排查": "MW-06", "漏水": "MW-07", "定位": "MW-09",
}


def fmt_level(lv: dict) -> str:
    if lv.get("label"):
        return lv["label"]
    parts = []
    if lv.get("ge") is not None:
        parts.append(f"≥{_num(lv['ge'])}")
    if lv.get("gt") is not None:
        parts.append(f">{_num(lv['gt'])}")
    if lv.get("le") is not None:
        parts.append(f"≤{_num(lv['le'])}")
    if lv.get("lt") is not None:
        parts.append(f"<{_num(lv['lt'])}")
    return " 且 ".join(parts)


def _num(v):
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def level_table(item: dict) -> str:
    unit = item.get("unit") or ""
    rows = [f"{lv['score']} 分 = {fmt_level(lv)}{(' ' + unit) if unit else ''}"
            for lv in item.get("levels", [])]
    return "\n".join("  " + r for r in rows)


def answer(text: str, standard: dict, session: dict | None = None) -> str | None:
    t = (text or "").lower()
    hits = _rank(text, standard)
    top = hits[0][2] if hits else 0

    # ① 明确在问"一票否决条款清单"（区别于问某个指标）
    if ("否决" in t or "强制更换" in t) and any(
            k in t for k in ("哪些", "有哪些", "条款", "情形", "几条", "什么情况")):
        vetoes = standard.get("vetoClauses") or []
        if vetoes:
            lines = [f"· {v['code']}：{v['text']}" for v in vetoes]
            return (f"一票否决条款（{standard.get('categoryName')}，命中任一即强制更换）：\n"
                    + "\n".join(lines))

    # ② 明确在问分级阈值（只有当完全没有细项命中时才给总则）
    if any(k in t for k in ("几级", "四级", "多少分", "阈值", "判定线", "分级")) and top < 2:
        th = standard.get("thresholds") or {}
        return ("判定线（综合得分，百分制）：\n"
                f"  ≥{_num(th.get('level4', 90))} 分 → Ⅳ 级（蓝）继续运行\n"
                f"  {_num(th.get('level3', 80))}~{_num(th.get('level4', 90) - 1)} 分 → Ⅲ 级（黄）评估后更换\n"
                f"  {_num(th.get('level2', 70))}~{_num(th.get('level3', 80) - 1)} 分 → Ⅱ 级（橙）限期更换\n"
                f"  <{_num(th.get('level2', 70))} 分 → Ⅰ 级（红）强制更换\n"
                "一票否决优先于分数：命中任一否决项，最终判定直接为 Ⅰ 级。")

    # ③ 具体细项
    if top < 2:
        return None
    item, dim, score = hits[0]

    lines = [f"【{standard.get('categoryName')} · {dim['name']} · {item['name']}】", "判定线：", level_table(item)]
    if item.get("basis"):
        lines.append(f"依据：{item['basis']}")
    if item.get("vetoOnScore"):
        lines.append(f"⚠ 一票否决项：得 {item['vetoOnScore']} 分即强制更换。")
    if item.get("note"):
        lines.append(f"备注：{item['note']}")
    if session and session.get("step") == "S2_FILL" and session.get("segment"):
        lines.append("（答题不打断填报，说“继续”回到刚才那一项。）")
    return "\n".join(lines)


def _rank(text: str, standard: dict):
    q = _bigrams(text)
    # 数字型线索（"30年""0.14MPa""9%"）是强信号，命中细项名就加分
    nums = [n.replace(" ", "") for n in re.findall(r"\d+(?:\.\d+)?\s*(?:年|%|MPa|mg/L|NTU)?", text or "")]
    scored = []
    # 别名优先：命中即给一个很高的分数，压过字面匹配的噪声
    for word, code in SYNONYMS.items():
        if word in (text or ""):
            for dim in standard.get("dimensions") or []:
                for item in dim.get("items") or []:
                    if item.get("code") == code:
                        scored.append((item, dim, 99))
    for dim in standard.get("dimensions") or []:
        for item in dim.get("items") or []:
            name = item.get("name") or ""
            # 名字命中权重最高，维度次之，依据最低——否则"管道"这种通用词会盖过真正的细项
            s = (len(q & _bigrams(name)) * 3
                 + len(q & _bigrams(dim.get("name") or "")) * 2
                 + len(q & _bigrams(item.get("basis") or "")))
            if nums and any(n and n in name.replace(" ", "") for n in nums):
                s += 3
            if s:
                scored.append((item, dim, s))
    scored.sort(key=lambda x: -x[2])
    return scored


STOP = set("为什么 什么 怎么 多少 是否 这个 那个 标准 要求 规定 是不是 ? 吗".split())


def _bigrams(s: str) -> set:
    s = re.sub(r"[\s，。、；：（）()「」\"'？?！!]", "", s or "")
    grams = {s[i:i + 2] for i in range(len(s) - 1)}
    return {g for g in grams if g not in STOP}
