# Architecture improvement roadmap

## Start with the measured bottleneck

For the same 256-pair eight-lane workload, physical counters measured 15,393 cycles for CPU load/config, 88 for launch/poll, and 35 for the kernel (contained inside launch/poll). The full suite improves only 1.335% from one to eight lanes. The highest-priority experiment is reducing CPU instruction and memory-transfer overhead, not widening the MAC array.

Baseline eight-lane physical implementation: 4,058 logic cells, all 30 EBR blocks, all 8 DSPs. The earlier 3,452-LC/28-EBR result belongs to a different characterization harness. Use the physical board wrapper for capacity decisions.

## Experiment 1 — firmware and bus profiling

Inspect the emitted RV32I disassembly and count the work in the operand upload loop. Compare pointer hoisting, pointer increments, modest unrolling, or explicitly aligned packed loads. `pairs` is a uint16_t array; the accelerator accepts one pair in the low half of each 32-bit MMIO write. A 32-bit load could feed two existing stores if alignment/bounds are handled correctly. Do not assume the compiler has missed an optimization; inspect its output.

Keep the accelerator and MMIO ABI unchanged for this experiment. Preserve exact vectors, signed results, lengths and suite reporting. Compare load/config cycles and whole-suite cycles; kernel cycles should remain unchanged. Also report binary size and the linker's stack reservation. This is the lowest-cost first improvement and provides a clean software baseline before new hardware.

## Experiment 2 — bounded local data mover

If instruction overhead remains dominant, design a minimal source-address/count/START mechanism to copy packed operand pairs from CPU RAM to scratchpad. Specify arbitration, request/response timing, ownership, alignment, length bounds, error status and reset cancellation before coding. The current RAM/CPU interface is not a multi-master fabric, and the scratchpad has no host readback.

First model the transfer cycle budget. A shared-port copy engine may save CPU instructions but still serialize memory accesses; do not label it a bandwidth improvement without measurement. Preserve legacy CPU-store mode as a comparison path. If a dual-port memory or burst register window is chosen instead, show that Yosys infers the intended memory and fits the board.

Required tests: same vectors and golden outputs, invalid/unaligned sources, zero/oversized counts, competing CPU access with a defined policy, start while active, reset mid-transfer, no accidental write outside bounds, repeated jobs. Report transfer cycles, CPU stall cycles, execution cycles, and full-workload time separately.

## Experiment 3 — reclaim memory capacity

The measurement report buffer and CPU RAM/register file compete with banked scratchpad for EBRs. Before adding buffering, inspect synthesis memory inference and utilization. Evaluate a compact streaming/report strategy or a verified SPRAM adapter for suitable bulk storage. SPRAM is not a drop-in initialized boot ROM: account for initialization, port width, latency, reset and mapping constraints.

A serialized report stream must not contaminate compute timing or drop reports. If it introduces CPU backpressure, version the measurement boundary and retain a comparable counter-only path. Document the resource/performance tradeoff rather than silently changing benchmark semantics.

## Experiment 4 — operand reuse and small tiled GEMM

After improving movement, add a bounded matrix/vector workload that reuses resident operands. Define signed accumulation, dimensions, tail masking, output storage and tile ownership. Keep a fresh-data workload alongside resident-reuse measurements. Start with a small, demonstrably correct matrix product and an independent Python matrix reference; do not call dot-product firmware a neural inference engine.

Double buffering and transfer/compute overlap require resources and explicit independent ownership. Add them only after measuring a transfer/compute bottleneck and showing a feasible memory map.

## Later experiments

Interrupt-driven completion can reduce polling/CPU occupancy; it is not automatically a latency improvement. Explore it only with correct PicoRV32 interrupt integration and firmware tests. Broader randomized bus stalls, protocol properties/assertions and formal checks are useful verification extensions. FPGA-vs-CPU energy comparisons require actual power instrumentation.

## Definition of a completed improvement

- Same baseline workload and independent oracle pass, including all supported lane counts unless an explicitly scoped experiment says otherwise.
- New behavior has meaningful error/reset/ownership tests.
- Baseline files and evidence remain recoverable; new results are separate.
- Before/after records contain workload definitions, tool/compiler options, source hashes, measurement boundaries and resource counts.
- Synthesis and board placement/routing pass when those tools are available. Report unavailable checks; do not substitute a generic harness for board timing.
- At least one measured objective improves, or a negative result is documented with a justified decision to retain the baseline. No invented speedup targets are presented as achieved.

Suggested first deliverable: a reproducible, ABI-compatible upload-loop improvement with unchanged numerical results, followed by a documented choice of whether hardware data movement is worth the resource cost.

## Status log

- 2026-11-29, Experiment 1 (firmware upload loop): implemented and verified in RTL simulation. Packed 32-bit loads cut 256-pair load/config from 15,393 to 4,123 cycles and the 8-lane suite from 111,469 to 33,679 cycles, with ABI and results unchanged. See `EXPERIMENT_1_UPLOAD.md`.
