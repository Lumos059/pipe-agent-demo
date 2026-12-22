"""智能体的"手"：报告、比对、待办、台账。

原则：
- 所有数字来自 Java 的 /api/**，本层只做**取数 + 组织语言**，不重算任何分数；
- 每个能力都返回三件套：reply（对话文本）、report（可渲染的结构化卡片）、speak（播报稿）；
- 写操作（改台账、提交评分）不在这里，仍走引导流程，避免"一句话改错数据"。
"""
import json
import re

from . import nlu, qa


# ==================================================================== 上下文
def context(s: dict, java) -> tuple[dict, dict]:
    """当前项目/批次；没有就取第一个有管段的项目 + 最新批次。"""
    if s.get("project"):
        if not s.get("batch"):
            raise ValueError(f"项目「{s['project']['name']}」下还没有批次")
        return s["project"], s["batch"]
    projects = [p for p in java.projects() if (p.get("segmentCount") or 0) > 0]
    if not projects:
        raise ValueError("业务系统里还没有项目")
    p = projects[0]
    batches = java.batches(p["id"])
    if not batches:
        raise ValueError(f"项目「{p['name']}」下还没有批次")
    b = next((x for x in batches if x.get("status") == "ONGOING"), batches[0])
    s["project"] = {"id": p["id"], "name": p["name"]}
    s["batch"] = {"id": b["id"], "batchNo": b["batchNo"]}
    return s["project"], s["batch"]


# ==================================================================== 业务细节查询
PROJECT_FIELDS = (
    ("项目名称", "name", ("项目名称", "项目名字")),
    ("项目编码", "code", ("项目编码", "项目编号")),
    ("行政区", "district", ("行政区", "所在区域", "区县")),
    ("覆盖范围", "coverage", ("覆盖范围", "覆盖区域")),
    ("建设单位", "org_name", ("建设单位", "业主单位")),
    ("负责人", "ownerName", ("项目负责人", "负责人")),
    ("项目状态", "status", ("项目状态",)),
    ("项目年份", "year_no", ("项目年份",)),
)
BATCH_FIELDS = (
    ("批次号", "batchNo", ("批次号", "批次编号", "当前批次号")),
    ("批次年份", "yearNo", ("批次年份",)),
    ("批次状态", "status", ("批次状态",)),
    ("标准版本", "stdVersionNo", ("标准版本", "标准版号")),
)
BATCH_KPIS = (
    ("管段总数", "segments", ("管段总数", "几根管段", "多少管段", "本批几根", "一共几根", "总共几根")),
    ("已评管段", "submitted", ("已评几根", "已评管段", "已提交几根")),
    ("待录管段", "pending", ("待录几根", "待录管段", "还剩几根")),
    ("完成度", "progress", ("完成度", "批次进度")),
    ("平均得分", "avgScore", ("平均分", "平均得分")),
    ("一票否决数量", "vetoCount", ("一票否决",)),
)
ATTRIBUTE_ALIASES = {
    "管材": ("管材", "材质", "材料"),
    "管径": ("管径", "口径", "直径"),
    "埋深": ("埋深", "埋设深度"),
    "建设年份": ("建设年份", "建成年份", "投运年份", "投运时间"),
}
DETAIL_HINTS = (
    "细节", "详情", "属性", "参数", "管材", "材质", "材料", "管径", "口径",
    "埋深", "建设年份", "投运年份", "运行年限", "细项", "维度", "得分",
    "评分", "录入", "填了", "填写", "实测", "数据", "数值", "当前项",
    "管段详情", "管段信息", "项目信息", "项目详情", "项目资料",
    "批次信息", "批次详情", "有哪些管段", "都有哪些管段", "哪些管段",
    "这根", "这段", "当前管", "这个管",
)
ALL_SEGMENT_HINTS = ("所有", "全部", "每根", "各管段", "分别", "哪些")


