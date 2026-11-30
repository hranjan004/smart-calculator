# Smart Calculator: PicoRV32 + INT8 accelerator SoC with a tiny GPT-2, on an iCEBreaker FPGA

A RISC-V SoC on a Lattice iCE40UP5K (iCEBreaker V1.1a) that works as a 32-bit keypad calculator with an HDMI screen. It also runs a tiny GPT-2-architecture transformer **on the RISC-V CPU itself**, with every matrix row executed by a custom INT8 dot-product accelerator.

## Demo

### 1. Entering two 32-bit numbers (single keystrokes, `B` = backspace)
![number entry](gifs/01-number-entry.gif)

### 2. Arithmetic on the CPU: add, subtract, multiply, divide, shifts, swap, divide by zero
![arithmetic](gifs/02-arithmetic.gif)

### 3. Primes between, overflow / underflow table, bitwise, suggestions, editing the second number
![primes, overflow, bitwise](gifs/03-primes-overflow-bitwise.gif)

### 4. ASK GPT: the tiny GPT-2 reproduces long multiplication, subtraction, next prime and a shift
![ask gpt](gifs/04-ask-gpt.gif)

### 5. GPT self-test: 8 random prompts through the transformer
![gpt self-test](gifs/05-gpt-self-test.gif)

*Every frame is the board's own screen: the 40x25 text memory the CPU wrote, mirrored over USB and rendered with the same font ROM and colours as the HDMI video hardware (a pixel reconstruction, not a camera recording). Inputs were sent over the USB UART remote-key channel, which the firmware handles exactly like the physical PmodKYPD keys. The caption bar names the physical input and the real time the board took; waits longer than 2.2 s are shortened and labelled with their real length.*

## What it does

You enter **two numbers** on a Digilent PmodKYPD. Each can be up to 4,294,967,295 (32-bit unsigned), and `D` accepts each number. Then **one key** picks a command:

| Key | Command | Notes |
|---|---|---|
| 1 | ADD | 64-bit exact result, carry |
| 2 | SUBTRACT | signed result, borrow |
| 3 | MULTIPLY | full 64-bit product and high word |
| 4 | DIVIDE / MODULO | quotient and remainder, divide-by-zero detection |
| 5 / 6 | SHIFT LEFT / RIGHT | bits lost / shifted out |
| 7 | PRIMES BETWEEN | deterministic Miller–Rabin for all 32-bit values; count + list |
| 8 | OVERFLOW / UNDERFLOW | table for 8, 16 and 32-bit unsigned ranges |
| 9 | BITWISE | AND, OR, XOR, NOT, popcount |
| 0 | SWAP A, B | |
| E | SUGGEST | next even / odd / prime of both numbers |
| A | **ASK GPT** | re-runs the last command on the transformer (operands 0–255) and compares |
| D | GPT SELF-TEST | 8 random prompts through the transformer |
| B / C | edit second number / new numbers | `B` is also backspace while typing |

All arithmetic runs directly on the RV32IM CPU (exact and immediate). The GPT is the "smart" part. It generates answers token by token, it can do long multiplication by chaining its own digit-multiply and addition steps, and the screen always shows its output next to the CPU's exact result.

## Results

| Check | Kind | Result |
|---|---|---|
| Float model, all 190,090 calculator prompts (greedy decoding) | host | 190,090 / 190,090 |
| INT8 model (bit-exact integer reference), all prompts | host | 190,090 / 190,090 |
| GPT long multiplication, every a×b with a,b in 0..255 | host composition | 65,536 / 65,536 |
| GPT primes-between, every interval in 0..255 | host composition | 32,896 / 32,896 |
| Firmware inference C code vs Python integer reference | native build | 190,090 / 190,090 identical tokens |
| Board demo: GPT token sequences vs host reference | **physical board** | 12 / 12 identical, 12 / 12 equal to the ALU; self-test 8 / 8 |
| FPGA utilisation | nextpnr | 5,136/5,280 LC, 30/30 EBR, 8/8 DSP, 4/4 SPRAM, 1 PLL |
| Timing (post-route estimate) | nextpnr | CPU 24.4 MHz vs 12 MHz target; pixel 25.44 MHz vs 25.14 MHz |
| GPT query time | physical, counters | 36.6–64.2 M cycles (3.1–5.4 s at 12 MHz) per query |

