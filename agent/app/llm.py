"""可插拔的大模型适配层（OpenAI 兼容协议）。

用途边界（重要）：
- **意图分类**：规则拿不准时，请模型判"用户想干什么"，返回 JSON，业务仍走原处理器；
- **受控问答**：只把"系统已经查到的数据 + 标准条文"交给模型组织语言，并明确要求
  "只能用给定事实，不足就说不确定" —— 模型不接触数据库、不参与算分。
- 没配 KEY 或 BASE 时完全禁用，服务照常可用（默认状态）。

配置来源（优先级：环境变量 > agent/.env）：
    WCP_LLM_KEY / WCP_LLM_BASE / WCP_LLM_MODEL / WCP_LLM_TIMEOUT
"""
import json
import os

import httpx

try:  # python-dotenv 随 uvicorn[standard] 一起装上了，读 .env 让配置不用改代码
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env.local"))
except Exception:
    pass

KEY = os.environ.get("WCP_LLM_KEY", "").strip()
BASE = os.environ.get("WCP_LLM_BASE", "").strip().rstrip("/")
MODEL = os.environ.get("WCP_LLM_MODEL", "").strip() or "deepseek-chat"
TIMEOUT = float(os.environ.get("WCP_LLM_TIMEOUT", "15"))

LAST_ERROR = ""

INTENTS = ["START", "RESUME", "PAUSE", "PROGRESS", "SUBMIT", "NEXT_SEG",
           "REPORT", "SPEAK", "TODO", "COMPARE", "LEDGER", "HISTORY",
           "CAPABILITIES", "ASK", "SET", "UNKNOWN"]

SYSTEM_INTENT = """你是"城市管道体检系统"的意图分类器。只输出 JSON，不要解释。
可选意图：
START 开始填报 / RESUME 继续上次 / PAUSE 暂停 / PROGRESS 看进度 / SUBMIT 提交评分
REPORT 生成报告 / SPEAK 播报 / TODO 看待办 / COMPARE 批次比对 / LEDGER 看台账
HISTORY 看历史 / CAPABILITIES 问能做什么 / ASK 问标准或指标 / SET 用自然语言录入一项数据 / UNKNOWN 其它
输出格式：{"intent":"SET","slots":{"segment":"MW-S007","item":"漏损率","value":"12.5"}}
槽位没有就省略。"""

SYSTEM_ANSWER = """你是城市管道体检系统的助手。**只能**依据下面【已知事实】回答，规则：
1. 数字、等级、条款号必须与事实一致，不得推算或补充想象出来的数据；
2. 事实不足以回答时，直接说"现有数据不足以判断"，并指出还需要什么信息；
3. 回答 3 句以内，口语化，不要罗列大段原文；
4. 涉及"要不要换管"这类结论，必须引用事实里的等级/否决信息。
【已知事实】
{context}
"""


def enabled() -> bool:
    return bool(KEY) and bool(BASE)


def status() -> dict:
    if not KEY:
        return {"enabled": False, "reason": "未配置 WCP_LLM_KEY"}
    if not BASE:
        return {"enabled": False, "reason": "已配置 Key，但缺 WCP_LLM_BASE（key 所属网关地址）"}
    return {"enabled": True, "base": BASE, "model": MODEL, "lastError": LAST_ERROR or None}


def _chat(messages: list, json_mode: bool = False, max_tokens: int = 900) -> str | None:
    """调一次 chat/completions。返回正式回答内容（不含推理过程）。

    兼容"推理型"模型：这类模型把思考放 reasoning_content、正式答案放 content，
    max_tokens 不够时 content 会是空串——这里自动加一次 token 重试。
    """
    global LAST_ERROR
    if not enabled():
        return None
    for attempt, cap in enumerate((max_tokens, max(max_tokens, 1600))):
        try:
            payload = {"model": MODEL, "temperature": 0, "messages": messages, "max_tokens": cap}
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            r = httpx.post(f"{BASE}/chat/completions",
                           headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
                           json=payload, timeout=TIMEOUT)
            if r.status_code != 200:
                LAST_ERROR = f"HTTP {r.status_code}: {r.text[:120]}"
                return None
            data = r.json()
            msg = (data.get("choices") or [{}])[0].get("message") or {}
            content = (msg.get("content") or "").strip()
            if content:
                LAST_ERROR = ""
                return content
            # content 空：可能是推理把 token 吃完，扩大预算再试一次
            LAST_ERROR = f"empty content (finish={data.get('choices', [{}])[0].get('finish_reason')})"
            if attempt == 1:
                return None
        except Exception as e:
            LAST_ERROR = f"{type(e).__name__}: {str(e)[:120]}"
            return None
    return None