def detail_lookup(s: dict, java, text: str) -> dict | None:
    """Answer concrete project, batch, and segment questions from business APIs."""
    text = (text or "").strip()
    code = nlu.segment_code(text)
    if not code and not _has_detail_hint(s, text):
        return None
    if _asks_detail_capabilities(text):
        return {
            "reply": (
                "可以查当前项目和批次资料、批次进度，以及指定管段的档案属性、"
                "总分与等级、维度分、细项录入值和细项得分。"
                "例如问“MW-S008 的水质各项得分”或“MW-S008 的管径是多少”。"
                "没有录入或评分的数据，我会明确标出来。"
            ),
            "options": [],
        }

    project, batch = context(s, java)
    wb = java.get(f"/api/projects/{project['id']}/workbench", batchId=batch["id"])
    project_row = wb.get("project") or {}
    batch_row = next(
        (row for row in wb.get("batches", []) if row.get("id") == batch.get("id")),
        {},
    )

    for label, key, aliases in PROJECT_FIELDS:
        if any(alias in text for alias in aliases):
            value = project_row.get(key)
            if key == "ownerName" and value in (None, ""):
                project_info = next(
                    (row for row in java.projects() if row.get("id") == project["id"]),
                    {},
                )
                value = project_info.get("ownerName")
            return _fact_reply(
                f"{project['name']}的{label}",
                value,
            )
    for label, key, aliases in BATCH_FIELDS:
        if any(alias in text for alias in aliases):
            return _fact_reply(f"当前批次的{label}", batch_row.get(key))
    batch_scope = any(phrase in text for phrase in (
        "批次", "本批", "项目整体", "当前项目", "所有管段", "总体",
        "管段总数", "多少管段", "已评几根", "待录几根", "总共几根", "一共几根",
    ))
    active_pipe_scope = bool(code) or (
        s.get("segment") and s.get("step") == "S2_FILL" and not batch_scope
    ) or any(word in text for word in ("这根", "这段", "当前管", "这个管", "它", "刚才"))
    if not active_pipe_scope or batch_scope:
        for label, key, aliases in BATCH_KPIS:
            if any(alias in text for alias in aliases):
                value = (wb.get("kpi") or {}).get(key)
                suffix = "%" if key == "progress" and value is not None else ""
                return _fact_reply(f"当前批次{label}", f"{value}{suffix}" if value is not None else None)

    if "项目信息" in text or "项目详情" in text or "项目资料" in text:
        fields = (("编码", "code"), ("行政区", "district"), ("覆盖范围", "coverage"),
                  ("负责人", "ownerName"), ("建设单位", "org_name"), ("状态", "status"))
        facts = [f"{label}={_display_fact(project_row.get(key))}"
                 for label, key in fields if project_row.get(key) not in (None, "")]
        return {"reply": f"{project['name']}项目信息：\n" + "；".join(facts), "options": []}
    if "批次信息" in text or "批次详情" in text:
        facts = [
            f"{label}={_display_fact(batch_row.get(key))}"
            for label, key in (("批次号", "batchNo"), ("年份", "yearNo"),
                               ("状态", "status"), ("标准版本", "stdVersionNo"))
            if batch_row.get(key) not in (None, "")
        ]
        return {"reply": f"当前批次信息：\n" + "；".join(facts), "options": []}

    segments = java.segments(batch["id"])
    target = _detail_segment(s, segments, text, code)
    if code and target is None:
        return {"reply": f"当前批次中没有找到管段 {code}。", "options": []}

    if target is None and _asks_for_all_segments(text):
        all_facts = _all_segment_attribute_lookup(segments, text)
        if all_facts:
            return all_facts
    if target is None:
        if any(word in text for word in ("哪根", "哪个管段", "最低分", "最高分", "最差", "最好")):
            return None
        by_value = _search_segments_by_value(segments, text)
        if by_value:
            return _segments_by_value_reply(by_value)
        by_cond, cond_desc = _search_segments_by_condition(segments, text)
        if by_cond is not None:
            return _condition_reply(by_cond, cond_desc)
        options = [{"label": f"{row['code']} {row['name']}", "value": row["code"]}
                   for row in segments[:6]]
        codes = "、".join(row["code"] for row in segments[:10])
        prompt = "请告诉我管段编号或名称，我就能查它的属性、已录细项和评分。"
        if codes:
            prompt += f"\n当前批次管段：{codes}"
        return {"reply": prompt, "options": options}

    form = java.form(target["id"], batch["id"])
    return _segment_detail_reply(target, form, text, project, batch, java)


def _has_detail_hint(s: dict, text: str) -> bool:
    if any(hint in text for hint in DETAIL_HINTS):
        return True
    fields = (*PROJECT_FIELDS, *BATCH_FIELDS, *BATCH_KPIS)
    if any(alias in text for _, _, aliases in fields for alias in aliases):
        return True
    if any(alias in text for aliases in ATTRIBUTE_ALIASES.values() for alias in aliases):
        return True
    if any(phrase in text for phrase in ("这是什么", "这个值", "当前值", "这一项", "刚才那个")):
        return True
    return any(_mentions_field(text, item.get("name")) for item in (s.get("items") or []))


