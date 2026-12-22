"""自然语言录入：让智能体"直接帮你填"，而不是只能一步步引导。

支持的说话方式：
    "S007 漏损率 12.5"            → 定位管段 + 细项 + 数值
    "把 S007 的结构性状况填成 2 级"  → 定性细项按档位
    "MW-S007 运行年限 满30年无重大隐患" → 直接给 4 级文案
    "剩下的都按 4 级"              → 批量填充
    "全部按3级"

安全约束：
- 只写**草稿**（Java /draft），不动已提交的评分；
- 提交必须由用户显式说「提交」，并走引导流程的 submit（会留痕、可追溯）；
- 一次只改一个细项或一个批量动作，改完回显"改了什么、现在进度多少"，避免闷头改一堆。
"""
import re

from . import nlu
from .guide import _sample

SET_VERBS = r"(?:填成|改成|设为|设置为|录入为|记为|填|录|写成|是|=|：|:)"

# 句尾的"值"：数字（可带单位）或 N 级
VAL_TAIL = re.compile(r"(?P<val>-?\d+(?:\.\d+)?\s*(?:%|mg/L|NTU|MPa)?|[1-4]\s*级)\s*[。.]?$")

FILLER = re.compile(r"(帮我|帮忙|请|麻烦|给我|把|将|一下|这个|那个|这根|该|的|，|,|：|:)")

# 带这些词的是"提问"，不是"录入"
QUESTION_HINTS = ("吗", "？", "?", "多少", "什么", "为什么", "怎么", "如何", "是否", "哪个", "哪几")


class EntryAction:
    def __init__(self, seg_code=None, item_text=None, level=None, number=None, raw_value=None):
        self.seg_code = seg_code
        self.item_text = item_text
        self.level = level
        self.number = number
        self.raw_value = raw_value

    def __repr__(self):
        return f"EntryAction(seg={self.seg_code}, item={self.item_text}, lv={self.level}, num={self.number})"


def parse(text: str) -> EntryAction | None:
    """解析"帮我录入"的句子；不是录入指令返回 None。

    思路：先剥掉"帮我/把/一下/的"等口语噪声与管段编号，再从**句尾取值**，
    剩下的就是细项名。比"猜动词"稳得多——"帮我录一下 S007 的漏损率 12.5" 也能解对。
    """
    t = (text or "").strip()
    if not t:
        return None
    if any(k in t for k in QUESTION_HINTS) and not nlu.segment_code(t):
        return None

    seg = nlu.segment_code(t)
    body = t
    m_seg = nlu.SEGMENT_CODE_RE.search(body)
    if m_seg:
        body = body[:m_seg.start()] + " " + body[m_seg.end():]

    m = VAL_TAIL.search(body)
    if not m:
        return None
    val = m.group("val").strip()
    item_text = body[:m.start()]
    item_text = FILLER.sub(" ", item_text)
    item_text = re.sub(SET_VERBS, " ", item_text)
    item_text = re.sub(r"\s+", " ", item_text).strip(" ，,。.、")
    if len(item_text) < 2:
        return None

    level = nlu.level_of(val) if (len(val) <= 4 or "级" in val) else None
    number = None if level is not None else nlu.number_of(val)
    if level is None and number is None:
        return None
    return EntryAction(seg_code=seg, item_text=item_text, level=level, number=number)


def is_batch(text: str) -> bool:
    t = text or ""
    return any(k in t for k in ("全部", "剩下的", "其他都", "其余", "都按", "批量", "一键")) and (
        batch_level(t) is not None)


def batch_level(text: str):
    """从「全部按4级」这类句子里取档位。"""
    m = re.search(r"([1-4])\s*级", text or "")
    if m:
        return int(m.group(1))
    return nlu.level_of(text)


# ------------------------------------------------------------------ 执行
def apply(s: dict, java, action: EntryAction) -> dict:
    seg = _resolve_segment(s, java, action.seg_code)
    items = _ensure_items(s, java, seg)

    item = _match_item(action.item_text, items)
    if item is None:
        near = "、".join(i["name"][:12] for i in items[:5])
        return {
            "reply": f"没在这根管的标准里找到「{action.item_text}」这个细项。\n"
                     f"可以说得更具体一点，比如：{near}…\n"
                     f"也可以说「进度」看我停在第几项。",
            "options": [{"label": "进度", "value": "进度"}],
        }

    value, describe = _to_value(item, action)
    if value is None:
        return {
            "reply": f"「{item['name']}」的值我没听明白，请给一个数值或 4/3/2/1 档位。",
            "options": [],
        }

    previous_value = s["values"].get(item["code"])
    s["values"][item["code"]] = {"source": item.get("defaultSource") or "MANUAL", "value": value}
    try:
        _draft(s, java)
    except Exception:
        if previous_value is None:
            s["values"].pop(item["code"], None)
        else:
            s["values"][item["code"]] = previous_value
        refresh_cursor(s)
        raise
    refresh_cursor(s)

    done = len(s["values"])
    total = len(s["items"])
    reply = (f"已记下：{seg['code']} · {item['dimName']} / {item['name']}\n"
             f"　　= {describe}（进度 {done}/{total}）")
    if done >= total:
        reply += "\n全部细项已录完，说「提交」我就评分出结果。"
    else:
        nxt = next((i for i in items if i["code"] not in s["values"]), None)
        if nxt:
            reply += f"\n下一项是「{nxt['name']}」。"
    return {
        "reply": reply,
        "options": [{"label": "提交并评分", "value": "提交并评分"},
                    {"label": "看进度", "value": "进度"},
                    {"label": "全部按 4 级", "value": "全部按4级"}],
    }