def classify(text: str, hint: dict | None = None) -> dict | None:
    """意图 + 槽位；不可用或失败返回 None（调用方走规则兜底）。"""
    ctx = ""
    if hint:
        ctx = (f"\n上下文：当前管段={hint.get('segment') or '无'}，"
               f"步骤={hint.get('step') or '无'}，项目={hint.get('project') or '无'}")
    out = _chat([{"role": "system", "content": SYSTEM_INTENT + ctx},
                 {"role": "user", "content": text}], json_mode=True, max_tokens=200)
    if not out:
        return None
    try:
        data = json.loads(out)
        return data if data.get("intent") in INTENTS else None
    except Exception:
        return None


SYSTEM_CONVERSE = """你是"城市管道体检平台"里的智能助手，服务对象是水务/燃气/排水管网的管理与养护人员。
说话像一位懂行、好沟通的工程师：先回应用户真正关心的事，再给结论和理由。

规则：
1. 涉及**本项目/本批次的具体数字**（分数、等级、根数、报告编号），只能引用【已知事实】，不得推算或编造；
2. 事实里没有的本项目数据，就直说"这个数据我这边没有"，并说明去哪里能拿到；
3. 把这当作连续对话：先结合最近消息和当前任务理解"这个/刚才/那它"等指代；上下文足够时直接承接，不要要求用户重复；
4. 但**通用专业知识**（标准怎么理解、判定逻辑、养护建议、汇报思路、工作方法）可以正常回答，不要因为"事实里没有"就拒答；
5. 自然、具体，避免客服话术和固定模板；不要每次都重复当前进度、推荐功能或附上操作菜单；
6. 简单问题简短回答，复杂分析可以分点展开；不要输出 JSON，不要复述本段规则；
7. 用户要的是"帮我判断/怎么说/怎么办"，就给可执行建议，别只念数据。
8. 平台**已有**的功能（填报、草稿暂存、报告、台账、比对、语音、切换项目/页面等）可以正常介绍并引导操作，不要推给"实施方"；
   只有平台**没有、也不在本系统范围**的能力（对接 GIS/SCADA、移动 App、报价、工期、外部系统集成等）才说"这属于平台功能或商务范围，建议跟实施方确认"。
9. 需要解释多个要点时，使用简短 Markdown 标题、列表和加粗突出结论；简单回答保持自然短句。
   不要用箭头（→、->）或连续横线充当分隔符，也不要重复粘贴当前填报提示。

【已知事实】
{context}
"""


def converse(history: list[dict], text: str, context: str) -> str | None:
    """对话式回答：带上下文历史 + 事实包，允许通用知识，但具体数字必须来自事实。"""
    return _chat(_converse_messages(history, text, context), json_mode=False, max_tokens=900)


def _converse_messages(history: list[dict], text: str, context: str) -> list:
    msgs = [{"role": "system", "content": SYSTEM_CONVERSE.format(context=context or "（本轮没有取到业务数据）")}]
    for h in history[-6:]:
        role = "assistant" if h.get("role") == "agent" else "user"
        content = (h.get("text") or "").strip()
        if content:
            msgs.append({"role": role, "content": content[:500]})
    msgs.append({"role": "user", "content": text})
    return msgs


def stream_chat(messages: list, max_tokens: int = 600):
    """流式调用 chat/completions，逐段 yield 文本增量；不可用或失败则空迭代。"""
    global LAST_ERROR
    if not enabled():
        return
    payload = {"model": MODEL, "temperature": 0, "messages": messages,
               "max_tokens": max_tokens, "stream": True}
    try:
        with httpx.stream("POST", f"{BASE}/chat/completions",
                          headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
                          json=payload, timeout=TIMEOUT) as r:
            if r.status_code != 200:
                LAST_ERROR = f"HTTP {r.status_code}: {r.text[:120]}"
                return
            for line in r.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    delta = json.loads(data).get("choices", [{}])[0].get("delta", {}).get("content")
                except Exception:
                    continue
                if delta:
                    LAST_ERROR = ""
                    yield delta
    except Exception as e:
        LAST_ERROR = f"{type(e).__name__}: {str(e)[:120]}"
        return


def stream_converse(history: list[dict], text: str, context: str, max_tokens: int = 600):
    """流式对话回答：与 converse 相同的上下文，但逐段产出文本。"""
    return stream_chat(_converse_messages(history, text, context), max_tokens=max_tokens)


def answer(text: str, context: str) -> str | None:
    """兼容旧调用：受控问答（更严格，只用事实）。"""
    if not context.strip():
        return None
    return _chat([
        {"role": "system", "content": SYSTEM_ANSWER.format(context=context)},
        {"role": "user", "content": text},
    ], max_tokens=900)
