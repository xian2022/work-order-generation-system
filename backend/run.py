"""打包入口：双击 exe → 启动后端 → 打开桌面窗口显示页面（pywebview）。

- 桌面窗口：程序内直接显示界面，不再跳浏览器、不再有黑色 cmd 窗口
- 任何启动异常写入 exe 同级 error.log / run.log，便于排查
- 关闭窗口 = 退出程序
"""
import sys
import threading
import time
import traceback
from pathlib import Path

_APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent

# 窗口化模式下 stdout/stderr 为 None，任何打印都会崩；重定向到 run.log
if getattr(sys, "frozen", False):
    try:
        _runlog = open(_APP_DIR / "run.log", "w", buffering=1, encoding="utf-8")
        sys.stdout = sys.stderr = _runlog
    except Exception:
        pass


def _log_error(msg: str):
    try:
        (_APP_DIR / "error.log").write_text(msg, encoding="utf-8")
    except Exception:
        pass


def _wait_server(url: str, timeout: float = 30.0) -> bool:
    """轮询等待后端就绪。"""
    import urllib.request
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=2):
                return True
        except Exception:
            time.sleep(0.25)
    return False


def _run_server(app, port: int):
    try:
        import uvicorn
        # 显式 asyncio + h11，避免 PyInstaller 漏收 uvloop/httptools
        uvicorn.run(app, host="127.0.0.1", port=port, loop="asyncio", http="h11",
                    log_level="info")
    except Exception:
        _log_error(traceback.format_exc())
        raise


def _pick_port() -> int:
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def main():
    try:
        t_start = time.time()
        from app.main import app          # 导入耗时也计入启动窗口期
        port = _pick_port()
        url = f"http://127.0.0.1:{port}"
        print(f"[run.py] app imported in {time.time()-t_start:.1f}s, port={port}")

        t = threading.Thread(target=_run_server, args=(app, port), daemon=True)
        t.start()
        if not _wait_server(url):
            raise RuntimeError("后端服务启动超时，详见 run.log")
        print(f"[run.py] server ready in {time.time()-t_start:.1f}s")

        if getattr(sys, "frozen", False) or "--gui" in sys.argv:
            # 桌面窗口模式（打包版默认；源码调试可加 --gui）
            try:
                import webview
                webview.create_window(
                    "加工单生成系统", url,
                    width=1440, height=920, min_size=(1100, 700),
                )
                webview.start()
            except Exception:
                # webview 不可用（如 Linux 缺 GTK）时兜底跳浏览器
                import webbrowser
                webbrowser.open(url)
                while t.is_alive():
                    time.sleep(1)
        else:
            print(f"开发模式: {url}  (Ctrl+C 退出)")
            while t.is_alive():
                time.sleep(1)
    except Exception:
        _log_error(traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
