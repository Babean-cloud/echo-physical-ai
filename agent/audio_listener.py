"""Standalone WebSocket audio listener for Echo Hackathon Agent (bridges EchoMic_Bridge.html -> echo_agent.py)."""
from __future__ import annotations

import asyncio
import json
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class NoteEvent:
    note: str
    margin_db: float
    ts_wall: float
    source: str


class WebSocketNoteListener:
    """Listens on ws://0.0.0.0:8765 (reachable from Windows Chrome as ws://127.0.0.1:8765)."""

    def __init__(self, host: str = "0.0.0.0", port: int = 8765):
        self.host = host
        self.port = port
        self._q: queue.Queue[NoteEvent] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_evt: asyncio.Event | None = None
        self._ready = threading.Event()
        self._err: Exception | None = None
        self._clients = 0

    def start(self) -> None:
        self._ready.clear()
        self._err = None
        self._thread = threading.Thread(target=self._run_loop, name="EchoMicWS", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5.0)
        if self._err is not None:
            raise RuntimeError(f"WebSocket 音频桥启动失败: {self._err}") from self._err

    def _run_loop(self) -> None:
        try:
            asyncio.run(self._serve())
        except Exception as exc:
            self._err = exc
            self._ready.set()

    async def _serve(self) -> None:
        import websockets

        self._loop = asyncio.get_running_loop()
        self._stop_evt = asyncio.Event()

        async def handler(ws):
            self._clients += 1
            print(f"\n  [EchoMic WS] 浏览器收音台已连接 (当前连接数: {self._clients})", flush=True)
            try:
                async for raw in ws:
                    try:
                        msg = json.loads(raw)
                    except Exception:
                        continue
                    if msg.get("type") == "note" and msg.get("note"):
                        self._q.put(NoteEvent(
                            note=str(msg["note"]),
                            margin_db=float(msg.get("margin_db", 0.0)),
                            ts_wall=time.perf_counter(),
                            source="echomic_ws",
                        ))
            finally:
                self._clients = max(0, self._clients - 1)
                print(f"\n  [EchoMic WS] 浏览器收音台已断开 (剩余连接数: {self._clients})", flush=True)

        async with websockets.serve(handler, self.host, self.port):
            print(f"  [EchoMic WS] 监听中: ws://127.0.0.1:{self.port}", flush=True)
            print("  -> 用 Windows 浏览器打开 EchoMic_Bridge.html 并点「开始 / 切换输入」即可实时收音", flush=True)
            self._ready.set()
            await self._stop_evt.wait()

    def flush(self) -> None:
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                break

    def wait_for_note(self, timeout_s: float = 0.5, context: dict[str, Any] | None = None) -> NoteEvent | None:
        try:
            return self._q.get(timeout=timeout_s)
        except queue.Empty:
            return None

    def stop(self) -> None:
        if self._loop is not None and self._stop_evt is not None:
            try:
                self._loop.call_soon_threadsafe(self._stop_evt.set)
            except RuntimeError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
