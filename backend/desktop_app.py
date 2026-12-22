"""Native desktop window launcher for DiagnostiQ (PS-EDU-04).

Starts the FastAPI backend (which also serves the compiled React UI from frontend/dist)
on an internal free port and opens a native Windows WebView2 desktop window.
"""

from __future__ import annotations

import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn
import webview

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_server(url: str, timeout_sec: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError("DiagnostiQ backend did not become ready in time.")


def main() -> None:
    dist_index = BACKEND_DIR.parent / "frontend" / "dist" / "index.html"
    if not dist_index.is_file():
        raise FileNotFoundError(
            f"Compiled frontend not found at {dist_index}. Run 'npm.cmd run build' inside frontend/ first."
        )

    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    _wait_for_server(base_url)

    window = webview.create_window(
        title="DiagnostiQ — Adaptive Diagnostic Learning",
        url=base_url,
        width=1280,
        height=840,
        min_size=(960, 680),
        background_color="#f8fafc",
    )

    def _on_closed() -> None:
        server.should_exit = True

    window.events.closed += _on_closed
    webview.start()
    server.should_exit = True
    thread.join(timeout=2.0)


if __name__ == "__main__":
    main()
