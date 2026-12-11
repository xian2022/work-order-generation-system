"""打包入口：单文件可执行程序启动器。

启动后端并自动打开浏览器；Ctrl+C 或关闭窗口退出。
"""
import sys
import threading
import webbrowser
import time


def _open_browser(url: str):
    time.sleep(1.5)
    try:
        webbrowser.open(url)
    except Exception:
        pass


def main():
    import uvicorn
    from app.main import app

    port = 8000
    url = f"http://127.0.0.1:{port}"
    # 仅打包模式下自动打开浏览器
    if getattr(sys, "frozen", False):
        threading.Thread(target=_open_browser, args=(url,), daemon=True).start()
    print(f"加工单生成系统已启动: {url}  (按 Ctrl+C 退出)")
    # 显式使用 asyncio + h11，避免 PyInstaller 漏收 uvloop/httptools
    uvicorn.run(app, host="127.0.0.1", port=port, loop="asyncio", http="h11",
                log_level="info")


if __name__ == "__main__":
    main()
