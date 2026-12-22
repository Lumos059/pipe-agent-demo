"""FastAPI 应用入口。

职责边界（与 Java 的分工）：
- 本服务只做「听懂话 + 说话 + 引导下一步」，不落业务库、不算分；
- 所有数据来自 Java 的 /api/**；写操作（暂存/提交）也由 Java 执行；
- 因此可以随意重启、扩容，不影响业务状态（会话状态单独落盘）。
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .api.routes import router

app = FastAPI(
    title="城市管道体检 · 智能体服务",
    version="0.2.0",
    description="问答型 + 引导型双模式智能体：意图识别、标准问答、引导填报、语音适配。",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],           # demo 放开；生产按小程序/PC 域名收敛
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")
app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    """零依赖版对话台（Vue 工程未启动时的兜底演示页）。"""
    return FileResponse(config.STATIC_DIR + "/index.html")
