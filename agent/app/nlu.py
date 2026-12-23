"""轻量中文意图识别。

为什么不用大模型做意图分类：
- 引导型场景的意图是**封闭集合**（10 个），规则准确率更高、零延迟、零成本；
- 关键原则：**先看上下文槽位，再判全局意图**。正在填第 7 个细项时，用户说"3"
  必须当成"选 3 级"，不能被识别成别的意图。
- 接大模型后，这一层保留为"快速通道 + 兜底"，模型只处理规则覆盖不到的自由表达。
"""
import re

INTENTS = {
    "START": ["开始", "填报", "录入", "新建", "开工", "起一个"],
    "RESUME": ["继续", "接着", "回到", "上次", "没填完", "断点"],
    "PROGRESS": ["进度", "到哪", "还剩", "还有几", "填了多少"],
    "PAUSE": ["暂停", "先这样", "停一下", "退出", "不填了", "回头再"],
    "SUBMIT": ["提交", "算分", "出分", "评分", "结算"],
    "NEXT_SEG": ["下一根", "再填", "换一根", "另一根", "下一段"],
    "HELP": ["帮助", "怎么用", "示例", "说明", "怎么操作"],
    "REPORT": ["生成报告", "出报告", "项目报告", "管段报告", "报告", "导出报告", "出份报告"],
    "SPEAK": ["播报", "朗读", "念一下", "念一遍", "语音播报", "读一下", "听一遍"],
    "TODO": ["待办", "待录", "没填完", "还剩几", "汇总一下", "还要做什么"],
    "COMPARE": ["比对", "对比", "同比", "差异", "变化情况", "升降"],
    "LEDGER": ["台账", "多少根", "清单", "分布", "红管", "都有哪些"],
    "HISTORY": ["历史", "记录", "之前聊", "会话", "聊天记录"],
    "CAPABILITIES": ["能做什么", "会做什么", "你能干", "能力", "有哪些功能", "帮我做什么", "怎么用你",
                     "干啥", "能帮我", "都能干", "能干什么"],
    "NEXT": ["下一步", "接下来", "然后呢", "然后做", "该干", "该做", "干嘛", "做什么",
             "怎么办", "怎么弄", "往下", "还要干嘛", "下一步呢"],
    "DRAFT": ["草稿", "暂存草稿", "草稿箱", "保存草稿", "我的草稿", "草稿在哪", "未提交"],
    "NEW_PROJECT": ["新建子项目", "创建子项目", "建个子项目", "新建项目", "创建项目",
                    "建个项目", "加个子项目", "加个项目", "新增项目"],
    "NEW_BATCH": ["新建批次", "创建批次", "建个批次", "加个批次", "开个批次", "新增批次"],
    "ASK": ["为什么", "多少", "标准是", "阈值", "要求", "怎么判", "是什么", "啥意思", "吗", "？", "?"],
}

# 同义词/口语补丁：用户不会按关键词说话，这里尽量把常见说法都收进来
ALIASES = {
    "START": ["帮我填", "帮我录", "开始录", "接着录", "开一单"],
    "RESUME": ["刚才那个", "接着来"],
    "PAUSE": ["先停", "保存一下", "等会儿再"],
    "PROGRESS": ["填了多", "还剩几", "完成度"],
    "SUBMIT": ["出分", "算一下分", "提交一下"],
    "REPORT": ["出报告", "出个报告", "报告一下", "评估报告", "汇总一下", "出份报告"],
    "SPEAK": ["读给我听", "念给我听", "播一下", "听一下报告"],
    "TODO": ["还差", "缺几", "没录", "未录", "未完成", "还要做什么"],
    "COMPARE": ["相比", "去年", "上一年", "涨了", "降了", "对比一下", "变化"],
    "LEDGER": ["红管", "红灯", "要换", "该换", "需要更换", "现状", "情况", "概览",
               "几根", "数量", "达标率", "不合格", "最差"],
    "HISTORY": ["之前问过", "聊过什么"],
    "CAPABILITIES": ["会干", "能做", "有啥功能", "你都会什么"],
    "NEW_PROJECT": ["建子项目", "开子项目", "加子项目", "开个项目", "建项目"],
    "NEW_BATCH": ["开批次", "加批次", "建批次", "新批次"],
    "ASK": ["依据", "条款", "规范", "标准值", "怎么算", "定义", "限值", "是多少"],
}

