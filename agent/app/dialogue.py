"""对话编排：意图路由 + 上下文优先 + 卡片状态。

路由顺序很关键——**先看当前任务上下文，再判全局意图**：
正在填第 7 个细项时，用户说"3"，必须当"选 3 级"，不能被识别成"问标准"。
"""
from . import guide as guide_mod
import re

from . import db, entry, llm, nlu, qa, tools
from .java_client import JavaUnavailable

STEP_LABELS = {
    "IDLE": "待开始",
    "S1_PICK_SEGMENT": "选管段",
    "S2_FILL": "逐项填报",
    "S3_SUBMIT": "待提交",
    "S4_DONE": "已出分",
}

# 填报过程中也要能打断的全局意图
GLOBAL_IN_S2 = {"PAUSE", "PROGRESS", "SUBMIT", "HELP", "ASK", "NEXT",
                "REPORT", "SPEAK", "TODO", "COMPARE", "LEDGER", "HISTORY", "CAPABILITIES",
                "NEW_PROJECT", "NEW_BATCH"}

# 命令类意图：必须优先于「查详情」等兜底，避免「提交评分」被误当成「查评分」
COMMAND_INTENTS = {"START", "RESUME", "PAUSE", "PROGRESS", "SUBMIT", "NEXT_SEG",
                   "NEXT", "REPORT", "SPEAK", "TODO", "COMPARE", "LEDGER",
                   "HISTORY", "CAPABILITIES", "HELP", "NEW_PROJECT", "NEW_BATCH"}

# 页面导航：这些页面没有专门的意图，用「打开/导航/跳转」等动词 + 页面名识别后给出跳转按钮
# （台账/比对/草稿/报告这些已有意图，在各自 handler 里直接带 nav）
NAV_MAP = [
    (("三维河道", "三维", "3d", "3D"), "/river-3d", "三维河道"),
    (("项目管理", "项目列表"), "/projects", "项目管理"),
    (("体检标准", "标准库", "标准"), "/standards", "体检标准"),
    (("总览", "首页", "概览", "主界面"), "/", "总览"),
]


def _nav_for(text: str) -> dict | None:
    t = text or ""
    if not any(v in t for v in ("打开", "导航", "跳转", "带我", "进入")):
        return None
    if any(q in t for q in ("什么", "吗", "？", "?", "怎么", "如何", "多少")):
        return None
    for keywords, path, label in NAV_MAP:
        if any(k in t for k in keywords):
            return {"path": path, "label": label}
    return None

CAPABILITIES = [
    {"group": "填报", "items": [
        {"label": "下一步该干什么", "say": "下一步该干什么", "desc": "按当前状态给建议"},
        {"label": "开始填报", "say": "开始填报", "desc": "按维度逐项录入并出分"},
        {"label": "直接录一条", "say": "MW-S007 漏损率 12.5", "desc": "说「管段 细项 数值」"},
        {"label": "批量按档位", "say": "剩下的都按4级", "desc": "一句话填完剩余细项"},
        {"label": "我的待办", "say": "我的待办", "desc": "本批次还差几根"},
    ]},
    {"group": "报告", "items": [
        {"label": "生成项目报告", "say": "生成项目报告", "desc": "结论 + 分类 + 重点问题"},
        {"label": "播报报告", "say": "播报报告", "desc": "语音朗读结论摘要"},
        {"label": "管段报告", "say": "生成管段报告", "desc": "单根管的评分与整改建议"},
    ]},
    {"group": "分析", "items": [
        {"label": "批次比对", "say": "看批次比对", "desc": "同比升降、新增与退出"},
        {"label": "台账概览", "say": "台账概览", "desc": "四级分布与最差管段"},
        {"label": "问标准", "say": "漏损率标准是多少", "desc": "带条款号的条文问答"},
        {"label": "查管段细节", "say": "FR-S004 的管材是什么", "desc": "查询管段属性、已录值与评分"},
    ]},
]

HELP = ("我能做的事情：\n"
        "· 填报：说「开始填报」，我按维度逐项带你录；也可以直接说「S007 漏损率 12.5」\n"
        "  「剩下的都按 4 级」批量填，随时可跳过/回退/暂停/继续；\n"
        "· 查细节：说「FR-S004 的管材是什么」或「这根管的运行年限录了多少」，我会查当前业务记录；\n"
        "· 报告：说「生成项目报告」「生成管段报告」，我给结论卡片，并能「播报报告」；\n"
        "· 分析：说「看批次比对」「台账概览」「我的待办」；\n"
        "· 问答：直接问标准，例如「漏损率标准是多少」，我引条款回答。\n"
        "每一轮对话都会存档，左侧「历史」可以随时回看或接着聊。")


def greeting() -> dict:
    return {
        "reply": ("我是城市管道体检助手。可以：\n"
                  "① 说「开始填报」逐项录入，或直接说「S007 漏损率 12.5」「剩下的都按4级」；\n"
                  "② 说「生成项目报告」，我出结论卡片，还能播报给你听；\n"
                  "③ 直接问标准，例如「漏损率标准是多少」；\n"
                  "④ 直接问管段细节，例如「FR-S004 的管材是什么」；\n"
                  "⑤ 说「我的待办」「看批次比对」，看当前进度与同比变化。"),
        "options": [{"label": "开始填报", "value": "开始填报"},
                    {"label": "生成项目报告", "value": "生成项目报告"},
                    {"label": "我的待办", "value": "我的待办"}],
        "card": None,
        "step": "IDLE",
    }


LEVEL_MEANING = {
    1: "1级（Ⅰ级）＝强制更换，得分低于 70 分",
    2: "2级（Ⅱ级）＝限期更换，得分 70~79 分",
    3: "3级（Ⅲ级）＝评估后更换，得分 80~89 分",
    4: "4级（Ⅳ级）＝继续运行，得分 90 分及以上",
}


def _level_number(text: str) -> int | None:
    """从“1级/一级/Ⅰ级”里取出等级数字；取不到返回 None。"""
    m = re.search(r"(?<![0-9])([1-4一二三四ⅠⅡⅢⅣⅰⅱⅲⅳ])\s*级", text or "")
    if not m:
        return None
    return {"1": 1, "一": 1, "Ⅰ": 1, "ⅰ": 1,
            "2": 2, "二": 2, "Ⅱ": 2, "ⅱ": 2,
            "3": 3, "三": 3, "Ⅲ": 3, "ⅲ": 3,
            "4": 4, "四": 4, "Ⅳ": 4, "ⅳ": 4}.get(m.group(1))


