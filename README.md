<div align="center">

# 🎹 ECHO — Autonomous Physical AI Robotic Musician

**An interactive robot musician that listens to your melody, improvises with OpenAI (`gpt-6.3-astra`), sees movable 3D-printed keys with zero ArUco markers, and performs live on a real SO-101 robotic arm.**

[![Hackathon](https://img.shields.io/badge/Hebbian_Robotics_%C3%97_OpenAI-Physical_AI_Hackathon_2026-0a7d6c?style=for-the-badge)](https://github.com/Hebbian-Robotics/rua)
[![Robot](https://img.shields.io/badge/SO--101_Soft_Gripper-RUA_Cloud_v0.3.0-111827?style=for-the-badge)](https://github.com/Hebbian-Robotics/rua)
[![Model](https://img.shields.io/badge/OpenAI_Responses_API-gpt--6.3--astra-412991?style=for-the-badge)](https://platform.openai.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=for-the-badge)](LICENSE)

<br/>

<img src="assets/demo_showcase.gif" alt="Echo Live Physical AI Musical Co-Creation Demo" width="760"/>

> 🎬 **1-Minute YouTube Demo Video:** `[PASTE_YOUTUBE_LINK_HERE]`
> *(Raw 720p hackathon captures are also included in [`assets/videos/`](assets/videos/).)*

</div>

---

## ✨ What Is Echo?

Most robot-music demos hardcode MIDI playback on a fixed keyboard. **Echo** turns a real 5-DOF **SO-101 robot arm** (with a compliant TPU soft gripper and built-in wrist camera) and **8 custom 3D-printed tactile musical buttons** (`C5`–`C6`) into an **autonomous physical AI musical partner**:

1. **You play a physical motif** directly on the custom 8-key tabletop instrument.
2. **Echo listens in real time** via a zero-install browser **4096-point FFT odd-harmonic (`1f / 3f / 5f / 7f`) pitch bridge** that locks onto square-wave buzzer tones while rejecting noisy hackathon crowd speech.
3. **Echo perceives the tabletop with zero ArUco markers** — its wrist camera directly detects the rigid Ø14 mm green top cylinders of every movable key across dynamic LiveKit simulcast resolutions (`320×240` to `640×480`).
4. **OpenAI (`gpt-6.3-astra`) freely co-creates** via the Responses API — choosing its own musical tools to repeat, answer (call-and-response), shift modes (C major → A minor / D Dorian), vary rhythm, or physically grasp and rearrange keys on the desk — and **performs the composition live** on the real arm over **RUA Cloud v0.3.0**.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/demo_human_jam.jpg" alt="Human playing the custom 8-key instrument" width="100%"/>
      <br/>
      <sub><b>1. Human Plays Live</b> — Arm yields clear while the browser FFT bridge streams real-time pitches over WebSocket.</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/hero_echo.jpg" alt="SO-101 robot arm performing live on Echo keys" width="100%"/>
      <br/>
      <sub><b>2. Echo Improvises Physically</b> — <code>gpt-6.3-astra</code> composes and executes live on the SO-101 soft-gripper arm.</sub>
    </td>
  </tr>
</table>

---

## 🧠 System Architecture

```mermaid
flowchart LR
    H["👤 Human Musician<br/>Plays custom 3D-printed keys (C5–C6)"]
    MIC["🎙️ EchoMic_Speaker.html<br/>4096-FFT (1f/3f/5f/7f)<br/>Per-bin Noise Sub + Anti-Voice Lock"]
    WS["🔌 WebSocket Bridge<br/>ws://127.0.0.1:8765"]
    LLM["🧠 OpenAI Responses API<br/>gpt-6.3-astra (Multi-Turn Tool Use)<br/>7 Autonomous Physical & Musical Tools"]
    RUA["☁️ RUA Cloud v0.3.0<br/>Monotonic Zero-Reversal Jobs<br/>Hardware-Compensated IK"]
    ARM["🦾 SO-101 Soft-Gripper Arm<br/>Pressing · Neck-Grasp Swapping<br/>4.5 mm Gravity-Drop Release"]
    CAM["📷 Wrist Camera (Zero-ArUco)<br/>Normalized Green-Top Detector<br/>0.83 mm Affine Calibration"]

    H -->|Acoustic Notes| MIC
    MIC -->|JSON Note Events| WS
    WS -->|Live Human Melody & Pitch Map| LLM
    CAM -->|Live 8-Key XY Coords| LLM
    LLM -->|play_composition / move_button / scan_board| RUA
    RUA -->|Real-Time Motion| ARM
    ARM -->|Physical Music & Rearranged Keys| H
```

### Autonomous Toolset Exposed to OpenAI (`agent/instrument_tools.py`)

| Tool | Role |
| :--- | :--- |
| `get_instrument_state` | Inspects current 8-key pitch layout, live `(x, y)` coordinates, and the human's latest melody |
| `locate_buttons_vision` | Runs zero-ArUco wrist-camera green-top localization across the white tabletop and updates coordinates |
| `scan_board` | Performs a single-job U-shape acoustic sweep across all 8 keys and reads live mic pitches |
| `record_human_melody` | Parks the arm clear and records a live human melody over WebSocket (auto-stops after silence) |
| `play_composition` | Compiles any LLM-composed melody & rhythm into zero-reversal monotonic RUA v0.3.0 steps and plays live |
| `move_button` | Executes pure-neck grasp + 4.5 mm mid-air gravity-drop release with reachability & ≥ 52 mm collision guards |
| `park_arm` | Retracts the arm cleanly out of the human's reach zone |

---

## 🔬 Real-World Physical AI Engineering Highlights

Building a compliant soft-gripper musician on real hardware in 24 hours surfaced real physics challenges we solved directly on the live robot (full notes in [`docs/calibration_and_physics.md`](docs/calibration_and_physics.md)):

| Subsystem | Challenge on Real Hardware | Solution & Verified Result |
| :--- | :--- | :--- |
| **Zero-ArUco Wrist Vision** | LiveKit simulcast dynamically switches `320×240 / 480×360 / 640×480`; blue button bases create 3D parallax & merge adjacent blobs | Normalized `(u/W, v/H)` direct detection of the **Ø14 mm rigid green top cylinders** + `z = 65 mm` affine refinement (`0.83 mm` residual, **8/8 keys** cleanly localized without fiducial paper) |
| **Compliant TPU Soft Gripper** | Soft fingers compress ~3–4 mm on press; moving finger is 1–2 mm longer and drags buttons sideways during release | Empirical per-slot X compensation + flat **`Z_PRESS = 17.5 mm`**, **`Z_GRIP = 23.7–26.2 mm`** (`+3.0°` pure-neck telemetry), and **4.5 mm mid-air gravity-drop release** (`open = 0.36`) for zero sideways drag |
| **RUA Cloud v0.3.0 Motion** | Single-step up/down reversals rejected by trajectory compiler; burst polling hits venue `429` limits | Zero-reversal monotonic step compilation, `z_hover = 48 mm` key-to-key clearance, single-job U-shape sweeps, and `job_run_id` gentle polling |
| **Noisy-Hall Acoustic Pitch Lock** | Speaker cavity resonates at `2.5–3.8 kHz`, making `5f/7f` louder than `1f` on `C5–E5`, while hall chatter causes false triggers | **4096-point Radix-2 FFT** with per-bin spectral subtraction, measured-`f1` odd-harmonic tracking (`1f/3f/5f/7f`), `2×C5 = C6` harmonic guard, and anti-voice `2f` rejection |

<table>
  <tr>
    <td align="center" width="54%">
      <img src="assets/wrist_pov_strip.jpg" alt="Wrist camera POV before and after physical swap" width="100%"/>
      <br/>
      <sub><b>Wrist-Camera POV (Zero-ArUco)</b> — Before & after a verified 3-move physical button swap (3/3 pure-neck grasps at <code>+2.7°..+3.4°</code>).</sub>
    </td>
    <td align="center" width="46%">
      <img src="hardware/cad/final_cad_cross_sections.png" alt="Custom 3D-printed Echo musical button CAD cross-sections" width="100%"/>
      <br/>
      <sub><b>Custom 3D-Printed Tactile Keys</b> — Low-CoM Ø46 mm base, Ø12.5 mm grasp neck, Ø19 mm cap, Ø14 mm green visual target (<code>H = 33.8 mm</code>).</sub>
    </td>
  </tr>
</table>

---

## 🚀 Quick Start

### 1. Install Dependencies & Connect RUA Cloud v0.3.0

```bash
# Install RUA CLI v0.3.0
curl -fsSL https://raw.githubusercontent.com/Hebbian-Robotics/rua/main/scripts/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

# Sign in and connect to your assigned SO-101 robot
rua auth login
rua arms robots
rua connect

# Install Python dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure OpenAI API Key

```bash
export OPENAI_API_KEY="sk-..."
# (or save your key to ~/.openai_api_key with chmod 600)
```

### 3. Launch Echo Interactive Musical Co-Creator

```bash
# Live real-robot session with OpenAI gpt-6.3-astra + real-time WebSocket mic bridge
python agent/echo_agent.py --provider openai --model gpt-6.3-astra --audio ws

# Offline dry-run smoke test (no physical arm required)
python agent/echo_agent.py --provider openai --dry-run
```

Then open **`audio/EchoMic_Speaker.html`** in Chrome/Edge, select your microphone, click **Start**, and wait 2 seconds for background noise calibration. Inside the terminal REPL:
- `/vision` — Zero-ArUco wrist-camera scan of all 8 buttons
- `/scan` — U-shape acoustic scan verifying each button's live pitch
- `/listen` — Park arm clear and record your live physical melody
- Or type naturally in English or Chinese:
  - *"Improvise a playful call-and-response answer to my melody and play it live!"*
  - *"Re-harmonize my motif in melancholic A natural minor with a slower rhythm."*
  - *"Swap keys 1 and 2 physically, then play a new variation."*

---

## 📁 Repository Structure

```text
echo-physical-ai/
├── agent/
│   ├── echo_agent.py                 # OpenAI Responses API (gpt-6.3-astra) musical co-creator REPL & CLI
│   ├── instrument_tools.py           # RUA v0.3.0 driver, zero-ArUco vision, 7 OpenAI tools & safety guards
│   ├── audio_listener.py             # Standalone WebSocket note receiver (ws://0.0.0.0:8765)
│   ├── wrist_tracker.py              # Standalone wrist-camera visual servoing utility
│   └── out/                          # Saved affine calibration & live 8-key coordinates
├── audio/
│   └── EchoMic_Speaker.html          # Zero-install browser 4096-FFT odd-harmonic pitch detector + WS bridge
├── firmware/
│   └── EchoKeys/                     # Microcontroller firmware for the 8 tactile musical buttons
├── hardware/
│   ├── cad/                          # Print-ready 3D STL files (bot_9.3g.stl, mid_top_13.4g.stl) & CAD views
│   └── Echo_Hardware_Requirements_EN.md
├── docs/
│   ├── calibration_and_physics.md    # Engineering notes on vision, soft-gripper kinematics, and FFT audio
│   └── SUBMISSION_KIT.md             # Hackathon bio, social posts, and 1-minute video script
└── assets/
    ├── demo_showcase.gif             # Auto-playing highlight reel from real hackathon hardware
    ├── hero_echo.jpg                 # Live SO-101 performance hero shot
    ├── demo_human_jam.jpg            # Live human melody input shot
    ├── wrist_pov_strip.jpg           # Wrist-camera POV before/after swap
    └── videos/                       # 4 raw 720p live hackathon clips (01..04)
```

---

## 🎥 Raw Hackathon Captures

| Clip | Description | Duration |
| :--- | :--- | :---: |
| [`01_arm_playing_8keys.mp4`](assets/videos/01_arm_playing_8keys.mp4) | SO-101 TPU soft-gripper navigating and playing across the 8 custom 3D-printed keys | 20.5 s |
| [`02_human_interaction_setup.mp4`](assets/videos/02_human_interaction_setup.mp4) | Shared tabletop workspace — arm yields clear for live human interaction | 13.3 s |
| [`03_human_melody_input.mp4`](assets/videos/03_human_melody_input.mp4) | Human playing a physical melody while Echo listens via the 4096-FFT mic bridge | 20.1 s |
| [`04_live_ai_performance.mp4`](assets/videos/04_live_ai_performance.mp4) | Live OpenAI `gpt-6.3-astra` musical improvisation performed on the Hebbian Robotics SO-101 arm | 30.7 s |

---

<div align="center">
  <sub>Built live in 24 hours at the <b>Hebbian Robotics × OpenAI Physical AI Hackathon (Singapore, Dec 2026)</b>.</sub>
</div>
