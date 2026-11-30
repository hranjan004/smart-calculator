# Verification and reproducibility

Run `make -C soc test`, then `make -C soc synth` from the repository. Tests exit nonzero on mismatch, CPU trap, firmware failure or timeout. Build products go to ignored `soc/build/`; evidence logs and JSON go to `soc/evidence/`. The GitHub workflow automates the functional regression but has not been run on GitHub in this task.

## Independent checks

| Layer | Check |
|---|---|
| Python golden model | Seed 142; Python integer `sum(a*b)` over signed INT8 lists, no RTL-derived arithmetic |
| Direct MMIO RTL | 40 vectors × 4 lane counts; exact results and cycle counts |
| Integration | PicoRV32 executes compiled C; 15 representative vectors × 4 variants; firmware and Python harness both check outputs |
| FPGA mapping | Same 40-vector MMIO/fault suite on synthesized DSP/EBR netlists for all 4 variants |
| Full mapped SoC | Eight-lane synthesized CPU/RAM/accelerator runs firmware; mailbox output and total cycles compared exactly with RTL |
| Existing project | SPL2 original vector/link/queue RTL and four host transport tests rerun in isolated copy |
| Synthesis | Yosys `check -assert` after technology mapping |
| Timing | nextpnr UP5K-SG48, seed 1, 20 MHz constraint; accelerator and full-SoC characterization harnesses |

The 40 vectors include lengths 1, 2, 7, 8, 9, 15, 31, 64, 127, 255, 256; all-negative extremes, mixed extreme signs, maximum positive inputs, zero inputs, and 25 further deterministic randomized lengths/data sets. Tail tests follow earlier larger jobs so stale scratch values cannot accidentally satisfy a zero-tail assumption.

Each direct/MMIO mapped variant also checks invalid length 0/257, unsupported partial writes, misalignment, unmapped register access, write-only scratchpad reads, scratchpad end bounds, busy writes, busy length changes, duplicate start, sticky error clearing, completion signaling, reset during execution, and successful reuse after reset. Assertions enforce bounded bus and execution completion.

## Measurement boundaries

- `kernel_cycles`: internal engine counter, excluding command delivery and CPU polling.
- `load_and_config_cycles`: CPU timer difference surrounding operand upload and length configuration. Includes firmware loop/instruction overhead and timer reads.
- `launch_and_poll_cycles`: CPU timer difference around START and polling. Includes MMIO, polling granularity and timer overhead, not just arithmetic.
- `soc_cycles`: testbench clocks from reset release to successful exit, including boot, all workloads, checks and report writes.
- nextpnr Fmax: tool estimate for a specific placed/routed characterization harness and seed; not a hardware measurement or guaranteed clock.

The testbench's 10 ns clock period is a simulation convenience, **not** evidence of 100 MHz timing closure. No wall-clock simulator runtime is presented as accelerator performance.

## Not covered

No formal proof, exhaustive ISA validation, randomized bus wait states, CDC analysis, independent electrical timing or power measurements. Real-board boot and hardware counter measurements were subsequently validated; see [HARDWARE.md](HARDWARE.md). This is a single-clock design. Core correctness relies on the established PicoRV32 implementation plus the exercised firmware paths. MMIO is single-owner; DMA/multi-master contention and interrupts are outside scope.

The timing harness pins are unconstrained and automatically chosen. This permits internal implementation characterization but does not validate iCEBreaker board wiring, external input/output timing, clock source or reset synchronization. The full mapped simulation checks functionality, not SDF-annotated timing.
