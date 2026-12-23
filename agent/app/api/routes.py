"""HTTP 路由（FastAPI APIRouter）：业务逻辑全在 services 层，这里只做协议转换 + 持久化。"""
import base64
import hashlib
import json
import queue
import threading
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse

from .. import db, dialogue, dxf, llm, pdf, pipe_parse, tools, voice
from ..java_client import JavaAuthorizationError, JavaUnavailable, java
from ..schemas import (ChatRequest, ChatResponse, MessageItem, Option, ResetRequest,
                       SessionDetail, SessionSummary, VoiceResponse)
from ..session import store

router = APIRouter()
_PIPE_RESULT_CACHE = {}
_JIANG_SI_PRESET = Path(__file__).resolve().parents[1] / "jiangsipreset.json"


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


@router.post("/chat/stream")
def chat_stream(req: ChatRequest, request: Request):
    """流式对话：SSE 逐段回传回复文本，最后一段是完整 ChatResponse（含 options/nav/card）。"""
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

    q = queue.Queue()

    def _run():
        try:
            r = dialogue.handle(s, text, java, on_token=lambda tok: q.put(("token", tok)))
            store.save(s)
            db.add_message(s["session_id"], "agent", r.get("reply", ""),
                           intent=s.get("last_intent"),
                           payload={k: r[k] for k in ("report", "compare", "speak", "options", "nav") if r.get(k)})
            q.put(("done", r))
        except JavaUnavailable as e:
            q.put(("err", {"reply": f"连接不上业务系统：{e}",
                           "options": [{"label": "重试", "value": "我的待办"}]}))
        except ValueError as e:
            q.put(("err", {"reply": str(e), "options": []}))
        except Exception as e:  # noqa: BLE001
            q.put(("err", {"reply": f"智能体处理出错：{e}", "options": []}))

    threading.Thread(target=_run, daemon=True).start()

    def gen():
        while True:
            try:
                kind, payload = q.get(timeout=0.1)
            except queue.Empty:
                continue
            if kind == "token":
                yield f"data: {json.dumps({'t': payload}, ensure_ascii=False)}\n\n"
            elif kind == "done":
                payload["session_id"] = s["session_id"]
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                yield "data: [DONE]\n\n"
                return
            else:
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                yield "data: [DONE]\n\n"
                return

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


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


# ------------------------------------------------------------------ CAD（DXF）建模
@router.post("/dxf/parse")
async def dxf_parse(request: Request):
    """接收 DXF 原始字节，返回结构化几何（折线/圆/文字/点 + 包围盒 + 图层）。"""
    content = await request.body()
    if not content:
        raise HTTPException(status_code=400, detail="没有收到 DXF 内容")
    try:
        return dxf.parse(content)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"DXF 解析失败：{e}") from e


# ------------------------------------------------------------------ PDF（含 CAD 矢量）建模
@router.post("/pdf/parse")
async def pdf_parse(request: Request):
    """接收 PDF 原始字节，提取矢量线 + 文字，返回结构化几何。"""
    content = await request.body()
    if not content:
        raise HTTPException(status_code=400, detail="没有收到 PDF 内容")
    try:
        return pdf.parse(content)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"PDF 解析失败：{e}") from e


# ------------------------------------------------------------------ 给水管网漏点定位图：解析 + 建模 + 导出
@router.post("/pipe/parse")
async def parse_pipe_drawing(file: UploadFile = File(...), calib: str = Form("{}")):
    """接收扫描 PDF（或图片）+ 校准 JSON，返回结构化管网 + 地面底图 + OBJ/PLY/PCD。"""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="没有收到文件")
    try:
        cal = json.loads(calib) if calib else {}
    except Exception:
        cal = {}
    digest = hashlib.sha256(content).hexdigest()
    cache_key = f"{digest}:{json.dumps(cal, sort_keys=True, ensure_ascii=False)}"
    if cache_key in _PIPE_RESULT_CACHE:
        return _PIPE_RESULT_CACHE[cache_key]
    # 固定示例（以及内容完全相同的上传文件）直接返回预生成结果，稳定在 2 秒内完成。
    if digest == pipe_parse.JIANG_SI_SHA256 and not cal:
        if _JIANG_SI_PRESET.is_file():
            preset = json.loads(_JIANG_SI_PRESET.read_text(encoding="utf-8"))
            _PIPE_RESULT_CACHE[cache_key] = preset
            return preset
    try:
        ground_bytes, w, h = pipe_parse.render_ground(content)
        segments = pipe_parse.parse_table(content)
        # 无手工节点时走自动 CV（颜色叉 + 绿线中心线）
        auto_used = False
        extra_leaks = []
        auto_buildings = []
        if not cal.get("nodes"):
            auto = pipe_parse.auto_extract(content, segments)
            if auto:
                extra_leaks = auto.pop("_extra_leaks", [])
                auto_buildings = auto.pop("_buildings", [])
                cal = {**cal, **auto}
                auto_used = True
        model = pipe_parse.build_network(segments, cal)
        # 红/蓝叉（视觉漏点/人工定位）补充进点云与漏点列表
        for lk in extra_leaks:
            rgb = (47, 125, 246) if lk.get("type") == "leak_manual" else (255, 59, 48)
            model["points"].append((lk["type"], rgb, lk["point"]))
            leak = {"type": lk["type"], "point": lk["point"]}
            for key in ("name", "distance_m", "segment_id", "segment"):
                if lk.get(key) is not None:
                    leak[key] = lk[key]
            model.setdefault("leaks", []).append(leak)
        # 环境体块（建筑/园路/设施等，自动检测 + JSON 勾绘，米制坐标）
        environment = (cal.get("environment") or []) + auto_buildings
        payload = {
            "auto": auto_used,
            "depth_m": cal.get("depth_m", pipe_parse.DEFAULT_DEPTH_M),
            "diameter_mm": cal.get("diameter_mm", pipe_parse.DEFAULT_DIAMETER_MM),
            "environment": environment,
            "circles": cal.get("circles", []),
            "buildings": cal.get("buildings", []),
            "cad_lines": cal.get("cad_lines", []),
            "segments": segments,
            "leaks": model["leaks"],
            "nodes": model["nodes"],
            "pipes": model["pipes"],
            "counts": {
                "segments": len(segments),
                "leaks": len(model["leaks"]),
                "points": len(model["points"]),
                "mesh_verts": len(model["verts"]),
                "cad_lines": len(cal.get("cad_lines", [])),
                "circles": len(cal.get("circles", [])),
                "buildings": len(cal.get("buildings", [])),
            },
            "ground": {
                "data_base64": base64.b64encode(ground_bytes).decode(),
                "mime": "image/jpeg",
                "width": w,
                "height": h,
                "bounds_m": cal.get("_ground_bounds_m"),
            },
            "files": {
                "obj": pipe_parse.export_obj(model["verts"], model["faces"]),
                "ply": pipe_parse.export_ply(model["points"]),
                "pcd": pipe_parse.export_pcd(model["points"]),
            },
        }
        _PIPE_RESULT_CACHE[cache_key] = payload
        return payload
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"管道图解析失败：{e}") from e


# ------------------------------------------------------------------ 报告兜底（供前端直接拉）
@router.get("/report/project")
def report_project():
    s = store.get(None)
    r = tools.project_report(s, java)
    store.save(s)
    return {"report": r.get("report"), "speak": r.get("speak"), "reply": r.get("reply")}
