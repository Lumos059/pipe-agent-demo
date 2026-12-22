"""引导填报：把"四步主流程"变成一个可执行的状态机。

    项目定位 → 选管段 → 逐维度逐细项录入 → 提交评分 → 解读结果

三条设计原则（也是它与"让大模型自由发挥"的分界线）：
1. **步子是有限的**：每一步只问一个最小问题，答完立刻落库（暂存），中断不丢；
2. **选项是算出来的**：4 个档位的文案直接来自标准版本快照，不由模型生成；
3. **写操作有留痕**：跳过/折算都会带标记，报告里能追到"这个分是怎么来的"。
"""
from . import nlu, qa


class Guide:
    def __init__(self, java):
        self.java = java

    # ================================================================ 入口
    def start(self, s: dict):
        projects = self.java.projects()
        selected_project_id = (s.get("project") or {}).get("id")
        if selected_project_id is not None:
            project = next((p for p in projects if p.get("id") == selected_project_id), None)
            if project is None:
                return _t("无法找到当前工作台指定的项目，请返回项目工作台重新进入智能体。")
            cands = [project]
        else:
            cands = [p for p in projects if p.get("segmentCount", 0) > 0] or projects
        if not cands:
            return _t("业务系统里还没有项目，先在 PC 端建一个项目与批次。")
        project = cands[0]
        batches = self.java.batches(project["id"])
        if not batches:
            return _t(f"项目「{project['name']}」下还没有批次，先去 PC 端建批次。")
        selected_batch_id = (s.get("batch") or {}).get("id")
        batch = next((b for b in batches if b.get("id") == selected_batch_id), None)
        if selected_batch_id is not None and batch is None:
            return _t("当前批次已不存在，请返回项目工作台选择有效批次后重新进入智能体。")
        if batch is None:
            batch = next((b for b in batches if b.get("status") == "ONGOING"), batches[0])

        all_segments = self.java.segments(batch["id"])
        pending = [x for x in all_segments if x.get("status") != "SUBMITTED"]

        s["project"] = {"id": project["id"], "name": project["name"]}
        s["batch"] = {"id": batch["id"], "batchNo": batch["batchNo"],
                      "stdVersionNo": batch.get("stdVersionNo")}
        # 清空上一根的填报状态，避免任务卡/进度条还显示旧管段
        s["segment"] = None
        s["items"] = []
        s["values"] = {}
        s["cursor"] = 0
        s["standard"] = None
        s["last_result"] = None
        s["pool"] = [{"id": x["id"], "code": x["code"], "name": x["name"],
                      "level": x.get("levelCode")} for x in (pending or all_segments)]
        s["step"] = "S1_PICK_SEGMENT"

        if not all_segments:
            s["step"] = "IDLE"
            return _t(f"项目「{project['name']}」的当前批次还没有管段，请先在工作台维护管段。")
        if not s["pool"]:
            s["step"] = "IDLE"
            return _t("这个批次的管段都已评完，没有待录入的了。")

        head_tpl = ("已定位：{p} · {b}（标准 {v}）\n本批 {total} 根管段，还有 {np} 根待录入。\n待录管段：")
        if pending:
            head = head_tpl.format(p=project["name"], b=batch["batchNo"],
                                   v=batch.get("stdVersionNo") or "V1.1",
                                   total=len(all_segments), np=len(pending))
        else:
            head = (f"已定位：{project['name']} · {batch['batchNo']}"
                    f"（标准 {batch.get('stdVersionNo') or 'V1.1'}）\n"
                    f"本批 {len(all_segments)} 根已全部评过。也可以选一根重评——"
                    "重新提交会按新内容重算，并覆盖上一版（同一管段只保留最新结论）。\n可重评管段：")
        choices = "\n".join(
            f"{index}. {segment['code']} {segment['name']}"
            for index, segment in enumerate(s["pool"], start=1)
        )
        return _t(f"{head}\n{choices}\n\n选一根开始体检：",
                  [{"label": f"{x['code']} {x['name']}", "value": x["code"]}
                         for x in s["pool"][:6]])

    def resume(self, s: dict):
        if s.get("step") == "S2_FILL" and s.get("items"):
            cur = min(s.get("cursor", 0), len(s["items"]) - 1)
            s["cursor"] = cur
            item = s["items"][cur]
            head = (f"上次停在：{s['segment']['code']} {s['segment']['name']}\n"
                    f"当前第 {cur + 1}/{len(s['items'])} 项「{item['name']}」。继续：")
            r = self.render_current(s)
            r["reply"] = head + "\n\n" + r["reply"]
            return r
        if s.get("step") == "S4_DONE":
            return _t("上一根已经评完。要不要填下一根？",
                      [{"label": "填下一根", "value": "填下一根"}, {"label": "结束", "value": "结束"}])
        return self.start(s)

    # ================================================================ 选管段
    def pick_segment(self, s: dict, text: str):
        batch = s.get("batch") or {}
        if not batch.get("id"):
            return self.start(s)
        all_segments = self.java.segments(batch["id"])
        pending = [x for x in all_segments if x.get("status") != "SUBMITTED"]
        available = pending or all_segments
        s["pool"] = [{"id": x["id"], "code": x["code"], "name": x["name"],
                      "level": x.get("levelCode")} for x in available]
        pool = s.get("pool") or []
        if not pool:
            return self.start(s)

        target = None
        code = nlu.segment_code(text)
        if code:
            target = next((x for x in pool if x["code"] == code), None)
        if target is None:
            idx = nlu.ordinal(text)
            if idx and 1 <= idx <= len(pool):
                target = pool[idx - 1]
        if target is None:
            target = next((x for x in pool if x["name"] and x["name"] in text), None)
        if target is None:
            return _t("这个编号不在当前可选管段中。请选下面的管段，或说“第 2 个”：",
                      [{"label": f"{x['code']} {x['name']}", "value": x["code"]}
                       for x in pool[:6]])

        form = self.java.form(target["id"], s["batch"]["id"])
        s["segment"] = {"id": target["id"], "code": target["code"], "name": target["name"]}
        s["standard"] = form["standard"]
        s["items"] = _flatten(form["standard"])
        s["values"] = {}      # 清空上一根的录入值，避免串到新管段
        s["cursor"] = 0
        s["step"] = "S2_FILL"
        from . import entry
        entry.restore_values(s, form)

        head = (f"{target['code']} {target['name']}\n"
                f"共 {len(s['items'])} 个细项、{len(form['standard']['dimensions'])} 个维度。"
                "我会逐个维度问，随时可以“跳过”“上一项”或“暂停”。")
        r = self.render_current(s)
        r["reply"] = head + "\n\n" + r["reply"]
        return r

    # ================================================================ 逐项填报
    def render_current(self, s: dict):
        items = s["items"]
        cur = s.get("cursor", 0)
        if cur >= len(items):
            s["step"] = "S3_SUBMIT"
            return _t(f"{len(items)} 个细项已全部录入。提交后立即出分：",
                      [{"label": "提交并评分", "value": "提交并评分"},
                       {"label": "检查上一项", "value": "上一项"}])

        item = items[cur]
        dim_name = item["dimName"]
        weight = item.get("weight")
        # 兜底：早期会话/自然语言录入生成的 items 可能没带权重，从标准快照里补
        if weight is None and s.get("standard"):
            for d in s["standard"].get("dimensions") or []:
                if d.get("code") == item.get("dimCode"):
                    weight = d.get("weight")
                    break
        head = f"【{cur + 1}/{len(items)}】{dim_name}（权重 {_fmt(weight)}%）\n{item['name']}"
        if item.get("vetoOnScore"):
            head += f"\n⚠ 一票否决项：得 {item['vetoOnScore']} 分即强制更换，与总分无关。"

        if item.get("ruleType") == "NUMERIC":
            tip = " / ".join(f"{lv['score']}级 {qa.fmt_level(lv)}{(' ' + item['unit']) if item.get('unit') else ''}"
                             for lv in item["levels"])
            head += f"\n参考档位：{tip}\n可以直接说档位（4/3/2/1），也可以输入实测值。"
        else:
            head += "\n请按现场情况选一档（4 最好、1 最差）："

        return _t(head, _options(item, cur))

    def fill(self, s: dict, text: str):
        items = s["items"]
        cur = s.get("cursor", 0)
        if cur >= len(items):
            return self.submit(s)
        item = items[cur]

        # 回退
        if nlu.is_back(text) and cur > 0:
            s["values"].pop(items[cur - 1]["code"], None)
            s["cursor"] = cur - 1
            r = self.render_current(s)
            r["reply"] = "已退回上一项，可重新选择。\n\n" + r["reply"]
            return r

        # 跳过
        if nlu.is_skip(text):
            s["values"][item["code"]] = {"source": "MANUAL", "missing": True,
                                          "reason": "用户跳过"}
            if item.get("noDataPolicy") == "SCORE_2":
                note = (f"已记为「无资料」——按“疑罪从有”保守计 2 分（{item['code']}），"
                        "不是漏空，也不会默认给 4 分。")
            else:
                note = f"已记为「—」（{item['code']} 不计分，该维度权重自动归一化）。"
            return self._advance(s, note)

        # 选档位：L4 / 4 / 四级 / 选项文案
        level = _level_from_text(item, text)
        if level is not None:
            lv = next((x for x in item["levels"] if x["score"] == level), None)
            if lv is None:
                return self.render_current(s)
            value = _sample(item, lv)
            s["values"][item["code"]] = {"source": item.get("defaultSource") or "MANUAL",
                                         "value": value}
            note = f"已记录：{lv['score']} 级"
            if lv.get("label"):
                note += f"（{_brief(lv['label'])}）"
            else:
                note += f"（折算实测值 {_fmt(value)}{(' ' + item['unit']) if item.get('unit') else ''}）"
            return self._advance(s, note)

        # 输入实测值
        if item.get("ruleType") == "NUMERIC":
            num = nlu.number_of(text)
            if num is not None:
                s["values"][item["code"]] = {"source": item.get("defaultSource") or "MANUAL",
                                             "value": num}
                return self._advance(s, f"已记录实测值 {_fmt(num)}"
                                        f"{(' ' + item['unit']) if item.get('unit') else ''}。")

        return _t("这一句我没接上。你可以：\n"
                  "  · 选 4 / 3 / 2 / 1（或直接点按钮）\n"
                  "  · 输入实测值（数值型细项）\n"
                  "  · 问「这一项怎么填」，我解释四档含义和判断依据\n"
                  "  · 说「跳过」「上一项」「暂停」",
                  _options(item, cur))

    def _advance(self, s: dict, note: str):
        previous_cursor = s.get("cursor", 0)
        current_code = s["items"][previous_cursor]["code"]
        s["cursor"] = s.get("cursor", 0) + 1
        while (s["cursor"] < len(s["items"])
               and s["items"][s["cursor"]]["code"] in s.get("values", {})):
            s["cursor"] += 1
        try:
            self._autosave(s)
        except Exception:
            s["values"].pop(current_code, None)
            s["cursor"] = previous_cursor
            raise
        if s["cursor"] >= len(s["items"]):
            s["step"] = "S3_SUBMIT"
            n = len(s["items"])
            return _t(f"{note}\n\n{n} 个细项已全部录入，提交后立即出分：",
                      [{"label": "提交并评分", "value": "提交并评分"},
                       {"label": "检查上一项", "value": "上一项"}])
        r = self.render_current(s)
        r["reply"] = note + "\n\n" + r["reply"]
        return r

    # ================================================================ 提交
    def submit(self, s: dict):
        if not s.get("segment"):
            return _t("还没有选管段，先说“开始填报”。")
        payload = _payload(s)
        s["step"] = "S3_SUBMIT"
        result = self.java.submit(s["segment"]["id"], s["batch"]["id"], payload)
        s["last_result"] = result
        s["step"] = "S4_DONE"
        return _t(_result_text(result), [{"label": "填下一根", "value": "填下一根"},
                                        {"label": "看薄弱项", "value": "看薄弱项"},
                                        {"label": "结束", "value": "结束"}])

    def explain(self, s: dict):
        r = s.get("last_result")
        if not r:
            return _t("还没有评分结果，先提交一根管段。")
        weak = [it for it in r.get("items", []) if it.get("score") is not None and it["score"] <= 2]
        if not weak:
            return _t("这根管没有 ≤2 分的细项，按周期巡检即可。")
        weak.sort(key=lambda x: x["score"])
        lines = [f"· {it['dimensionName']} / {it['name']}：{it['score']} 分"
                 for it in weak[:6]]
        return _t("薄弱项（≤2 分，优先整改）：\n" + "\n".join(lines)
                  + "\n\n建议：先处理否决项与 1 分项，其余列入年度更新改造计划。")

    # ================================================================ 杂项
    def progress(self, s: dict):
        if not s.get("items"):
            return _t("当前没有进行中的填报任务。说“开始填报”即可。")
        done = len(s["values"])
        total = len(s["items"])
        item = s["items"][min(s.get("cursor", 0), total - 1)]
        return _t(f"进度：{s['segment']['code']} 已录 {done}/{total} 项。\n"
                  f"当前第 {min(s.get('cursor', 0) + 1, total)} 项：{item['name']}",
                  _options(item, s.get("cursor", 0)))

    def _autosave(self, s: dict):
        """每答一项就写一次草稿，中断/关页面都不丢（这是“断点续录”的底座）。"""
        self.java.draft(s["segment"]["id"], s["batch"]["id"], _payload(s))