def _asks_detail_capabilities(text: str) -> bool:
    asks_what = any(phrase in text for phrase in (
        "可以查哪些", "可以查询哪些", "能查哪些", "能查询哪些",
        "可以查什么", "可以查询什么", "能查什么", "能查询什么",
    ))
    about_details = any(word in text for word in (
        "细节", "详情", "信息", "数据", "内容", "字段", "属性", "管段", "管道", "管网",
    ))
    return asks_what and about_details


def _detail_segment(s: dict, segments: list[dict], text: str, code: str | None):
    if code:
        return next((row for row in segments if row.get("code") == code), None)

    named = [row for row in segments if row.get("name") and row["name"] in text]
    if len(named) == 1:
        return named[0]
    if len(named) > 1:
        return None

    active = s.get("segment") or {}
    if active.get("id") and (
        s.get("step") == "S2_FILL"
        or any(word in text for word in ("这根", "这段", "当前管", "这个管", "它", "刚才"))
        or any(_mentions_field(text, item.get("name")) for item in (s.get("items") or []))
    ):
        return next((row for row in segments if row.get("id") == active["id"]), active)
    return None


def _segment_detail_reply(target: dict, form: dict, text: str, project: dict,
                          batch: dict, java) -> dict:
    segment = form.get("segment") or target
    attrs = segment.get("attributes") or {}
    standard = form.get("standard") or {}
    items = []
    item_by_code = {}
    for dimension in standard.get("dimensions") or []:
        for item in dimension.get("items") or []:
            row = {
                "code": item.get("code"),
                "name": item.get("name"),
                "dimension": dimension.get("name"),
                "unit": item.get("unit"),
            }
            if row["code"]:
                item_by_code[row["code"]] = row
            items.append(row)

    records = {}
    for row in form.get("existing") or []:
        records[row.get("code")] = {
            "value": row.get("display"),
            "score": row.get("score"),
            "state": "已提交",
        }
    for row in form.get("draftItems") or []:
        records[row.get("code")] = {
            "value": "跳过" if row.get("missing") else row.get("value"),
            "score": None,
            "state": "草稿",
        }

    code = segment.get("code") or target.get("code") or "当前管段"
    title = f"{code} {segment.get('name') or target.get('name') or ''}".strip()
    status = segment.get("status")
    score = segment.get("score")

    if text.strip().upper() == code.upper():
        lines = [f"{title} · {project['name']} · {batch['batchNo']}"]
        if status == "SUBMITTED":
            lines.append(
                f"已提交评分：{_display_fact(score)} 分（{segment.get('levelName') or '等级未提供'}）"
            )
        else:
            lines.append("当前尚未提交评分。")
        if attrs:
            lines.append("已登记属性：" + "；".join(
                f"{key}={_display_fact(value)}" for key, value in attrs.items()
            ))
        lines.append("还想看哪个维度或细项？例如“水质各项得分”或“浑浊度得分”。")
        return {"reply": "\n".join(lines), "options": []}

    if "一票否决" in text:
        if status != "SUBMITTED":
            return {
                "reply": f"{title}尚未提交评分，目前没有一票否决判定。",
                "options": [],
            }
        veto = "命中" if segment.get("veto") else "未命中"
        return {"reply": f"{title}{veto}一票否决。", "options": []}

    if any(word in text for word in ("什么级", "等级", "判定级别")):
        if status != "SUBMITTED":
            return {"reply": f"{title}尚未提交评分，因此还没有评定等级。", "options": []}
        level = segment.get("levelName") or segment.get("levelCode")
        return _fact_reply(f"{title}评定等级", level)

    attributes = _matching_attributes(text, attrs)
    if len(attributes) > 1:
        details = "；".join(
            f"{name}={_display_fact(attrs.get(key) if key else None)}"
            for name, key in attributes
        )
        return {"reply": f"{title}的管段属性：{details}。", "options": []}
    if attributes:
        name, key = attributes[0]
        return _fact_reply(f"{title}的{name}", attrs.get(key) if key else None)

    dimensions = standard.get("dimensions") or []
    dimension = next(
        (row for row in dimensions if _mentions_field(text, row.get("name"))),
        None,
    )
    item = next(
        (row for row in items if _mentions_field(text, row.get("name"))),
        None,
    )

    asks_all_dimension_items = any(word in text for word in (
        "各项", "各细项", "每项", "每个细项", "分别", "明细",
    ))
    asks_for_score = any(word in text for word in ("得分", "分数", "评分", "打分"))
    if dimension and asks_all_dimension_items and asks_for_score:
        dimension_items = [row for row in items if row.get("dimension") == dimension.get("name")]
        details = []
        for row in dimension_items:
            record = records.get(row["code"])
            if record and record.get("score") is not None:
                details.append(f"{row['name']}：{record['score']} 分")
            elif record:
                details.append(f"{row['name']}：已录入，尚未提交评分")
            else:
                details.append(f"{row['name']}：未录入")
        if status != "SUBMITTED":
            prefix = f"{title}「{dimension['name']}」细项尚未提交，暂无正式得分。"
        else:
            prefix = f"{title}「{dimension['name']}」各细项得分："
        return {"reply": prefix + "\n" + "\n".join(details), "options": []}

    if dimension and asks_for_score and not item:
        if status != "SUBMITTED":
            return {
                "reply": f"{title}尚未提交评分，因此没有「{dimension['name']}」维度得分。",
                "options": [],
            }
        result = java.result(target["id"], batch["id"])
        dimension_result = next(
            (row for row in result.get("dims", [])
             if row.get("name") == dimension.get("name")),
            None,
        )
        if dimension_result:
            return _fact_reply(
                f"{title}「{dimension['name']}」维度得分",
                dimension_result.get("score100"),
                "分",
            )

    if item:
        record = records.get(item["code"])
        if record is None:
            return {
                "reply": f"{title}的「{item['name']}」目前没有已保存的录入值。",
                "options": [],
            }
        value = _display_fact(record.get("value"))
        unit = f" {item['unit']}" if item.get("unit") else ""
        result = f"{title}的「{item['name']}」（{item['dimension']}）当前{record['state']}值是：{value}{unit}。"
        if record.get("score") is not None:
            result += f"该细项得分为 {record['score']} 分。"
        elif record["state"] == "草稿":
            result += "草稿尚未提交评分。"
        return {"reply": result, "options": []}

    if dimension and any(word in text for word in ("维度", "维度分")):
        if status != "SUBMITTED":
            return {
                "reply": f"{title}尚未提交评分，因此没有「{dimension['name']}」维度得分。",
                "options": [],
            }
        result = java.result(target["id"], batch["id"])
        dimension_result = next(
            (row for row in result.get("dims", [])
             if row.get("name") == dimension.get("name")),
            None,
        )
        if dimension_result:
            return _fact_reply(
                f"{title}「{dimension['name']}」维度得分",
                dimension_result.get("score100"),
                "分",
            )

    if not dimension and not item and asks_for_score:
        if status != "SUBMITTED":
            return {"reply": f"{title}尚未提交评分，因此还没有综合得分。", "options": []}
        level = segment.get("levelName") or segment.get("levelCode")
        result = _fact_reply(f"{title}综合得分", score, "分")
        if level and score is not None:
            result["reply"] += f"评定等级：{level}。"
        return result

    lines = [f"### {title}", f"{project['name']} · {batch['batchNo']}"]
    if status == "SUBMITTED":
        lines.append(f"**综合得分**：{_display_fact(score)} 分 · {segment.get('levelName') or '—'}")
    else:
        lines.append("**状态**：尚未提交评分")

    if attrs:
        lines.append("")
        lines.append("**管段属性**")
        for key, value in attrs.items():
            lines.append(f"- {key}：{_display_fact(value)}")

    if items:
        lines.append("")
        lines.append("**细项数据**")
        current_dim = None
        for item in items:
            if item["dimension"] != current_dim:
                current_dim = item["dimension"]
                lines.append(f"\n**{current_dim}**")
            record = records.get(item["code"])
            unit = f" {item['unit']}" if item.get("unit") else ""
            if record is None:
                lines.append(f"- {item['name']}：未录入")
            elif record["state"] == "草稿":
                lines.append(f"- {item['name']}：{_display_fact(record['value'])}{unit}（草稿）")
            else:
                score_txt = f" · {record['score']} 分" if record.get("score") is not None else ""
                lines.append(f"- {item['name']}：{_display_fact(record['value'])}{unit}{score_txt}")
    elif not attrs:
        lines.append("")
        lines.append("当前业务记录中没有已登记的属性或细项值。")

    if any(word in text for word in ("是什么", "是多少", "有没有", "是否", "哪天", "什么时候")):
        available = list(attrs) + [item["name"] for item in items if item.get("name")]
        fields = "、".join(dict.fromkeys(available)) or "无"
        lines.append(f"\n没找到对应的已登记字段；当前可查字段：{fields}。")
    return {"reply": "\n".join(lines), "options": []}