def _answer_level_question(text: str) -> dict | None:
    """“1级是什么 / 一级什么意思”这类问题：直接给确定答案，不交给模型猜。"""
    lv = _level_number(text)
    if lv is None:
        return None
    if not re.search(r"是|什么|啥|意思|含义|代表|意味着|判定|标准|怎么|等于|就是", text or ""):
        return None
    return {
        "reply": (f"{LEVEL_MEANING[lv]}。\n"
                  "（四级判定：≥90 为 4 级、80~89 为 3 级、70~79 为 2 级、<70 为 1 级；"
                  "命中一票否决也判 1 级。）"),
        "options": [],
    }


def handle(s: dict, text: str, java, on_token=None) -> dict:
    g = guide_mod.Guide(java)
    step = s.get("step", "IDLE")
    intent, score = nlu.detect_scored(text)

    # 规则没命中就不猜：一律交给对话（带事实 + 历史），避免"模型把长句关进某个命令"
    # 关键词撞车归一化：长句里出现"继续/开始/提交/暂停"多半是业务词（如"继续运行"），不是命令
    if intent in ("START", "RESUME", "PAUSE", "PROGRESS", "SUBMIT", "NEXT_SEG") \
            and not _is_command_like(text, intent):
        intent = "ASK"
    s["last_intent"] = intent

    try:
        # 分步新建子项目/批次：上一轮在收集中，这一轮把名称/类别/年份接住
        cont = _continue_create(s, java, text)
        if cont is not None:
            return _wrap(s, cont)

        if step != "S1_PICK_SEGMENT":
            contextual_query = _contextual_segment_question(s, text)
            if contextual_query:
                detail = tools.detail_lookup(s, java, contextual_query)
                if detail:
                    return _wrap(s, detail)
            if _is_short_segment_reference(text):
                detail = tools.detail_lookup(s, java, nlu.segment_code(text))
                if detail:
                    return _wrap(s, detail)

        # ---------------------------------------------------------- 自然语言录入（最高优先）
        # "S007 漏损率 12.5" / "剩下的都按 4 级"：用户明确在给值，先当录入处理
        if entry.is_batch(text):
            lv = entry.batch_level(text)
            if lv:
                return _wrap(s, entry.apply_batch(s, java, lv))
        act = entry.parse(text)
        if act is not None:
            return _wrap(s, entry.apply(s, java, act))

        # 等级含义：用户问"1级是什么 / 一级什么意思"，直接给确定答案，不交给模型猜
        lv_ans = _answer_level_question(text)
        if lv_ans:
            return _wrap(s, lv_ans)

        # 页面导航：用户明确要"打开/导航/跳转"某个页面
        nav = _nav_for(text)
        if nav:
            return _wrap(s, {"reply": f"好的，点下面按钮打开「{nav['label']}」页面。", "options": [], "nav": nav})

        if (intent not in COMMAND_INTENTS
                and not _looks_like_standard_lookup(text)
                and _is_fact_detail_request(s, text)):
            detail = tools.detail_lookup(s, java, text)
            if detail:
                if step == "S2_FILL":
                    detail["options"] = g.render_current(s).get("options", [])
                return _wrap(s, detail)

        # 寒暄 / 自我介绍 / 打听某一根管：这些最像"人"，先接住
        t_strip = (text or "").strip()
        greeting_text = re.sub(r"[\s，。！？!?、,.]+", "", t_strip).lower()
        if greeting_text in {w.lower() for w in GREETING_WORDS} and len(t_strip) <= 14:
            if llm.enabled():
                gr = _converse(s, text, java, on_token=on_token)
                if gr:
                    return _wrap(s, gr)
            return _wrap(s, {
                "reply": "在。要看进度就说「我的待办」，要录数据就说「开始填报」，也可以直接问我这批管网的情况。",
                "options": [{"label": "我的待办", "value": "我的待办"},
                            {"label": "开始填报", "value": "开始填报"},
                            {"label": "生成项目报告", "value": "生成项目报告"}]})
        ack_text = re.sub(r"[，。！？!?、,.]+$", "", t_strip).strip().lower()
        if ack_text in {w.lower() for w in ACK_WORDS}:
            return _wrap(s, {
                "reply": "不客气。要继续的话，说「下一步」我按进度给建议，或者「我的待办」看还差什么。",
                "options": [{"label": "下一步该干什么", "value": "下一步该干什么"},
                            {"label": "我的待办", "value": "我的待办"}]})
        if any(k in t_strip for k in SELF_WORDS):
            return _wrap(s, {
                "reply": ("我是这个系统里的管道体检助手。能做的：带你按标准逐项填报、"
                          "用自然语言直接录数据、生成并播报项目/管段报告、查台账与批次比对、"
                          "按条款回答标准问题。\n"
                          "我的数字都来自业务库，拿不准的会直说，不编。"),
                "options": [{"label": "下一步该干什么", "value": "下一步该干什么"},
                            {"label": "我的待办", "value": "我的待办"},
                            {"label": "你能做什么", "value": "你能做什么"}]})
        seg_code = nlu.segment_code(t_strip)
        if seg_code and any(k in t_strip for k in
                            ("怎么样", "情况", "如何", "分析", "评价", "报告", "该换")):
            target = _find_segment(s, java, seg_code)
            if target:
                return _wrap(s, tools.segment_report(s, java, target["id"]))

        if step == "S2_FILL" and intent == "NEXT" and _is_command_like(text, intent):
            return _wrap(s, _next_action(s, java, g))

        # 填报中问“这一项填什么 / 怎么判断 / 依据是什么”——当助手解释当前项，不能回“没听懂”
        if step == "S2_FILL" and _looks_like_question(text):
            return _wrap(s, _answer_during_fill(s, java, g, text, on_token=on_token))

        # ---------------------------------------------------------- 上下文优先
        if step == "S1_PICK_SEGMENT" and _asks_for_segment_list(text):
            return _wrap(s, g.start(s))

        if step == "S2_FILL" and intent not in GLOBAL_IN_S2:
            if intent in ("RESUME", "START"):
                return _wrap(s, g.render_current(s))
            if _is_fill_response(s, text):
                return _wrap(s, g.fill(s, text))
            if llm.enabled():
                r = _converse(s, text, java, on_token=on_token)
                if r:
                    r["options"] = g.render_current(s).get("options", [])
                    return _wrap(s, r)
            return _wrap(s, g.fill(s, text))

        if step == "S1_PICK_SEGMENT" and _looks_like_pick(text) and intent not in (
                "ASK", "PROGRESS", "HELP", "PAUSE", "NEXT", "REPORT", "SPEAK", "TODO",
                "COMPARE", "LEDGER", "HISTORY", "CAPABILITIES"):
            if intent == "START":
                return _wrap(s, g.start(s))
            return _wrap(s, g.pick_segment(s, text))

        # 非"命令式"输入 → 先检索标准（精确），再交给模型对话（带真实数据 + 历史）
        if llm.enabled() and not _is_command_like(text, intent):
            r = _answer_or_converse(s, text, java, on_token=on_token)
            if r:
                return _wrap(s, r)

        # ---------------------------------------------------------- 能力与历史
        if intent == "CAPABILITIES":
            return _wrap(s, {
                "reply": "我目前能做这些，点一下就行：",
                "options": [{"label": i["label"], "value": i["say"]}
                            for grp in CAPABILITIES for i in grp["items"]][:9],
                "capabilities": CAPABILITIES,
            })
        if intent == "HISTORY":
            return _wrap(s, {
                "reply": "对话都已存档，左侧「历史」可以切换会话、回看每一轮；"
                         "也可以直接说「继续」，我回到上次中断的那一项。",
                "options": [{"label": "继续上次", "value": "继续"},
                            {"label": "我的待办", "value": "我的待办"}],
            })

        # ---------------------------------------------------------- "下一步该干什么"：按状态给具体动作
        if intent == "NEXT":
            return _wrap(s, _next_action(s, java, g))

        # ---------------------------------------------------------- 报告 / 播报
        if intent == "REPORT":
            if _wants_segment(text):
                return _wrap(s, tools.segment_report(s, java))
            return _wrap(s, tools.project_report(s, java))
        if intent == "SPEAK":
            return _wrap(s, _speak(s, java, text))

        # ---------------------------------------------------------- 分析类
        if intent == "COMPARE":
            return _wrap(s, tools.compare(s, java))
        if intent == "TODO":
            return _wrap(s, tools.todo(s, java))
        if intent == "LEDGER":
            return _wrap(s, tools.ledger(s, java))
        if intent == "DRAFT":
            return _wrap(s, _draft_reply(s))

        # ---------------------------------------------------------- 新建项目 / 批次
        if intent == "NEW_PROJECT":
            return _wrap(s, _create_project(s, java, text))
        if intent == "NEW_BATCH":
            return _wrap(s, _create_batch(s, java, text))

        # ---------------------------------------------------------- 填报类
        if intent == "START":
            return _wrap(s, g.start(s))
        if intent == "RESUME":
            return _wrap(s, g.resume(s))
        if intent == "PROGRESS":
            # 没有进行中的填报任务时，问"还有几根没录"应该答批次级缺口，而不是"没有任务"
            if s.get("items"):
                return _wrap(s, g.progress(s))
            return _wrap(s, tools.todo(s, java))
        if intent == "HELP":
            return _wrap(s, {"reply": HELP, "options": [
                {"label": "开始填报", "value": "开始填报"},
                {"label": "生成项目报告", "value": "生成项目报告"}]})
        if intent == "PAUSE":
            return _wrap(s, {"reply": "已暂停，进度和已录的项都存下来了。下次说「继续」即可回到这一项。",
                             "options": [{"label": "继续", "value": "继续"}]})
        if intent == "SUBMIT":
            return _wrap(s, g.submit(s))
        if intent == "NEXT_SEG":
            return _wrap(s, g.start(s))
        if intent == "ASK":
            return _wrap(s, _ask(s, text, java, g, on_token=on_token))
        if intent == "LEVEL" and step == "S3_SUBMIT":
            return _wrap(s, g.submit(s))
        if "薄弱" in text or "明细" in text:
            return _wrap(s, g.explain(s))

        # ---------------------------------------------------------- 兜底：先检索，再解释边界
        return _wrap(s, _fallback(s, text, java, on_token=on_token))
    except JavaUnavailable as e:
        return _wrap(s, {"reply": f"连接不上业务系统：{e}\n（先启动 Java 后端，再试一次。）",
                         "options": [{"label": "重试", "value": "我的待办"}]})
    except ValueError as e:
        return _wrap(s, {"reply": str(e), "options": []})


