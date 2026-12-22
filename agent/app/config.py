"""智能体服务配置（零依赖，环境变量可覆盖）。"""
import os

# Java 业务后端（手和账本）；智能体只读它的接口，不直连数据库
JAVA_BASE = os.environ.get("WCP_JAVA_BASE", "http://127.0.0.1:18080")

# 智能体自身监听端口（小程序/PC 的 /api/agent/* 最终指向这里）
PORT = int(os.environ.get("WCP_AGENT_PORT", "8000"))
HOST = os.environ.get("WCP_AGENT_HOST", "127.0.0.1")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

SESSION_FILE = os.path.join(DATA_DIR, "sessions.json")

# 单次给用户的可选项上限（引导时列管段用）
MAX_CHOICES = 6