def _matching_attributes(text: str, attributes: dict) -> list[tuple[str, str | None]]:
    matched = []
    for canonical, aliases in ATTRIBUTE_ALIASES.items():
        if any(alias in text for alias in aliases):
            key = next((key for key in attributes if key == canonical or key in aliases), None)
            matched.append((canonical, key))
    for key in attributes:
        if key and key in text and all(name != key and matched_key != key
                                       for name, matched_key in matched):
            matched.append((key, key))
    return matched


def _mentions_field(text: str, name: str | None) -> bool:
    if not name:
        return False
    if name in text:
        return True
    base = re.sub(r"[（(][^）)]*[）)]", "", name).strip()
    if len(base) >= 2 and base in text:
        return True
    parts = re.split(r"[与和及/、，,]", base)
    return any(len(part.strip()) >= 2 and part.strip() in text for part in parts)


def _asks_for_all_segments(text: str) -> bool:
    return any(hint in text for hint in ALL_SEGMENT_HINTS)


def _all_segment_attribute_lookup(segments: list[dict], text: str) -> dict | None:
    for canonical, aliases in ATTRIBUTE_ALIASES.items():
        if not any(alias in text for alias in aliases):
            continue
        rows = [
            f"{row.get('code')} {row.get('name')}: {_display_fact(value)}"
            for row in segments
            for key, value in (row.get("attributes") or {}).items()
            if key == canonical or key in aliases
        ]
        if rows:
            return {"reply": f"当前批次各管段{canonical}：\n" + "\n".join(rows), "options": []}
        return {"reply": f"当前批次的管段资料里没有登记{canonical}。", "options": []}
    return None