The model has the GPT-2 block structure at toy size: learned token and position embeddings, 2 pre-LayerNorm blocks, 4-head causal self-attention, a GELU MLP, and a tied output head. It has 86,272 parameters, d = 64, context 18, and 24 tokens. It was trained from scratch on calculator text (60,000 AdamW steps, about 59 min on a laptop CPU). It is **not** OpenAI's GPT-2 checkpoint, and nothing is claimed outside the trained 0–255 operand ranges.

## Architecture

```text
SPI flash @1 MiB --boot ROM (EBR)--> 128 KiB SPRAM @0x4000_0000 : app code + INT8 model (117 KB image)
PicoRV32 RV32IM (sequential multiplier, software divide) --MMIO--> INT8 dot-product accelerator (8 lanes, 8 DSPs)
IO 0x3000_0000: PmodKYPD scanner (P2) | 40x25 text DVI 640x480 (P1A/P1B) | UART 1 Mbaud (mirror + remote keys) | SPI flash
```

Each generated token runs about 1,050 accelerator dot products (K = 64 or 192, signed INT8 → INT32). LayerNorm (integer square root), softmax (exp table), GELU (interpolated table), dequantization and sampling run on the CPU, following the exact integer specification in `soc/gpt/quantize.py`.

## Repository map

| Path | Content |
|---|---|
| `GPT_CALCULATOR.md` | full technical write-up, verification, bring-up bugs |
| `soc/gpt/` | task definition, training, INT8 quantization + integer reference + export |
| `soc/firmware/gpt/` | boot ROM, calculator app, integer GPT engine, runtime helpers |
| `soc/board/top_gpt.v`, `icebreaker_gpt.pcf` | board top and pins |
| `soc/rtl/` | SoC, accelerator, SPRAM wrapper; `soc.v` features are opt-in, legacy defaults unchanged |
| `soc/scripts/build_gpt.py`, `record_session.py`, `make_gifs.py`, `check_gpt_uart.py` | build, recorded board session, GIF rendering, hardware-vs-reference check |
| `soc/evidence/gpt-v3-2026-11-29-final/` | logs, bitstream, app image, UART captures of the final build |
| `gifs/`, `soc/demo/` | demo GIFs, the key plan and the raw board session they were made from |
| `EXPERIMENT_1_UPLOAD.md`, `DISPLAY_KEYPAD_BUILD.md`, `soc/HARDWARE.md` | earlier measured SoC work this builds on |

## Build and run

```sh
cd soc
python3 -m venv venv && venv/bin/pip install torch numpy
venv/bin/python gpt/train.py --ff 192 --seed 2 --steps 60000 --out gpt/runs/v2-ff192
venv/bin/python gpt/quantize.py gpt/runs/v2-ff192/model.npz --out gpt/out-ff192
python3 scripts/build_gpt.py --model-dir gpt/out-ff192          # native check + bitstream
iceprog -o 1M build/gpt/app-flash.bin                           # app + model into flash
iceprog evidence/gpt-v3-2026-11-29-final/gpt-8.bin              # bitstream
python3 scripts/record_session.py /dev/cu.usbserial-XXXX1 demo/plan-calculator.json demo/calc-session.jsonl && python3 scripts/make_gifs.py demo/calc-session.jsonl ../gifs
```

Toolchain: Yosys 0.55, nextpnr-ice40, IceStorm, Icarus Verilog 12, riscv32-esp-elf-gcc 14.2, PyTorch 2.15. Third-party code: PicoRV32 (ISC licence, `soc/vendor/picorv32`) and font8x8 (public domain, `soc/board/third_party`).
