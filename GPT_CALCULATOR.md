# GPT-2 smart calculator on the PicoRV32 + INT8 accelerator SoC

Date: 2026-11-29. This is a separate board image. A tiny GPT-2-architecture decoder, trained on the host and quantized to INT8, runs **on the RISC-V CPU**, and every matrix row goes to the INT8 accelerator as a dot product. The final version (v3) is a 32-bit calculator. You enter two numbers of up to 4,294,967,295 with single keystrokes, and the CPU computes every command exactly and immediately. The GPT runs on demand (key `A`, "ask GPT", and key `D`, self-test) for operands inside its trained range (0–255). It generates the answer token by token, including long multiplication built from its own digit and addition steps, and the result is compared with the CPU's. The screen and the key guide are on HDMI. The keypad can also be driven over USB, and every screen is mirrored over USB for exact screenshots.

This is a demonstration of a real transformer running on a 12 MHz soft CPU. It is not a speedup claim, and it is not the GPT-2 checkpoint. The model has the GPT-2 block structure at toy size and was trained from scratch on calculator text.

## Using it (single keystrokes, v3)

Stages: ENTER FIRST NUMBER → `D` → ENTER SECOND NUMBER (the screen suggests the next prime after A; `A` accepts it) → `D` → command menu. While typing, `B` is backspace and `C` clears. In the menu:

| Key | Command (computed on the CPU) |
|---|---|
| 1 / 2 / 3 / 4 | ADD (carry), SUB (borrow), MUL (64-bit product), DIV/MOD (divide-by-zero detection) |
| 5 / 6 | SHL / SHR (bits lost, bits shifted out) |
| 7 | PRIMES BETWEEN (deterministic Miller–Rabin, bases 2, 7, 61; first 40 listed, count for ranges ≤ 100,000) |
| 8 | OVERFLOW / UNDERFLOW for 8, 16 and 32-bit unsigned ranges, for ADD, SUB, MUL, SHL |
| 9 / 0 | BITWISE (AND, OR, XOR, NOT, popcount) / SWAP A and B |
| E | SUGGEST next even, odd and prime for both numbers |
| A | ASK GPT: re-run the last ADD/SUB/MUL/SHL/SHR/next-prime on the transformer, operands 0–255, and compare with the CPU |
| D | GPT SELF-TEST, 8 random prompts |
| B / C | edit second number / new numbers |

`C` aborts a long GPT command or prime search.

## How the GPT computes (key A)

| Command | GPT queries (prompt → answer) |
|---|---|
| ADD | `xxxxx+yyyyy=` → sign + 5 digits (LSB first) |
| SUBTRACT | `aaa-bbb=` → `~` sign for negatives |
| MULTIPLY a×b | long multiplication: `aaa*d=` for each nonzero digit of b, then `xxxxx+yyyyy=` to add the shifted partial products (×10/×100 = appending zero digits). Each step is shown on screen. |
| SHIFT | `aaa<d=` / `aaa>d=` |
| PRIMES BETWEEN | repeated `Paaa=` (next prime) from the lower bound until past the upper bound |
| Suggestions | `Paaa=`, `Eaaa=`, `Oaaa=` |
| Overflow report | ADD, SUB, SHL and the multiply chain, each with its 8-bit flag |

The overflow/underflow decision is made by the CPU from the GPT's numeric answer, and the ALU result is shown next to it.

## Model and training (host)

`gpt/train.py`: learned token and position embeddings, pre-LayerNorm blocks with causal 4-head self-attention and a GELU(tanh) MLP, a final LayerNorm, and an output head tied to the token embedding. Vocabulary is 24 tokens, context is 18. Training uses AdamW with cosine decay and teacher forcing, with the loss on answer tokens only. Every batch also includes random 5-digit additions to encourage a general carry rule. The deployment domain, meaning every query the calculator can issue, has 190,090 cases (`gpt/tasks.py`) and is evaluated exhaustively with greedy decoding.

Deployed model: 2 layers, d = 64, 4 heads, MLP 192, context 18, **86,272 parameters**, 60,000 steps (59 min on the Mac CPU). Results:

| Check | Result |
|---|---|
| float, greedy, all 190,090 prompts | 190,090 correct |
| INT8 integer reference, all prompts | 190,090 correct |
| composed GPT long multiplication, all 65,536 a×b (0..255) | 65,536 correct |
| composed primes-between, all 32,896 intervals in 0..255 | 32,896 correct |

A smaller run (MLP 128, 69,760 parameters) was also 100% in float. After INT8 it lost 2 digit-multiply cases (24 × 9 among them), which broke 96 composed products. The larger model was chosen because it has no INT8 losses. The first version (v1, 3-digit operands, 140,544 prompts) reached 140,543 after INT8 and is kept in `gpt/tasks_v1.py`, `gpt/runs-v1`, `gpt/out-v1`.

## INT8 inference on the SoC

`gpt/quantize.py` folds LayerNorm γ/β into the next linear layer and quantizes weights to INT8 with per-row scales. It also defines exact integer rules for everything else: LayerNorm (integer isqrt), softmax (exp table), GELU (interpolated table), requantization shifts, and argmax. The firmware engine `firmware/gpt/gpt_infer.c` implements the same rules, and a native build of that file is compared against the Python integer model on every one of the 190,090 cases.