# ---------------------------------------------------------------- 内部
def _wants_segment(text: str) -> bool:
    return any(k in text for k in ("管段", "这根", "该管", "单根", "它"))


def _context_pack(s: dict, java, text: str) -> str:
    """给大模型的事实包：只放业务库与标准里能查到的内容，避免它自由发挥。"""
    lines = [
        "评分规则：细项 1~4 分 → 维度均分 ÷ 4 × 100 = 达成率 → 按有效权重加权求和 = 综合得分（0~100）。"
        "某维度全部“—”时剔除并按剩余权重归一化。",
        "四级阈值（数字越小越严重，1 级最差、4 级最好）："
        "4级/Ⅳ级≥90 分＝继续运行；3级/Ⅲ级80~89＝评估后更换；"
        "2级/Ⅱ级70~79＝限期更换；1级/Ⅰ级<70＝强制更换。命中一票否决则强制 1 级。",
    ]
    try:
        project, batch = tools.context(s, java)
        wb = java.get(f"/api/projects/{project['id']}/workbench", batchId=batch["id"])
        k = wb["kpi"]
        batch_row = next(
            (row for row in wb.get("batches", []) if row.get("id") == batch.get("id")),
            {},
        )
        batch_no = batch_row.get("batchNo") or batch.get("batchNo")
        lines.append(f"项目：{project['name']}；批次：{batch_no}；"
                     f"标准版本：{batch_row.get('stdVersionNo') or 'V1.1.0'}")
        lines.append(f"管段 {k['segments']} 根，已评 {k['submitted']}，待录 {k['pending']}，"
                     f"平均 {k['avgScore']} 分，一票否决 {k['vetoCount']} 根")
        lines.append("等级含义：1级=强制更换（<70分）；2级=限期更换（70~79）；"
                     "3级=评估后更换（80~89）；4级=继续运行（≥90）。")
        items = s.get("items") or []
        if s.get("step") == "S2_FILL" and items:
            cursor = min(s.get("cursor", 0), len(items) - 1)
            current = items[cursor]
            lines.append(f"当前任务：正在填 {s.get('segment', {}).get('code', '当前管段')}，"
                         f"已完成 {len(s.get('values') or {})}/{len(items)} 项。")
            unit = f"（单位：{current['unit']}）" if current.get("unit") else ""
            lines.append(f"当前细项：{current.get('dimName', '')}/{current.get('name', '')}"
                         f"{unit}；"
                         f"档位为 {', '.join(str(x.get('score')) for x in current.get('levels', []))} 分。")
            values = s.get("values") or {}
            item_by_code = {item.get("code"): item for item in items}
            completed = [(item_by_code.get(code, {}).get("name", code),
                          "跳过" if value.get("missing") else value.get("value"))
                         for code, value in values.items()]
            if completed:
                lines.append("本次已录入：" + "；".join(
                    f"{name}={value}" for name, value in completed[-6:]))
        segs = [x for g in wb.get("groups", []) for x in g.get("segments", [])]
        dist: dict[str, int] = {}
        for x in segs:
            if x.get("levelCode"):
                dist[x["levelCode"]] = dist.get(x["levelCode"], 0) + 1
        if dist:
            lines.append("四级分布：" + " / ".join(f"{c} {n} 根" for c, n in sorted(dist.items())))
        # 每根管都列出来，模型才能回答"先换哪三根"这类问题
        scored = sorted([x for x in segs if x.get("score") is not None], key=lambda x: x["score"])
        if scored:
            lines.append("各管段明细（按得分升序）：" + "；".join(
                f"{x['code']} {x['score']} 分 {x.get('levelCode')} 级"
                f"{'（一票否决）' if x.get('veto') else ''}" for x in scored))
        pending = [x for x in segs if x.get("status") != "SUBMITTED"]
        if pending:
            lines.append("待录入：" + "、".join(x["code"] for x in pending[:5]))

        std = _std_for_chat(s, java)
        if std:
            ranked, best_score = [], 0
            for v in _standards(s, java):
                hits = qa._rank(text, v)
                if hits and hits[0][2] > best_score:
                    best_score, ranked = hits[0][2], hits[:3]
                    lines.append(f"（以下条款来自：{v.get('categoryName')} 标准）")
            for item, dim, _ in ranked:
                levels = "；".join(f"{lv['score']} 分 {qa.fmt_level(lv)}" for lv in item.get("levels", []))
                basis = f"；依据 {item['basis']}" if item.get("basis") else ""
                lines.append(f"标准·{dim['name']}/{item['name']}：{levels}{basis}")

        # 问到某根具体管段时，补上它的维度分与最差细项，"为什么这么低"才有内容可答
        code = nlu.segment_code(text)
        if code:
            target = _find_segment(s, java, code)
            if target:
                try:
                    rep = java.get(f"/api/reports/segment/{target['id']}", batchId=batch["id"])
                    r0 = rep.get("result") or {}
                    dims = "、".join(f"{d['name']}{d.get('score100')}"
                                    for d in (r0.get("dims") or []) if d.get("score100") is not None)
                    lines.append(f"{code} 明细：总分 {r0.get('total')}（{r0.get('levelCode')} 级），维度分 {dims}")
                    weak = [i for i in (r0.get("items") or [])
                            if i.get("score") is not None and i["score"] <= 2][:4]
                    if weak:
                        lines.append("最差细项：" + "；".join(
                            f"{i['name']}（{i['score']} 分）" for i in weak))
                except Exception:
                    pass
    except Exception:
        pass
    return "\n".join(lines)


