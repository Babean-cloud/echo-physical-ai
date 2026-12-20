#!/usr/bin/env python3
"""Zero-ArUco wrist-camera button detector, closed-loop visual servo, and pure-neck grasper for RUA v0.3.0."""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

OUT = Path("/mnt/e/UserFiles/Desktop/My journal/项目/RUA夜间工作_Astra_2026-12-14/Echo/hackathon_agent/out")
CALIB_PATH = OUT / "wrist_calib.json"


def load_calib() -> dict:
    cal = json.loads(CALIB_PATH.read_text())
    return cal


def rua(*args: str, stdin_obj: dict | None = None, retries: int = 3) -> dict | None:
    inp = json.dumps(stdin_obj) if stdin_obj is not None else None
    for k in range(retries):
        r = subprocess.run(["rua", *args], input=inp, text=True, capture_output=True)
        if r.returncode == 0:
            return json.loads(r.stdout) if r.stdout.strip() else {}
        err = (r.stderr or r.stdout).strip()
        print(f"  [rua retry {k+1}/{retries}] {err[:160]}")
        time.sleep(0.8)
    return None


def pose_obj(x: float, y: float, z: float) -> dict:
    return {
        "position_mm": [float(x), float(y), float(z)],
        "orientation": {"approach": [0.0, 0.0, -1.0], "jaw_yaw_degrees": 180.0},
    }


def step_pose(arm: str, x: float, y: float, z: float, grip: float | None = None, speed: float = 55.0, waypoints: list[dict] | None = None) -> dict:
    a: dict = {
        "goal": pose_obj(x, y, z),
        "max_joint_speed_degrees_per_second": float(speed),
    }
    if grip is not None:
        a["gripper_opening"] = float(grip)
    if waypoints:
        a["waypoints"] = waypoints
    return {"arms": {arm: a}}


def step_grip(arm: str, grip: float, speed: float = 40.0) -> dict:
    return {"arms": {arm: {"gripper_opening": float(grip), "max_joint_speed_degrees_per_second": float(speed)}}}


def run_steps(steps: list[dict], purpose: str) -> dict | None:
    return rua("job", "run", "-", "--purpose", purpose, stdin_obj={"steps": steps})


def snap_fresh(cam: str, path: Path, settle_s: float = 0.75) -> np.ndarray | None:
    time.sleep(settle_s)
    res = rua("camera", "snapshot", "--out", str(path), cam)
    if res is None:
        return None
    return cv2.imread(str(path))


def detect_blue_buttons(img: np.ndarray, hsv_lo=(90, 75, 35), hsv_hi=(135, 255, 255)) -> list[dict]:
    """Detect all standard-blue buttons in normalized (u/W, v/H) coordinates (immune to LiveKit resolution switching)."""
    H, W = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(hsv_lo, np.uint8), np.array(hsv_hi, np.uint8))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cnts:
        area = cv2.contourArea(c)
        norm_area = area / float(W * H)
        if norm_area < 0.005:
            continue
        M = cv2.moments(c)
        if M["m00"] <= 0:
            continue
        u = np.array([M["m10"] / M["m00"] / W, M["m01"] / M["m00"] / H])
        out.append({"u": u, "area": float(area), "norm_area": float(norm_area)})
    out.sort(key=lambda d: d["area"], reverse=True)
    return out


def z_grip_for_xy(x_mm: float, y_mm: float, base_z: float = 27.5, sag_slope: float = 0.03) -> float:
    r = float(np.hypot(x_mm, y_mm))
    return base_z + sag_slope * (r - 175.0)


