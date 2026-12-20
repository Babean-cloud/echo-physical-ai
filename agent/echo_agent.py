#!/usr/bin/env python3
"""Echo Interactive Musical Co-Creator Agent (OpenAI Responses API + RUA v0.3.0 Real SO-101 + Zero-ArUco Wrist Vision).

Usage (Hackathon Stage):
  export OPENAI_API_KEY="sk-..."          # or save to ~/.openai_api_key
  ~/rua-neon/.venv/bin/python echo_agent.py --provider openai --model gpt-5.4 --audio ws

Offline dry-run smoke test:
  ~/rua-neon/.venv/bin/python echo_agent.py --provider openai --dry-run
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from instrument_tools import (
    EchoInstrumentBackend,
    to_chat_completions_tools,
    to_openai_responses_tools,
)

SYSTEM_INSTRUCTIONS = """You are **Echo**, an autonomous physical AI musician controlling a real 8-key C-major (C5..C6) robotic instrument via an SO-101 robot arm with a TPU soft gripper and wrist camera.

Hardware context:
- 8 movable tactile musical buttons arranged in 2 rows of 4 (plus temp pads 9 for Row 1 and 10 for Row 2).
- Default U-shape layout: Row 1 (near) = [1:C5, 2:D5, 3:E5, 4:F5], Row 2 (far) = [5:C6, 6:B5, 7:A5, 8:G5].
- Available pitches: C5, D5, E5, F5, G5, A5, B5, C6 (full diatonic octave: C major, A minor, D Dorian, G Mixolydian, F Lydian, pentatonic, etc.).
- You have full freedom to compose, improvise, vary rhythm/harmony/mode, listen to the human (`record_human_melody`), locate buttons with the wrist camera (`locate_buttons_vision`), scan pitches (`scan_board`), physically rearrange buttons (`move_button`), and perform live (`play_composition`).

