# Enxame on the Guition S31

This silent APP1 benchmark uses the C3D rasterizer and two flocks of animated
kites. Even indices chase the closest opponent and odd indices flee. All
agents separate on contact, rebound from boundaries and jump under gravity.
Each kite banks as its animation phase advances. The simulation advances
20 ms per frame. Frames per second use elapsed device time including display
synchronization, input, hashing and OS work.

[SwarmStep](../../platforms/celeros/swarm.h) submits a prefix of up to 256
agents to the LP, then shares the rest across the two HP CPUs with JOB1.
Call `begin` with two distinct arrays, render the current array, call
`finish` at the start of the next tick, then swap. Only the application
arrays and the step object survive between ticks. Buffer addresses from
APP1 are never retained. The same integer kernel runs on all three CPUs.
A late result is replaced locally. With an older ABI, the HP handles the
whole simulation. Call `stop` on a long pause to release the LP.

The budget starts at one third of the flock. Eight on-time batches add
eight agents. A late batch cuts the budget by one sixth. A fixed batch of
192 for 512 agents made all 40 deadlines in the short pilot, then missed
or skipped 50 of 240 frames in a longer run. The adaptive run used LP
results in 352 of 360 frames at this workload.

## Device measurements

Guition S31, CelerOS 1.23.0 API 71 bench build, CPU 320 MHz, PSRAM 200 MHz,
panel 46.4 Hz, double buffering, 512 × 300 raster scaled 2× to 1024 × 600.
Each row combines two runs per mode from a single binary, with 30 warm-up
frames and 180 measured frames per run. Order alternates ABBA and BAAB.
The controls use the same spatial grid, dual-core jobs, meshes, initial
state and clock. The LP audio program was disabled.

| Agents | Triangles/frame | HP FPS | HP + LP FPS | FPS change | HP simulation time saved | LP results used |
|---:|---:|---:|---:|---:|---:|---:|
| 384 | 3,072 | 46.01 | 46.27 | +0.55% | 22.67% | 341/360 |
| 416 | 3,328 | 35.09 | 38.84 | +10.70% | 20.32% | 339/360 |
| 448 | 3,584 | 26.51 | 26.94 | +1.61% | 22.38% | 343/360 |
| 512 | 4,096 | 23.01 | 22.98 | −0.13% | 32.41% | 352/360 |

Over 1,440 frames per mode, throughput rose from 30.44 to 31.25 FPS
(+2.67%). HP simulation time fell by 25.08%. At 416 agents, frames above
26 ms fell from 116 to 70. At 512, rendering alone averaged about 22 ms
per frame, exceeding the 21.55 ms refresh interval. Small FPS differences
are within the observed run variation. These results apply to this scene.
Two extra attempts at the middle workloads produced no complete set before
an interruption and a device restart. Only complete runs are in the CSV.

## Reproduction

Use the CelerOS `sdkconfig.lp-game` bench profile documented in
`Documentation/LP_Game.pt-BR.md` in that checkout. The native loader
requires trusted apps and storage. From the C3D root, with both checkouts
side by side, run the host check and build the first pair.

```sh
g++ -std=c++17 -O2 -I../CelerOS/tools/native/common examples/enxame/test.cpp -o build/swarm_test
build/swarm_test
bash examples/enxame/build.sh ../CelerOS
python3 ../CelerOS/tools/celerctl.py -p "$PORT" apps install build/EnxameLP --run
```

Collect the eight `[CLRN] SWARM` lines after automatic exit with
`celerctl logcat --dump` or `celerctl shell 'dmesg 200'`. Repeat with
`bash examples/enxame/build.sh ../CelerOS middle` for 416 and 448 agents.
The package is local to this test. Use a free folder named EnxameLP.

```sh
python3 examples/enxame/report.py
python3 examples/enxame/report.py outer.log middle.log --save build/new.csv
```

The [CSV](s31.csv) header lists log fields in order. Simulation time
includes submission, join, result collection and retries. Render time
includes instance transforms and rasterization. The state checksum folds
all 16 bytes of every agent after every measured tick. All paired checksums
matched, with zero capacity drops. The host test also compares framebuffers.