QUESTION_WORDS = ("什么", "怎么", "为什么", "如何", "吗", "？", "?", "意思", "区别",
                  "依据", "标准", "需要填", "要填", "填什么", "怎么选", "判断", "这一项", "这项",
                  "这个呢", "那这个", "那刚才", "刚才那个", "具体说说", "展开说", "再解释")

ACK_WORDS = ("谢谢", "谢了", "好的", "好", "收到", "明白", "知道了", "ok", "OK", "嗯")
SELF_WORDS = ("你是谁", "你叫什么", "你是什么", "自我介绍", "你都会什么")
GREETING_WORDS = ("你好", "在吗", "hi", "hello", "嗨", "早上好", "下午好", "晚上好")

# 这些是"短句命令"，用规则保证确定性；长句/开放问题一律走模型对话
ALWAYS_COMMAND = {"SUBMIT", "PAUSE", "RESUME", "PROGRESS", "NEXT_SEG"}
# 意图本身已由关键词确定的命令族：短句直接执行
SHORT_COMMAND_INTENTS = {"NEXT", "TODO", "LEDGER", "REPORT", "SPEAK", "COMPARE",
                         "CAPABILITIES", "HISTORY", "HELP", "START", "PROGRESS"}
QUESTION_MARKERS = ("什么", "多少", "几", "哪", "怎么", "为什么", "如何", "是否",
                    "吗", "？", "?", "建议", "分析", "你觉得", "如果", "汇报")


def _is_command_like(text: str, intent: str) -> bool:
    t = (text or "").strip()
    if intent == "NEXT" and any(k in t for k in ("下一步", "接下来", "然后呢")) \
            and not any(k in t for k in ("为什么", "为何", "依据", "标准")):
        return True
    if any(k in t for k in QUESTION_MARKERS):
        return False
    if intent in ALWAYS_COMMAND:
        # "继续""提交"是命令；"达到多少分可以继续运行"不是
        return len(t) <= 8
    if intent in SHORT_COMMAND_INTENTS:
        return len(t) <= 8
    # 其余（尤其 UNKNOWN）不猜命令：交给对话
    if len(t) > 12:
        return False
    return True


def _is_fill_response(s: dict, text: str) -> bool:
    if nlu.level_of(text) is not None or nlu.is_skip(text) or nlu.is_back(text):
        return True
    items = s.get("items") or []
    cursor = s.get("cursor", 0)
    if cursor >= len(items) or items[cursor].get("ruleType") != "NUMERIC":
        return False
    return bool(re.fullmatch(
        r"\s*-?\d+(?:\.\d+)?\s*(?:%|％|年|MPa|mg/L|NTU)?\s*", text or "", re.I))


def _looks_like_pick(text: str) -> bool:
    """在"选管段"这一步，只有真的像选择才当选择，否则让问题往下走。"""
    t = (text or "").strip()
    if nlu.segment_code(t) or nlu.ordinal(t):
        return True
    return len(t) <= 8 and any(k in t for k in ("选", "第", "这根", "那根", "全部"))


def _asks_for_segment_list(text: str) -> bool:
    t = (text or "").strip()
    return any(phrase in t for phrase in (
        "有哪些根", "有哪些管段", "哪几根", "哪几条", "还有哪些",
        "管段清单", "待录清单", "待录入清单", "可选管段", "列出来", "列一下",
    ))


