"""智能体服务入口。

启动： .venv\\Scripts\\python.exe run.py
或：   .venv\\Scripts\\python.exe -m uvicorn app.main:app --port 8000 --reload
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn  # noqa: E402

from app import config  # noqa: E402

if __name__ == "__main__":
    print(f"[pipe-agent] http://{config.HOST}:{config.PORT}  → 业务后端 {config.JAVA_BASE}")
    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT,
                reload=os.environ.get("WCP_RELOAD") == "1", log_level="info")
