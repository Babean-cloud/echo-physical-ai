"""Open-ended Echo Instrument Tool Backend for Real SO-101 (RUA v0.3.0 + Zero-ArUco Wrist Vision) & Dry-Run.

Design Philosophy ("Thin Physical Safety Guardrails, Maximum LLM Musical Autonomy"):
- Exposes 7 composable physical, visual & musical primitives to OpenAI Responses API:
    1. get_instrument_state()       — current board map, detected button coordinates, human melody, kinematics
    2. locate_buttons_vision()      — zero-ArUco wrist-camera scan (solid-filled distanceTransform) to locate all buttons
    3. scan_board(slots?)           — press keys & listen via EchoMic_Bridge.html to identify/verify slot -> note map
    4. record_human_melody()        — park arm clear & listen live for human playing (notes + measured rhythm beats)
    5. play_composition(...)        — perform ANY LLM-composed 1-octave melody, rhythm, and tempo on the real SO-101!
    6. move_button(src, dst)        — cable-safe neck-grasp button relocation with reachability & collision guardrails
    7. park_arm()                   — move arm safely clear of the keyboard for human interaction
"""
from __future__ import annotations

import asyncio
import json
import math
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

THIS_DIR = Path(__file__).resolve().parent
ECHO_ROOT = THIS_DIR.parent
PROJ_ROOT = ECHO_ROOT.parent
MINIARM_BENCH = ECHO_ROOT / "miniarm_bench"
OUT_DIR = THIS_DIR / "out"
OUT_DIR.mkdir(parents=True, exist_ok=True)
WRIST_CALIB_PATH = OUT_DIR / "wrist_calib.json"

for _p in (str(MINIARM_BENCH), str(THIS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

NOTES_OCTAVE = ["C5", "D5", "E5", "F5", "G5", "A5", "B5", "C6"]
U_TARGET_MAP: dict[str, str] = {
    "1": "C5", "2": "D5", "3": "E5", "4": "F5",
    "5": "C6", "6": "B5", "7": "A5", "8": "G5",
}
SERPENTINE_ORDER = [1, 2, 3, 4, 8, 7, 6, 5]

# Nominal symmetric 2x4 grid centered directly in front of the real SO-101 arm (all inside ±85mm reachable zone!)
# Row 1 (near): x=152mm, y=[+84, +28, -28, -84] (left-to-right from audience/arm perspective)
# Row 2 (far):  x=210mm, y=[+84, +28, -28, -84]
# Temp pads 9 (Row 1) & 10 (Row 2): safe right/left wings if needed
DEFAULT_REAL_GRID_MM: np.ndarray = np.array([
    [152.0,  84.0],  # Slot 1
    [152.0,  28.0],  # Slot 2
    [152.0, -28.0],  # Slot 3
    [152.0, -84.0],  # Slot 4
    [210.0,  84.0],  # Slot 5
    [210.0,  28.0],  # Slot 6
    [210.0, -28.0],  # Slot 7
    [210.0, -84.0],  # Slot 8
    [135.0,   0.0],  # Temp 9 (front-center buffer if free)
    [225.0,   0.0],  # Temp 10 (far-center buffer if free)
], dtype=float)

# Real SO-101 TPU soft-gripper motion timing profile (for interactive streaming & job mode)
SO101_INTERACTIVE_PROFILE = {
    "same_key_repeat_min_s": 0.55,
    "adjacent_55mm_min_s": 0.75,
    "two_step_110mm_min_s": 0.95,
    "far_jump_min_s": 1.15,
}
SO101_JOB_PROFILE = {
    "same_key_repeat_min_s": 1.25,
    "adjacent_55mm_min_s": 1.55,
    "two_step_110mm_min_s": 1.80,
    "far_jump_min_s": 2.10,
}


def est_min_transit_s(s1: int, s2: int, prof: dict[str, float]) -> float:
    if s1 == s2:
        return float(prof["same_key_repeat_min_s"])
    r1, c1 = (s1 - 1) // 4, (s1 - 1) % 4
    r2, c2 = (s2 - 1) // 4, (s2 - 1) % 4
    dist = math.hypot(r1 - r2, c1 - c2)
    if dist <= 1.05:
        return float(prof["adjacent_55mm_min_s"])
    if dist <= 2.25:
        return float(prof["two_step_110mm_min_s"])
    return float(prof["far_jump_min_s"])


# =============================================================================
# Open-Ended Tool Schemas (OpenAI Responses API & Chat Completions)
# =============================================================================
TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "get_instrument_state",
        "description": (
            "Inspect the current 8-key physical Echo instrument: slot->note layout (slots 1..8, temp pads 9..10), "
            "live physical (x, y) button coordinates, last human melody (notes + rhythm beats), and arm speed profile."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "locate_buttons_vision",
        "description": (
            "Use the SO-101 wrist camera (zero ArUco, zero calibration paper) to visually scan the white desk, "
            "detect all physical blue/green buttons, and update their exact (x, y) millimeter positions even if someone bumped or moved them."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "expected_count": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 8,
                    "description": "How many buttons are on the desk (default 8).",
                },
                "refine": {
                    "type": "boolean",
                    "description": "If true, perform a quick 1-frame close-up refinement on each detected button (default true).",
                },
            },
            "required": [],
        },
    },
    {
        "name": "scan_board",
        "description": (
            "Physically press keys and listen to live microphone feedback (EchoMic_Bridge.html) to discover or verify "
            "which musical note (C5..C6) is sitting at each physical slot."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "slots": {
                    "type": "array",
                    "items": {"type": "integer", "minimum": 1, "maximum": 8},
                    "description": "Optional list of slots to probe. Omit to scan all currently occupied slots 1..8.",
                }
            },
            "required": [],
        },
    },
    {
        "name": "move_button",
        "description": (
            "Physically pick up ONE button by its skinny neck (Z_GRIP=26.8mm, gentle slow release) and relocate it to an empty slot on the SAME row. "
            "Use this to sort scrambled keys OR ergonomically rearrange keys for a new composition. "
            "Cable safety rule: Row 1 uses {1,2,3,4,9}; Row 2 uses {5,6,7,8,10}. Never cross rows."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "src_slot": {"type": "integer", "minimum": 1, "maximum": 10, "description": "Occupied source slot (1..10)."},
                "dst_slot": {"type": "integer", "minimum": 1, "maximum": 10, "description": "Currently empty destination slot on the same row."},
                "reason": {"type": "string", "description": "Brief musical/ergonomic reason."},
            },
            "required": ["src_slot", "dst_slot"],
        },
    },
    {
        "name": "play_composition",
        "description": (
            "Perform ANY original melody, variation, call-and-response answer, modal re-harmonization (e.g. A-minor / D-Dorian / G-Mixolydian on white keys), "
            "or rhythm transformation on the physical 8-key SO-101 instrument! "
            "All notes must be in C5..C6 and currently seated in slots 1..8."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short creative title for this performance or variation."},
                "musical_notes_explanation": {
                    "type": "string",
                    "description": "1-2 sentences explaining your musical idea (mode/harmony, motif transformation, rhythm feel) for the audience.",
                },
                "notes": {
                    "type": "array",
                    "items": {"type": "string", "enum": NOTES_OCTAVE},
                    "description": "Ordered sequence of 1-octave notes (C5..C6) to perform.",
                },
                "beats": {
                    "type": "array",
                    "items": {"type": "number", "minimum": 0.25, "maximum": 4.0},
                    "description": "Relative musical beat duration of each note (e.g. 1.0=quarter, 0.5=eighth, 1.5=dotted, 2.0=half). Same length as `notes`.",
                },
                "t_beat_s": {
                    "type": "number",
                    "description": "Optional desired seconds per 1.0 beat (e.g. 0.7..1.4). Clamped safely to physical arm limits while keeping exact rhythm ratios.",
                },
            },
            "required": ["title", "musical_notes_explanation", "notes", "beats"],
        },
    },
    {
        "name": "record_human_melody",
        "description": (
            "Park the arm safely out of the way and listen via microphone for the human to play a melody on the physical buttons, "
            "returning the heard notes and their measured relative rhythm beats."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "max_silence_s": {"type": "number", "description": "Stop listening after this many seconds of silence (default 3.0)."},
            },
            "required": [],
        },
    },
    {
        "name": "park_arm",
        "description": "Lift and park the SO-101 arm safely clear of the keyboard so a human can touch or play the buttons.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
]