# ==================================================================== 工具
def _t(text: str, options=None) -> dict:
    return {"reply": text, "options": options or []}


def _flatten(standard: dict) -> list:
    out = []
    for dim in standard.get("dimensions") or []:
        for item in dim.get("items") or []:
            it = dict(item)
            it["dimCode"] = dim["code"]
            it["dimName"] = dim["name"]
            it["weight"] = dim.get("weight")
            out.append(it)
    return out


def _options(item: dict, cur: int) -> list:
    opts = []
    for lv in item.get("levels", []):
        tag = lv.get("label") or qa.fmt_level(lv)
        opts.append({"label": f"{lv['score']} 级 · {_brief(tag)}", "value": f"L{lv['score']}"})
    opts.append({"label": "跳过（不计分）", "value": "跳过"})
    if cur > 0:
        opts.append({"label": "上一项", "value": "上一项"})
    return opts


def _level_from_text(item: dict, text: str):
    lv = nlu.level_of(text)
    if lv is not None and any(x["score"] == lv for x in item.get("levels", [])):
        return lv
    t = (text or "").strip()
    for x in item.get("levels", []):
        label = x.get("label")
        if label and (t == label or (len(t) >= 4 and t in label)):
            return x["score"]
    return None


def _sample(item: dict, lv: dict):
    """按档位反推一个落在档内的值（与 Java ValueSampler 同口径）。"""
    if lv.get("label"):
        return lv["label"]
    ge, gt, le, lt = lv.get("ge"), lv.get("gt"), lv.get("le"), lv.get("lt")
    if ge is not None and le is not None:
        v = (ge + le) / 2
    elif gt is not None and le is not None:
        v = (gt + le) / 2
    elif ge is not None and lt is not None:
        v = (ge + lt) / 2
    elif gt is not None and lt is not None:
        v = (gt + lt) / 2
    elif ge is not None:
        v = min(100.0, ge + 1) if item.get("unit") == "%" and ge >= 90 else ge * 1.02
    elif gt is not None:
        v = gt * 1.02
    elif le is not None:
        v = le * 0.98
    elif lt is not None:
        v = lt * 0.98
    else:
        return None
    return round(v, 3)


