# Echo | Hardware requirements

> **Early design brief.** The live demo used a speaker and amplifier for melody repetition. The piezo circuit and key sorting tests below describe the prototype and design goals.
18 Dec 2026  •  SO-101 music challenge  •  Prototype handoff

## 01  Build one working key first

**Your first decision** is which switch and return mechanism give us a forgiving stroke in a compact key. Please prototype one complete key with its cable, measure it and report the results before we build the other seven.

### What the audience sees

With the robot's camera covered, a person plays a short tune and shuffles eight identical keys. The robot taps each position, listens through a microphone, learns the new layout and plays back the tune. If time permits, the gripper also picks up two keys and swaps them.

**Keep the sound path independent.** The Arduino is a standalone instrument. It can know which switch plays each pitch. The robot learns positions only from microphone audio during exploration. No switch IDs, serial messages or digital audio loopback go to the agent.

### What to keep

- Eight movable keys in two rows of four. Keep the outside shape and colour identical. Labels on the mat identify positions only.
- A fixed central handle carries the base. A separate ring travels vertically. The two gripper fingers straddle the handle to press the ring. A human can press either side.
- Keep the Arduino circuit, fixed sounder and central microphone. Prioritise reliable note detection after a manual shuffle. Physical sorting is optional.

### What you can change

**The switch is open for selection.** Please reconsider the original short-lever microswitch. We want more usable travel after the contact closes, reliable release and a quiet action. Suggest a different switch, compliant mount or linkage if it fits better.

Prefer a printed PLA leaf spring, locating slots, keyed joints and replaceable snap-in parts. Use the switch's own return spring if it resets the whole ring reliably. Avoid unnecessary stacked springs. Keep a screw or pin where it improves retention.

### What to send back

- Switch part number, measured envelope including terminals, force if available, and a photo of the installed switch.
- Resting height, first closure, release and hard-stop travel measured at the ring. Include off-centre tests.
- Chosen sliding clearance, print settings, cable routing and any changes to the positions or height that need robot recalibration.

---

## 02  Choose the switch by usable travel

**Measure from the resting ring surface.** The target is early electrical closure followed by enough compliant travel for small robot positioning errors. A longer total stroke alone does not guarantee that the robot will trigger the switch.

### Proposed acceptance targets

- First closure after 1.2–1.5 mm of downward ring travel. Aim for reliable opening by the time the ring returns to within 0.55 mm of rest.
- Provide about 3 mm of usable ring travel. Aim for at least 1.5 mm of travel beyond closure through the mechanism. Include a separate mechanical stop.
- The switch must stay within its own rated travel. Size the stop using the actual part, tolerances, preload and motion ratio. Add compliance if the switch bottoms out first.
- Keep the action light and quiet. Record force at closure and at 2.4 mm if you can. Test repeated notes and partial off-centre presses.

### Why this matters

In the final three RUA simulations, peak depression ranged from 1.93 to 2.42 mm across scan and playback. A switch that only closes at 2 mm could miss a shallow press. The simulated thresholds were 1.45 mm down and below 0.55 mm on release. Real thresholds still need measuring.

### Candidates to evaluate

**CHERRY MX Low Profile RGB Red** is a useful starting point for a linear switch. The datasheet gives 1.2 ± 0.3 mm pretravel, 3.2 ± 0.25 mm total travel and 45 ± 15 cN actuation force. Nominal travel after actuation is 2.0 mm. The worst combination of listed travel tolerances leaves 1.45 mm before any preload.

Check the housing, stem, PCB pins and required support against the central guide. The nominal annular contact area is only 11.5 mm wide. This is not a drop-in fit for the existing switch rails. Consider a small transfer lever or a revised base if necessary.

**Omron D2F-01FL** was the original reference. Its rated minimum overtravel is only 0.55 mm. The lever's operating position is a dimension from a drawing datum, not the ring's pretravel. Retain it only if the mount or linkage safely takes up the remaining motion.

**Selection rule.** Use whichever locally available part passes the assembled-key test. Check low-current contact suitability at 5 V and approximately 1.5 mA. Verify pinout with a multimeter.

---

## 03  Mechanical interfaces and assembly

**Preserve the robot-facing geometry where possible.** These dimensions come from the simulated layout and the first CAD concept. Tell the software team about changes before the final calibration. All dimensions are in mm.