def to_openai_responses_tools() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "name": t["name"],
            "description": t["description"],
            "parameters": t["parameters"],
        }
        for t in TOOL_SPECS
    ]


def to_chat_completions_tools() -> list[dict[str, Any]]:
    return [{"type": "function", "function": t} for t in TOOL_SPECS]


# =============================================================================
# Real RUA v0.3.0 CLI + Zero-ArUco Wrist Vision Hardware Driver
# =============================================================================
def _pose_obj(x: float, y: float, z: float, jaw_yaw_deg: float = 180.0) -> dict[str, Any]:
    return {
        "position_mm": [float(x), float(y), float(z)],
        "orientation": {"approach": [0.0, 0.0, -1.0], "jaw_yaw_degrees": float(jaw_yaw_deg)},
    }


def _step_pose(
    arm: str,
    x: float,
    y: float,
    z: float,
    grip: float | None = None,
    speed: float = 135.0,
    waypoints: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    a: dict[str, Any] = {
        "goal": _pose_obj(x, y, z),
        "max_joint_speed_degrees_per_second": float(speed),
    }
    if grip is not None:
        a["gripper_opening"] = float(grip)
    if waypoints:
        a["waypoints"] = waypoints
    return {"arms": {arm: a}}


def _step_grip(arm: str, grip: float, speed: float = 120.0) -> dict[str, Any]:
    return {"arms": {arm: {"gripper_opening": float(grip), "max_joint_speed_degrees_per_second": float(speed)}}}


def detect_buttons_solid_wrist(img: np.ndarray) -> list[dict[str, Any]]:
    """Solid-filled distanceTransform detector for standard blue+green & cyan buttons on white desk.
    Immune to LiveKit dynamic resolution switching (320x240 / 480x360 / 640x480), green-center holes,
    touching adjacent buttons, and bottom white-finger occlusion."""
    H, W = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    m_blue = cv2.inRange(hsv, np.array([80, 75, 35], np.uint8), np.array([135, 255, 255], np.uint8))
    m_green = cv2.inRange(hsv, np.array([35, 45, 25], np.uint8), np.array([80, 255, 255], np.uint8))
    mask = cv2.bitwise_or(m_blue, m_green)
    # Mask out bottom white TPU finger triangle (v > 0.67)
    mask[int(H * 0.67):, :] = 0
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(mask)
    for c in cnts:
        if cv2.contourArea(c) >= 40:
            cv2.drawContours(filled, [c], -1, 255, -1)
    dist = cv2.distanceTransform(filled, cv2.DIST_L2, 5)
    min_r = max(8.0, 0.065 * H)
    min_sep = max(18, int(0.18 * H))
    ks = min_sep | 1
    dil = cv2.dilate(dist, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ks, ks)))
    peaks = sorted(np.argwhere((dist == dil) & (dist >= min_r)), key=lambda rc: dist[rc[0], rc[1]], reverse=True)
    kept: list[tuple[int, int, float]] = []
    for r, c in peaks:
        if all(math.hypot(r - kr, c - kc) >= min_sep for kr, kc, _ in kept):
            kept.append((int(r), int(c), float(dist[r, c])))
    out = []
    for r, c, rad in kept:
        yy, xx = np.ogrid[:H, :W]
        circ = ((yy - r) ** 2 + (xx - c) ** 2) <= (rad * 0.95) ** 2
        ys, xs = np.nonzero((filled > 0) & circ)
        if len(xs) < 20:
            continue
        out.append({"u": np.array([xs.mean() / W, ys.mean() / H]), "rad_norm": rad / H})
    return out