def _search_segments_by_value(segments: list[dict], text: str) -> list[dict]:
    """按属性值模糊匹配（如“ppr管”“球墨铸铁管”“2015年”）：返回命中管段。"""
    t = (text or "").lower()
    matched = []
    for seg in segments:
        hit = None
        for key, value in (seg.get("attributes") or {}).items():
            v = str(value).lower().strip()
            if len(v) >= 2 and (v in t or t in v):
                hit = (key, value)
                break
        if hit:
            matched.append({
                "code": seg.get("code"),
                "name": seg.get("name"),
                "score": seg.get("score"),
                "levelCode": seg.get("levelCode"),
                "attr": hit[0],
                "value": hit[1],
            })
    return matched


def _segments_by_value_reply(matched: list[dict]) -> dict:
    lines = [f"按属性匹配到 {len(matched)} 根管段："]
    for m in matched[:10]:
        score = f" · {_display_fact(m['score'])} 分 {m['levelCode']} 级" if m.get("score") is not None else ""
        lines.append(f"- {m['code']} {m['name']}（{m['attr']}={_display_fact(m['value'])}）{score}")
    if len(matched) > 10:
        lines.append(f"……还有 {len(matched) - 10} 根")
    lines.append("想查某一根的详细数据，直接说管段编号，例如「BW-S001 的各项数据」。")
    return {"reply": "\n".join(lines), "options": []}


_LEVEL_WORDS = {
    "I": ("一级", "1级", "Ⅰ级", "红管", "不合格", "强制更换"),
    "II": ("二级", "2级", "Ⅱ级", "限期更换"),
    "III": ("三级", "3级", "Ⅲ级", "评估后更换"),
    "IV": ("四级", "4级", "Ⅳ级", "继续运行"),
}


def _search_segments_by_condition(segments: list[dict], text: str):
    """按等级 / 分数 / 状态筛选管段；返回 (matched, 条件描述)，不匹配返回 (None, None)。"""
    t = text or ""

    level = None
    for code, words in _LEVEL_WORDS.items():
        if any(w in t for w in words):
            level = code
            break

    score_below = None
    score_above = None
    m = re.search(r"(?:低于|不到|不足|小于|以下|少于)\s*(\d+(?:\.\d+)?)\s*分", t)
    if m:
        score_below = float(m.group(1))
    m = re.search(r"(?:以上|超过|大于|高于|不低于|≥|>=)\s*(\d+(?:\.\d+)?)\s*分", t)
    if m:
        score_above = float(m.group(1))

    status = None
    if any(k in t for k in ("待录", "未提交", "未评", "没录", "还没")):
        status = "PENDING"
    elif any(k in t for k in ("已评", "已提交", "评过", "已录")):
        status = "SUBMITTED"

    if level is None and score_below is None and score_above is None and status is None:
        return None, None

    matched = []
    for seg in segments:
        if level is not None and seg.get("levelCode") != level:
            continue
        s = seg.get("score")
        if score_below is not None and (s is None or s >= score_below):
            continue
        if score_above is not None and (s is None or s < score_above):
            continue
        if status == "PENDING" and seg.get("status") == "SUBMITTED":
            continue
        if status == "SUBMITTED" and seg.get("status") != "SUBMITTED":
            continue
        matched.append(seg)

    desc_parts = []
    if level:
        desc_parts.append(f"{level} 级")
    if score_below is not None:
        desc_parts.append(f"低于 {score_below:g} 分")
    if score_above is not None:
        desc_parts.append(f"{score_above:g} 分以上")
    if status == "PENDING":
        desc_parts.append("待录")
    if status == "SUBMITTED":
        desc_parts.append("已评")
    return matched, "、".join(desc_parts)