# 判定顺序＝优先级：越靠前越先匹配（"播报报告"必须先于"报告"）；ASK 放最后兜底
INTENT_ORDER = ("PAUSE", "RESUME", "SPEAK", "REPORT", "TODO", "COMPARE", "LEDGER",
                "HISTORY", "CAPABILITIES", "NEW_PROJECT", "NEW_BATCH", "NEXT", "PROGRESS",
                "SUBMIT", "NEXT_SEG", "HELP", "START", "DRAFT", "ASK")

LEVEL_WORDS = {"4": 4, "四": 4, "ⅳ": 4, "iv": 4,
               "3": 3, "三": 3, "ⅲ": 3, "iii": 3,
               "2": 2, "二": 2, "ⅱ": 2, "ii": 2,
               "1": 1, "一": 1, "ⅰ": 1, "i": 1}

SKIP_WORDS = ["跳过", "不知道", "没有数据", "无数据", "缺", "不填", "—", "-"]
BACK_WORDS = ["上一", "回退", "改一下", "重来"]

NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
SEGMENT_CODE_RE = re.compile(
    r"(?<![A-Z0-9])(?:(?P<prefix>MW|BW|GS|SW|FR)-?)?S0*(?P<number>\d{1,3})(?!\d)",
    re.I,
)


def detect_scored(text: str) -> tuple[str, int]:
    """带置信度的意图判定：关键词按长度加权，长词更可信；返回 (intent, score)。"""
    t = (text or "").strip().lower()
    if not t:
        return "UNKNOWN", 0
    if t in LEVEL_WORDS:
        return "LEVEL", 10
    scores: dict[str, int] = {}
    for intent in INTENT_ORDER:
        s = 0
        for w in INTENTS[intent]:
            if w in t:
                s += len(w) + 1
        for w in ALIASES.get(intent, []):
            if w in t:
                s += len(w)
        if s:
            scores[intent] = s
    if not scores:
        return "UNKNOWN", 0
    best = max(scores.items(), key=lambda kv: (kv[1], -INTENT_ORDER.index(kv[0])))
    return best[0], best[1]


def detect(text: str, step: str) -> str:
    """返回意图；识别不到返回 UNKNOWN。"""
    intent, _ = detect_scored(text)
    if intent != "UNKNOWN":
        return intent
    t = (text or "").strip().lower()
    if any(w in t for w in INTENTS["ASK"]):
        return "ASK"
    return "UNKNOWN"


def level_of(text: str):
    """把 "3" / "三级" / "L3" 解析成 3；解析不了返回 None。"""
    t = (text or "").strip().lower()
    if t.startswith("l") and len(t) >= 2:
        t = t[1:]
    if t in LEVEL_WORDS:
        return LEVEL_WORDS[t]
    m = re.fullmatch(
        r"(?:我给(?:了)?|我选(?:择)?|给|选(?:择)?)?\s*([1-4一二三四])\s*(?:级|分)?(?:吧|呢|。)?",
        t,
    )
    if m:
        return LEVEL_WORDS[m.group(1)]
    return None


def is_skip(text: str) -> bool:
    t = (text or "").strip().lower()
    if t in ("—", "-"):
        return True
    return any(w in t for w in SKIP_WORDS if w not in ("—", "-"))


def is_back(text: str) -> bool:
    t = (text or "").strip().lower()
    return any(w in t for w in BACK_WORDS)


def number_of(text: str):
    """取出文本里的数值（用于数值型细项直接录入）。"""
    t = (text or "").replace("％", "%").replace("兆帕", "").replace("mpa", "")
    m = NUM_RE.search(t)
    return float(m.group()) if m else None


def segment_code(text: str):
    """识别专业管段编号；不带专业前缀的 S 编号沿用市政默认值。"""
    t = (text or "").upper()
    m = SEGMENT_CODE_RE.search(t)
    if m:
        prefix = (m.group("prefix") or "MW").upper()
        return f"{prefix}-S{int(m.group('number')):03d}"
    return None


def ordinal(text: str):
    """“第2个”“第二个” → 2。用于从候选列表里选管段。"""
    t = (text or "").strip()
    m = re.search(r"第\s*([0-9一二三四五六七八九])\s*个?", t)
    if not m:
        return None
    v = m.group(1)
    return int(v) if v.isdigit() else "一二三四五六七八九".index(v) + 1