def find_and_grasp_once(
    target_xy: tuple[float, float] = (175.0, 0.0),
    z_grip_base: float = 27.5,
    open_g: float = 0.42,
    tag: str = "rand",
    fast: bool = False,
) -> dict:
    cal = load_calib()
    arm = cal["arm"]
    cam = cal["camera"]
    u_star = np.array([0.506, 0.4691])
    W_u2x = np.array(cal["W_u2x_mm_per_norm"])

    spd_fast = 140.0 if fast else 65.0
    spd_grip = 140.0 if fast else 35.0
    settle_s = 0.65 if fast else 0.75
    tol_mm = 2.5 if fast else 1.2
    max_servo = 2 if fast else 4

    t0 = time.monotonic()

    # 1. Wide multi-tile scan (center -> left -> right) so we find the button anywhere on desk!
    scan_tiles = [(180.0, 0.0), (180.0, 60.0), (180.0, -60.0)]
    cmd_xy = None
    for idx, (sx, sy) in enumerate(scan_tiles):
        run_steps([step_pose(arm, sx, sy, 90.0, grip=0.0, speed=spd_fast)], f"{tag} scan tile {idx}")
        img = snap_fresh(cam, OUT / f"{tag}_scan_{idx}.jpg", settle_s=settle_s)
        if img is None:
            continue
        dets = detect_blue_buttons(img)
        if dets:
            u = dets[0]["u"]
            delta_xy = -((u - u_star) @ W_u2x)
            cmd_xy = np.array([sx, sy]) + delta_xy
            print(f"[{tag}] Found in tile {idx} ({sx:.0f},{sy:.0f}) -> est=({cmd_xy[0]:.1f}, {cmd_xy[1]:.1f}) mm")
            break
    if cmd_xy is None:
        return {"ok": False, "reason": "No blue button found in workspace"}

    # 2. Closed-loop visual servoing (damped 0.85 to eliminate far-reach oscillation)
    for it in range(max_servo):
        cmd_xy[0] = float(np.clip(cmd_xy[0], 125.0, 240.0))
        cmd_xy[1] = float(np.clip(cmd_xy[1], -100.0, 100.0))
        run_steps([step_pose(arm, cmd_xy[0], cmd_xy[1], 90.0, grip=0.0, speed=spd_fast)], f"{tag} servo {it}")
        img = snap_fresh(cam, OUT / f"{tag}_servo_{it}.jpg", settle_s=settle_s)
        dets = detect_blue_buttons(img) if img is not None else []
        if not dets:
            return {"ok": False, "reason": f"Lost button at servo iter {it}"}
        det = min(dets, key=lambda d: float(np.linalg.norm(d["u"] - u_star)))
        delta_xy = -((det["u"] - u_star) @ W_u2x)
        err = float(np.linalg.norm(delta_xy))
        print(f"  [{tag}] Servo {it}: cmd=({cmd_xy[0]:.1f},{cmd_xy[1]:.1f}) -> |err|={err:.2f} mm")
        if err < tol_mm:
            break
        cmd_xy = cmd_xy + (0.85 * delta_xy if it > 0 else delta_xy)

    cx, cy = float(cmd_xy[0]), float(cmd_xy[1])
    zg = z_grip_for_xy(cx, cy, base_z=z_grip_base)
    tx, ty = target_xy
    zp = z_grip_for_xy(tx, ty, base_z=z_grip_base) + 0.5

    if fast:
        # Ultra-fast 5-step continuous-waypoints atomic job:
        # 1) Descend + open gripper to 0.42 simultaneously (1 continuous step!)
        # 2) Close gripper onto neck at 140 deg/s
        # 3) Continuous lift -> long carry -> descend arc (0 pauses at apex!)
        # 4) Release gripper to 0.42 at 140 deg/s
        # 5) Clear lift up to z=78mm & close gripper once clear
        t_move = time.monotonic()
        res = run_steps([
            step_pose(
                arm, cx, cy, zg, grip=open_g, speed=spd_fast,
                waypoints=[{"at": pose_obj(cx, cy, 52.0), "gripper_opening": open_g}],
            ),
            step_grip(arm, 0.0, speed=spd_grip),
            step_pose(
                arm, tx, ty, zp, speed=spd_fast,
                waypoints=[{"at": pose_obj(cx, cy, 68.0)}, {"at": pose_obj(tx, ty, 68.0)}],
            ),
            step_grip(arm, open_g, speed=spd_grip),
            step_pose(
                arm, tx, ty, 82.0, grip=0.0, speed=spd_fast,
                waypoints=[{"at": pose_obj(tx, ty, 58.0), "gripper_opening": open_g}],
            ),
        ], f"{tag} turbo waypoints pick-place")
        move_dt = time.monotonic() - t_move
        total_dt = time.monotonic() - t0
        g_deg = float(res["steps"][1][0]["record"].get("completion", {}).get("gripper", {}).get("measured_angle_degrees", -99.0)) if res else -99.0
        print(f"  [{tag}] TURBO waypoints move done in {move_dt:.2f}s (total {total_dt:.2f}s), grasp_angle={g_deg:.1f} deg")
        return {
            "ok": res is not None and g_deg >= 0.5,
            "pick_xy": [round(cx, 1), round(cy, 1)],
            "target_xy": [tx, ty],
            "z_grip_used": round(zg, 2),
            "grasp_angle_deg": round(g_deg, 1),
            "move_seconds": round(move_dt, 2),
            "total_seconds": round(total_dt, 2),
        }

    print(f"  [{tag}] Pure-neck grasp at ({cx:.1f},{cy:.1f}), Z_GRIP={zg:.2f} mm -> target ({tx:.0f},{ty:.0f}), Z_PLACE={zp:.2f} mm")

    # 3. Grasp with automatic verify + 1 retry (-1.2 mm) if angle < 0.5 deg (empty)
    grabbed = False
    g_deg = -99.0
    z_try = zg
    for attempt in range(2):
        res_g = run_steps([
            step_pose(arm, cx, cy, 55.0, grip=open_g, speed=60.0),
            step_pose(arm, cx, cy, z_try, grip=open_g, speed=30.0),
            step_grip(arm, 0.0, speed=35.0),
            step_pose(arm, cx, cy, 75.0, speed=45.0),
        ], f"{tag} grasp attempt {attempt+1}")
        if res_g is None:
            return {"ok": False, "reason": "RUA grasp job failed"}
        gcomp = res_g["steps"][2][0]["record"].get("completion", {})
        g_deg = float(gcomp.get("gripper", {}).get("measured_angle_degrees", -99.0))
        print(f"  [{tag}] Attempt {attempt+1} (z={z_try:.2f} mm): grasp_angle={g_deg:.1f} deg")
        if g_deg >= 0.5:
            grabbed = True
            break
        print(f"  [{tag}] Angle < 0.5 deg (missed top) -> retrying 1.2 mm lower...")
        run_steps([step_grip(arm, open_g, speed=45.0)], f"{tag} open retry")
        z_try -= 1.2

    snap_fresh(cam, OUT / f"{tag}_midair.jpg")
    if not grabbed:
        run_steps([step_pose(arm, 180.0, 0.0, 90.0, grip=0.0, speed=55.0)], f"{tag} park after miss")
        return {"ok": False, "grasp_angle_deg": g_deg, "pick_xy": [cx, cy], "reason": "Missed grasp"}

    # 4. Carry & place gently
    run_steps([
        step_pose(arm, tx, ty, 75.0, speed=55.0),
        step_pose(arm, tx, ty, zp, speed=30.0),
        step_grip(arm, open_g, speed=35.0),
        step_pose(arm, tx, ty, 90.0, grip=open_g, speed=55.0),
        step_grip(arm, 0.0, speed=55.0),
    ], f"{tag} carry and place")

    img_after = snap_fresh(cam, OUT / f"{tag}_after.jpg")
    dets_after = detect_blue_buttons(img_after) if img_after is not None else []
    place_err = None
    if dets_after:
        det_a = min(dets_after, key=lambda d: float(np.linalg.norm(d["u"] - u_star)))
        delta_a = -((det_a["u"] - u_star) @ W_u2x)
        place_err = float(np.linalg.norm(delta_a))
        print(f"  [{tag}] Placed at ({tx:.0f},{ty:.0f}): delta=({delta_a[0]:+.1f},{delta_a[1]:+.1f}) mm, |err|={place_err:.2f} mm")
    else:
        print(f"  [{tag}] WARNING: Button not visible at target after place!")

    return {
        "ok": place_err is not None and place_err < 15.0,
        "pick_xy": [round(cx, 1), round(cy, 1)],
        "target_xy": [tx, ty],
        "z_grip_used": round(z_try, 2),
        "grasp_angle_deg": round(g_deg, 1),
        "place_err_mm": None if place_err is None else round(place_err, 2),
        "midair_img": str(OUT / f"{tag}_midair.jpg"),
        "after_img": str(OUT / f"{tag}_after.jpg"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tx", type=float, default=175.0)
    ap.add_argument("--ty", type=float, default=0.0)
    ap.add_argument("--z-grip", type=float, default=27.5)
    ap.add_argument("--tag", type=str, default="rand")
    ap.add_argument("--fast", action="store_true")
    args = ap.parse_args()
    res = find_and_grasp_once((args.tx, args.ty), z_grip_base=args.z_grip, tag=args.tag, fast=args.fast)
    print("RESULT:", json.dumps(res))


if __name__ == "__main__":
    main()
