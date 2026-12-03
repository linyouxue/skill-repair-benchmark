---
name: flight-plan-parser
description: Use to parse natural-language takeoff, hover, land, and point-to-point commands into independent simulation start/goal states and deadlines.
---

# Parse one flight command per input file

The parser is bundled in `position-controller-trajectory-planner/scripts/quadrotor.py` as `parse_command(text)`, returning `Command(mode, start, goal, duration)`. Parse the text, not the file ID; IDs determine only the output directory name. Do not carry pose, time, or controller state between independent files.

| Form | `mode` | Start `[x,y,z]` at time 0 | Goal at time `t` |
|---|---|---|---|
| `Take off to <h> m height in <t> seconds` | `takeoff` | `(0,0,0)` | `(0,0,h)` |
| `Hover at <h> m height for <t> seconds` | `hover` | `(0,0,h)` | `(0,0,h)` |
| `Land from <h> m height in <t> seconds` | `land` | `(0,0,h)` | `(0,0,0)` |
| `Fly from (x,y,z) to (x',y',z') in <t> seconds` | `fly` | explicit `from` point | explicit `to` point |

Start in the specified position at rest. In particular, hover is a **hold at height**, not a step from the ground, and a land command starts at its stated altitude. The command grammar does not specify yaw; use fixed yaw zero. If your planner accepts the older waypoint format, a single command maps to two columns `[x,y,z,yaw]`, two times `[0,t]`, and one mode tag. Thus `N` waypoints imply `N−1` segments, with start and goal allowed to be identical.

Use anchored, case-insensitive matches with a numeric pattern accepting signed decimals. Allow whitespace around coordinate delimiters and trim the whole input. Convert to floats; reject nonfinite numbers, nonpositive duration, negative altitude (world floor at `z=0`), and unrecognized or extra commands rather than falling back to hover. Preserve fractional seconds, negative horizontal coordinates, and nonzero starting coordinates/heights. Preserve a stem such as `001` as text when constructing `/root/results/001/`.

If extending to multiple commands in **one** file, carry the ending pose and time into the next segment and reject conflicting explicitly specified start poses; never splice with a jump. The supplied CLI intentionally accepts one command per file and evaluates each against its own mode and goal.