### Layout and contact surfaces

- Base diameter 46. Pitch 55 in both directions. The footprint is 211 × 101. The nearest gap between adjacent bases is 9.
- Near row X = 151, far row X = 206. Column Y coordinates are −82.5, −27.5, +27.5 and +82.5. Centre (178.5, 0). See the full-scale A4 sheet.
- Ring OD 44, top opening 21, face thickness 3. Resting surface Z = 18 from the common tabletop. The hidden sliding bore is much smaller than the visible top opening.
- Fixed neck diameter 11. Cap diameter 14, thickness 2.5. Cap underside Z = 30, top Z = 32.5. Keep 12 clear above the ring for the gripper. Transfer lifting loads directly into the base.
- Aim for key centres within 1 mm of their marks and board yaw below 1°. Use a flat non-slip surface, thin stops or a simple placement jig. Avoid deep precision sockets.

### PLA return and fit

Borrow the principle from our M&M gripper. Use a long, thin printed flexure with a generous root radius and a separate rigid travel stop. Orient the beam so bending loads run along continuous printed roads. Minimise sustained preload and allow replacement if it takes a permanent set.

For an 11.0 shaft, try an 11.6 guide bore first. That is **0.30 mm radial clearance per side**. The 11.9 alternative gives 0.45 mm per side. Print short fit samples first. Remove elephant foot, stringing and support scars before increasing clearance. Test for rocking as well as binding.

### Existing CAD status

The included STL files are the **earlier screw-and-foam prototype**. The printed spring, snap fits and longer-travel switch mount remain design work. The appendix section view shows the earlier stack. Do not print eight sets yet.

For the original fit test, print one base, one stem and one ring. Choose one bore. The two rails and three foam seats are optional reference pieces. Start with PLA, 0.4 nozzle, 0.2 layers and three walls. Keep the sliding surfaces clean. The original stem accepts a flush M3 × 10 plastic screw.

---

## 04  Electronics and wiring

**Use one Arduino Uno R3 and one shared passive piezo.** Each key carries one switch and one flexible pair. Moving a key moves its pitch with it. The sounder stays a constant distance from the microphone.

### Parts to prepare

- One 5 V Uno R3 with USB data cable, a breadboard and jumper wires. Use separate USB power for the instrument during the demo if practical.
- Eight momentary normally open contacts plus two spares. Buy one sample first if fit is uncertain. Prefer prewired parts when time is tight.
- Eight 3.3 kΩ resistors plus two spares. One 1 kΩ series resistor plus spares. One externally driven passive piezo plus a spare. Test all eight pitches before mounting.
- One low-profile omnidirectional mic and a matching laptop audio adapter. Check TRS/TRRS, mic bias and actual recording input.
- About 5–6 m of soft 28–30 AWG stranded two-core wire, heat-shrink, strain relief, a flat board, tape and thin isolation pads. Bring calipers and a multimeter.

### Electrical logic

Connect each common terminal to GND and its normally open terminal to one input. Leave NC insulated. For two-pin contacts, connect one side to GND and the other to the input. Give each input its own 3.3 kΩ pull-up to Uno 5 V. Keep INPUT_PULLUP enabled. Open reads HIGH and pressed reads LOW.

**D2 through D9, in order**

C5 523 Hz, D5 587 Hz, E5 659 Hz, F5 698 Hz, G5 784 Hz, A5 880 Hz, B5 988 Hz and C6 1047 Hz.

D10 feeds the passive piezo through 1 kΩ. Return the other lead to GND. A fixed-tone active buzzer cannot reproduce the scale. Never connect a bare low-impedance speaker directly to the pin.

### Firmware and cable routing

Load EchoKeys/EchoKeys.ino. It debounces for 12 ms and plays a 200 ms tone with a minimum 65 ms gap. Release all keys between notes. Start with at least 350 ms between human taps. This version reproduces note order only. Set SELF_TEST true for a startup scale, then restore false and reflash.

Exit low on the outer side of each row. Bring four flexible pairs through one loose guide per row. Let each pair slide separately. Keep slack off the playing surface. Join grounds at the board. Avoid daisy-chaining movable keys.

---

## 05  Audio, validation and handoff

