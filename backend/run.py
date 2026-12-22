"""打包入口：双击 exe → 启动后端 → 打开桌面窗口显示页面（pywebview）。

- 桌面窗口：程序内直接显示界面，不再跳浏览器、不再有黑色 cmd 窗口
- 桌面能力桥接（js_api）：导出/下载时弹系统「另存为」对话框，由用户自己挑
  保存目录，避免文件下载到不知名的地方
  · Windows：另起一个 STA 子进程弹 WinForms 对话框（pywebview 的 js_api 在
    MTA 线程执行，直接调用对话框会失败；子进程也不会卡住界面消息循环）
  · Linux/macOS：退回 pywebview 内置的文件对话框
- 任何启动异常写入 exe 同级 error.log / run.log，便于排查
"""
import os
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

_APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent

# 「另存为」helper 模式：本进程只负责弹对话框并输出选中的路径
_PICK_MODE = "--pick-save-path" in sys.argv
_PICK_MARK = "__PICK__"

# 窗口化模式下 stdout/stderr 为 None，任何打印都会崩；重定向到 run.log
# （helper 模式除外：它需要把结果写到 stdout 管道）
if getattr(sys, "frozen", False) and not _PICK_MODE:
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


# ---------------- 「另存为」helper（Windows） ----------------

def _run_pick_helper(default_name: str, default_dir: str, out_file: str = "",
                     auto_cancel: bool = False) -> str:
    """在 STA 线程弹出 WinForms「另存为」对话框，把选中路径返回（并写入 out_file）。

    必须在 import clr 之前 CoInitializeEx(STA)，否则 CLR 会把线程当 MTA，
    WinForms 的 OLE 调用会报 "Current thread must be set to single thread
    apartment (STA) mode"。
    打包版是 windowed 模式（stdout 为 None），所以结果同时写入临时文件。
    """
    try:
        ole32 = ctypes.WinDLL("ole32")
        ole32.CoInitializeEx(None, 0x2)          # COINIT_APARTMENTTHREADED
    except Exception:
        pass
    import clr
    clr.AddReference("System.Windows.Forms")
    from System.Windows.Forms import SaveFileDialog, Timer

    dlg = SaveFileDialog()
    dlg.Filter = "Excel 工作簿 (*.xlsx)|*.xlsx"
    dlg.FileName = default_name or "加工单.xlsx"
    dlg.RestoreDirectory = True
    if default_dir and os.path.isdir(default_dir):
        dlg.InitialDirectory = default_dir
    if auto_cancel:
        # 自检用：2 秒后自动关闭（DialogResult.Cancel 才会关闭模态窗）
        from System.Windows.Forms import DialogResult
        t = Timer()
        t.Interval = 2000

        def _tick(sender, e):
            dlg.DialogResult = DialogResult.Cancel

        t.add_Tick(EventHandler(_tick))
        t.Start()
    try:
        result = dlg.ShowDialog()
    except Exception as e:
        print(f"[pick] dialog failed: {e}", flush=True)
        path = ""
    else:
        path = dlg.FileName if result is not None else ""
    if out_file:
        try:
            Path(out_file).write_text(path or "", encoding="utf-8")
        except Exception:
            pass
    try:
        print(_PICK_MARK + (path or ""), flush=True)
    except Exception:
        pass
    return path or ""


