# Echo experiments | December 14–19, 2026

[Competition video](https://youtu.be/br95QYRnXW0) · [Hardware notes](../calibration_and_physics.md)

**What reached the stage?** A real SO-101 repeated a melody on eight stationary keys. Everything below is simulation or offline testing. The videos use synthesized audio. This archive preserves selected results, not a runnable simulator.

## Four ideas we tried

We wanted an audience to understand the task without a long explanation. With Echo, listeners can compare the human phrase and the robot's answer themselves.

| Idea | Test | Observation |
| --- | --- | --- |
| Lift and weigh | Fixed pickup vs. a second camera observation | On 200 shared seeds, successful trials rose from 129 to 200. Four additional fixed-only runs were excluded. |
| Listen and repeat | Synthetic tones with noise, with a limit of 15 listens | Short-window checks and probing again after conflicting observations raised passes from 277/288 to 287/288. |
| Infer hidden wiring | Probe a simulated switch panel and adapt to wiring changes | All 504 stress cases passed. This only covers the generated circuits. |
| Draw together | Trace virtual strokes with the arm | Gravity compensation alone increased worst path error from 3.65 to 4.15 mm. Adding intermediate waypoints reduced it to 1.71 mm at the cost of time. |

[Trial index](ideas.csv) contains 1,892 rows from the early experiments, including pilots and repeated scenarios. Group by series before counting passes. Match blind to optical and tone_stress to tone_retry by seed. The switch series is switch_stress. Drawing tests used ink variants and virtual traces. The binary pass field does not capture path error. The four tasks had different scoring rules, so an overall success rate would be misleading.

## From a musical idea to a physical instrument

- **Press geometry.** Moving the center post onto the moving lid let the gripper press directly on top. The final CAD reduced assembled height from 39.05 to 33.80 mm. We modeled each weighted key at 44.7 g using slicer estimates and assumed component masses.
- **Cable routing.** We modeled flexible leads and kept swaps within each row. Two temporary positions let the robot rearrange the keys without carrying them across rows.
- **Audio.** The early simulator supplied synthetic tones. On the bench the speaker emphasized higher harmonics. The [browser detector](../../audio/EchoMic_Speaker.html) uses those harmonics to distinguish notes. The early 287/288 result cannot measure the live microphone's accuracy.

## Why pressing was easier than sorting

[Watch three simulated melodies](melodies.mp4) · [Watch a simulated wired sort at 2×](sorting-2x.mp4)

| Simulation run | Result | Data |
| --- | --- | --- |
| Three auxiliary springs, 44.7 g, friction coefficient 0.55 | Three melodies completed. The row sort with 0.25 N modeled adhesion took 93.44 simulated seconds and passed the scale check. | [Playback and sorting](final_parts_45g_eval.json) |
| Switch return only, 44.7 g, friction 0.55 | All eight off-center presses registered. Maximum final drift was 0.28 mm. | [Press tests](final_parts_nospring_eval.json) |
| Switch return only, 44.7 g, friction 0.75, zero adhesion | The sort failed the scale check. Maximum drift reached 154.36 mm. | [Sorting failures](final_parts_nospring_eval.json) |
| Modified pinch, 44.7 g, friction 0.75, zero adhesion | The scale check still failed. Maximum drift reached 168.98 mm. | [Pinch test](final_parts_sympinch_eval.json) |

A grippy base resisted sliding during a press. During release, one edge could stick while a finger still pushed the top sideways, tipping the key. Several parameters changed between runs, so these examples do not isolate friction or establish a threshold. The successful sorting clip shows one simulated configuration. Reliable physical sorting remains open.
