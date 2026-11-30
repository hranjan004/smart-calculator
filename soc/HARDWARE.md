# Physical FPGA measurements — November 29, 2026

**Completed on the attached iCEBreaker V1.1a, serial `ib0K3xH8`.** PicoRV32 executed the real C firmware and drove the INT8 accelerator. Both one-lane and eight-lane builds passed **205 complete runs each**, including five warmups: **6,150 checked dot products total**, of which **6,000 belong to the measured samples**. All CRCs, results and hardware cycle counters passed; every report exactly matches its RTL simulation counterpart.

The original flash image was **restored and verified**, with CDONE high. The board is now running its original flash configuration, not the SoC test image.

## Hardware counter measurements

Native oscillator: **nominal 12 MHz**, no PLL. Counter values below were read from physical hardware over UART. Times are calculated from those counters and the nominal oscillator rate; no independent oscillator-frequency or electrical latency measurement was made.

| Metric | One lane | Eight lanes |
|---|---:|---:|
| 256-pair dot-product kernel | 259 cycles | 35 cycles |
| Kernel time derived at 12 MHz | 21.583 µs | 2.917 µs |
| CPU load/config, same 256-pair case | 15,393 cycles | 15,393 cycles |
| CPU launch/poll, same case | 296 cycles | 88 cycles |
| Complete 15-workload firmware suite | 112,977 cycles | 111,469 cycles |
| Suite time derived at 12 MHz | 9.41475 ms | 9.28908 ms |

The arithmetic kernel improves **7.4×**, while the complete suite uses **1.335% fewer cycles** (1.01353×). Scalar CPU loading dominates. The suite includes boot, scratchpad uploads, checks and mailbox writes; it is not a sustained queued inference benchmark. Eight lanes do not improve end-to-end work by 7.4×.

All 205 runs per variant produced the same hardware counters. The result buffer captures CPU reports without backpressure; UART transmission begins only after firmware exits, so it does not alter the measured execution counters.

## Host-observed request/response latency

One request launches one complete 15-workload suite; one 330-byte response follows. These measurements include host scheduling, USB/FTDI, command reception, CPU execution and report transmission. Five warmups are excluded from the 200 samples per variant.

| Milliseconds | One lane | Eight lanes |
|---|---:|---:|
| Median | 15.098 | 15.000 |
| p95 (nearest rank) | 58.875 | 15.651 |
| Minimum | 13.632 | 14.440 |
| Maximum | 659.383 | 15.903 |

The one-lane run encountered large host/transport outliers despite identical device counters. Runs were sequential (eight lanes first), not randomized independent trials. **Do not interpret this host-latency difference as a demonstrated architectural speedup.** Raw samples retain the outliers; none were discarded. Hardware cycle counts are the controlled comparison.

## Board implementation

Both builds use the existing board's actual pin constraints, a synchronized reset, nominal 12 MHz clock and 1 Mbaud UART. The physical wrapper adds report RAM and serialization hardware, so its resource counts differ from the earlier characterization harness.

| Build | Routed logic cells / 5,280 | EBR / 30 | DSP / 8 | Target | nextpnr estimated Fmax |
|---|---:|---:|---:|---:|---:|
| 1 lane(s) | 3,081 | 23 | 1 | 12 MHz PASS | 26.99 MHz |
| 8 lane(s) | 4,058 | 30 | 8 | 12 MHz PASS | 30.15 MHz |

Fmax values are implementation-tool estimates, not measured hardware frequency limits. The eight-lane board build consumes all EBRs and DSPs. The clock was not swept. No power, energy, thermal, or sustained long-duration reliability measurements were taken.

## Programming and restoration

1. Identified the attached board and its UART interface B (`/dev/cu.usbserial-ib0K3xH81`).
2. Read the first 256 KiB of the original flash into a local backup. This covers the image area touched by the tested images; it is not a full 16 MiB flash dump.
3. Attempted volatile SRAM programming. The programmer returned zero but CDONE remained low; no UART data arrived. This attempt is recorded as failed.
4. Verified the original flash remained unchanged and reloaded it. After explicit user approval, programmed and verified each candidate through flash.
5. Collected 205 runs per candidate, checked CRC/results/counters against the independent reference, and retained every measured host latency.
6. Restored the backed-up 256 KiB, read-back verification passed, CDONE high. Higher flash addresses were not written.

Reproduction instructions and packet specification: [board guide](board/README.md). To repeat physical tests, first preserve the current board image and arrange to restore it; the board is shared with existing projects.

## Evidence

- [Eight-lane summary](evidence/hardware-2026-11-29/summary-8.json) and [all raw runs](evidence/hardware-2026-11-29/measurements-8.jsonl).
- [One-lane summary](evidence/hardware-2026-11-29/summary-1.json) and [all raw runs](evidence/hardware-2026-11-29/measurements-1.jsonl).
- [Session and restoration status](evidence/hardware-2026-11-29/session-status.json) and [restoration log](evidence/hardware-2026-11-29/restore-original.log).
- Build source/firmware hashes, bitstream hashes, pin-level UART simulation logs, board timing reports and programming logs are stored alongside the measurements.

The original-image backup remains locally available in that evidence directory but is excluded from the downloadable source archive. All original accelerator/SoC computation RTL and firmware remain unchanged; this session adds board transport, test/build/measurement scripts and physical evidence.
