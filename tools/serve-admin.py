"""管理端预览服务：静态托管 admin-web/dist，并把 /api、/agent 反向代理到两个后端。

为什么需要它：
- Vite dev server 需要 esbuild 子进程，本机沙箱下会 EPERM；预览用标准库起一个
  ~100 行的静态服务器即可，零依赖、零子进程；
- 同源代理让前端只写 /api 与 /agent，不用处理跨域，也和生产形态一致（Nginx 干同一件事）。

用法： python tools/serve-admin.py [端口]
"""
import http.server
import json
import os
import socketserver
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "admin-web", "dist")
JAVA = os.environ.get("WCP_JAVA_BASE", "http://127.0.0.1:18080")
AGENT = os.environ.get("WCP_AGENT_BASE", "http://127.0.0.1:8000")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("WCP_ADMIN_PORT", "5174"))

HOP = {"host", "connection", "content-length", "accept-encoding", "origin", "referer"}


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIST, **kwargs)

    # ---------------------------------------------------------------- 路由
    def do_GET(self):
        if self._is_proxy():
            return self._proxy()
        return self._static()

    def do_POST(self):
        if self._is_proxy():
            return self._proxy()
        self.send_error(404)

    def do_DELETE(self):
        if self._is_proxy():
            return self._proxy()
        self.send_error(404)

    def _is_proxy(self):
        return self.path.startswith("/api") or self.path.startswith("/agent")

    # ---------------------------------------------------------------- 代理
    def _proxy(self):
        if self.path.startswith("/agent"):
            target = AGENT + self.path[len("/agent"):]
        else:
            target = JAVA + self.path

        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length) if length else None

        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        req = urllib.request.Request(target, data=body, method=self.command, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                status, payload = resp.status, resp.read()
                ctype = resp.headers.get("content-type", "application/json")
        except urllib.error.HTTPError as e:
            status, payload = e.code, e.read()
            ctype = "application/json"
        except Exception as e:  # 上游没起来
            status = 502
            payload = json.dumps(
                {"error": "UPSTREAM_DOWN", "message": f"{target} 不可达：{e}"},
                ensure_ascii=False).encode("utf-8")
            ctype = "application/json; charset=utf-8"

        self.send_response(status)
        if "json" in ctype and "charset" not in ctype:
            ctype += "; charset=utf-8"   # 上游没带 charset 时补上，避免客户端按 Latin-1 解
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    # ---------------------------------------------------------------- 静态
    def _static(self):
        clean = self.path.split("?")[0]
        candidate = os.path.join(DIST, clean.lstrip("/"))
        if clean == "/" or not os.path.exists(candidate) or os.path.isdir(candidate):
            self.path = "/index.html"   # SPA 路由回退（history 模式）
        super().do_GET()

    def log_message(self, fmt, *args):
        # 只记代理失败，静态请求不刷屏
        if " 502 " in (fmt % args):
            sys.stderr.write("[admin-preview] " + (fmt % args) + "\n")


def main():
    if not os.path.isdir(DIST):
        raise SystemExit(f"未找到构建产物：{DIST}\n先执行：cd admin-web && npm install && npx vite build")
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", PORT), Handler) as httpd:
        print(f"[admin-preview] http://127.0.0.1:{PORT}  →  /api {JAVA}  |  /agent {AGENT}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
