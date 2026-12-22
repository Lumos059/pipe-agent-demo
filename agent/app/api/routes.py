"""HTTP 路由（FastAPI APIRouter）：业务逻辑全在 services 层，这里只做协议转换 + 持久化。"""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from .. import db, dialogue, llm, tools, voice
from ..java_client import JavaAuthorizationError, JavaUnavailable, java
from ..schemas import (ChatRequest, ChatResponse, MessageItem, Option, ResetRequest,
                       SessionDetail, SessionSummary, VoiceResponse)
from ..session import store

router = APIRouter()


@router.get("/health")
def health():
    return {
        "status": "UP",
        "service": "pipe-agent",
        "framework": "fastapi",
        "java": java.alive(),
        "java_base": java.base,
        "sessions": len(store.history("demo", 1000)),
        "llm": llm.status(),
        "voice": voice.status(),
    }


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest, request: Request):
    context = _validated_project_context(req.project_id, req.batch_id, request)
    s = store.get(req.session_id, req.user_id)
    if context:
        existing_project_id = (s.get("project") or {}).get("id")
        if existing_project_id not in (None, context["project"]["id"]):
            raise HTTPException(status_code=409, detail="会话属于其他项目，请从当前项目工作台新开对话")
        s["project"] = context["project"]
        s["batch"] = context["batch"]
    text = (req.text or "").strip()

    if not text:
        r = dialogue.greeting()
        r["session_id"] = s["session_id"]
        r["card"] = dialogue.build_card(s)
        return r

    db.add_message(s["session_id"], "user", text)
    s["last_user_text"] = text
    r = dialogue.handle(s, text, java)
    store.save(s)
    db.add_message(s["session_id"], "agent", r.get("reply", ""),
                   intent=s.get("last_intent"),
                   payload={k: r[k] for k in ("report", "compare", "speak", "options", "nav") if r.get(k)})
    r["session_id"] = s["session_id"]
    return r


@router.post("/reset", response_model=ChatResponse)
def reset(req: ResetRequest, request: Request):
    context = _validated_project_context(req.project_id, req.batch_id, request)
    s = store.reset(
        req.session_id, "demo",
        project=context["project"] if context else None,
        batch=context["batch"] if context else None,
    )
    r = dialogue.greeting()
    r["session_id"] = s["session_id"]
    r["card"] = None
    return r


def _validated_project_context(project_id: int | None, batch_id: int | None, request: Request):
    if project_id is None:
        if batch_id is not None:
            raise HTTPException(status_code=400, detail="指定批次时必须同时指定项目")
        return None
    authorization = request.headers.get("authorization")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="请先登录后从项目工作台进入智能体")
    try:
        workbench = java.authorized_workbench(project_id, batch_id, authorization)
    except JavaAuthorizationError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e
    except JavaUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e)) from e

    project = workbench["project"]
    selected_batch_id = workbench.get("currentBatchId")
    batch = next((row for row in workbench.get("batches", [])
                  if row.get("id") == selected_batch_id), None)
    return {
        "project": {"id": project["id"], "name": project["name"]},
        "batch": ({"id": batch["id"], "batchNo": batch["batchNo"],
                   "stdVersionNo": batch.get("stdVersionNo")} if batch else None),
    }


# ------------------------------------------------------------------ 历史记录
@router.get("/sessions", response_model=list[SessionSummary])
def sessions(user_id: str = "demo", limit: int = 30):
    return store.history(user_id, limit)


@router.get("/sessions/{session_id}", response_model=SessionDetail)
def session_detail(session_id: str):
    s = store.get(session_id)
    rows = store.messages(session_id)
    return SessionDetail(
        session=SessionSummary(
            id=s["session_id"], title=s.get("title"), step=s.get("step"),
            summary=s.get("summary"), last_intent=s.get("last_intent"),
            message_count=len(rows),
            created_at=s.get("created_at"), updated_at=str(s.get("updated_at"))),
        messages=[MessageItem(**m) for m in rows],
        card=dialogue.build_card(s),
    )


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str):
    store.delete(session_id)
    return {"deleted": True, "session_id": session_id}


@router.post("/sessions/{session_id}/rename")
def rename_session(session_id: str, body: dict):
    store.rename(session_id, str(body.get("title") or "未命名对话"))
    return {"renamed": True}


# ------------------------------------------------------------------ 能力清单
@router.get("/capabilities")
def capabilities():
    return {"groups": dialogue.CAPABILITIES}


# ------------------------------------------------------------------ 语音
@router.post("/tts")
async def tts(request: Request):
    """文字转语音：返回 wav 音频；不可用时返回 JSON 让前端回落到浏览器合成。"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    text = str(body.get("text") or "").strip()
    if not text:
        return JSONResponse({"available": False, "hint": "text 为空"})
    audio = voice.tts(text, body.get("voice"))
    if audio:
        return Response(content=audio, media_type="audio/wav",
                        headers={"cache-control": "no-store"})
    return JSONResponse({"available": False, "provider": "ant-ling",
                         "hint": voice.status().get("lastError") or "TTS 不可用，请用浏览器合成"})


@router.post("/asr")
async def asr(request: Request):
    """语音转文字：直接收音频二进制体（audio/webm|wav），转发到灵平台识别。"""
    audio = await request.body()
    if not audio:
        return JSONResponse({"available": False, "hint": "没有收到音频"})
    ctype = request.headers.get("content-type", "audio/webm")
    ext = "wav" if "wav" in ctype else ("mp3" if "mpeg" in ctype else "webm")
    text = voice.asr(audio, f"audio.{ext}", ctype)
    if text is None:
        return JSONResponse({"available": False, "provider": "ant-ling",
                             "hint": voice.status().get("lastError") or "ASR 不可用"})
    return {"available": True, "text": text}


# ------------------------------------------------------------------ 报告兜底（供前端直接拉）
@router.get("/report/project")
def report_project():
    s = store.get(None)
    r = tools.project_report(s, java)
    store.save(s)
    return {"report": r.get("report"), "speak": r.get("speak"), "reply": r.get("reply")}
