#!/bin/sh
# Experiment 1 physical run: same-session baseline control vs packed-upload firmware.
# Backs up flash, programs each candidate with verify, measures, and ALWAYS restores the backup.
# Run from soc/ on the host with the iCEBreaker attached. Writes only to new evidence dirs.
set -eu
SERIAL=ib0K3xH8
DEV="s:0x0403:0x6010:$SERIAL"
PORT=${PORT:-/dev/cu.usbserial-${SERIAL}1}
BACKUP=${BACKUP:-../../flash-backup/board-flash-256k-2026-11-29-pre-exp1.bin}
EXPECT_SHA=60c4cde5c7453ddd4920c04a691c58a8555c92f9a05923f3f3009f9036ab9a3e
CTRL=evidence/hardware-2026-11-29-exp1-control
PACK=evidence/hardware-2026-11-29-exp1-packed
export PATH=/opt/homebrew/bin:$PATH

[ "$(shasum -a 256 "$BACKUP" | cut -d' ' -f1)" = "$EXPECT_SHA" ] || { echo "backup hash mismatch"; exit 1; }
iceprog -d "$DEV" -R 256k -r /tmp/exp1-now.bin >/dev/null 2>&1
cmp -s /tmp/exp1-now.bin "$BACKUP" || { echo "board flash differs from backup; stop and re-back-up"; exit 1; }

restore() {
  echo "Restoring original image"
  iceprog -d "$DEV" "$BACKUP" > "$PACK/restore-original.log" 2>&1
  iceprog -d "$DEV" -R 256k -r /tmp/exp1-after.bin > "$PACK/restore-readback.log" 2>&1
  if cmp -s /tmp/exp1-after.bin "$BACKUP" && grep -q 'cdone: high' "$PACK/restore-original.log"; then
    echo "RESTORE VERIFIED (read-back identical, cdone high)" | tee "$PACK/restore-status.txt"
  else
    echo "RESTORE FAILED - reprogram $BACKUP manually" | tee "$PACK/restore-status.txt"; exit 2
  fi
}
trap restore EXIT

mkdir -p "$CTRL" "$PACK"
cp ../baseline-evidence/hardware-2026-11-29/board-8.bin ../baseline-evidence/hardware-2026-11-29/board-1.bin "$CTRL/"
for L in 8 1; do
  [ -f "$PACK/board-$L.bin" ] || { echo "missing $PACK/board-$L.bin; run build_board.py first"; exit 1; }
  for D in "$CTRL" "$PACK"; do
    iceprog -d "$DEV" "$D/board-$L.bin" > "$D/program-flash-$L.log" 2>&1
    grep -q 'cdone: high' "$D/program-flash-$L.log" && ! grep -q 'Found difference' "$D/program-flash-$L.log" || { echo "program failed: $D lanes $L"; exit 1; }
    sleep 1
    HW_EVIDENCE_DIR="$D" python3 scripts/measure_board.py --port "$PORT" --lanes "$L" | tee "$D/measure-$L.log"
  done
done