def _helper_command(default_name: str, default_dir: str, out_file: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--pick-save-path", default_name, default_dir, out_file]
    return [sys.executable, str(Path(__file__).resolve()), "--pick-save-path",
            default_name, default_dir, out_file]


class DesktopApi:
    """暴露给前端页面的桌面能力（pywebview js_api）。

    - choose_save_path: 弹系统「另存为」对话框，返回用户选择的完整路径
    - open_folder / reveal_file: 在文件管理器里打开目录 / 定位文件
    """

    def __init__(self, window):
        self._window = window

    # ---------- 另存为 ----------
    def choose_save_path(self, default_name: str = "", default_dir: str = "") -> dict:
        """弹出保存对话框。返回 {ok, path, cancelled, error}。"""
        default_name = default_name or "加工单.xlsx"
        if not default_dir:
            default_dir = ""
        errors = []

        # 首选：独立 STA 子进程弹 WinForms 对话框（不阻塞界面消息循环）
        if sys.platform.startswith("win"):
            out_file = ""
            try:
                import tempfile
                out_file = str(Path(tempfile.gettempdir()) /
                               f"jiagongdan_pick_{os.getpid()}_{int(time.time() * 1000)}.txt")
                proc = subprocess.run(
                    _helper_command(default_name, default_dir, out_file),
                    capture_output=True, text=True, timeout=120,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                picked = ""
                if out_file and os.path.exists(out_file):
                    picked = Path(out_file).read_text(encoding="utf-8", errors="ignore").strip()
                if not picked:
                    out = (proc.stdout or "").strip()
                    if out.startswith(_PICK_MARK):
                        picked = out[len(_PICK_MARK):].strip()
                if picked:
                    return {"ok": True, "path": picked, "cancelled": False, "error": ""}
                # 文件存在但内容为空 = 用户取消
                if out_file and os.path.exists(out_file):
                    return {"ok": False, "path": "", "cancelled": True, "error": ""}
                errors.append((proc.stderr or proc.stdout or "").strip()[-300:])
            except subprocess.TimeoutExpired:
                errors.append("保存对话框等待超时")
            except Exception as e:
                errors.append(str(e))
            finally:
                if out_file:
                    try:
                        Path(out_file).unlink(missing_ok=True)
                    except Exception:
                        pass

        # 备选：pywebview 内置对话框（Linux/macOS 或 Windows 子进程失败时）
        try:
            result = self._window.create_file_dialog(
                self._save_dialog_type(),
                directory=default_dir,
                save_filename=default_name,
                file_types=("Excel 工作簿 (*.xlsx)",),
            )
            if not result:
                return {"ok": False, "path": "", "cancelled": True, "error": ""}
            if isinstance(result, (list, tuple)):
                result = result[0] if result else ""
            path = str(result or "")
            if not path:
                return {"ok": False, "path": "", "cancelled": True, "error": ""}
            return {"ok": True, "path": path, "cancelled": False, "error": ""}
        except Exception as e:
            errors.append(str(e))

        print(f"[run.py] choose_save_path failed: {errors}", flush=True)
        return {"ok": False, "path": "", "cancelled": False,
                "error": "；".join([e for e in errors if e]) or "无法打开保存对话框"}

    @staticmethod
    def _save_dialog_type() -> int:
        """兼容新旧 pywebview：FileDialog.SAVE（新版）/ SAVE_DIALOG（旧版）。"""
        try:
            import webview
            fd = getattr(webview, "FileDialog", None)
            if fd is not None and hasattr(fd, "SAVE"):
                return fd.SAVE
            return getattr(webview, "SAVE_DIALOG", 30)
        except Exception:
            return 30

    # ---------- 文件管理器 ----------
    def open_folder(self, path: str = "") -> bool:
        """在系统文件管理器中打开目录。"""
        return self._reveal(path, folder=True)

    def reveal_file(self, path: str = "") -> bool:
        """在系统文件管理器中定位文件。"""
        return self._reveal(path, folder=False)

    def _reveal(self, path: str, folder: bool) -> bool:
        try:
            p = Path(path).expanduser()
            if folder:
                target = p if p.is_dir() else p.parent
            else:
                target = p.parent
            if sys.platform.startswith("win"):
                if folder:
                    os.startfile(str(target))  # noqa: S606
                else:
                    subprocess.Popen(["explorer", f"/select,{p}"])
            elif sys.platform == "darwin":
                if folder:
                    subprocess.Popen(["open", str(target)])
                else:
                    subprocess.Popen(["open", "-R", str(p)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
            return True
        except Exception as e:
            print(f"[run.py] reveal failed: {e}", flush=True)
            return False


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
                window = webview.create_window(
                    "加工单生成系统", url,
                    width=1440, height=920, min_size=(1100, 700),
                )
                # 前端通过 window.pywebview.api 调用：选择保存位置、打开文件夹
                window.js_api = DesktopApi(window)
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
    if _PICK_MODE:
        i = sys.argv.index("--pick-save-path")
        _name = sys.argv[i + 1] if len(sys.argv) > i + 1 else "加工单.xlsx"
        _dir = sys.argv[i + 2] if len(sys.argv) > i + 2 else ""
        _out = sys.argv[i + 3] if len(sys.argv) > i + 3 else ""
        _run_pick_helper(_name, _dir, _out, auto_cancel="--auto-cancel" in sys.argv)
    else:
        main()
