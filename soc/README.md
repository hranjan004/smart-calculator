# RISC-V-controlled INT8 accelerator SoC

A runnable RTL/firmware vertical slice extending Silicon Performance Lab's banked eight-lane vector engine. PicoRV32 boots compiled RV32I C firmware, loads signed INT8 operands into local scratchpad banks, launches dot products through memory-mapped registers, polls completion, checks independent Python golden results, and reports cycle measurements.

**Start here:** [architecture and register map](ARCHITECTURE.md) · [verification](TESTING.md) · [measured results](RESULTS.md).

## Physical FPGA validation — November 29, 2026

**6,150 dot products passed on the attached iCEBreaker**, across one- and eight-lane builds. Hardware counters confirm 259 versus 35 cycles for a 256-pair dot product. The complete firmware suite improves only 1.335% in cycles. The original flash image was restored and verified. See [physical measurements and raw evidence](HARDWARE.md) and the [board build/measurement guide](board/README.md).

## Run it

From this repository:

```sh
make -C soc test
make -C soc synth
```

`test` requires Python 3, Icarus Verilog (`iverilog`, `vvp`), and a bare-metal RISC-V GCC/binutils toolchain. It generates deterministic vectors, builds firmware from C/assembly, and runs four lane variants. No Python packages are required. `synth` additionally requires Yosys with iCE40 support and nextpnr-ice40; run `test` first. No command programs a board.

If the toolchain is not on PATH:

```sh
RISCV_PREFIX=/absolute/path/to/riscv32-unknown-elf- make -C soc test
```

The build also discovers an installed Espressif RISC-V toolchain. Compilation explicitly targets `rv32i`/`ilp32`, without compressed, multiply, divide, runtime libraries, or ESP-specific instructions. `riscv64-unknown-elf-` GCC can also emit RV32I. The GitHub Actions workflow runs the regression on Ubuntu; it is included but has **not** been executed remotely.

## Implemented

- Parameterized 1/2/4/8-lane signed INT8 dot product, INT32 accumulation, lengths 1–256, masked tail lanes.
- 512-byte banked synchronous operand scratchpad, pipelined products, per-lane accumulation, final reduction.
- Word MMIO control/status/length/result/cycle/capability registers; completion signal, sticky errors, busy ownership protection and reset cancellation.
- Vendored, pinned PicoRV32 RV32I CPU, 8 KiB boot/data RAM, byte write strobes for CPU RAM, native valid/ready interconnect.
- Bare-metal C firmware and linker/startup code; boot-to-completion simulation and FPGA primitive simulation.
- Independent Python oracle, deterministic randomized regression, synthesized DSP/EBR checks, synthesis and placement/routing characterization.

## Scope and limits

This SoC prototype is validated in simulation and in the documented short physical FPGA test. It is not a trained-model inference system. Operands move through CPU stores; **DMA, AXI, caches, BF16, matrix tiling, double buffering, software interrupt handling and physical power measurements are not implemented; the board wrapper supplies a UART measurement interface**. Completion is exposed by the accelerator, but PicoRV32 interrupts are disabled and firmware polls. No claim of CPU-versus-FPGA speedup is made.

The timing wrappers use automatically assigned pins solely for characterization. They are not wired to the iCEBreaker clock, reset or UART pins. Do not flash their output. Use the separate `board/` port for the validated iCEBreaker pins, clock, reset and firmware image; see `HARDWARE.md` for its physical validation.

## Relationship to existing work

The original `runtime/v2/rtl/vector.v` remains unchanged. Its signed INT16, fixed-256-element banked pipeline is the direct structural baseline for `rtl/int8_dot.v`. This extension changes operand width, masks variable-length tails, adds MMIO ownership and integrates a CPU. It does not replace the working SPL2 UART/runtime/DVI projects or inherit their measured physical performance.

This SoC extends [silicon-performance-lab](https://github.com/hranjan004/silicon-performance-lab).

PicoRV32 comes from [YosysHQ](https://github.com/YosysHQ/picorv32), commit `ef203c2b0a3fb793280f5114941416c425c5b461`; its ISC notice is retained in `vendor/picorv32/COPYING`. No blanket license is added over existing project material.

## Internship design targets

The [Tenstorrent Hardware Intern — Architecture, AI HW & SoC posting](https://job-boards.greenhouse.io/tenstorrentuniversity/jobs/5256691007) motivates three concrete demonstration areas: architectural performance measurements, compute/data-movement RTL verification, and subsystem integration with synthesis/timing analysis. This project supplies evidence for each through lane sweeps, fault-tested memory ownership, a booting RISC-V system, and separate kernel/application/resource measurements. Power remains unmeasured; resource counts and timing estimates are not a complete PPA result.
