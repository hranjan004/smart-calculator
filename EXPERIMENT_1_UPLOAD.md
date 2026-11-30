# Experiment 1: ABI-compatible operand upload loop

Date: 2026-11-29. Status: **verified in simulation and on the physical iCEBreaker** (same-session control and candidate, 205 runs each; see "Physical results").

## What changed

Only firmware and scripts changed. The RTL, MMIO ABI, vectors, oracle, report format and 330-byte packet are unchanged.

`firmware/main.c` has three compile-time upload variants, selected by `FW_VARIANT` in `scripts/build_firmware.py`:

| Variant | Code | Purpose |
|---|---|---|
| `legacy` | original inline indexed loop | baseline; image byte-identical to the baseline (`firmware.hex` SHA-256 `17cc4428…9db4`, matches `baseline-evidence/hardware-2026-11-29/board-8-build.json`) |
| `hoisted` | same indexed loop in a helper taking a pointer | isolates the effect of hoisting `offsets[t]` out of the loop |
| `packed` (default) | align source, then each aligned 32-bit RAM load feeds two pair stores (`w` and `w>>16`), unrolled 4 loads / 8 stores, halfword tail | the optimization |

Why `packed` is legal under the existing ABI: `rtl/accelerator.v` writes `wdata[15:0]` into the scratchpad and requires only a full-word strobe, so bits 31:16 of a pair store are ignored. A new MMIO regression check (`UPPER_HALF_IGNORED`) now writes pairs with `0xdead` in the upper half for all lane counts and checks the result, so this assumption is tested rather than assumed.

Disassembly finding (legacy): the inner loop was 12 instructions per pair. `offsets[t]` was reloaded every iteration because the volatile MMIO stores block the compiler from proving it unchanged. Each pair also cost a separate `lhu` plus index arithmetic.

## Results: Icarus RTL simulation (PicoRV32 + real compiled firmware + accelerator), not hardware

Compiler: `riscv32-esp-elf-gcc` esp-14.2.0_20260121, `-march=rv32i -mabi=ilp32 -Os`, same flags as baseline. All 15 workloads match the independent Python oracle. The kernel and launch/poll counts are identical in all variants.

| Metric (8 lanes unless noted) | legacy | hoisted | packed | packed vs legacy |
|---|---:|---:|---:|---:|
| Load/config, 256-pair case | 15,393 | 13,608 | 4,123 | 3.73× fewer |
| Load/config, sum of 15 cases | 108,435 | 95,947 | 30,213 | 3.59× fewer |
| Kernel, 256-pair case | 35 | 35 | 35 | unchanged |
| Launch/poll, 256-pair case | 88 | 88 | 88 | unchanged |
| Whole suite, 8 lanes | 111,469 | 98,988 | 33,679 | 3.31× fewer cycles |
| Whole suite, 4 lanes | 111,703 | 99,222 | 33,913 | |
| Whole suite, 2 lanes | 112,067 | 99,586 | 34,277 | |
| Whole suite, 1 lane | 112,977 | 100,496 | 35,187 | 3.21× fewer cycles |
| `.text` bytes | 4,142 | 4,150 | 4,426 | +284 B |
| Stack frame of `main` | 32 B | | 48 B | 2 KiB reservation unchanged |

Legacy numbers reproduce the baseline exactly (112,977 and 111,469).

Lane scaling now matters more. One-lane to eight-lane suite improvement rises from 1.335% fewer cycles (legacy) to 4.29% fewer cycles (packed), because load/config shrank while the kernel saving stayed the same.

Negative result: very short jobs got slower. For length 1, load/config goes from 93 to 151 cycles, and for length 2 from 153 to 166. Packed wins from length 7 upward. The extra cost is alignment and loop-count setup. A `n<4` fast path could recover it but was not added, so the measured variant stays simple.


## Physical results (iCEBreaker V1.1a `ib0K3xH8`, 2026-11-29, hardware cycle counters over UART)

Same session, same board. The control reprogrammed the original baseline bitstreams. Each row has 200 measured runs plus 5 warmups, and every run passed CRC, the result checks and the kernel-cycle checks.

| Build | Suite cycles (all runs identical) | 256-pair load/config | Kernel | Launch/poll | Host round-trip median / p95 / max (ms) |
|---|---:|---:|---:|---:|---|
| Control, 8 lanes (baseline bitstream) | 111,469 | 15,393 | 35 | 88 | 15.090 / 15.45 / 15.966 |
| Packed, 8 lanes | **33,679** | **4,123** | 35 | 88 | 15.061 / 15.364 / 15.609 |
| Control, 1 lane | 112,977 | 15,393 | 259 | 296 | 15.096 / 15.316 / 27.645 |
| Packed, 1 lane | **35,187** | **4,123** | 259 | 296 | 15.071 / 15.359 / 15.545 |