CATEGORY_HINTS = [
    ("MUNICIPAL_WATER", ("市政", "公共供水", "供水管网")),
    ("BUILDING_WATER", ("建筑", "二次供水", "小区", "楼栋")),
    ("GAS", ("燃气",)),
    ("SEWAGE", ("污水", "排水", "雨污")),
    ("FIRE", ("消防", "喷淋", "消火栓")),
]


def _category_of(text: str):
    """问题里点名了哪类管道？点名了就只查那一类，避免串味。"""
    t = text or ""
    for cat, kws in CATEGORY_HINTS:
        if any(k in t for k in kws):
            return cat
    return None


def _search_standards(s: dict, java, text: str) -> list[dict]:
    """按"点名的类别 → 其余类别"的顺序给出检索范围。"""
    allstd = _standards(s, java)
    cat = _category_of(text)
    if not cat:
        return allstd
    hit = [v for v in allstd if v.get("category") == cat]
    return hit + [v for v in allstd if v.get("category") != cat]


def _answer_or_converse(s: dict, text: str, java, on_token=None) -> dict | None:
    """标准和业务数据走本地事实查询；其余开放问题再交给模型理解上下文。"""
    if _looks_like_standard_lookup(text):
        for std in _search_standards(s, java, text):
            try:
                ans = qa.answer(text, std, s)
            except Exception:
                ans = None
            if ans:
                return {"reply": ans, "options": []}
    detail = tools.detail_lookup(s, java, text)
    if detail:
        return detail
    return _converse(s, text, java, on_token=on_token)


def _contextual_segment_question(s: dict, text: str) -> str | None:
    """Reuse the previous segment-detail question for short follow-ups like "MW-S006呢"."""
    code = nlu.segment_code(text)
    if not code or not s.get("session_id") or not _is_short_segment_reference(text):
        return None

    history = db.list_recent_messages(s["session_id"], 8)
    if history and history[-1].get("role") == "user" and history[-1].get("text") == text:
        history.pop()
    elif (len(history) >= 2 and history[-2].get("role") == "user"
          and history[-2].get("text") == text and history[-1].get("role") == "agent"):
        history = history[:-2]
    previous = next((message for message in reversed(history)
                     if message.get("role") == "user"), None)
    if not previous:
        return None

    previous_text = (previous.get("text") or "").strip()
    previous_code = nlu.segment_code(previous_text)
    if (not previous_code or previous_code == code
            or not tools._has_detail_hint(s, previous_text)
            or not any(word in previous_text for word in (
                "是什么", "是多少", "有没有", "是否", "分别", "哪天", "什么时候",
                "什么", "多少", "吗", "怎么", "如何",
            ))):
        return None

    return nlu.SEGMENT_CODE_RE.sub(code, previous_text, count=1)


def _is_short_segment_reference(text: str) -> bool:
    if not nlu.segment_code(text):
        return False
    remainder = nlu.SEGMENT_CODE_RE.sub("", text, count=1)
    remainder = re.sub(r"[\s，,。.!！?？呢啊]", "", remainder)
    return remainder in {"", "那", "这个", "这根", "这段", "那这个", "那根", "那这根", "那这段"}


def _is_fact_detail_request(s: dict, text: str) -> bool:
    if not tools._has_detail_hint(s, text):
        return False
    if any(word in text for word in ("为什么", "为何", "原因", "怎么回事")):
        return False
    return any(word in text for word in (
        "是什么", "是多少", "什么", "多少", "得分", "分数", "评分", "打分",
        "录入", "录了", "填了", "实测", "数值", "属性", "详情", "数据", "信息",
        "各项", "各细项", "分别", "有没有", "是否", "哪些", "查询", "查一下",
        "当前值", "值", "呢", "管材", "材质", "管径", "埋深", "建设年份",
        "运行年限",
    ))


def _looks_like_standard_lookup(text: str) -> bool:
    return any(k in (text or "") for k in (
        "标准", "条款", "依据", "规范", "阈值", "分档", "判定线", "限值",
        "多少算", "多少才算", "达标线",
    ))


def _converse(s: dict, text: str, java, on_token=None) -> dict | None:
    """模型对话：事实包 + 最近几轮历史，允许通用知识，但本项目数字只能来自事实。"""
    try:
        ctx = _context_pack(s, java, text)
        hist = db.list_recent_messages(s["session_id"], 7)
        if hist and hist[-1].get("role") == "user" and hist[-1].get("text") == text:
            hist.pop()
        if on_token:
            parts = []
            for delta in llm.stream_converse(hist[-6:], text, ctx) or ():
                parts.append(delta)
                on_token(delta)
            out = "".join(parts).strip()
        else:
            out = llm.converse(hist[-6:], text, ctx)
        if not out:
            return None
        return {"reply": out, "options": []}
    except Exception:
        return None


def _find_segment(s: dict, java, code: str):
    try:
        project, batch = tools.context(s, java)
        rows = java.segments(batch["id"])
        return next((r for r in rows if r.get("code") == code), None)
    except Exception:
        return None


def _looks_like_question(text: str) -> bool:
    t = text or ""
    if nlu.level_of(t) is not None or nlu.is_skip(t) or nlu.is_back(t):
        return False
    return any(k in t for k in QUESTION_WORDS)


def _answer_during_fill(s: dict, java, g, text: str, on_token=None) -> dict:
    """填报中的提问：先看是不是在问别的指标，否则解释当前这一项。"""
    if _looks_like_standard_lookup(text):
        for std in _search_standards(s, java, text):
            try:
                ans = qa.answer(text, std, s)
            except Exception:
                ans = None
            if ans:
                return {"reply": ans, "options": g.render_current(s).get("options", [])}
    detail = tools.detail_lookup(s, java, text)
    if detail:
        detail["options"] = g.render_current(s).get("options", [])
        return detail
    r = _converse(s, text, java, on_token=on_token) if llm.enabled() else None
    if r:
        r["options"] = g.render_current(s).get("options", [])
        return r
    return _explain_current(s, java, g)


