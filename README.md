# ECHO — Can a robot play it back?

Play a short melody on eight 3D-printed keys. Echo listens through a microphone, then a real SO-101 arm presses the keys to repeat the notes.

**🥈 2nd Place · Hebbian Robotics × OpenAI Physical AI Hackathon · Singapore**

In the live demo, Echo repeated a human melody on the physical instrument. The eight keys stayed in place throughout playback.

**[Watch the Echo demo on YouTube](https://youtu.be/br95QYRnXW0)**

![Echo at the hackathon](assets/demo_showcase.gif)

[Watch the human input](assets/videos/03_human_melody_input.mp4) · [Watch the robot play](assets/videos/04_live_ai_performance.mp4) · [All four raw clips](assets/videos/)

| Human performance | Robot playback |
| --- | --- |
| ![Playing the eight keys](assets/demo_human_jam.jpg) | ![SO-101 over the keyboard](assets/hero_echo.jpg) |

## How Repeat works

1. **Listen.** A microphone picks up the speaker output. The [browser pitch detector](audio/EchoMic_Speaker.html) uses a 4096-point FFT and odd harmonics to identify notes from C5 through C6. It sends note events to Python over WebSocket.
2. **Find the keys.** The wrist-camera code detects green key tops. The controller combines the calibrated positions with a note-to-key map. The physical layout must still match that map.
3. **Play back.** The Python controller translates the note sequence into hover, press and lift movements, then submits them through [RUA](https://github.com/Hebbian-Robotics/rua). The OpenAI Responses API integration lets a model request musical tools. Local code handles pitch detection and motion timing.

## Before the live demo

[Experiment archive](docs/experiments/) · [Simulated melodies](docs/experiments/melodies.mp4) · [Simulated sorting at 2×](docs/experiments/sorting-2x.mp4)

We tested four ideas before choosing Echo. In MuJoCo, we also explored whether the arm could rearrange wired keys. A key that stayed put during a press could tip during release. On the competition arm we demonstrated Repeat only.

## Future work

- **Grasping and sorting.** We ran out of time to complete reliable pick-and-place on the competition arm. The experimental `move_button` tool remains in the code. Repeat needs no key relocation.
- **Musical variations.** Test improvised answers, mode changes and rhythm variations end to end on hardware. The competition demo covered repetition only.

## Hardware and calibration

![Button geometry](hardware/cad/final_cad_cross_sections.png)

The demo used a speaker and amplifier. The [firmware example](firmware/EchoKeys/EchoKeys.ino) and [early hardware brief](hardware/Echo_Hardware_Requirements_EN.md) describe an Arduino Uno and passive piezo prototype. They do not document the final speaker wiring.

See [CAD files](hardware/cad/) and [calibration notes](docs/calibration_and_physics.md). The saved coordinates in [agent/out](agent/out/) belong to our setup. Recalibrate for your robot before any motion.

## Quick start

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

### 2. Test the CLI without a robot or cloud model

```bash
python agent/echo_agent.py --provider dry-run --dry-run
```

The dry-run provider uses a scripted musical response. This checks the CLI only.

### 3. Prepare a supervised hardware session

Set `OPENAI_API_KEY` and `ECHO_OPENAI_MODEL` in your environment. Choose a model available to your account that supports tool calling. Keep credentials out of the repository.

**Live mode can move the arm.** Check the robot identity, tool offsets, key positions and clearance first. Keep the work area clear and have an operator ready to stop motion. The live agent exposes experimental tools, including key relocation.

```bash
python agent/echo_agent.py --provider openai --model "$ECHO_OPENAI_MODEL" --audio ws
```

Open `audio/EchoMic_Speaker.html` in Chrome or Edge, select the microphone, start detection and allow two quiet seconds for noise calibration. Check the WebSocket connection on port 8765 and confirm note events reach Python.

| Terminal command | Purpose |
| --- | --- |
| `/vision` | Locate the keys with the wrist camera |
| `/scan` | Press keys to check the pitch map |
| `/listen` | Park the arm and capture the human phrase |
| `/play C5 D5 E5` | Test a specified note sequence |

For Repeat, capture a phrase with `/listen`, check the detected notes and ask the agent to repeat them in order. To test playback separately, give the captured notes directly to `/play`.

## Project files

- [Agent CLI](agent/echo_agent.py) and [robot tools](agent/instrument_tools.py)
- [Audio receiver](agent/audio_listener.py) and [wrist tracker](agent/wrist_tracker.py)
- [Hackathon write-up and video outline](docs/SUBMISSION_KIT.md)
- [MIT license](LICENSE)