The physical counters equal the simulation values exactly. At the nominal 12 MHz, the 8-lane suite drops from 9.289 ms to 2.807 ms of device execution. The host round-trip does not improve. It is dominated by the 330-byte 1 Mbaud response (about 3.3 ms of wire time) plus USB and host scheduling, so the firmware gain does not appear at the host boundary. It is reported, not claimed. The packed 8-lane bitstream routed with 4,058/5,280 LC, 30/30 EBR, 8/8 DSP and a nextpnr estimate of 30.15 MHz (PASS at 12 MHz). Afterwards the original 256 KiB image was restored, read back identical, with `cdone: high`. Evidence is in `soc/evidence/hardware-2026-11-29-exp1-control/` and `soc/evidence/hardware-2026-11-29-exp1-packed/`.

## Physical test status (historical note)

- Toolchain and board were present on the host. The 256 KiB flash backup was read twice (identical), SHA-256 `60c4cde5…9a3e`, which matches the original image recorded by the baseline session. The backup is saved at `~/accel-soc/flash-backup/` (read-only, not bundled).
- The 8-lane packed board build passed the pin-level UART two-run simulation. Synthesis, place and route were in progress when the host disconnected from the session. **No routed resource counts, timing or bitstream for the packed build are claimed.**
- **The board was not programmed in this session.** It still holds its original image.

To finish on the host, from `soc/`:

```sh
export RISCV_PREFIX=$HOME/.espressif/tools/riscv32-esp-elf/esp-14.2.0_20260121/riscv32-esp-elf/bin/riscv32-esp-elf-
FW_VARIANT=packed EVIDENCE_DIR=evidence/exp1-upload-packed python3 scripts/regress.py
for L in 8 1; do FW_VARIANT=packed EVIDENCE_DIR=evidence/exp1-upload-packed \
  HW_EVIDENCE_DIR=evidence/hardware-2026-11-29-exp1-packed python3 scripts/build_board.py --lanes $L; done
sh scripts/run_exp1_hardware.sh   # flashes the board: backup check, control+packed runs, verified restore
```

`run_exp1_hardware.sh` refuses to start unless the board's current flash matches the backup. It programs the original baseline bitstreams (same-session control) and the packed bitstreams, runs 205 checked runs each, and restores and read-back-verifies the original image on exit, including after a failure. Expected evidence: `measure-{8,1}.log` and `summary-{8,1}.json` in both `evidence/hardware-2026-11-29-exp1-control/` and `…-exp1-packed/`, plus `restore-status.txt` containing `RESTORE VERIFIED`. Since the change is firmware-only and the kernel and report path are unchanged, the expected physical counters equal the simulation values above (packed 8-lane suite 33,679). Any difference is a finding, not noise, because the baseline counters were bit-identical across all 205 runs.

## Decision for the next data-movement step

After packing, the 256-pair upload costs about 16.1 CPU cycles per pair. The unrolled loop spends 19 instructions per 8 pairs, and 8 of those are MMIO stores, each paying the registered-response plus bubble handshake. Further firmware tuning is near the CPU-store floor. The next bounded step is roadmap Experiment 2, a local copy engine.

Resource and ownership plan (design, not implemented):

- **No new EBR or DSP.** The board is at 30/30 EBR and 8/8 DSP. The mover reuses the existing CPU RAM and scratchpad ports. Budget is control logic only (source/count registers, address counter, FSM, arbiter mux), within the 1,222 free logic cells (4,058/5,280 used).
- **MMIO, versioned additively:** `0x18` source byte address (word-aligned, inside 0x0000–0x1fff), `0x1c` pair count (1–256), command `3` = COPY. The legacy pair-store path remains for comparison.
- **Ownership:** COPY sets busy, and the mover owns the scratchpad write port and has priority on the CPU RAM port. CPU RAM accesses stall by withholding ready (no wire changes to PicoRV32). Scratch/length/START writes while copying set sticky error, as today. Reset cancels the copy and clears control state.
- **Errors (sticky, no copy started):** unaligned source, source+count beyond RAM, count 0 or above 256, COPY while busy.
- **Cycle model to verify, not a result:** one RAM word read per cycle supplies two pairs, and a 1-pair/cycle scratch write gives about 256 + small overhead cycles for 256 pairs, against 4,123 now. The CPU is stalled rather than free, so this is a CPU-instruction and latency saving, not a bandwidth claim.
- **Required tests:** same oracle vectors through both paths, invalid/unaligned/out-of-range sources, zero/oversized counts, CPU RAM access during copy, COPY/START while active, reset mid-copy, no writes outside `[0,count)`, repeated jobs, all lane counts, and then a board route proving it still fits at 12 MHz.