**Keep audio physical.** The mic listens to air sound from the instrument. EchoMic_EN.html is a local bench aid. Its calculated answer is for checking the test only. The competition agent must infer the map from microphone observations.

### Audio placement

Place the mic at (178.5, 0), between positions 2, 3, 6 and 7. Place the piezo at (178.5, +55). Include pads and mounts within 16 × 16 × 8 for the mic and 20 × 20 × 9 for the piezo. Route cables in opposite directions along the centre gap, at most 3 high.

Mount them separately on soft pads. Leave acoustic ports open. Disable automatic gain, echo cancellation and noise reduction where possible. Avoid clipping. If the mic is too large, move both devices to the edge together and retest.

### Bench test sequence

- Open EchoMic_EN.html in Chrome or Edge. Select the mic, allow access and measure two seconds of background noise. If required, serve the folder locally with python -m http.server 8018 --bind 127.0.0.1.
- Make 20 normal and 20 off-centre presses. Require one note each, reliable release, no stuck ring and no repeats on hold. Lift the base by the handle ten times.
- Check for zero false notes during 30 seconds of arm motion without pressing. Aim for at least 79 correct detections out of 80 taps. Include E5/F5, B5/C6, C5/C6 and four repeated notes.

### End-to-end check

Record a human melody, shuffle the keys under cover, then scan positions **1 2 3 4 8 7 6 5**. Require eight distinct pitches. Investigate missing or duplicate notes before replay. Never lower the arm blindly to compensate for missing audio.

Run three fresh shuffles. Then test a same-row swap manually ten times. Reject cable snags, trapped leads or movement of neighbouring keys. Keep manual shuffling if physical sorting proves unreliable.

### What has been tested

WSL RUA simulations passed four nominal runs and 15 eight-note stress sequences. Final scan and playback took about 11 and 14.6 seconds respectively, excluding calibration. Playback used a cached sequence. Simulation key events came from displacement sensors. Hardware, real audio and cable handling still need validation.

A nominal geometry sweep over 64 transitions found minimum sampled gaps of 13.65 mm to the mic and 10.09 mm to the piezo. These are estimates. Verify clearance at low speed, including startup and handling. Collision scores are calculated after a batch. They cannot stop a real collision in progress.

---

## 06  References and drawing index

**Use the three drawings that follow as interface references.** The key placement and electrical wiring are current. The enlarged section is an earlier construction example. The hardware lead owns the final switch, retention and spring design.

### Drawing 1   /   Key layout

Print the A4 landscape sheet at actual size. Check the 100 mm bar. The position numbers belong on the fixed mat. The eight moving modules should be indistinguishable. The template does not calibrate a camera.

### Drawing 2   /   Original cross-section

This is the initial short-lever, foam-return design. If using it for a quick sample, set the lever tangentially near radius 15.8. The switch rails are 13 × 1.5 × 4.2. The foam seats are 5 × 5 × 4.6. Check installed height and terminal clearance before bonding. These details can change.

### Drawing 3   /   Circuit

The 3k3 labels mean 3.3 kΩ. Wire one resistor per input. Keep the microphone electrically separate from the Uno. The input channel defines the note. Its position on the board can change.

### Manufacturer references

- [CHERRY MX Low Profile RGB Red](https://www.cherry.de/fileadmin/media/Industrial/Switch/MX_LP_RED/EN_CHERRY_MX_LOW_PROFILE_RED.pdf)
- [Omron D2F switch family](https://omronfs.omron.com/en_US/ecb/products/pdf/en-d2f.pdf)
- [Arduino digital input pull-up](https://docs.arduino.cc/tutorials/generic/digital-input-pullup/)
- [Arduino tone function](https://docs.arduino.cc/language-reference/en/functions/advanced-io/tone/)

### Files in the handoff package

- Echo_Hardware_Requirements_EN.pdf includes the three A4 reference drawings.
- Echo_Hardware_Requirements_EN.md is the editable brief. Echo_Bench.pdf contains the drawings alone.
- EchoKeys/EchoKeys.ino is the Uno firmware. EchoMic_EN.html runs the microphone check locally.
- V1_reference_STL contains the original prototype meshes. No revised flexure or keyboard-switch geometry has been fabricated or validated.