def _explain_current(s: dict, java, g) -> dict:
    items = s.get("items") or []
    cur = s.get("cursor", 0)
    if not items or cur >= len(items):
        return {"reply": "现在不在填报状态。说「开始填报」，我们从头来。",
                "options": [{"label": "开始填报", "value": "开始填报"}]}

    it = items[cur]
    r = g.render_current(s)
    lines = [f"【当前项 {cur + 1}/{len(items)}】{it.get('dimName')} / {it['name']}"]
    if it.get("unit"):
        lines.append(f"单位：{it['unit']}")
    lines.append("四个档位分别是：")
    for lv in it.get("levels", []):
        veto = "　← 命中即一票否决" if (it.get("vetoOnScore") and lv["score"] == it["vetoOnScore"]) else ""
        lines.append(f"  {lv['score']} 分 = {qa.fmt_level(lv)}{veto}")
    if it.get("offline"):
        lines.append(f"现场怎么判：{_clip(it['offline'], 80)}")
    if it.get("online"):
        lines.append(f"线上怎么取：{_clip(it['online'], 80)}")
    if it.get("basis"):
        lines.append(f"依据：{it['basis']}")
    lines.append("你只需要选一档（4/3/2/1，或点下面按钮）；情况不明就说「跳过」。")
    r["reply"] = "\n".join(lines)
    return r


def _clip(text: str, n: int) -> str:
    text = (text or "").replace("\n", " ")
    return text if len(text) <= n else text[:n] + "…"


def _next_action(s: dict, java, g) -> dict:
    """「下一步该干什么」——必须按当前状态给出**一个具体动作**，不能给通用清单。"""
    step = s.get("step", "IDLE")

    if step == "S2_FILL" and s.get("items"):
        cur = s.get("cursor", 0)
        total = len(s["items"])
        done = len(s.get("values") or {})
        r = g.render_current(s)
        segment_code = (s.get("segment") or {}).get("code") or "当前管段"
        r["reply"] = (f"### 填报进度\n已完成 **{done}/{total}** 项，当前管段 **{segment_code}**。\n\n"
                      f"### 接下来填写\n{r['reply']}")
        return r

    if step == "S3_SUBMIT":
        return {
            "reply": "18 项都录完了，下一步：说「提交」或点按钮，我出分并给结论。",
            "options": [{"label": "提交并评分", "value": "提交并评分"},
                        {"label": "检查上一项", "value": "上一项"}],
        }

    if step == "S1_PICK_SEGMENT" and s.get("pool"):
        return {
            "reply": f"你还没选管段。下一步：从下面 {len(s['pool'])} 根里选一根开始体检"
                     "（直接说编号也行）。",
            "options": [{"label": f"{x['code']} {x['name']}", "value": x["code"]}
                        for x in s["pool"][:6]],
        }

    if step == "S4_DONE":
        last = s.get("last_result") or {}
        return {
            "reply": (f"这根管已经出分（{last.get('total')} 分 · {last.get('levelCode')} 级）。"
                      "下一步三选一：\n"
                      "· 出报告：「生成管段报告」\n"
                      "· 换一根：「填下一根」\n"
                      "· 看整体：「我的待办」或「看批次比对」"),
            "options": [{"label": "生成管段报告", "value": "生成管段报告"},
                        {"label": "填下一根", "value": "填下一根"},
                        {"label": "我的待办", "value": "我的待办"}],
        }

    # 空闲态：看批次真实进度给建议（不是套话）
    try:
        todo = tools.todo(s, java)
        pending = re.search(r"待录 (\d+)", todo.get("reply", ""))
        n = int(pending.group(1)) if pending else None
        if n == 0:
            head = "本批次已全部录完，下一步建议出报告或做批次比对。\n\n"
        else:
            head = f"还有很多没录（待录 {n} 根），下一步建议先把台账补齐。\n\n"
        todo["reply"] = "按你现在的进度：\n" + head + todo["reply"]
        return todo
    except Exception:
        return {
            "reply": ("下一步可以做三件事：\n"
                      "① 说「开始填报」录管段；\n"
                      "② 说「生成项目报告」看结论；\n"
                      "③ 说「我的待办」看还差什么。"),
            "options": [{"label": "开始填报", "value": "开始填报"},
                        {"label": "生成项目报告", "value": "生成项目报告"},
                        {"label": "我的待办", "value": "我的待办"}],
        }


def _state_hint(s: dict, java) -> str:
    """一句话播报"你现在在哪"，用于兜底时先给方向。"""
    try:
        step = s.get("step")
        if step == "S2_FILL" and s.get("items"):
            return f"你正在填 {s['segment']['code']}，{len(s.get('values') or {})}/{len(s['items'])} 项"
        if step == "S1_PICK_SEGMENT" and s.get("pool"):
            return f"还有 {len(s['pool'])} 根管段待选"
        if step == "S4_DONE":
            last = s.get("last_result") or {}
            return f"上一根已出分 {last.get('total')} 分（{last.get('levelCode')} 级）"
        project, batch = tools.context(s, java)
        return f"当前批次 {batch.get('batchNo')}，说「下一步」我可以按进度给建议"
    except Exception:
        return ""


def _fallback(s: dict, text: str, java, on_token=None) -> dict:
    """自由表达优先交给模型；明确标准查询仍使用可引用的规则答案。"""
    if _looks_like_standard_lookup(text):
        for std in _search_standards(s, java, text):
            try:
                ans = qa.answer(text, std, s)
            except Exception:
                ans = None
            if ans:
                return {"reply": ans, "options": []}

    if llm.enabled():
        r = _converse(s, text, java, on_token=on_token)
        if r:
            return r

    # 模型不可用时，像在问项目/批次整体情况就至少给出真实进度
    if any(k in text for k in ("项目", "批次", "片区", "整体", "总体", "怎么样", "如何", "情况")):
        try:
            return tools.todo(s, java)
        except Exception:
            pass

    # 没有模型服务时，填报问题仍有基于标准的解释兜底
    if _looks_like_question(text) and (s.get("items") or []):
        return _explain_current(s, java, guide_mod.Guide(java))

    # 都不中：先给"你现在在哪"，再说边界（比"没听懂"有用）
    hint = _state_hint(s, java)
    head = (hint + "。\n") if hint else ""
    return {
        "reply": (head + "这句我没把握准确理解。可以说「下一步」让我按进度给建议，或者：\n"
                  "· 查：我的待办 / 台账概览 / 批次比对\n"
                  "· 出：生成项目报告 / 播报报告\n"
                  "· 录：开始填报，或直接说「S007 漏损率 12.5」\n"
                  "· 问：标准条文（例如“漏损率标准是多少”）"),
        "options": [{"label": "你能做什么", "value": "你能做什么"},
                    {"label": "我的待办", "value": "我的待办"},
                    {"label": "生成项目报告", "value": "生成项目报告"},
                    {"label": "开始填报", "value": "开始填报"}],
    }