Guidelines:
- Inspect `get_instrument_state()` first when you need the current board state or the human's latest melody.
- After performing, reply naturally and concisely in the user's language explaining your musical choices.
"""


def _load_openai_key() -> str:
    k = os.environ.get("OPENAI_API_KEY", "").strip()
    if k:
        return k
    p = Path.home() / ".openai_api_key"
    if p.is_file():
        k = p.read_text(encoding="utf-8").strip()
        if k:
            return k
    raise RuntimeError(
        "OPENAI_API_KEY not found. Set `export OPENAI_API_KEY=...` or save your key in `~/.openai_api_key`."
    )


def _load_deepseek_key() -> str:
    k = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if k:
        return k
    p = Path.home() / ".deepseek_api_key"
    if p.is_file():
        k = p.read_text(encoding="utf-8").strip()
        if k:
            return k
    raise RuntimeError("DEEPSEEK_API_KEY not found in env or ~/.deepseek_api_key")


class EchoMusicalAgent:
    """Multi-turn conversational agent driving EchoInstrumentBackend via OpenAI Responses API."""

    def __init__(
        self,
        backend: EchoInstrumentBackend,
        provider: str = "openai",
        model: str | None = None,
        max_tool_rounds: int = 12,
    ):
        self.backend = backend
        self.provider = provider.lower().strip()
        self.max_tool_rounds = max_tool_rounds

        if self.provider == "openai":
            self.model = model or os.environ.get("ECHO_OPENAI_MODEL", "gpt-6.3-astra")
            self._prev_response_id: str | None = None
            self._openai_client = None
        elif self.provider == "deepseek":
            self.model = model or "deepseek-chat"
            self._chat_messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_INSTRUCTIONS}]
        elif self.provider == "dry-run":
            self.model = "dry-run-musician"
        else:
            raise ValueError(f"Unknown provider: {provider}")

        self.turn_logs: list[dict[str, Any]] = []

    async def chat_turn(self, user_text: str) -> str:
        t0 = time.perf_counter()
        if self.provider == "openai":
            reply, calls = await self._run_openai_turn(user_text)
        elif self.provider == "deepseek":
            reply, calls = await self._run_deepseek_turn(user_text)
        else:
            reply, calls = await self._run_dry_turn(user_text)
        self.turn_logs.append({
            "user": user_text,
            "assistant": reply,
            "tool_calls": calls,
            "elapsed_s": round(time.perf_counter() - t0, 3),
        })
        return reply

    async def _run_openai_turn(self, user_text: str) -> tuple[str, list[dict[str, Any]]]:
        from openai import AsyncOpenAI

        if self._openai_client is None:
            api_key = _load_openai_key()
            base_url = os.environ.get("OPENAI_BASE_URL") or None
            self._openai_client = AsyncOpenAI(api_key=api_key, base_url=base_url)

        tools = to_openai_responses_tools()
        pending_input: Any = [{"role": "user", "content": user_text}]
        call_trace: list[dict[str, Any]] = []

        for _ in range(self.max_tool_rounds):
            kwargs: dict[str, Any] = {
                "model": self.model,
                "instructions": SYSTEM_INSTRUCTIONS,
                "tools": tools,
                "input": pending_input,
                "store": True,
                "reasoning": {"effort": "low"},
            }
            if self._prev_response_id:
                kwargs["previous_response_id"] = self._prev_response_id

            try:
                resp = await self._openai_client.responses.create(**kwargs)
            except Exception:
                kwargs.pop("reasoning", None)
                resp = await self._openai_client.responses.create(**kwargs)
            self._prev_response_id = resp.id

            fn_calls = [item for item in resp.output if getattr(item, "type", None) == "function_call"]
            if not fn_calls:
                text = getattr(resp, "output_text", "") or ""
                return text.strip(), call_trace

            tool_outputs = []
            for fc in fn_calls:
                args = json.loads(fc.arguments) if fc.arguments else {}
                print(f"  [OpenAI ({self.model}) -> tool] {fc.name}({json.dumps(args, ensure_ascii=False)[:140]})", flush=True)
                res = await self.backend.dispatch_tool(fc.name, args)
                call_trace.append({"tool": fc.name, "args": args, "result": res})
                tool_outputs.append({
                    "type": "function_call_output",
                    "call_id": fc.call_id,
                    "output": json.dumps(res, ensure_ascii=False),
                })
            pending_input = tool_outputs

        return "(Reached max tool rounds for this turn.)", call_trace

    async def _run_deepseek_turn(self, user_text: str) -> tuple[str, list[dict[str, Any]]]:
        key = _load_deepseek_key()
        tools = to_chat_completions_tools()
        self._chat_messages.append({"role": "user", "content": user_text})
        call_trace: list[dict[str, Any]] = []

        for _ in range(self.max_tool_rounds):
            body = {
                "model": self.model,
                "messages": self._chat_messages,
                "tools": tools,
                "temperature": 0.7,
                "max_tokens": 1800,
            }
            req = urllib.request.Request(
                "https://api.deepseek.com/chat/completions",
                json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            )
            def _fetch():
                with urllib.request.urlopen(req, timeout=60) as resp:
                    return json.load(resp)

            reply = await asyncio.to_thread(_fetch)
            msg = reply["choices"][0]["message"]
            self._chat_messages.append(msg)

            tcalls = msg.get("tool_calls") or []
            if not tcalls:
                return (msg.get("content") or "").strip(), call_trace

            for tc in tcalls:
                fn = tc["function"]["name"]
                args = json.loads(tc["function"]["arguments"]) if tc["function"].get("arguments") else {}
                print(f"  [DeepSeek -> tool] {fn}({json.dumps(args, ensure_ascii=False)[:140]})", flush=True)
                res = await self.backend.dispatch_tool(fn, args)
                call_trace.append({"tool": fn, "args": args, "result": res})
                self._chat_messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(res, ensure_ascii=False),
                })

        return "(Reached max tool rounds for this turn.)", call_trace

    async def _run_dry_turn(self, user_text: str) -> tuple[str, list[dict[str, Any]]]:
        st = await self.backend.dispatch_tool("get_instrument_state", {})
        hm = st.get("last_human_melody") or {"notes": ["C5", "E5", "G5", "F5", "E5", "D5"], "beats": [1, 1, 1, 1, 1, 1]}
        notes = list(hm["notes"])
        ans_notes = ["G5", "F5", "E5", "D5", "E5", "D5", "D5", "C5"]
        ans_beats = [1.0, 1.0, 1.0, 1.0, 1.5, 0.5, 1.0, 2.0]
        res = await self.backend.dispatch_tool("play_composition", {
            "title": "Dry-Run Call & Response",
            "musical_notes_explanation": f"Answering your motif ({' '.join(notes)}) with a dotted cadence back to C5.",
            "notes": ans_notes,
            "beats": ans_beats,
        })
        return f"[dry-run] 已仿写并演奏回应乐句：{' '.join(ans_notes)} (T_beat={res['t_beat_s_used']}s)", [
            {"tool": "get_instrument_state", "args": {}, "result": st},
            {"tool": "play_composition", "args": {"notes": ans_notes, "beats": ans_beats}, "result": res},
        ]


async def interactive_repl(args: argparse.Namespace) -> None:
    listener = None
    if args.audio == "ws":
        from audio_listener import WebSocketNoteListener
        listener = WebSocketNoteListener(port=args.ws_port)
        listener.start()

    backend_mode = "dry-run" if args.dry_run else "rua-v3"
    backend = EchoInstrumentBackend(
        backend_mode=backend_mode,
        audio_listener=listener,
        use_interactive_play=args.interactive_play,
    )
    if args.human_melody:
        backend.set_human_melody(args.human_melody.split())

    agent = EchoMusicalAgent(backend, provider=args.provider, model=args.model)

    print("=" * 74)
    print(f"  ECHO 物理 AI 音乐共创 Agent | provider={args.provider} ({agent.model}) | mode={backend_mode}")
    print("  快捷命令:")
    print("    /vision [N]             腕部相机免 ArUco 扫盘定位 N 颗按键（默认 8）")
    print("    /scan                   逐键敲击听音标定音高映射")
    print("    /listen                 机械臂避让并听人手弹一段旋律")
    print("    /human C5 E5 G5 F5 E5   手动输入人弹旋律")
    print("    /play C5 D5 E5 F5 G5    直接测试弹奏一段音符")
    print("    /park | /state | /quit")
    print("  直接用中文/英文向 Echo 提即兴要求，例如：")
    print("    “仿写我刚才弹的旋律，接一段带附点律动的下句并收在 C5，直接弹出来！”")
    print("    “把它改成忧郁的小调变奏，节奏放缓再弹一遍！”")
    print("=" * 74)

    try:
        await backend.connect()
        if args.auto_vision and not args.dry_run:
            print("  [启动自动视觉扫描] 正在用腕部相机定位按键...", flush=True)
            vres = await backend.tool_locate_buttons_vision(expected_count=args.num_buttons)
            print(" ", json.dumps(vres, ensure_ascii=False))

        if args.once:
            print(f"\n你 > {args.once}", flush=True)
            reply = await agent.chat_turn(args.once)
            print(f"\nEcho > {reply}", flush=True)
            return

        while True:
            try:
                user_in = input("\n你 > ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not user_in:
                continue
            if user_in.lower() in ("/quit", "/exit", "quit", "exit"):
                break
            if user_in.startswith("/vision"):
                parts = user_in.split()
                n = int(parts[1]) if len(parts) > 1 else args.num_buttons
                res = await backend.tool_locate_buttons_vision(expected_count=n)
                print(json.dumps(res, indent=2, ensure_ascii=False))
                continue
            if user_in == "/scan":
                res = await backend.tool_scan_board()
                print(json.dumps(res, indent=2, ensure_ascii=False))
                continue
            if user_in == "/listen":
                res = await backend.tool_record_human_melody()
                print(json.dumps(res, indent=2, ensure_ascii=False))
                continue
            if user_in.startswith("/human "):
                ns = user_in[len("/human "):].strip().split()
                backend.set_human_melody(ns)
                print(f"  [已记录人弹旋律] {' '.join(ns)}")
                continue
            if user_in.startswith("/play "):
                ns = user_in[len("/play "):].strip().split()
                res = await backend.tool_play_composition("Quick Test", "Direct manual play", ns, [1.0] * len(ns))
                print(json.dumps(res, indent=2, ensure_ascii=False))
                continue
            if user_in == "/park":
                print(await backend.park_arm())
                continue
            if user_in == "/state":
                print(json.dumps(backend.tool_get_state(), indent=2, ensure_ascii=False))
                continue

            reply = await agent.chat_turn(user_in)
            print(f"\nEcho > {reply}")
    finally:
        await backend.close()
        if listener is not None:
            listener.stop()


def main() -> None:
    p = argparse.ArgumentParser(description="Echo Interactive Musical Co-Creator Agent (RUA v0.3.0 + OpenAI)")
    p.add_argument("--provider", choices=["openai", "deepseek", "dry-run"], default="openai")
    p.add_argument("--model", default=None, help="OpenAI model name (default: ECHO_OPENAI_MODEL or gpt-6.3-astra)")
    p.add_argument("--dry-run", action="store_true", help="Do not connect to real RUA arm")
    p.add_argument("--audio", choices=["none", "ws"], default="none", help="Use 'ws' for EchoMic_Bridge.html live mic")
    p.add_argument("--ws-port", type=int, default=8765)
    p.add_argument("--human-melody", default=None, help="Preload a human melody, e.g. 'C5 E5 G5 F5 E5 D5'")
    p.add_argument("--auto-vision", action="store_true", help="Run wrist-camera button localization immediately at startup")
    p.add_argument("--num-buttons", type=int, default=8, help="Expected number of buttons on the desk (default 8)")
    p.add_argument("--once", default=None, help="Run one prompt non-interactively and exit")
    p.add_argument("--interactive-play", action="store_true", help="Use experimental RUA --interactive streaming instead of monotonic jobs")
    args = p.parse_args()
    asyncio.run(interactive_repl(args))


if __name__ == "__main__":
    main()