def _condition_reply(matched: list[dict], desc: str) -> dict:
    if not matched:
        return {"reply": f"当前批次没有符合「{desc}」的管段。", "options": []}
    lines = [f"符合「{desc}」的管段有 {len(matched)} 根："]
    for seg in matched[:10]:
        s = seg.get("score")
        score = f"{_display_fact(s)} 分" if s is not None else "未评"
        lines.append(f"- {seg['code']} {seg['name']} · {score} · {seg.get('levelCode') or '—'} 级")
    if len(matched) > 10:
        lines.append(f"……还有 {len(matched) - 10} 根")
    lines.append("想查某一根详情，直接说管段编号。")
    return {"reply": "\n".join(lines), "options": []}


def _fact_reply(label: str, value, suffix: str = "") -> dict:
    if value is None or value == "":
        return {"reply": f"业务系统目前没有登记{label}。", "options": []}
    return {
        "reply": f"{label}：{_display_fact(value)}{suffix}。",
        "options": [],
    }


def _display_fact(value) -> str:
    if value is None or value == "":
        return "未登记"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


# ==================================================================== 项目报告
def project_report(s: dict, java) -> dict:
    project, batch = context(s, java)
    data = java.get("/api/reports/project", projectId=project["id"], batchId=batch["id"])
    c = data["conclusion"]
    issues = data.get("issues") or []
    cats = data.get("categoryStats") or []

    lines = [
        f"📄 已生成《{project['name']}》项目评估报告（{data['reportNo']}）",
        f"结论：{_n(c.get('score'))} 分 · {c.get('levelCode')} 级（{c.get('levelName')}）",
        f"范围：{c.get('submitted')}/{c.get('total')} 根已评（完成度 {c.get('completion')}%）"
        f"，一票否决 {c.get('vetoCount')} 根，Ⅰ 级 {c.get('redCount')} 根",
    ]
    if cats:
        lines.append("分类均分：" + "、".join(
            f"{x['name']} {_n(x.get('avgScore'))}" for x in cats if x.get("avgScore") is not None))
    if issues:
        lines.append("重点问题：")
        for it in issues[:3]:
            tag = "（否决）" if it.get("veto") else ""
            lines.append(f"  · {it['code']} {it['name']}：{_n(it['score'])} 分{tag} → {it['advice']}")
    lines.append("需要我播报这份报告吗？说「播报报告」即可。")

    report = {
        "kind": "PROJECT",
        "title": f"{project['name']} 项目评估报告",
        "reportNo": data["reportNo"],
        "generatedAt": data["generatedAt"],
        "standardVersionNo": data.get("standardVersionNo"),
        "batchNo": data.get("batchNo"),
        "score": c.get("score"),
        "levelCode": c.get("levelCode"),
        "levelName": c.get("levelName"),
        "completion": c.get("completion"),
        "vetoCount": c.get("vetoCount"),
        "redCount": c.get("redCount"),
        "submitted": c.get("submitted"),
        "total": c.get("total"),
        "levelDist": data.get("levelDist"),
        "categoryStats": cats,
        "issues": issues,
        "url": f"/reports/project?projectId={project['id']}&batchId={batch['id']}",
    }
    s["last_report"] = report
    return {
        "reply": "\n".join(lines),
        "options": [{"label": "播报报告", "value": "播报报告"},
                    {"label": "看批次比对", "value": "看批次比对"},
                    {"label": "我的待办", "value": "我的待办"}],
        "report": report,
        "speak": _speak_project(report),
    }


