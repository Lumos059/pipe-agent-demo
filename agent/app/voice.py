"""语音适配层：文字转语音（TTS）与语音转文字（ASR）。

供应商：蚂蚁「灵」平台（Ant Ling），OpenAI 兼容协议。
- TTS: POST {BASE}/audio/speech        model=Ming-3.0-tts-0.5B   → audio/wav
- ASR: POST {BASE}/audio/transcriptions model=Ming-3.0-asr-tiny  → {"text": "..."}

设计约束：
- 与 llm.py 共用 KEY/BASE；任一缺失就整体降级为"不可用"，前端自动回落到浏览器合成；
- 任何异常都吞掉并记录，语音是增强功能，绝不能让对话 500。
"""
import os

import httpx

try:
    from dotenv import load_dotenv
    _here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    load_dotenv(os.path.join(_here, ".env"))
    load_dotenv(os.path.join(_here, ".env.local"))
except Exception:
    pass

KEY = os.environ.get("WCP_LLM_KEY", "").strip()
BASE = os.environ.get("WCP_LLM_BASE", "").strip().rstrip("/")
TTS_MODEL = os.environ.get("WCP_TTS_MODEL", "").strip() or "Ming-3.0-tts-0.5B"
TTS_VOICE = os.environ.get("WCP_TTS_VOICE", "").strip() or "alloy"
ASR_MODEL = os.environ.get("WCP_ASR_MODEL", "").strip() or "Ming-3.0-asr-tiny"
TIMEOUT = float(os.environ.get("WCP_VOICE_TIMEOUT", "60"))

LAST_ERROR = ""


def enabled() -> bool:
    return bool(KEY) and bool(BASE)


def status() -> dict:
    if not enabled():
        return {"enabled": False, "reason": "未配置 WCP_LLM_KEY / WCP_LLM_BASE"}
    return {"enabled": True, "tts": TTS_MODEL, "asr": ASR_MODEL,
            "lastError": LAST_ERROR or None}


def tts(text: str, voice: str | None = None) -> bytes | None:
    """合成语音，返回 wav 字节；失败返回 None（前端会回落到浏览器合成）。"""
    global LAST_ERROR
    if not enabled() or not text.strip():
        return None
    try:
        r = httpx.post(f"{BASE}/audio/speech",
                       headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
                       json={"model": TTS_MODEL, "input": text[:600], "voice": voice or TTS_VOICE},
                       timeout=TIMEOUT)
        if r.status_code != 200:
            LAST_ERROR = f"TTS HTTP {r.status_code}: {r.text[:100]}"
            return None
        content_type = r.headers.get("content-type", "").lower()
        if not r.content:
            LAST_ERROR = "TTS returned an empty audio response"
            return None
        if not content_type.startswith("audio/") and "octet-stream" not in content_type:
            LAST_ERROR = f"TTS returned non-audio content: {content_type or 'unknown'}"
            return None
        LAST_ERROR = ""
        return r.content
    except Exception as e:
        LAST_ERROR = f"TTS {type(e).__name__}: {str(e)[:100]}"
        return None


def asr(audio: bytes, filename: str = "audio.wav", content_type: str = "audio/wav") -> str | None:
    """识别语音，返回文本；失败返回 None。"""
    global LAST_ERROR
    if not enabled() or not audio:
        return None
    try:
        files = {"file": (filename, audio, content_type)}
        r = httpx.post(f"{BASE}/audio/transcriptions",
                       headers={"Authorization": f"Bearer {KEY}"},
                       files=files, data={"model": ASR_MODEL}, timeout=TIMEOUT)
        if r.status_code != 200:
            LAST_ERROR = f"ASR HTTP {r.status_code}: {r.text[:100]}"
            return None
        LAST_ERROR = ""
        return (r.json() or {}).get("text", "").strip()
    except Exception as e:
        LAST_ERROR = f"ASR {type(e).__name__}: {str(e)[:100]}"
        return None
