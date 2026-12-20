# Echo — Calibration & Physical AI Engineering Notes

The competition demo covered melody repetition. These SO-101 calibration values are specific to our setup. Grasp and release parameters are experimental.

## 1. Zero-ArUco Wrist-Camera Vision (`host6_arm10_wrist`)
- **Dynamic LiveKit Simulcast Resolution**: Snapshots switch dynamically among `320×240`, `480×360`, and `640×480`. All image features are computed in normalized coordinates `(u/W, v/H)` so calibration matrices stay invariant to frame size.
- **Direct Ø14 mm Green Top-Cylinder Detection**: Segmenting the lower blue button bases introduced 3D perspective parallax and merged adjacent buttons. Detecting the rigid green top cylinders (`H ∈ [38, 86]`, `S ≥ 50`, `V ≥ 35`) yields clean, isolated centers across all 8 keys with zero ArUco markers on the desk.
- **Two-Stage Affine Calibration**:
  - Wide tile scan at `z = 90 / 75 mm` (`0.83 mm` fit residual) followed by `z = 65 mm` direct green-center refinement (`u_star_green_65 = [0.4982, 0.5826]`).
  - Orientation fixed at `approach = [0, 0, -1]`, `jaw_yaw_degrees = 180.0` (dead-center of `wrist_roll` range, aligning image axes directly with robot world X/Y).

## 2. Compliant TPU Soft-Gripper Mechanics
- **Pressing**: The flexible TPU fingers deform vertically ~3–4 mm on contact. Setting `Z_PRESS = 17.5 mm` with `z_hover = 48.0 mm` (clean +14 mm clearance above the `33.8 mm` button caps) and empirical per-slot X compensation gives crisp, repeatable actuation across all 8 keys.

### Experimental grasp and release

The prototype targets the 12.5 mm neck below the 19 mm cap. Unequal finger lengths can drag a key sideways on release. We explored releasing slightly above the table, but did not complete reliable physical swaps. Gripper telemetry thresholds and release heights still need validation.

## 3. RUA Cloud v0.3.0 Trajectory & Rate-Limit Resilience
- **Zero-Reversal Monotonic Compilation**: RUA v0.3.0 rejects up-then-down reversals inside a single step's `waypoints`. Every note press splits cleanly into (A) monotonic lift + transit to hover and (B) vertical press down, allowing an entire 8–15 note melody to execute in **one continuous RUA job**.
- **Venue `429` Backoff & `job_run_id` Recovery**: When shared hackathon Wi-Fi hits `429 Too many requests` during status polling after a job has already started on the arm, `RealRuaV3Driver` detects `job_run_id` and polls `rua job inspect` gently instead of re-submitting a conflicting job.

## 4. 4096-FFT Odd-Harmonic Browser Audio (`EchoMic_Speaker.html`)
- **Why `5f` & `7f` Matter on the Speaker**: Acoustic spectra logged from the physical buttons showed a strong `2.5–3.8 kHz` speaker resonance. While `F5–C6` hit that peak via `3f`, `C5/D5/E5` (`523–659 Hz`) hit it via **`5f` (`2615–3295 Hz`)** and **`7f` (`3663 Hz`)**.
- **Anti-Voice Lock**: A pure-JS 4096-point Radix-2 FFT subtracts a 2-second per-bin calibrated noise floor (reducing steady background noise), tracks `3f / 5f / 7f` around the parabolic-interpolated fundamental `f1`, prevents `2×C5 = C6` self-interference, and aims to reject human speech via narrowband skirt sharpness + even-harmonic (`2f`) suppression.
