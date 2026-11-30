# Architecture and programming contract

```text
                 PicoRV32 RV32I (single clock, no caches/IRQ/M extension)
                                     |
                          native valid/ready + byte strobes
                          /            |                  \
              8 KiB boot/data RAM   MMIO accelerator    test mailbox/timer
                                       |
                              ownership + start/status
                                       |
                          LANES synchronous 16-bit banks
                            [signed A8 | signed B8]
                                       |
                              registered INT8 products
                                       |
                           lane-local INT32 accumulators
                                       |
                              INT32 reduction + result
```

## Address map

| Byte address | Access | Meaning |
|---|---|---|
| `0x00000000–0x00001fff` | RW | 8 KiB initialized CPU boot/data RAM; stack grows down from `0x2000` |
| `0x10000000` | W | Command: 1=start; 2=clear done/error |
| `0x10000004` | R | Status: bit 0 busy, bit 1 sticky done, bit 2 sticky error |
| `0x10000008` | RW | Length, 1–256 when launched; reset value 256 |
| `0x1000000c` | R | Signed INT32 result, retained until a new job completes |
| `0x10000010` | R | Active kernel cycles, zeroed on start |
| `0x10000014` | R | Number of lanes |
| `0x10001000+4*i`, `0≤i<256` | W | Pair i: A in bits 7:0, B in 15:8; upper halfword ignored |
| `0x20000000` | W | Test mailbox report word |
| `0x20000004` | W | Test exit code; zero=success |
| `0x20000010` | R | Free-running SoC cycle counter |

The accelerator uses aligned full-word accesses only. Partial writes, misaligned accesses, reads of scratchpad, writes to read-only registers and unmapped accesses in its 64 KiB window complete with sticky error. Invalid reads return `0xbad00000`. The native bus has no error response wire; firmware checks status. An unmapped CPU access outside accelerator/RAM/mailbox terminates the test with `0xbadadd00`.

CPU RAM supports byte strobes and little-endian word layout. PicoRV32 handles instruction alignment and traps; the interconnect is not a general multi-master bus. Each target registers a response and inserts a bubble after acknowledgment. A master must hold address/data/strobes while waiting, then retire the request on valid && ready. The CPU and direct bus testbench exercise this handshake.

## Ownership, reset and errors

1. Firmware writes every operand needed by the next job while idle, then writes length and START.
2. START latches length, clears accumulators/cycle counter/done/error, and owns scratchpad until completion. The pending start pulse counts as busy.
3. Scratchpad writes, length writes and additional START commands while busy are rejected and set error. The running job continues unchanged.
4. Result and done update at completion. The completion `irq` output mirrors sticky done; the CPU does not consume it as an interrupt.
5. CLEAR clears done/error without canceling a running job. Reset cancels work and clears control state; scratchpad contents persist and are unspecified until initialized. CPU RAM is initialized from the firmware image, not cleared on reset.
6. Zero/out-of-range lengths may be stored for diagnostics, but START rejects them. Software must initialize all requested operands; there is no per-word valid tracking.

## Datapath timing

Supported lane counts are 1, 2, 4 and 8. Capacity is 256 pairs; rows per bank are `256/LANES`. Pair index modulo LANES selects the bank, integer division selects the row. Each bank reads synchronously, then registers one signed 8×8 product. Accumulation masks lanes whose logical pair index exceeds length. Arithmetic uses two's-complement INT32; the worst allowed positive result, `256*128*128=4,194,304`, fits exactly without overflow.

The last reduction is registered after accumulation settles. Measured active cycles are `ceil(length/LANES)+3`, counted from the engine's accepted start through completion. MMIO launch, firmware polling, operand loading and reporting are excluded from this counter. The result register remains stable across an in-flight job.

This follows the existing SPL2 banked pipeline, but uses smaller operands and runtime tail masks. A lane sweep compares identical inputs and clock targets; it does not compare the new INT8 workload to the historical INT16 physical UART benchmark as a speedup claim.

## Implementation choices

The CPU has no hardware multiply/divide; accelerator multipliers map to iCE40 DSPs. Firmware uses precomputed golden values and address arithmetic. A packed operand array keeps firmware and its test vectors inside 8 KiB RAM with a 2 KiB stack reservation. The startup sets SP and calls main; the current workload has no mutable globals requiring a BSS/data runtime initializer. A more general firmware runtime would need that initialization.

The first synthesis trial used 16 KiB CPU RAM and required 44 EBR blocks, above the UP5K's 30. Packing firmware vectors allowed 8 KiB RAM. Final resource/timing counts are recorded separately. No external RAM or SPRAM adapter is implemented.
