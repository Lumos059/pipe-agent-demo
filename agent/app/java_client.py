"""与 Java 业务后端通信（只读为主；提交评分也走 Java，智能体不写库）。

设计约束：
- 智能体不直连 MySQL，全部通过 Java 的 HTTP 接口取数；
- 所有查询都带项目/批次上下文，权限校验留在 Java（此处 demo 未接登录）；
- 网络异常统一包装成 JavaUnavailable，由对话层给出可读提示，不让模型瞎猜。
"""
import os

import httpx

from . import config

# 内部服务令牌：业务后端据此信任智能体的只读调用（见 AuthInterceptor）
SERVICE_KEY = os.environ.get("WCP_SERVICE_KEY", "wcp-internal-demo")


class JavaUnavailable(RuntimeError):
    pass


class JavaAuthorizationError(JavaUnavailable):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


class JavaClient:
    def __init__(self, base: str | None = None, timeout: float = 8.0):
        self.base = (base or config.JAVA_BASE).rstrip("/")
        self.timeout = timeout

    # ------------------------------------------------------------------ 基础
    def _get(self, path: str, **params):
        try:
            r = httpx.get(self.base + path, params=params or None, headers={"X-Service-Key": SERVICE_KEY},
                          timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            raise JavaUnavailable(_describe(e.response)) from e
        except Exception as e:  # 连接失败 / 超时
            raise JavaUnavailable(f"业务后端未就绪（{self.base}）：{e}") from e

    def _post(self, path: str, payload, **params):
        try:
            r = httpx.post(self.base + path, params=params or None, json=payload,
                           headers={"X-Service-Key": SERVICE_KEY}, timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            raise JavaUnavailable(_describe(e.response)) from e
        except Exception as e:
            raise JavaUnavailable(f"业务后端未就绪（{self.base}）：{e}") from e

    def alive(self) -> bool:
        try:
            return self._get("/api/health").get("status") == "UP"
        except JavaUnavailable:
            return False

    def get(self, path: str, **params):
        """通用只读查询（智能体的工具都走这里）。"""
        return self._get(path, **params)

    def authorized_workbench(self, project_id: int, batch_id: int | None, authorization: str):
        """Validate agent project context with the same user token as the PC workbench."""
        try:
            params = {"batchId": batch_id} if batch_id is not None else None
            response = httpx.get(
                f"{self.base}/api/projects/{project_id}/workbench",
                params=params,
                headers={"Authorization": authorization},
                timeout=self.timeout,
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            raise JavaAuthorizationError(e.response.status_code, _describe(e.response)) from e
        except JavaAuthorizationError:
            raise
        except Exception as e:
            raise JavaUnavailable(f"业务后端未就绪（{self.base}）：{e}") from e

    # ------------------------------------------------------------------ 只读
    def projects(self):
        return self._get("/api/projects")

    def batches(self, project_id: int):
        return self._get(f"/api/projects/{project_id}/batches")

    def segments(self, batch_id: int, status: str | None = None):
        return self._get("/api/segments", batchId=batch_id, status=status)

    def form(self, segment_id: int, batch_id: int):
        return self._get(f"/api/segments/{segment_id}/form", batchId=batch_id)

    def result(self, segment_id: int, batch_id: int):
        return self._get(f"/api/segments/{segment_id}/result", batchId=batch_id)

    def standard(self, version_id: int):
        return self._get(f"/api/standards/versions/{version_id}")

    # ------------------------------------------------------------------ 写入
    def draft(self, segment_id: int, batch_id: int, items):
        return self._post(f"/api/segments/{segment_id}/draft", {"items": items}, batchId=batch_id)

    def submit(self, segment_id: int, batch_id: int, items):
        return self._post(f"/api/segments/{segment_id}/submit", {"items": items}, batchId=batch_id)

    def create_project(self, payload):
        return self._post("/api/projects", payload)

    def create_batch(self, project_id: int, payload):
        return self._post(f"/api/projects/{project_id}/batches", payload)


def _describe(resp) -> str:
    try:
        body = resp.json()
        return f"业务接口返回 {resp.status_code}：{body.get('message') or body}"
    except Exception:
        return f"业务接口返回 {resp.status_code}"


# 全局单例（uvicorn 单进程即可，多进程时换连接池）
java = JavaClient()