def _payload(s: dict) -> list:
    items = []
    for code, v in s.get("values", {}).items():
        if v.get("missing"):
            items.append({"code": code, "source": v.get("source", "MANUAL"),
                          "value": None, "missing": True})
        else:
            items.append({"code": code, "source": v.get("source", "MANUAL"),
                          "value": v.get("value"), "missing": False})
    return items


def _result_text(r: dict) -> str:
    total = r.get("total")
    if total is None:
        return "提交完成，但没有可计分的细项（全部为“—”），无法判定。"
    lines = [f"✅ 提交完成：{_fmt(total)} 分 · {r.get('levelCode')} 级（{r.get('levelName')}）"]
    if r.get("veto"):
        hits = "；".join(r.get("vetoHits") or []) or "命中否决项"
        lines.append(f"⚠ 一票否决：{hits}")
        lines.append(f"   按分数本应是 {r.get('scoreLevelCode')} 级（{r.get('scoreLevelName')}），"
                     "最终判定强制为 Ⅰ 级。")
    dims = r.get("dims") or []
    if dims:
        lines.append("维度得分：")
        for d in dims:
            lines.append(f"  {d['name']}（{_fmt(d['weight'])}%）→ {_fmt(d.get('score100'))}")
    weak = [it for it in r.get("items", []) if it.get("score") is not None and it["score"] <= 2]
    if weak:
        weak.sort(key=lambda x: x["score"])
        lines.append("优先整改：" + "、".join(f"{it['name']}（{it['score']} 分）" for it in weak[:3]))
    return "\n".join(lines)


def _fmt(v):
    if v is None:
        return "—"
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def _brief(text: str, n: int = 16) -> str:
    text = (text or "").replace("\n", " ")
    return text if len(text) <= n else text[:n] + "…"
