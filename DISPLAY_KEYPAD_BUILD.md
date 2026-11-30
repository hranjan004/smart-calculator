# Interactive build: DVI text display + PmodKYPD

Date: 2026-11-29. A separate board image in which PicoRV32 draws its own live state on an HDMI monitor and takes input from a Digilent PmodKYPD. Each keypad job runs on the INT8 accelerator and is checked against an independent software multiply on the CPU. The measured UART benchmark wrapper (`board/top.v`) and its evidence are unchanged.

## Hardware and pins

| Device | Port | Pins | Source |
|---|---|---|---|
| 1BitSquared 12-bit DVI Pmod V1.1b | P1A (red/green), P1B (blue, clock, HS/VS/DE) | `board/icebreaker_display.pcf` | reused from the user's verified `mac-performance-lab` iCEBreaker backend |
| Digilent PmodKYPD | P2 | COL4..COL1 = 27, 25, 21, 19; ROW4..ROW1 = 26, 23, 20, 18 | Digilent reference manual (J1 pins 1–4 COL4..COL1, 7–10 ROW4..ROW1) and the official iCEBreaker pcf (P2 pins) |

Columns are driven open-drain, one at a time. Rows use the Pmod's 10 kΩ pull-ups plus the iCE40 internal pull-up.

## Architecture

```text
 12 MHz osc ──SB_PLL40_2_PAD── A: 12 MHz (CPU, accelerator, keypad, UART)
                              └ B: 25.125 MHz (pixel clock)
 PicoRV32 ── RAM 8 KiB ─ accelerator (8 lanes, unchanged)
         └── IO window 0x3000_0000 (soc ENABLE_IO=1; legacy builds keep ENABLE_IO=0)
               ├ 0x00 R keypad state (bit row*4+col)        ├ 0x08 R video frame counter
               ├ 0x04 R key event FIFO head (read pops)      ├ 0x0C R tx busy / W UART byte
               └ 0x1000+4*i W text cell i (40x25, bit 7 = highlight)
 text RAM: 1 KiB dual-clock EBR, written at 12 MHz, read at 25.125 MHz
 font: public-domain font8x8 in logic cells; 16x16 px cells, 640x480 @ 59.82 Hz
```

Memory budget: the 8-lane board build already used all 30 EBRs. This image drops the 512-byte UART report RAM (2 EBR, needed only by the benchmark wrapper) and uses those 2 EBRs for the text RAM. The font is in logic cells, so no new EBR or DSP is needed.

Firmware (`firmware/display.c`, 5,429 bytes): live PC, cycle counter, frame counter and a snapshot of x1–x15; a live keypad map; accelerator jobs with CPU software reference, load/launch/kernel/software cycle counts and the software÷accelerator cycle ratio; a 32-job random self-test; and the −128×−128×256 worst case. Every event is mirrored as text on the USB UART (1 Mbaud) so it can be checked without a camera.

## Verification

| Check | Kind | Result |
|---|---|---|
| Legacy and packed regressions after the `soc.v` IO-port change | Icarus RTL simulation | unchanged: 112,977/111,469 and 35,187/33,679 cycles; legacy firmware hash unchanged |
| `tests/display_tb.v`: CPU + firmware + accelerator + keypad scanner + video, with a behavioural 4×4 matrix | Icarus RTL simulation | PASS: screen text, held-key highlight and release, key entry `1 0 0` + A, accel = CPU result, kernel 16 cycles for length 100; D = 4,194,304 with 35 kernel cycles; B self-test 34 pass / 0 fail; one full frame of 525 lines, 480 DE lines, 640 DE pixels, 800-pixel HS period |
| Synthesis / place and route (`display_top`, 8 lanes) | Yosys 0.55 / nextpnr estimates | 4,460/5,280 LC, 30/30 EBR, 8/8 DSP, 1/1 PLL. CPU clock estimate 25.99 MHz against 12 MHz; pixel clock estimate 27.02 MHz against 25.14 MHz (small margin) |
| Flash programming | Physical | `VERIFY OK`, `cdone: high` |
| Boot + first job over UART | Physical | `JOB len=64 acc=-28585 sw=-28585 kernel=11 load=1612 swcyc=16524 OK`, identical to simulation |
| Video timing generator alive | Physical (UART counter) | frame counter advances about 59.8 frames per CPU second, as expected for 25.125 MHz / 420,000 |
| Picture on monitor, keypad labels | Physical, user observation | see "Hardware session" below |

The frame counter shows the pixel-clock domain is running at the expected rate. It does not show that the TFP410 or the monitor display the picture correctly. Only looking at the screen can confirm that.

The bug found in simulation was a dropped second keypress, because the one-entry event latch was still holding the first. It was replaced by a 4-entry FIFO. An Icarus-specific issue with continuous assigns from memory arrays was avoided by using a packed FIFO vector.

## Rebuild, flash and restore

```sh
cd soc
export RISCV_PREFIX=$HOME/.espressif/tools/riscv32-esp-elf/esp-14.2.0_20260121/riscv32-esp-elf/bin/riscv32-esp-elf-
python3 scripts/build_display.py --lanes 8           # sim + synth + route + pack -> evidence/display-2026-11-29/
iceprog -d s:0x0403:0x6010:ib0K3xH8 evidence/display-2026-11-29/display-8.bin
python3 scripts/uart_listen.py /dev/cu.usbserial-ib0K3xH81 60 /tmp/uart.log   # optional: watch the mirror
# restore the original board image (backup SHA-256 60c4cde5…9a3e, read twice, identical):
iceprog -d s:0x0403:0x6010:ib0K3xH8 ~/accel-soc/flash-backup/board-flash-256k-2026-11-29-pre-exp1.bin
```

## Hardware session

Source is the physical UART mirror, `evidence/display-2026-11-29/uart-interactive.log`. The keys were pressed by the user on the real PmodKYPD.

| UART line (seconds into capture) | Meaning |
|---|---|
| `K:1` `K:2` `K:8` `K:A` (244–248 s) | keys decoded with the expected labels; length entry 128 |
| `JOB len=128 acc=-61141 sw=-61141 kernel=19 load=3148 swcyc=32674 OK` | accelerator = CPU software reference; kernel 19 = ceil(128/8)+3 |
| `K:B` then `SELFTEST pass=33 fail=0` | 32 random-length jobs plus the earlier A job, all matched |
| `K:D` then `WORST len=256 acc=4194304 … kernel=35 … OK` | exact worst-case sum, 35 kernel cycles, same counts as simulation |
| `K:C`, `K:D` | clear and a second worst case |

The CPU, accelerator, keypad scanner and UART are therefore confirmed on the physical board. One irregularity is kept as recorded. After the last `K:D`, two identical `WORST` lines arrived in the same host read with only one `K:D` line before them. Since every key event prints its `K:` line first, the likeliest cause is a lost line on the host/USB side, or a second debounced press whose `K:` line was lost. This was not investigated further. An earlier truncated line (`2334` at 23 s) came from two listener processes briefly reading the same port.

Whether the monitor shows a stable, correct picture still depends on the user's visual confirmation.

## Not done / limits

No measurement of DVI signal quality, power or long-duration stability. The software÷accelerator ratio on screen compares a shift-add RV32I loop against upload+launch cycles. It is a demonstration figure, not a benchmark claim. The register panel shows a snapshot taken at one fixed point in the main loop, not a continuous trace. Only the 8-lane image was routed for the display build.