def apply_batch(s: dict, java, level: int) -> dict:
    seg = _resolve_segment(s, java, None)
    items = _ensure_items(s, java, seg)
    previous_values = dict(s["values"])
    filled = 0
    for item in items:
        if item["code"] in s["values"]:
            continue
        lv = next((x for x in item["levels"] if x["score"] == level), None)
        if lv is None:
            continue
        s["values"][item["code"]] = {
            "source": item.get("defaultSource") or "MANUAL",
            "value": _sample(item, lv),
        }
        filled += 1
    try:
        _draft(s, java)
    except Exception:
        s["values"] = previous_values
        refresh_cursor(s)
        raise
    refresh_cursor(s)
    done = len(s["values"])
    total = len(s["items"])
    return {
        "reply": (f"已按 {level} 级把剩余 {filled} 项填好（{seg['code']} 进度 {done}/{total}）。\n"
                  "说「提交」立即出分；想改某一项，直接说「XX 改成 YY」。"),
        "options": [{"label": "提交并评分", "value": "提交并评分"},
                    {"label": "看进度", "value": "进度"}],
    }


# ------------------------------------------------------------------ 内部
def _resolve_segment(s: dict, java, code: str | None) -> dict:
    from . import tools
    project, batch = tools.context(s, java)
    rows = java.segments(batch["id"])
    if code:
        target = next((r for r in rows if r.get("code") == code), None)
        if not target:
            raise ValueError(f"本批次没有管段 {code}")
    elif s.get("segment"):
        target = next((r for r in rows if r["id"] == s["segment"]["id"]), s["segment"])
    else:
        pending = [r for r in rows if r.get("status") != "SUBMITTED"]
        if not pending:
            raise ValueError("本批次已没有待录入的管段")
        target = pending[0]

    if not s.get("segment") or s["segment"].get("id") != target["id"]:
        s["segment"] = {"id": target["id"], "code": target["code"], "name": target["name"]}
        s["items"] = []
        s["standard"] = None
        s["values"] = {}
    return s["segment"]


def _ensure_items(s: dict, java, seg: dict) -> list:
    from . import tools
    if s.get("items"):
        return s["items"]
    project, batch = tools.context(s, java)
    form = java.form(seg["id"], batch["id"])
    s["standard"] = form["standard"]
    flat = []
    for d in form["standard"]["dimensions"]:
        for it in d["items"]:
            it = dict(it)
            it["dimName"] = d["name"]
            it["dimCode"] = d["code"]
            it["weight"] = d.get("weight")
            flat.append(it)
    s["items"] = flat
    s["step"] = "S2_FILL"
    restore_values(s, form)
    return flat


def restore_values(s: dict, form: dict):
    """Seed the task state from saved drafts/results so its progress matches Java."""
    valid_codes = {item["code"] for item in s.get("items") or []}
    restored = {}
    for row in form.get("existing") or []:
        code = row.get("code")
        if code not in valid_codes:
            continue
        value = row.get("display")
        restored[code] = {
            "source": row.get("source") or "MANUAL",
            "value": value,
            "missing": value is None,
        }
    for row in form.get("draftItems") or []:
        code = row.get("code")
        if code not in valid_codes:
            continue
        restored[code] = {
            "source": row.get("source") or "MANUAL",
            "value": row.get("value"),
            "missing": bool(row.get("missing")),
        }

    restored.update({
        code: value for code, value in (s.get("values") or {}).items()
        if code in valid_codes
    })
    s["values"] = restored
    refresh_cursor(s)


def refresh_cursor(s: dict):
    items = s.get("items") or []
    values = s.get("values") or {}
    s["cursor"] = next(
        (index for index, item in enumerate(items) if item["code"] not in values),
        len(items),
    )
    if items:
        s["step"] = "S3_SUBMIT" if s["cursor"] == len(items) else "S2_FILL"


def _match_item(text: str, items: list):
    """细项名匹配：先精确包含，再二元组重合度。"""
    t = (text or "").strip()
    for it in items:
        if t and (t == it["name"] or t in it["name"]):
            return it
    grams = {t[i:i + 2] for i in range(len(t) - 1)}
    if not grams:
        return None
    best, score = None, 0
    for it in items:
        name = it["name"]
        s = len([g for g in grams if g in name])
        if s > score:
            best, score = it, s
    return best if score >= 2 else None


def _to_value(item: dict, action: EntryAction):
    if action.level is not None:
        lv = next((x for x in item["levels"] if x["score"] == action.level), None)
        if lv is None:
            return None, ""
        label = lv.get("label") or f"{action.level} 级"
        return _sample(item, lv), label
    if action.number is not None:
        unit = f" {item['unit']}" if item.get("unit") else ""
        return action.number, f"{_fmt(action.number)}{unit}"
    if action.raw_value and item.get("ruleType") == "QUALITATIVE":
        lv = next((x for x in item["levels"] if x.get("label") and action.raw_value in x["label"]), None)
        if lv:
            return lv["label"], lv["label"]
    return None, ""


def _draft(s: dict, java):
    from . import tools
    project, batch = tools.context(s, java)
    payload = []
    for code, v in (s.get("values") or {}).items():
        payload.append({"code": code, "source": v.get("source", "MANUAL"),
                        "value": None if v.get("missing") else v.get("value"),
                        "missing": bool(v.get("missing"))})
    java.draft(s["segment"]["id"], batch["id"], payload)


def _fmt(v):
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)