# ==================================================================== 管段报告
def segment_report(s: dict, java, segment_id: int | None = None) -> dict:
    project, batch = context(s, java)
    if segment_id is None and s.get("segment"):
        segment_id = s["segment"]["id"]
    if segment_id is None:
        rows = [r for r in java.segments(batch["id"]) if r.get("score") is not None]
        if not rows:
            return {"reply": "本批次还没有已评分的管段，先录一根再说。", "options": []}
        rows.sort(key=lambda r: r["score"])
        segment_id = rows[0]["id"]

    data = java.get(f"/api/reports/segment/{segment_id}", batchId=batch["id"])
    r = data["result"]
    issues = data.get("issues") or []
    dims = r.get("dims") or []

    lines = [f"📄 {data['reportNo']}",
             f"结论：{_n(r.get('total'))} 分 · {r.get('levelCode')} 级（{r.get('levelName')}）"]
    if r.get("veto"):
        lines.append(f"⚠ 一票否决：{'；'.join(r.get('vetoHits') or [])}")
        lines.append(f"   按分数本应是 {r.get('scoreLevelCode')} 级，判定强制 Ⅰ 级。")
    if dims:
        weak = sorted([d for d in dims if d.get("score100") is not None], key=lambda d: d["score100"])[:2]
        lines.append("薄弱维度：" + "、".join(f"{d['name']} {_n(d['score100'])}" for d in weak))
    if issues:
        lines.append("整改建议：")
        for it in issues[:3]:
            lines.append(f"  · {it['name']}（{it['score']} 分）：{it['advice']}")

    report = {
        "kind": "SEGMENT",
        "title": f"{data['segment']['code']} {data['segment']['name']}",
        "reportNo": data["reportNo"],
        "generatedAt": data["generatedAt"],
        "standardVersionNo": data.get("standardVersionNo"),
        "batchNo": data.get("batchNo"),
        "score": r.get("total"),
        "levelCode": r.get("levelCode"),
        "levelName": r.get("levelName"),
        "veto": r.get("veto"),
        "vetoHits": r.get("vetoHits"),
        "dims": dims,
        "issues": issues,
        "url": f"/segments/{segment_id}/result",
    }
    s["last_report"] = report
    return {
        "reply": "\n".join(lines),
        "options": [{"label": "播报报告", "value": "播报报告"},
                    {"label": "生成项目报告", "value": "生成项目报告"},
                    {"label": "看薄弱项", "value": "看薄弱项"}],
        "report": report,
        "speak": _speak_segment(report),
    }


# ==================================================================== 批次比对
def compare(s: dict, java, batch_a: int | None = None, batch_b: int | None = None) -> dict:
    project, _ = context(s, java)
    batches = java.batches(project["id"])
    if len(batches) < 2:
        return {"reply": f"「{project['name']}」目前只有 1 个批次，没法比对。先建上一轮批次或换个项目。",
                "options": [{"label": "我的待办", "value": "我的待办"}]}
    ordered = sorted(batches, key=lambda b: (b.get("yearNo") or 0))
    a, b = batch_a, batch_b
    if not a or not b:
        a, b = ordered[-2]["id"], ordered[-1]["id"]

    data = java.get("/api/compare/segments", projectId=project["id"], batchA=a, batchB=b)
    rows = data["rows"]
    sm = data["summary"]
    changed = [r for r in rows if r.get("type") == "批次更新"]
    up = [r for r in changed if (r.get("delta") or 0) > 0]
    down = [r for r in changed if (r.get("delta") or 0) < 0]

    lines = [f"📊 {data['batchA'].get('batchNo')} → {data['batchB'].get('batchNo')}（{project['name']}）",
             f"{sm['total']} 根管段：变化 {sm['changed']} 根（↑{sm['up']} / ↓{sm['down']}），"
             f"新增 {sm['added']}，退出 {sm['removed']}"]
    if down:
        lines.append("得分下降：")
        for r in sorted(down, key=lambda x: x["delta"])[:3]:
            lines.append(f"  · {r['code']} {_n(r['aScore'])} → {_n(r['bScore'])}（{_n(r['delta'])}）")
    if up:
        lines.append("得分提升：")
        for r in sorted(up, key=lambda x: -x["delta"])[:3]:
            lines.append(f"  · {r['code']} {_n(r['aScore'])} → {_n(r['bScore'])}（+{_n(r['delta'])}）")

    return {
        "reply": "\n".join(lines),
        "options": [{"label": "生成项目报告", "value": "生成项目报告"},
                    {"label": "我的待办", "value": "我的待办"}],
        "compare": {
            "batchA": data["batchA"], "batchB": data["batchB"],
            "summary": sm,
            "rows": rows,
            "url": f"/compare?projectId={project['id']}&batchA={a}&batchB={b}",
        },
        "speak": (f"{data['batchA'].get('batchNo')} 到 {data['batchB'].get('batchNo')}，"
                  f"共 {sm['total']} 根管段，变化 {sm['changed']} 根，"
                  f"其中上升 {sm['up']} 根、下降 {sm['down']} 根。"),
    }