class RealRuaV3Driver:
    """Drives the real Hackathon SO-101 arm + wrist camera via RUA v0.3.0 CLI."""

    def __init__(self, calib_path: Path = WRIST_CALIB_PATH, use_interactive_play: bool = True):
        cal = json.loads(calib_path.read_text()) if calib_path.exists() else {}
        self.arm: str = cal.get("arm", "host6-robot1-arm1")
        self.cam: str = cal.get("camera", "host6_arm10_wrist")
        self.u_star = np.array(cal.get("u_star_norm", [0.506, 0.4691]), dtype=float)
        self.W_u2x = np.array(cal.get("W_u2x_mm_per_norm", [[-260.9, 4.92], [4.19, 191.9]]), dtype=float)

        # Verified real-hardware Z, grip & hard-offset parameters (Dec 20 live tuning!)
        self.u_star_green_65 = np.array(cal.get("u_star_green_65", [0.4982, 0.5826]), dtype=float)
        self.W_u2x_65 = np.array(cal.get("W_u2x_65", [[-191.4, -12.1], [-11.5, 191.7]]), dtype=float)
        self.press_dx_mm: float = 9.0       # Default press DX (mm)
        self.grasp_dx_mm: float = 3.0       # Default grasp DX (mm)
        # Explicit per-slot hardware X compensation tables (measured live on host6-robot10, mm):
        self.slot_press_dx_mm: dict[int, float] = {
            1: 9.0, 2: 10.0, 3: 12.0, 4: 11.0,
            5: 11.0, 6: 11.0, 7: 4.0, 8: 5.0,
            9: 9.0, 10: 11.0,
        }
        self.slot_grasp_dx_mm: dict[int, float] = {
            1: 3.0, 2: 3.0, 3: 3.0, 4: 3.0,
            5: 3.0, 6: 1.0, 7: -2.0, 8: 0.0,
            9: 3.0, 10: 1.0,
        }
        self.z_press_base: float = float(cal.get("z_press_mm", 17.5))
        self.z_hover_mm: float = 48.0
        self.z_grip_base: float = 26.2      # Flat pure-neck grasp across both Row 1 & Row 2
        self.z_place_offset: float = 4.5    # Open 4.5mm above tabletop so button drops straight down with ZERO finger drag!
        self.sag_slope: float = 0.0         # Flat Z (no over-lifting Row 2 into empty air!)
        self.open_release: float = 0.36     # Small crisp release opening -> arm lifts away immediately
        self.speed_fast: float = 143.0
        self.speed_release: float = 100.0   # Fast crisp mid-air release (no table friction!)
        self.use_interactive_play: bool = False
        self._rua_bin: str = str(Path.home() / ".local" / "bin" / "rua")
        if not Path(self._rua_bin).exists():
            self._rua_bin = "rua"

    def z_press(self, x: float, y: float) -> float:
        return self.z_press_base + self.sag_slope * (math.hypot(x, y) - 175.0)

    def z_grip(self, x: float, y: float) -> float:
        return self.z_grip_base + self.sag_slope * (math.hypot(x, y) - 175.0)

    def rua_sync(self, *args: str, stdin_obj: dict | None = None, retries: int = 5) -> dict[str, Any] | None:
        inp = json.dumps(stdin_obj) if stdin_obj is not None else None
        for k in range(retries):
            r = subprocess.run([self._rua_bin, *args], input=inp, text=True, capture_output=True)
            if r.returncode == 0:
                return json.loads(r.stdout) if r.stdout.strip() else {}
            err = (r.stderr or r.stdout).strip()
            # If a job was ALREADY submitted and only status polling hit 429, wait on job_run_id instead of re-submitting!
            try:
                err_obj = json.loads(err)
                jrid = err_obj.get("error", {}).get("job_run_id")
            except Exception:
                jrid = None
            if jrid:
                print(f"  [rua job {jrid[:8]} already running; polling gently...]", flush=True)
                for poll_i in range(20):
                    time.sleep(3.0)
                    ri = subprocess.run([self._rua_bin, "job", "inspect", jrid], text=True, capture_output=True)
                    if ri.returncode == 0 and ri.stdout.strip():
                        rec = json.loads(ri.stdout)
                        st = str(rec.get("phase", {}).get("state") or rec.get("status") or "").lower()
                        if st in ("completed", "succeeded"):
                            return rec
                        if st and st not in ("pending", "queued", "running", "in_progress", "executing", "active", "starting"):
                            print(f"  [rua job {jrid[:8]} ended: state={st}]", flush=True)
                            return None
                    else:
                        if poll_i % 2 == 0:
                            print(f"  [rua poll {poll_i+1} waiting (429/net)...]", flush=True)
                        time.sleep(2.0)
                return None
            if "Connect to the robot first" in err:
                subprocess.run([self._rua_bin, "connect"], capture_output=True, text=True)
            wait_s = 2.0 * (k + 1) if ("429" in err or "busy" in err.lower()) else 0.8
            print(f"  [rua retry {k+1}/{retries}] {err[:180]} (wait {wait_s:.1f}s)", flush=True)
            time.sleep(wait_s)
        return None

    async def rua(self, *args: str, stdin_obj: dict | None = None, retries: int = 3) -> dict[str, Any] | None:
        return await asyncio.to_thread(self.rua_sync, *args, stdin_obj=stdin_obj, retries=retries)

    async def run_steps(self, steps: list[dict[str, Any]], purpose: str) -> dict[str, Any] | None:
        return await self.rua("job", "run", "-", "--purpose", purpose, stdin_obj={"steps": steps})

    async def preview_reachable(self, x: float, y: float, z: float, max_err_mm: float = 3.5) -> tuple[bool, float]:
        res = await self.rua("preview-pose", "-", stdin_obj={
            "arm": self.arm,
            "poses": [{"label": "chk", "pose": _pose_obj(x, y, z)}],
        })
        if not res:
            return False, 999.0
        out = res["results"][0]["answer"]["projection"]["outcome"]
        err = float(out.get("position_error_mm") or 0.0)
        return bool(out.get("within_tolerance")) and err <= max_err_mm, err

    async def snap_fresh(self, name: str, settle_s: float = 0.65) -> np.ndarray | None:
        await asyncio.sleep(settle_s)
        p = OUT_DIR / name
        res = await self.rua("camera", "snapshot", "--out", str(p), self.cam)
        if res is None:
            return None
        return cv2.imread(str(p))

    async def connect(self) -> None:
        # Lightweight connect: skip extra HTTP calls if already connected & holding (avoids RUA Cloud 429)
        st = await self.rua("state")
        if st is None:
            await self.rua("connect")
            st = await self.rua("state")
        if st and st.get("arms"):
            mode = st["arms"][0].get("mode")
            if mode == "disabled":
                await self.rua("enable", self.arm)
            elif mode == "faulted":
                await self.rua("clear-fault", self.arm)
                await self.rua("enable", self.arm)

    async def park(self) -> bool:
        res = await self.run_steps([
            _step_pose(self.arm, 145.0, 92.0, 95.0, grip=0.0, speed=120.0,
                       waypoints=[{"at": _pose_obj(165.0, 45.0, 95.0)}]),
        ], "echo:park_clear")
        return res is not None

    @staticmethod
    def detect_green_centers(img: np.ndarray, mask_fingers: bool = True) -> list[dict[str, Any]]:
        """Fast direct Ø14mm green top-cylinder detector — zero blue-base parallax, never merges buttons."""
        H, W = img.shape[:2]
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        gmask = cv2.inRange(hsv, np.array([38, 50, 35], np.uint8), np.array([86, 255, 255], np.uint8))
        if mask_fingers:
            gmask[int(H * 0.72):, :] = 0
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        gmask = cv2.morphologyEx(gmask, cv2.MORPH_OPEN, k)
        gmask = cv2.morphologyEx(gmask, cv2.MORPH_CLOSE, k)
        cnts, _ = cv2.findContours(gmask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        out = []
        for c in cnts:
            area = cv2.contourArea(c)
            na = area / float(W * H)
            if not (0.0007 <= na <= 0.03):
                continue
            M = cv2.moments(c)
            if M["m00"] <= 0:
                continue
            out.append({"u": np.array([M["m10"] / M["m00"] / W, M["m01"] / M["m00"] / H]), "area": float(area)})
        return out

    async def locate_all_buttons(self, expected_count: int = 8, refine: bool = False) -> list[np.ndarray]:
        """Fast low-API-call green-center wrist scan (covers y=±145mm, x=105..265mm in ~10-15s, zero 429!)."""
        # Known-reachable tiles ordered for fastest full 8-button coverage (no redundant preview-pose calls!)
        tiles = [
            (175.0,  62.0, 90.0, 1.00),
            (175.0, -62.0, 90.0, 1.00),
            (190.0, 102.0, 75.0, 0.87),
            (190.0,-102.0, 75.0, 0.87),
            (150.0,  45.0, 75.0, 0.87),
            (150.0, -45.0, 75.0, 0.87),
            (158.0,  95.0, 65.0, 0.78),
            (158.0, -95.0, 65.0, 0.78),
        ]
        u_star_g = np.array([0.495, 0.525])
        clusters: list[list[np.ndarray]] = []
        for idx, (sx, sy, sz, wscale) in enumerate(tiles):
            res = await self.run_steps([_step_pose(self.arm, sx, sy, sz, grip=0.0, speed=self.speed_fast)], f"echo:vscan_{idx}")
            if res is None:
                continue
            im = await self.snap_fresh(f"vscan_tile_{idx}.jpg", settle_s=0.38)
            if im is None:
                continue
            for d in self.detect_green_centers(im, mask_fingers=True):
                xy = np.array([sx, sy]) - ((d["u"] - u_star_g) @ (self.W_u2x * wscale))
                if 100.0 <= xy[0] <= 265.0 and -150.0 <= xy[1] <= 150.0:
                    matched = False
                    for cl in clusters:
                        if np.linalg.norm(xy - np.mean(cl, axis=0)) <= 36.0:
                            cl.append(xy)
                            matched = True
                            break
                    if not matched:
                        clusters.append([xy])
            if len(clusters) >= expected_count and idx >= 1:
                break
        pts: list[np.ndarray] = [np.mean(cl, axis=0) for cl in clusters]

        if refine and pts:
            # Visit buttons in fast serpentine spatial order to minimize arm transit time!
            pts.sort(key=lambda p: (0 if p[0] < 195.0 else 1, -p[1] if p[0] < 195.0 else p[1]))
            refined: list[np.ndarray] = []
            for idx, p in enumerate(pts):
                px = float(np.clip(p[0], 130.0, 236.0))
                py = float(np.clip(p[1], -108.0, 108.0))
                if math.hypot(px, py) <= 246.0:
                    res_r = await self.run_steps([_step_pose(self.arm, px, py, 65.0, grip=0.0, speed=self.speed_fast)], f"echo:vref_{idx}")
                    if res_r is not None:
                        im = await self.snap_fresh(f"vref_{idx}.jpg", settle_s=0.45)
                        if im is not None:
                            ds = self.detect_green_centers(im, mask_fingers=False)
                            if ds:
                                best = min(ds, key=lambda d: float(np.linalg.norm(d["u"] - self.u_star_green_65)))
                                delta = -((best["u"] - self.u_star_green_65) @ self.W_u2x_65)
                                if float(np.linalg.norm(delta)) < 30.0:
                                    p = np.array([px, py]) + delta
                refined.append(p)
            # Deduplicate (>36mm)
            uniq: list[np.ndarray] = []
            for p in refined:
                if all(np.linalg.norm(p - q) > 36.0 for q in uniq):
                    uniq.append(p)
            pts = uniq
        return pts

    def press_x_for(self, raw_x: float, slot: int | None = None) -> float:
        dx = self.slot_press_dx_mm.get(slot, self.press_dx_mm) if slot is not None else self.press_dx_mm
        return raw_x + dx

    def grasp_x_for(self, raw_x: float, slot: int | None = None) -> float:
        dx = self.slot_grasp_dx_mm.get(slot, self.grasp_dx_mm) if slot is not None else self.grasp_dx_mm
        return raw_x + dx

    async def press_single(self, x: float, y: float, purpose: str = "echo:tap", slot: int | None = None) -> bool:
        px = self.press_x_for(x, slot=slot)
        zp = self.z_press(px, y)
        res = await self.run_steps([
            _step_pose(self.arm, px, y, zp, grip=0.0, speed=self.speed_fast,
                       waypoints=[{"at": _pose_obj(px, y, self.z_hover_mm)}]),
            _step_pose(self.arm, px, y, self.z_hover_mm, grip=0.0, speed=self.speed_fast),
        ], purpose)
        return res is not None

    def _play_interactive_sync(self, xy_list: list[tuple[float, float]], onsets_s: list[float]) -> tuple[bool, str]:
        """Stream real-time poses via `rua job run --interactive` for crisp ~0.6-0.9s/beat musical rhythm!"""
        proc = subprocess.Popen(
            [self._rua_bin, "job", "run", "--interactive", "--arm", self.arm],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        q = {"kind": "quaternion", "quaternion": [0.0, 1.0, 0.0, 0.0]}

        def send(pos_mm: tuple[float, float, float]) -> None:
            msg = {"position": [pos_mm[0] / 1000.0, pos_mm[1] / 1000.0, pos_mm[2] / 1000.0], "orientation": q}
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()

        # Wait briefly for interactive job ready message on stderr or start streaming after initial pre-position
        t_lead = 0.24   # command downward press 240ms before target beat
        t_hold = 0.22   # hold bottom 220ms for crisp switch click
        t0 = time.monotonic() + 0.50
        try:
            # Pre-position above first key
            send((xy_list[0][0], xy_list[0][1], self.z_hover_mm))
            for idx, (x, y) in enumerate(xy_list):
                zp = self.z_press(x, y)
                # Hover above key early
                if idx > 0:
                    t_move = t0 + onsets_s[idx] - t_lead - 0.25
                    dt = t_move - time.monotonic()
                    if dt > 0:
                        time.sleep(dt)
                    send((x, y, self.z_hover_mm))
                # Press down on beat
                dt = (t0 + onsets_s[idx] - t_lead) - time.monotonic()
                if dt > 0:
                    time.sleep(dt)
                send((x, y, zp))
                # Release up
                time.sleep(t_hold)
                send((x, y, self.z_hover_mm))
            time.sleep(0.30)
            proc.stdin.write("finish\n")
            proc.stdin.flush()
        except BrokenPipeError:
            pass
        out, err = proc.communicate(timeout=20)
        ok = (proc.returncode == 0)
        return ok, (err or out)[:240]

    async def play_melody(
        self,
        xy_list: list[tuple[float, float]],
        onsets_s: list[float],
        title: str,
        slot_list: list[int] | None = None,
        end_park: bool = False,
    ) -> tuple[bool, str]:
        """Play a full melody in ONE fast zero-reversal RUA job (no redundant preview-pose calls -> zero 429!)."""
        steps: list[dict[str, Any]] = []
        prev_xy: tuple[float, float] | None = None
        for idx, (raw_x, y) in enumerate(xy_list):
            sl = slot_list[idx] if (slot_list is not None and idx < len(slot_list)) else None
            x = self.press_x_for(raw_x, slot=sl)
            # Soft radial reach guard without extra preview-pose HTTP round-trip
            r = math.hypot(x, y)
            if r > 256.0:
                x = raw_x + min(self.slot_press_dx_mm.get(sl, self.press_dx_mm) if sl else self.press_dx_mm, 4.0)
            zp = self.z_press(x, y)
            if prev_xy is None:
                steps.append(_step_pose(self.arm, x, y, self.z_hover_mm, grip=0.0, speed=self.speed_fast))
            elif math.hypot(x - prev_xy[0], y - prev_xy[1]) < 3.0:
                steps.append(_step_pose(self.arm, x, y, self.z_hover_mm, grip=0.0, speed=self.speed_fast))
            else:
                steps.append(_step_pose(
                    self.arm, x, y, self.z_hover_mm, grip=0.0, speed=self.speed_fast,
                    waypoints=[{"at": _pose_obj(prev_xy[0], prev_xy[1], self.z_hover_mm)}],
                ))
            steps.append(_step_pose(self.arm, x, y, zp, grip=0.0, speed=self.speed_fast))
            prev_xy = (x, y)
        if end_park:
            steps.append(_step_pose(
                self.arm, 145.0, 92.0, 95.0, grip=0.0, speed=self.speed_fast,
                waypoints=[{"at": _pose_obj(prev_xy[0], prev_xy[1], 68.0)}],
            ))
        else:
            steps.append(_step_pose(self.arm, prev_xy[0], prev_xy[1], 65.0, grip=0.0, speed=self.speed_fast))
        res = await self.run_steps(steps, f"echo:play_{title[:24]}")
        return res is not None, "monotonic_job"

    async def move_button_xy(
        self,
        src_xy: tuple[float, float],
        dst_xy: tuple[float, float],
        tag: str,
        src_slot: int | None = None,
        dst_slot: int | None = None,
    ) -> dict[str, Any]:
        """Neck-only grasp (per-slot hardware X comp) + 4.5mm drop release + reachability guard + auto angle verify."""
        sx, sy = self.grasp_x_for(float(src_xy[0]), slot=src_slot), float(src_xy[1])
        dx, dy = self.grasp_x_for(float(dst_xy[0]), slot=dst_slot), float(dst_xy[1])
        zg = self.z_grip(sx, sy)
        zp = self.z_grip(dx, dy) + self.z_place_offset

        ok_s, err_s = await self.preview_reachable(sx, sy, zg)
        ok_d, err_d = await self.preview_reachable(dx, dy, zp)
        ok_sh, err_sh = await self.preview_reachable(sx, sy, 70.0)
        ok_dh, err_dh = await self.preview_reachable(dx, dy, 70.0)
        if not (ok_s and ok_d and ok_sh and ok_dh):
            return {"ok": False, "error": f"Reachability guard blocked move: src={err_s:.1f}/{err_sh:.1f}mm, dst={err_d:.1f}/{err_dh:.1f}mm"}

        # Quick 1-frame visual center check on src before grasping (only if z=90 reachable!)
        ok_src_obs, _ = await self.preview_reachable(sx, sy, 90.0, max_err_mm=3.0)
        if ok_src_obs:
            await self.run_steps([_step_pose(self.arm, sx, sy, 90.0, grip=0.0, speed=self.speed_fast)], f"echo:mv_chk_{tag}")
            im = await self.snap_fresh(f"mv_chk_{tag}.jpg", settle_s=0.65)
            if im is not None:
                ds = detect_buttons_solid_wrist(im)
                if ds:
                    best = min(ds, key=lambda d: float(np.linalg.norm(d["u"] - self.u_star)))
                    delta = -((best["u"] - self.u_star) @ self.W_u2x)
                    if float(np.linalg.norm(delta)) < 20.0:
                        sx, sy = sx + float(delta[0]), sy + float(delta[1])
                        zg = self.z_grip(sx, sy)

        # Grasp with automatic angle verify & 1 gentle retry (-2.0 mm) if shallow
        z_try = zg
        grabbed = False
        g_deg = -99.0
        for att in range(2):
            if att == 0:
                steps_g = [
                    _step_pose(self.arm, sx, sy, z_try, grip=self.open_release, speed=self.speed_fast,
                               waypoints=[{"at": _pose_obj(sx, sy, 68.0), "gripper_opening": self.open_release}]),
                    _step_grip(self.arm, 0.0, speed=110.0),
                ]
            else:
                steps_g = [
                    _step_pose(self.arm, sx, sy, z_try, grip=self.open_release, speed=90.0),
                    _step_grip(self.arm, 0.0, speed=110.0),
                ]
            res_g = await self.run_steps(steps_g, f"echo:mv_pick_{tag}_{att}")
            if not res_g:
                return {"ok": False, "error": "RUA grasp job failed"}
            g_deg = float(res_g["steps"][1][0]["record"].get("completion", {}).get("gripper", {}).get("measured_angle_degrees", -99.0))
            if g_deg >= 0.8:
                grabbed = True
                break
            z_try -= 2.0

        if not grabbed:
            await self.run_steps([_step_pose(self.arm, sx, sy, 75.0, grip=self.open_release, speed=self.speed_fast)], "echo:mv_abort")
            return {"ok": False, "error": f"Grasp angle too shallow ({g_deg:.1f} deg); button not lifted."}

        # Smooth carry -> place -> crisp mid-air gravity-drop release -> vertical lift!
        res_p = await self.run_steps([
            _step_pose(self.arm, dx, dy, 56.0, speed=115.0,
                       waypoints=[{"at": _pose_obj(sx, sy, 56.0)}]),
            _step_pose(self.arm, dx, dy, zp, speed=115.0),
            _step_grip(self.arm, self.open_release, speed=self.speed_release),
            _step_pose(self.arm, dx, dy, 56.0, grip=self.open_release, speed=self.speed_fast),
            _step_grip(self.arm, 0.0, speed=120.0),
        ], f"echo:mv_place_{tag}")
        if not res_p:
            return {"ok": False, "error": "RUA carry/place job failed"}

        # Refresh actual landed (x, y) if (dx, dy, 90) is reachable, else keep target [dx, dy]
        landed_xy = [dx, dy]
        ok_obs, _ = await self.preview_reachable(dx, dy, 90.0, max_err_mm=3.0)
        if ok_obs:
            await self.run_steps([_step_pose(self.arm, dx, dy, 90.0, grip=0.0, speed=self.speed_fast)], f"echo:mv_verify_{tag}")
            im2 = await self.snap_fresh(f"mv_land_{tag}.jpg", settle_s=0.65)
            if im2 is not None:
                ds2 = detect_buttons_solid_wrist(im2)
                if ds2:
                    best2 = min(ds2, key=lambda d: float(np.linalg.norm(d["u"] - self.u_star)))
                    delta2 = -((best2["u"] - self.u_star) @ self.W_u2x)
                    if float(np.linalg.norm(delta2)) < 25.0:
                        landed_xy = [round(dx + float(delta2[0]), 1), round(dy + float(delta2[1]), 1)]
        return {"ok": True, "grasp_angle_deg": round(g_deg, 1), "landed_xy": landed_xy}


# =============================================================================
# Unified Echo Instrument Controller (Real RUA v0.3.0 + Dry-Run)
# =============================================================================
@dataclass
class HumanMelody:
    notes: list[str]
    beats: list[float]
    raw_ioi_s: list[float] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


class EchoInstrumentBackend:
    """Executes open-ended LLM tool calls on the real RUA v0.3.0 SO-101 arm or offline dry-run."""

    def __init__(
        self,
        backend_mode: str = "rua-v3",
        initial_map: dict[str, str] | None = None,
        audio_listener=None,
        use_interactive_play: bool = False,
    ):
        self.backend_mode = backend_mode
        self.dry_run = (backend_mode == "dry-run")
        self.listener = audio_listener

        base_map = dict(initial_map or U_TARGET_MAP)
        self.occ: dict[int, str | None] = {i: base_map.get(str(i)) for i in range(1, 9)}
        self.occ[9] = None
        self.occ[10] = None

        self.xy: np.ndarray = DEFAULT_REAL_GRID_MM.copy()
        live_xy_file = OUT_DIR / "live_board_xy.json"
        if live_xy_file.is_file():
            try:
                saved_xy = json.loads(live_xy_file.read_text())
                for k, v in saved_xy.items():
                    idx = int(k) - 1
                    if 0 <= idx < 8:
                        self.xy[idx] = np.array([float(v[0]), float(v[1])], dtype=float)
            except Exception:
                pass
        self.last_human_melody: HumanMelody | None = None
        self.history: list[dict[str, Any]] = []
        self.driver: RealRuaV3Driver | None = None if self.dry_run else RealRuaV3Driver(use_interactive_play=use_interactive_play)

    async def connect(self) -> None:
        if self.driver is not None:
            await self.driver.connect()

    async def close(self) -> None:
        if self.driver is not None:
            try:
                await self.driver.park()
            except Exception:
                pass

    def set_human_melody(self, notes: list[str], beats: list[float] | None = None) -> None:
        clean_notes = [n.strip().upper() for n in notes]
        clean_beats = [float(b) for b in beats] if beats else [1.0] * len(clean_notes)
        self.last_human_melody = HumanMelody(notes=clean_notes, beats=clean_beats)

    def _motion_profile(self) -> dict[str, float]:
        if self.driver is not None and self.driver.use_interactive_play:
            return SO101_INTERACTIVE_PROFILE
        return SO101_JOB_PROFILE

    async def dispatch_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "get_instrument_state":
            return self.tool_get_state()
        if name == "locate_buttons_vision":
            return await self.tool_locate_buttons_vision(
                expected_count=int(args.get("expected_count", 8)),
                refine=bool(args.get("refine", True)),
            )
        if name == "scan_board":
            return await self.tool_scan_board(args.get("slots"))
        if name == "move_button":
            return await self.tool_move_button(int(args["src_slot"]), int(args["dst_slot"]), args.get("reason", ""))
        if name == "play_composition":
            return await self.tool_play_composition(
                title=str(args["title"]),
                explanation=str(args.get("musical_notes_explanation", "")),
                notes=list(args["notes"]),
                beats=[float(b) for b in args["beats"]],
                t_beat_s=float(args["t_beat_s"]) if args.get("t_beat_s") is not None else None,
            )
        if name == "record_human_melody":
            return await self.tool_record_human_melody(float(args.get("max_silence_s", 3.0)))
        if name == "park_arm":
            return await self.park_arm()
        return {"ok": False, "error": f"Unknown tool: {name}"}

    def tool_get_state(self) -> dict[str, Any]:
        board_8 = {str(i): self.occ[i] for i in range(1, 9)}
        coords_8 = {str(i): [round(float(self.xy[i - 1, 0]), 1), round(float(self.xy[i - 1, 1]), 1)] for i in range(1, 9)}
        hm = None
        if self.last_human_melody is not None:
            hm = {"notes": self.last_human_melody.notes, "beats": self.last_human_melody.beats}
        return {
            "ok": True,
            "mode": self.backend_mode,
            "available_notes": NOTES_OCTAVE,
            "board_slots_1_to_8": board_8,
            "slot_xy_mm": coords_8,
            "temp_pads_9_10": {"9": self.occ[9], "10": self.occ[10]},
            "layout_note": "Row 1 (near): slots 1..4 + temp 9. Row 2 (far): slots 5..8 + temp 10. All inside reachable ±85mm zone.",
            "motion_profile_s": self._motion_profile(),
            "last_human_melody": hm,
        }

    async def park_arm(self) -> dict[str, Any]:
        if self.driver is not None:
            ok = await self.driver.park()
            return {"ok": ok, "status": "parked_clear_for_human"}
        return {"ok": True, "status": "parked_clear_for_human (dry_run)"}

    async def tool_locate_buttons_vision(self, expected_count: int = 8, refine: bool = False) -> dict[str, Any]:
        if self.driver is None:
            return {"ok": True, "mode": "dry_run", "detected": expected_count, "slot_xy_mm": self.tool_get_state()["slot_xy_mm"]}
        pts = await self.driver.locate_all_buttons(expected_count=expected_count, refine=refine)
        if not pts:
            return {"ok": False, "error": "No blue/green buttons detected by wrist camera."}
        # Organize detected buttons into Row 1 (smaller X, near) and Row 2 (larger X, far), left-to-right (+Y to -Y)
        pts_arr = np.array(pts)
        if len(pts) <= 4:
            # Single row -> assign slots 1..len(pts) sorted +Y to -Y
            ordered = sorted(pts, key=lambda p: -p[1])
            for idx, p in enumerate(ordered):
                self.xy[idx] = p
            assigned = {str(i + 1): [round(float(p[0]), 1), round(float(p[1]), 1)] for i, p in enumerate(ordered)}
        else:
            x_split = 0.5 * (float(pts_arr[:, 0].min()) + float(pts_arr[:, 0].max()))
            row1 = sorted([p for p in pts if p[0] <= x_split], key=lambda p: -p[1])[:4]
            row2 = sorted([p for p in pts if p[0] > x_split], key=lambda p: -p[1])[:4]
            assigned = {}
            for idx, p in enumerate(row1):
                self.xy[idx] = p
                assigned[str(idx + 1)] = [round(float(p[0]), 1), round(float(p[1]), 1)]
            for idx, p in enumerate(row2):
                self.xy[4 + idx] = p
                assigned[str(5 + idx)] = [round(float(p[0]), 1), round(float(p[1]), 1)]
        try:
            (OUT_DIR / "live_board_xy.json").write_text(json.dumps(assigned, indent=2))
        except Exception:
            pass
        return {"ok": True, "detected_count": len(pts), "updated_slot_xy_mm": assigned}

    async def tool_record_human_melody(self, max_silence_s: float = 2.5, skip_park: bool = False) -> dict[str, Any]:
        if not skip_park:
            await self.park_arm()
        if self.listener is not None:
            self.listener.flush()
            heard_notes: list[str] = []
            heard_ts: list[float] = []
            print(f"  [听人弹奏] 请在物理琴键上弹一段旋律（停顿 {max_silence_s:.1f}s 自动结束）...", flush=True)
            while True:
                to = 20.0 if not heard_notes else max_silence_s
                ev = await asyncio.to_thread(self.listener.wait_for_note, to)
                if ev is None:
                    break
                heard_notes.append(ev.note)
                heard_ts.append(ev.ts_wall)
                print(f"    听到: {ev.note} (+{ev.margin_db:.0f} dB)", flush=True)
            if heard_notes:
                iois = [round(heard_ts[i + 1] - heard_ts[i], 3) for i in range(len(heard_ts) - 1)]
                med = float(np.median(iois)) if iois else 0.6
                beats = [max(0.5, round((dt / max(med, 0.15)) * 2.0) / 2.0) for dt in iois] + [1.0]
                self.last_human_melody = HumanMelody(notes=heard_notes, beats=beats, raw_ioi_s=iois)
                return {"ok": True, "notes": heard_notes, "beats": beats, "raw_ioi_s": iois}
            return {"ok": False, "error": "No notes heard before timeout."}
        if self.last_human_melody is not None:
            return {"ok": True, "source": "preloaded_human_melody", "notes": self.last_human_melody.notes, "beats": self.last_human_melody.beats}
        return {"ok": False, "error": "No live mic attached and no human melody loaded yet."}

    async def tool_scan_board(self, slots: list[int] | None = None, end_park: bool = False) -> dict[str, Any]:
        seq = [int(s) for s in slots] if slots else [s for s in SERPENTINE_ORDER if self.occ[s] is not None]
        for s in seq:
            if s < 1 or s > 8:
                return {"ok": False, "error": f"Slot {s} out of range 1..8"}
        if self.driver is None:
            return {"ok": True, "scanned": {str(s): self.occ[s] for s in seq}, "mode": "dry_run"}

        # Single smooth 1-job U-shape scan (avoids 8x HTTP 429 burst!) while collecting live mic notes
        if self.listener is not None:
            self.listener.flush()
        xy_seq = [(float(self.xy[s - 1, 0]), float(self.xy[s - 1, 1])) for s in seq]
        ok, _ = await self.driver.play_melody(
            xy_seq, [i * 1.0 for i in range(len(seq))], title="scan_board", slot_list=seq, end_park=end_park
        )
        if not ok:
            return {"ok": False, "error": "Single-job board scan failed"}
        heard: list[str] = []
        if self.listener is not None:
            await asyncio.sleep(0.4)
            while True:
                ev = self.listener.wait_for_note(0.05)
                if ev is None:
                    break
                heard.append(ev.note)
        discovered: dict[str, str] = {}
        if len(heard) == len(seq):
            for s, n in zip(seq, heard):
                self.occ[s] = n
                discovered[str(s)] = n
        else:
            for s in seq:
                discovered[str(s)] = self.occ[s] or "UNKNOWN"
        return {
            "ok": True,
            "heard_notes_raw": heard,
            "matched_exact_count": (len(heard) == len(seq)),
            "scanned": discovered,
            "full_board": {str(i): self.occ[i] for i in range(1, 9)},
        }

    async def tool_move_button(self, src_slot: int, dst_slot: int, reason: str = "") -> dict[str, Any]:
        row1 = {1, 2, 3, 4, 9}
        row2 = {5, 6, 7, 8, 10}
        if not ((src_slot in row1 and dst_slot in row1) or (src_slot in row2 and dst_slot in row2)):
            return {"ok": False, "error": f"CABLE SAFETY REJECTED: Cannot cross rows ({src_slot} -> {dst_slot})."}
        if src_slot == dst_slot:
            return {"ok": False, "error": "src_slot and dst_slot are identical."}
        if self.occ.get(src_slot) is None:
            return {"ok": False, "error": f"Source slot {src_slot} is empty!"}
        if self.occ.get(dst_slot) is not None:
            return {"ok": False, "error": f"Destination slot {dst_slot} is occupied by {self.occ[dst_slot]}!"}

        # Collision guardrail: ensure destination is >= 52mm away from all OTHER occupied buttons
        dst_xy = self.xy[dst_slot - 1]
        for other_s, other_note in self.occ.items():
            if other_note is not None and other_s != src_slot:
                d_mm = float(np.linalg.norm(dst_xy - self.xy[other_s - 1]))
                if d_mm < 52.0:
                    return {"ok": False, "error": f"COLLISION GUARD: dst slot {dst_slot} is only {d_mm:.1f}mm from occupied slot {other_s} ({other_note})."}

        note = self.occ[src_slot]
        if self.driver is not None:
            src_xy = (float(self.xy[src_slot - 1, 0]), float(self.xy[src_slot - 1, 1]))
            res = await self.driver.move_button_xy(
                src_xy, (float(dst_xy[0]), float(dst_xy[1])), tag=f"{src_slot}to{dst_slot}",
                src_slot=src_slot, dst_slot=dst_slot,
            )
            if not res.get("ok"):
                return res
            if "landed_xy" in res:
                self.xy[dst_slot - 1] = np.array(res["landed_xy"], dtype=float)

        self.occ[dst_slot] = note
        self.occ[src_slot] = None
        self.history.append({"tool": "move_button", "src": src_slot, "dst": dst_slot, "note": note, "reason": reason})
        return {
            "ok": True,
            "moved": f"slot {src_slot} -> slot {dst_slot} ({note})",
            "board_slots_1_to_8": {str(i): self.occ[i] for i in range(1, 9)},
            "temp_pads_9_10": {"9": self.occ[9], "10": self.occ[10]},
        }

    async def tool_play_composition(
        self,
        title: str,
        explanation: str,
        notes: list[str],
        beats: list[float],
        t_beat_s: float | None = None,
    ) -> dict[str, Any]:
        if not notes or len(notes) != len(beats):
            return {"ok": False, "error": "`notes` and `beats` must be non-empty lists of identical length."}
        if len(notes) > 32:
            return {"ok": False, "error": "Please keep each performance <= 32 notes."}

        note_to_slot = {self.occ[i]: i for i in range(1, 9) if self.occ[i] is not None}
        slots: list[int] = []
        for n in notes:
            nu = n.upper().strip()
            if nu not in note_to_slot:
                return {"ok": False, "error": f"Note {nu} is not seated in slots 1..8 (board: {note_to_slot})."}
            slots.append(note_to_slot[nu])

        prof = self._motion_profile()
        min_req = (
            max(est_min_transit_s(slots[i], slots[i + 1], prof) / max(0.25, beats[i]) for i in range(len(slots) - 1))
            if len(slots) >= 2 else prof["same_key_repeat_min_s"]
        )
        req_tb = float(t_beat_s) if t_beat_s is not None else round(min_req + 0.08, 2)
        used_tb = round(max(req_tb, min_req + 0.05), 2)
        clamped = (used_tb > req_tb + 0.01)

        onsets = [0.0]
        for i in range(len(slots) - 1):
            onsets.append(round(onsets[-1] + beats[i] * used_tb, 3))

        print(f"\n  ♪ [{title}] ({len(notes)} 音, T_beat={used_tb:.2f}s) — {explanation}", flush=True)
        print(f"    notes={notes} | beats={beats} | slots={slots}", flush=True)

        if self.driver is None:
            return {
                "ok": True, "title": title, "notes_played": len(notes),
                "t_beat_s_used": used_tb, "tempo_clamped_for_physics": clamped,
                "target_onset_s": onsets, "mode": "dry_run",
            }

        xy_list = [(float(self.xy[s - 1, 0]), float(self.xy[s - 1, 1])) for s in slots]
        t0 = time.monotonic()
        ok, mode_used = await self.driver.play_melody(xy_list, onsets, title=title, slot_list=slots)
        elapsed = round(time.monotonic() - t0, 2)
        self.history.append({"tool": "play_composition", "title": title, "notes": notes, "beats": beats, "elapsed_s": elapsed, "mode": mode_used, "ok": ok})
        return {
            "ok": ok, "title": title, "notes_played": len(notes),
            "t_beat_s_used": used_tb, "tempo_clamped_for_physics": clamped,
            "play_mode": mode_used, "elapsed_s": elapsed,
        }