def _speak(s: dict, java, text: str) -> dict:
    """播报：优先播最近一份报告；没有就先生成项目报告再播。"""
    if any(k in text for k in ("管段", "这根")) or (
            (s.get("last_report") or {}).get("kind") == "SEGMENT" and "项目" not in text):
        if s.get("last_report"):
            speech = tools.speech_of(s["last_report"])
            return _speech_reply(s["last_report"], speech)
        r = tools.segment_report(s, java)
        return _speech_reply(r.get("report"), r.get("speak"))
    if s.get("last_report") and (s["last_report"].get("kind") == "PROJECT"):
        return _speech_reply(s["last_report"], tools.speech_of(s["last_report"]))
    r = tools.project_report(s, java)
    return _speech_reply(r.get("report"), r.get("speak"))


def _speech_reply(report: dict | None, speech: str) -> dict:
    return {
        "reply": (f"🔊 播报稿（点击播放按钮或右上「朗读：开」自动播报）：\n\n{speech}"
                  if speech else "还没有可播报的报告，先说「生成项目报告」。"),
        "options": [{"label": "生成项目报告", "value": "生成项目报告"},
                    {"label": "看批次比对", "value": "看批次比对"}],
        "report": report,
        "speak": speech,
        "autoSpeak": True,
    }


def _draft_reply(s: dict) -> dict:
    """草稿/暂存：说明自动暂存机制，并给出跳转到「暂存草稿」页的入口。"""
    if s.get("step") == "S2_FILL" and s.get("items"):
        reply = ("你正在填报，**每一项填完都会自动暂存草稿**，随时中断、关页面都不丢。\n"
                 "要继续就点「继续填报」；要查看或管理草稿，点下面「打开暂存草稿」。")
        options = [{"label": "继续填报", "value": "继续"},
                   {"label": "看进度", "value": "进度"}]
    else:
        reply = ("填报过程中每一项都会**自动暂存草稿**，不用手动保存。\n"
                 "点下面「打开暂存草稿」可以查看未提交的记录，并从中继续填写。")
        options = [{"label": "开始填报", "value": "开始填报"}]
    return {
        "reply": reply,
        "options": options,
        "nav": {"path": "/drafts", "label": "打开暂存草稿"},
    }


PROJECT_CATEGORIES = [
    ("MUNICIPAL_WATER", "市政供水管"),
    ("BUILDING_WATER", "建筑供水管"),
    ("GAS", "燃气管道"),
    ("SEWAGE", "排水管道"),
    ("FIRE", "消防管道"),
]

CATEGORY_HINTS = {
    "市政": "MUNICIPAL_WATER", "供水": "MUNICIPAL_WATER",
    "建筑": "BUILDING_WATER",
    "燃气": "GAS", "天然": "GAS",
    "排水": "SEWAGE", "污水": "SEWAGE",
    "消防": "FIRE",
}

_PROJECT_CMD_WORDS = ("新建子项目", "创建子项目", "建个子项目", "新建项目", "创建项目",
                      "建个项目", "加个子项目", "加个项目", "新增项目", "建子项目",
                      "开个子项目", "开个项目", "新建", "创建", "加个", "建个", "新增")


def _extract_project_name(text):
    """从「新建子项目叫XX / 建个叫XX的子项目」里取名字；取不到返回 None。"""
    t = (text or "").strip()
    m = re.search(r"(?:叫|名叫|名为|叫做|称作|称为|为|：|:|是)\s*[「“\"']?(.{2,30}?)[」”\"']?\s*$", t)
    if m:
        name = m.group(1).strip().rstrip("，。！？!? ")
        name = re.sub(r"(子项目|项目)$", "", name).strip()
        if name and name not in ("子项目", "项目"):
            return name
    for w in _PROJECT_CMD_WORDS:
        t = t.replace(w, "")
    t = t.strip("，。！？!? ：:、 ")
    return t if len(t) >= 2 else None


def _parse_category(text):
    t = (text or "").strip()
    for hint, code in CATEGORY_HINTS.items():
        if hint in t:
            return code
    return None


def _parse_year(text):
    m = re.search(r"(20\d{2})", text or "")
    return int(m.group(1)) if m else None


def _parse_project(t, java):
    projects = java.projects()
    for p in projects:
        if p.get("name") == t or str(p.get("id")) == t:
            return p
    for p in projects:
        if p.get("name") and t in p.get("name"):
            return p
    return None


def _ask_category(retry=False):
    opts = [{"label": label, "value": label} for _, label in PROJECT_CATEGORIES]
    return {"reply": ("第 2 步：这个子项目是**哪类管道**？" if not retry
                      else "没识别出类别，请点下面选一个："),
            "options": opts}


def _ask_year(step_no=3):
    return {"reply": f"第 {step_no} 步：**哪一年**体检？（回年份如「2026」，或点「跳过」用默认）",
            "options": [{"label": "2026", "value": "2026"},
                        {"label": "跳过", "value": "跳过"}]}


def _do_create_project(s, java, data):
    parent = s.get("project")
    payload = {"name": data["name"], "category": data.get("category"), "yearNo": data.get("yearNo")}
    if parent:
        payload["parentId"] = parent["id"]
    res = java.create_project(payload)
    cat_label = dict(PROJECT_CATEGORIES).get(data.get("category"), data.get("category") or "未指定")
    reply = f"已创建子项目「{data['name']}」（编号 {res.get('code')}，类别 {cat_label}）"
    reply += f"，挂在「{parent['name']}」下。" if parent else "。"
    return {"reply": reply,
            "options": [{"label": "新建批次", "value": "新建批次"}],
            "nav": {"path": "/projects", "label": "打开项目管理"}}


def _do_create_batch(s, java, data):
    target = data["project"]
    stds = _standards(s, java)
    cat = target.get("category")
    std = next((v for v in stds if cat and v.get("category") == cat), stds[0] if stds else None)
    if not std:
        return {"reply": "没找到可用的体检标准版本，暂时无法建批次。", "options": []}
    res = java.create_batch(target["id"], {"stdVersionId": std["id"], "yearNo": data.get("yearNo")})
    std_name = std.get("versionName") or std.get("versionNo") or str(std["id"])
    # 切到新批次，之后「开始填报」就在这个批次上
    s["project"] = {"id": target["id"], "name": target["name"], "category": target.get("category")}
    s["batch"] = {"id": res.get("id"), "batchNo": res.get("batchNo")}
    s["standard"] = std
    s.pop("catalog_stds", None)
    year_txt = str(data.get("yearNo") or "默认")
    return {"reply": f"已在「{target['name']}」下新建批次 {res.get('batchNo')}"
                     f"（年份 {year_txt}，标准：{std_name}）。",
            "options": [{"label": "开始填报", "value": "开始填报"},
                        {"label": "生成项目报告", "value": "生成项目报告"}],
            "nav": {"path": "/projects", "label": "打开项目管理"}}