# ==================================================================== 待办
def todo(s: dict, java) -> dict:
    project, batch = context(s, java)
    wb = java.get(f"/api/projects/{project['id']}/workbench", batchId=batch["id"])
    kpi = wb["kpi"]
    pending = [seg for g in wb["groups"] for seg in g["segments"] if seg.get("status") != "SUBMITTED"]

    lines = [f"📋 {project['name']} · {batch['batchNo']}",
             f"管段 {kpi['segments']} 根，已评 {kpi['submitted']}，待录 {kpi['pending']}"
             f"（完成度 {kpi['progress']}%），平均 {_n(kpi.get('avgScore'))} 分"]
    if pending:
        lines.append("待录入：")
        for seg in pending[:5]:
            lines.append(f"  · {seg['code']} {seg['name']}")
        lines.append("说「开始填报」我带你逐项录；也可以直接说管段编号。")
    else:
        lines.append("本批次已全部录完，可以做项目报告或批次比对了。")

    options = []
    if pending:
        options.append({"label": "开始填报", "value": "开始填报"})
    options += [{"label": "生成项目报告", "value": "生成项目报告"},
                {"label": "看批次比对", "value": "看批次比对"}]
    return {
        "reply": "\n".join(lines),
        "options": options,
        "speak": (f"{batch['batchNo']} 共 {kpi['segments']} 根管段，已评 {kpi['submitted']} 根，"
                  f"还有 {kpi['pending']} 根待录。"),
        "nav": {"path": "/ledger", "label": "打开管段台账"},
    }


# ==================================================================== 台账概览
def ledger(s: dict, java) -> dict:
    project, batch = context(s, java)
    rows = java.segments(batch["id"])
    scored = [r for r in rows if r.get("score") is not None]
    dist = {"IV": 0, "III": 0, "II": 0, "I": 0}
    for r in scored:
        if r.get("levelCode") in dist:
            dist[r["levelCode"]] += 1
    worst = sorted(scored, key=lambda r: r["score"])[:3]

    lines = [f"📚 {batch['batchNo']} 台账：{len(rows)} 根管段",
             f"Ⅳ {dist['IV']} · Ⅲ {dist['III']} · Ⅱ {dist['II']} · Ⅰ {dist['I']}"
             f"（未评 {len(rows) - len(scored)}）"]
    if worst:
        lines.append("最差三根：")
        for r in worst:
            v = "（否决）" if r.get("veto") else ""
            lines.append(f"  · {r['code']} {_n(r['score'])} 分 {r['levelCode']} 级{v}")
    return {
        "reply": "\n".join(lines),
        "options": [{"label": "生成项目报告", "value": "生成项目报告"},
                    {"label": "我的待办", "value": "我的待办"},
                    {"label": "开始填报", "value": "开始填报"}],
        "speak": (f"本批次 {len(rows)} 根管段，四级分布为 Ⅳ {dist['IV']} 根、"
                  f"Ⅲ {dist['III']} 根、Ⅱ {dist['II']} 根、Ⅰ {dist['I']} 根。"),
        "nav": {"path": "/ledger", "label": "打开管段台账"},
    }


# ==================================================================== 播报稿
def speech_of(report: dict) -> str:
    if not report:
        return ""
    if report.get("kind") == "PROJECT":
        return _speak_project(report)
    return _speak_segment(report)


def _speak_project(r: dict) -> str:
    parts = [f"{r['title']}。",
             f"综合得分 {_n(r.get('score'))} 分，判定 {r.get('levelCode')} 级，{r.get('levelName')}。"]
    if r.get("vetoCount"):
        parts.append(f"其中 {r['vetoCount']} 根管段命中一票否决，必须强制更换。")
    issues = r.get("issues") or []
    if issues:
        top = issues[0]
        parts.append(f"最严重的是 {top['code']} {top['name']}，{_n(top.get('score'))} 分。")
    parts.append(f"本批次已评 {r.get('submitted')} 根，共 {r.get('total')} 根，完成度 {r.get('completion')}%。")
    return "".join(parts)


def _speak_segment(r: dict) -> str:
    parts = [f"{r['title']}，评分报告。",
             f"综合得分 {_n(r.get('score'))} 分，判定 {r.get('levelCode')} 级。"]
    if r.get("veto"):
        parts.append("注意，该管段命中一票否决，最终判定为强制更换。")
    dims = [d for d in (r.get("dims") or []) if d.get("score100") is not None]
    if dims:
        weak = min(dims, key=lambda d: d["score100"])
        parts.append(f"最薄弱维度是 {weak['name']}，{_n(weak['score100'])} 分。")
    return "".join(parts)


def _n(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)