Per token, the CPU runs 1,048 accelerator dot products (K = 64 or 192, signed INT8 → INT32 exact). The pair upload, dequantization, attention, LayerNorm and sampling run on PicoRV32.

## Hardware (board/top_gpt.v)

```text
SPI flash @1 MiB --(boot ROM 2 KiB EBR, SPI master 6 MHz)--> 128 KiB SPRAM @0x40000000 (app + INT8 model)
PicoRV32 RV32IM (sequential MUL, software divide) -- accelerator (8 lanes, unchanged)
IO: keypad (P2), DVI text 40x25 (P1A/P1B, box glyphs + palette), UART (mirror, remote keys, screen dumps), SPI flash
```

Final build (`evidence/gpt-v3-2026-11-29-final/`): 5,136/5,280 logic cells, 30/30 EBR, 8/8 DSP, 4/4 SPRAM, 1 PLL. Post-route estimates: CPU 24.39 MHz (target 12 MHz), pixel 25.44 MHz (target 25.14 MHz; small margin). Memory: a 117,644-byte image in SPRAM (code, plus 97 KB of INT8 weights, scales and embeddings) and about 4.6 KB of SPRAM stack. The 8 KiB EBR RAM holds the 1.8 KB boot ROM; after boot it holds the KV cache key half and the screen shadow.

Physical board, all from the UART capture of the scripted demo in `scripts/demo_capture.py`:

| Item | Result |
|---|---|
| boot (flash → SPRAM copy + checksum + read-back) | about 0.9 s |
| GPT queries in the demo (long multiplication 123×45, subtraction, 8-prompt self-test) | 12 / 12 equal to the ALU, 12 / 12 token-identical to the host integer reference (`uart-vs-reference.txt`) |
| cycles per GPT query (12 MHz) | 36.6 M (unary, 9 steps) to 64.2 M (5-digit add, 17 steps) |
| screens captured | 15 (the README now shows GIFs recorded from a later full session, `soc/demo/calc-session.jsonl`) |

The SoC changes are opt-in parameters with legacy defaults: `RAM_WORDS`, `STACK_ADDR`, `ENABLE_SPRAM`, `ENABLE_MUL`, `ENABLE_IO`. The legacy regression is unchanged after all of them (112,977/111,469 cycles; legacy firmware hash `17cc4428…`).

## Bugs found and fixed during bring-up

1. **Recursive `__muldi3`.** The shift-add 64-bit multiply helpers were compiled by GCC back into a 64-bit multiply, which is a call to `__muldi3` itself, so they recursed forever. The board hung inside the first token, after the first projection. A fast-boot RTL simulation traced the PC to `__muldi3`. The fix is 32-bit limb multiplication, and the binary now contains no `__muldi3` call.
2. **`-march=rv32im` emitted `divu`.** The CPU has no divider, so the first division trapped. The fix is to build with `-mno-div`.
3. A testbench used the wrong keypad index, and boot needed about 12M cycles, longer than its first timeout.
4. Memory: the larger model plus the v3 code exceeded 128 KiB of SPRAM by about 1 KB. The EBR RAM was raised to 8 KiB (the legacy size) and reused after boot for the KV cache key half and the screen shadow.
5. One keystroke sent over USB was lost once during a scripted run. The demo driver now waits for the firmware's `K:` echo and resends; the final run needed no resends.

## Reproduce

```sh
cd soc
venv/bin/python gpt/train.py --ff 192 --seed 2 --steps 60000 --out gpt/runs/v2-ff192
venv/bin/python gpt/quantize.py gpt/runs/v2-ff192/model.npz --out gpt/out-ff192
python3 scripts/build_gpt.py --model-dir gpt/out-ff192
iceprog -d s:0x0403:0x6010:ib0K3xH8 -o 1M build/gpt/app-flash.bin          # app + model
iceprog -d s:0x0403:0x6010:ib0K3xH8 evidence/gpt-v3-2026-11-29-final/gpt-8.bin   # bitstream
python3 scripts/uart_listen.py /dev/cu.usbserial-ib0K3xH81 600 uart.log
python3 scripts/check_gpt_uart.py uart.log gpt/out-ff192/int-reference-answers.tsv
python3 scripts/demo_capture.py /dev/cu.usbserial-ib0K3xH81 shots.jsonl && python3 scripts/render_screens.py shots.jsonl ../screenshots
```

Restore the original board image: `iceprog -d s:0x0403:0x6010:ib0K3xH8 ~/accel-soc/flash-backup/board-flash-256k-2026-11-29-pre-exp1.bin`. The 1 MiB region was erased (all 0xFF) before the app was written; its backup is `flash-1MiB-256k-pre-gpt.bin`.

## Limits

Each GPT query takes 3–5 s on the 12 MHz CPU, and the screen shows step progress. That is why arithmetic itself runs on the CPU and the GPT is on demand. Accuracy is measured exhaustively on the supported input ranges only; nothing is claimed outside 0–255 operands. The on-screen ALU check is what makes the calculator trustworthy. The GPT is the demonstration.
