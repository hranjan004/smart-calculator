# Simulation and implementation results — November 16, 2026

**Update:** [November 29 physical FPGA measurements](HARDWARE.md) validate the one- and eight-lane results. The report below preserves the earlier simulation-only scope.

All numbers below come from this extension's local simulation or implementation tools. No board was programmed, no physical power was measured, and no old SPL2 hardware number is reused as a measurement of this SoC.

## Same-workload lane sweep

| Lanes | 256-pair kernel cycles | Full 15-workload firmware suite cycles | Accelerator LUT4 | EBR | DSP | Accelerator harness routed LC | Harness Fmax estimate (MHz) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 259 | 112,977 | 270 | 1 | 1 | 574 | 35.43 |
| 2 | 131 | 112,067 | 375 | 2 | 2 | 699 | 35.04 |
| 4 | 67 | 111,703 | 602 | 4 | 4 | 990 | 34.04 |
| 8 | 35 | 111,469 | 1057 | 8 | 8 | 1541 | 33.26 |

Every accelerator harness passes the 20 MHz constraint (UP5K-SG48, seed 1). LUT4 counts describe the accelerator alone; routed LC/Fmax include its low-pin-count input/output characterization registers. Do not compare those two cell categories as equivalent area measures.

Eight lanes reduce the 256-pair kernel from **259 to 35 cycles (7.4×)**. At the common 20 MHz target these counts correspond to 12.95 and 1.75 microseconds respectively; these are calculated times, not physical latency measurements. For arbitrary lengths the measured kernel counter follows `ceil(N/LANES)+3`.

## Data movement dominates this vertical slice

For the 256-pair random workload (case 10, result 41,459):

| Lanes | CPU load/config cycles | CPU launch/poll cycles | Kernel cycles (contained within launch/poll interval) |
|---:|---:|---:|---:|
| 1 | 15,393 | 296 | 259 |
| 2 | 15,393 | 166 | 131 |
| 4 | 15,393 | 114 | 67 |
| 8 | 15,393 | 88 | 35 |

The full firmware suite improves only **1.0135×**, or **1.33% fewer cycles**, from one to eight lanes. Packed operand loads and scalar MMIO stores dominate. The suite includes initialization, checks and reporting; it is not a saturation benchmark. CPU load/config and launch/poll include timer/instruction overhead. The practical next step is a measured burst data mover or operand reuse experiment, not an unsupported claim that more lanes accelerate the full application by 7.4×.

## Complete eight-lane SoC

- Firmware binary and packed test vectors: **4,142 bytes**, with 8 KiB CPU memory and a linker-enforced 2 KiB stack reservation.
- Technology mapping: **2,817 LUT4**, **28 EBR**, **8 DSP**.
- Routed full-SoC characterization harness: **3,452/5,280 logic cells**, **28/30 EBR**, **8/8 DSP**.
- 20 MHz target: **PASS**; nextpnr post-route estimate **28.96 MHz**.
- Full synthesized CPU/RAM/accelerator firmware simulation: **PASS**, identical mailbox reports and **111,469** total clocks to the RTL eight-lane run.

There is no DSP headroom and only two EBRs remain. The initial 16 KiB CPU-memory trial needed 44 EBRs; firmware packing and a smaller RAM reduced the final count to 28. SPRAM is unused. These are FPGA resource/timing estimates, not ASIC area or silicon PPA measurements.

The complete SoC timing run includes `soc_timing_top.v`, which serializes mailbox output to limit pin count. Pins are automatically assigned. This confirms internal fit/timing for that harness, **not iCEBreaker board pin compatibility**, external I/O timing, reset synchronization, or physical boot. No flashable board release is supplied.

## Validation evidence

- 160 direct golden-vector RTL checks (40 × four lane counts), plus invalid-command/busy/reset tests for every variant.
- 60 CPU/C firmware workloads (15 × four lane counts), independently checked by the firmware and Python driver.
- The same 160 vector checks and control fault tests repeated after mapping to DSP/EBR primitives.
- An additional 15 workloads executed by the full eight-lane mapped SoC, cycle-matched against RTL.
- Existing SPL2 vector/link/queue and host transport regression: passed in the isolated repository copy.
- All 222 original tracked files match the original checkout byte-for-byte. CI workflow supplied; remote CI not run.

Raw records: [functional results](evidence/results.json), [accelerator synthesis](evidence/synthesis.json), [full SoC synthesis](evidence/soc-synthesis.json), [full timing report](evidence/soc-timing.json), [mapped SoC log](evidence/soc-mapped-test.log), [legacy regression](evidence/legacy-regression.log), [tool versions](evidence/tools.json). Full synthesis, route, MMIO and CPU logs are retained beside these files.

Remaining work: DMA/bulk transfer, operand reuse or tiled GEMM, interrupt handling, board pin/clock/reset integration and loading, physical performance/power measurement. Those features are not represented as implemented.
