# Echo — Calibration & Physical AI Engineering Notes

This note summarizes the real-world hardware calibrations and failure modes solved directly on the **SO-101 (`soft-gripper-camera`)** robot arm via **RUA Cloud v0.3.0**.

## 1. Zero-ArUco Wrist-Camera Vision (`host6_arm10_wrist`)
- **Dynamic LiveKit Simulcast Resolution**: Snapshots switch dynamically among `320×240`, `480×360`, and `640×480`. All image features are computed in normalized coordinates `(u/W, v/H)` so calibration matrices stay invariant to frame size.
- **Direct Ø14 mm Green Top-Cylinder Detection**: Segmenting the lower blue button bases introduced 3D perspective parallax and merged adjacent buttons. Detecting the rigid green top cylinders (`H ∈ [38, 86]`, `S ≥ 50`, `V ≥ 35`) yields clean, isolated centers across all 8 keys with zero ArUco markers on the desk.
- **Two-Stage Affine Calibration**:
  - Wide tile scan at `z = 90 / 75 mm` (`0.83 mm` fit residual) followed by `z = 65 mm` direct green-center refinement (`u_star_green_65 = [0.4982, 0.5826]`).
  - Orientation fixed at `approach = [0, 0, -1]`, `jaw_yaw_degrees = 180.0` (dead-center of `wrist_roll` range, aligning image axes directly with robot world X/Y).

## 2. Compliant TPU Soft-Gripper Mechanics
- **Pressing**: The flexible TPU fingers deform vertically ~3–4 mm on contact. Setting `Z_PRESS = 17.5 mm` with `z_hover = 48.0 mm` (clean +14 mm clearance above the `33.8 mm` button caps) and empirical per-slot X compensation gives crisp, repeatable actuation across all 8 keys.
- **Neck-Only Grasping**: Descending with a wide opening (`0.62`, ~28 mm) clears the `Ø19 mm` mushroom cap cleanly before closing onto the `Ø12.5 mm` neck (`Z_GRIP = 23.7–26.2 mm`). Closed-loop gripper angle telemetry (`measured_angle_degrees ∈ [0.5°, 6.5°]`, typically `+3.0°`) reliably distinguishes pure-neck grasps from rim grabs (`> 9°`) or empty-air misses (`< -4°`), powering our automatic collision-abort guard.
- **4.5 mm Mid-Air Gravity-Drop Release**: Because the moving finger is 1–2 mm longer than the fixed finger, opening directly on the tabletop drags buttons sideways. Opening crisply (`0.36 @ 110 deg/s`) at `Z_PLACE = Z_GRIP + 4.5 mm` lets the weighted 45 g low-CoM button drop straight down vertically with zero tilt.

## 3. RUA Cloud v0.3.0 Trajectory & Rate-Limit Resilience
- **Zero-Reversal Monotonic Compilation**: RUA v0.3.0 rejects up-then-down reversals inside a single step's `waypoints`. Every note press splits cleanly into (A) monotonic lift + transit to hover and (B) vertical press down, allowing an entire 8–15 note melody to execute in **one continuous RUA job**.
- **Venue `429` Backoff & `job_run_id` Recovery**: When shared hackathon Wi-Fi hits `429 Too many requests` during status polling after a job has already started on the arm, `RealRuaV3Driver` detects `job_run_id` and polls `rua job inspect` gently instead of re-submitting a conflicting job.

## 4. 4096-FFT Odd-Harmonic Browser Audio (`EchoMic_Speaker.html`)
- **Why `5f` & `7f` Matter on Small Buzzers**: Acoustic spectra logged from the physical buttons showed a strong `2.5–3.8 kHz` speaker resonance. While `F5–C6` hit that peak via `3f`, `C5/D5/E5` (`523–659 Hz`) hit it via **`5f` (`2615–3295 Hz`)** and **`7f` (`3663 Hz`)**.
- **Anti-Voice Lock**: A pure-JS 4096-point Radix-2 FFT subtracts a 2-second per-bin calibrated noise floor (eliminating steady PC/AC hum), tracks `3f / 5f / 7f` around the parabolic-interpolated fundamental `f1`, prevents `2×C5 = C6` self-interference, and rejects human speech via narrowband skirt sharpness + even-harmonic (`2f`) suppression.