def _create_project(s, java, text):
    """新建子项目：名称 → 管道类别 → 年份，分步收集。"""
    name = _extract_project_name(text)
    if not name:
        s["create"] = {"kind": "project", "field": "name", "data": {}}
        return {"reply": "好的，新建子项目。第 1 步：**名称**叫什么？（直接回名字，例如「南城片区」）",
                "options": []}
    s["create"] = {"kind": "project", "field": "category", "data": {"name": name}}
    return _ask_category()


def _create_batch(s, java, text):
    """新建批次：子项目 → 年份，标准版本按项目类别自动匹配。"""
    projects = java.projects()
    subs = [p for p in projects if (p.get("levelNo") or 1) > 1]
    cur = s.get("project")
    target = None
    if cur:
        full = next((p for p in projects if p.get("id") == cur["id"]), None)
        if full and (full.get("levelNo") or 1) > 1:
            target = full
    if target is None:
        if not subs:
            return {"reply": "还没有子项目可挂批次。请先「新建子项目」，再建批次。",
                    "options": [{"label": "新建子项目", "value": "新建子项目"}],
                    "nav": {"path": "/projects", "label": "打开项目管理"}}
        s["create"] = {"kind": "batch", "field": "project", "data": {}}
        opts = [{"label": p["name"], "value": p["name"]} for p in subs]
        return {"reply": "新建批次。第 1 步：挂在哪**个子项目**下？", "options": opts}
    s["create"] = {"kind": "batch", "field": "year", "data": {"project": target}}
    return _ask_year(2)


def _continue_create(s, java, text):
    """分步收集中途的输入：名称 / 类别 / 年份 / 子项目。返回 None 表示不在此流程中。"""
    create = s.get("create")
    if not create:
        return None
    t = (text or "").strip()
    if t in {"取消", "算了", "不建了", "不用了"}:
        s.pop("create", None)
        return {"reply": "好的，已取消。", "options": []}
    kind = create["kind"]
    field = create["field"]
    data = create["data"]

    if kind == "project":
        if field == "name":
            data["name"] = t
            s["create"] = {"kind": "project", "field": "category", "data": data}
            return _ask_category()
        if field == "category":
            code = _parse_category(t)
            if not code:
                return _ask_category(retry=True)
            data["category"] = code
            s["create"] = {"kind": "project", "field": "year", "data": data}
            return _ask_year()
        if field == "year":
            s.pop("create", None)
            data["yearNo"] = None if "跳过" in t else _parse_year(t)
            return _do_create_project(s, java, data)
    else:  # batch
        if field == "project":
            p = _parse_project(t, java)
            if not p:
                subs = [x for x in java.projects() if (x.get("levelNo") or 1) > 1]
                opts = [{"label": x["name"], "value": x["name"]} for x in subs]
                return {"reply": "没找到这个子项目，请点下面选一个：", "options": opts}
            data["project"] = p
            s["create"] = {"kind": "batch", "field": "year", "data": data}
            return _ask_year(2)
        if field == "year":
            s.pop("create", None)
            data["yearNo"] = None if "跳过" in t else _parse_year(t)
            return _do_create_batch(s, java, data)
    return None


def _ask(s: dict, text: str, java, g, on_token=None) -> dict:
    r = _answer_or_converse(s, text, java, on_token=on_token)
    if r:
        if s.get("step") == "S2_FILL":
            r["options"] = g.render_current(s).get("options", [])
        return r
    return {
        "reply": ("这条我暂时答不了。你可以告诉我具体的指标、管段或想解决的问题；"
                  "涉及本批次的数据，我会按业务库里的结果回答。"),
        "options": [],
    }


def _std_for_chat(s: dict, java) -> dict | None:
    """当前管段所属类别的标准（没有就用市政）。"""
    if s.get("standard"):
        return s["standard"]
    cat = (s.get("segment") or {}).get("category")
    if cat:
        for std in _standards(s, java):
            if std.get("category") == cat:
                return std
    return _standards(s, java)[0] if _standards(s, java) else None


def _standards(s: dict, java) -> list[dict]:
    """五类标准全量（会话内缓存），供跨类别检索。"""
    if s.get("catalog_stds"):
        return s["catalog_stds"]
    out = []
    try:
        cats = java.get("/api/standards/categories")
        for c in cats:
            try:
                out.append(java.get(f"/api/standards/versions/{c['id']}"))
            except Exception:
                continue
    except Exception:
        pass
    # 市政排第一位：默认答题用
    out.sort(key=lambda v: 0 if v.get("category") == "MUNICIPAL_WATER" else 1)
    s["catalog_stds"] = out
    return out


def _wrap(s: dict, r: dict) -> dict:
    return {
        "session_id": s["session_id"],
        "reply": r.get("reply", ""),
        "options": r.get("options", []),
        "card": build_card(s),
        "step": s.get("step"),
        "intent": r.get("intent") or s.get("last_intent"),
        "report": r.get("report"),
        "compare": r.get("compare"),
        "speak": r.get("speak"),
        "autoSpeak": bool(r.get("autoSpeak")),
        "capabilities": r.get("capabilities"),
        "nav": r.get("nav"),
    }


def build_card(s: dict) -> dict:
    items = s.get("items") or []
    total = len(items)
    values = s.get("values") or {}
    done = sum(1 for item in items if item.get("code") in values)
    cur = s.get("cursor", 0)
    cur_item = items[cur] if total and cur < total else None
    last = s.get("last_result") or {}
    project = (s.get("project") or {}).get("name")
    batch = (s.get("batch") or {}).get("batchNo")
    seg = s.get("segment")
    return {
        "project": project,
        "batch": batch,
        "segment": f"{seg['code']} {seg['name']}" if seg else None,
        "stepLabel": STEP_LABELS.get(s.get("step"), "—"),
        "done": done,
        "total": total,
        "dimension": cur_item.get("dimName") if cur_item else None,
        "currentItem": cur_item.get("name") if cur_item else None,
        "currentIndex": cur + 1 if cur_item else None,
        "weight": cur_item.get("weight") if cur_item else None,
        "progress": round(done / total * 100) if total else 0,
        "score": last.get("total"),
        "level": last.get("levelCode"),
        "veto": bool(last.get("veto")),
    }
