import os,shutil,subprocess
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
prefix=os.environ.get('RISCV_PREFIX')
if not prefix:
 for name in ('riscv32-unknown-elf-','riscv64-unknown-elf-','riscv32-esp-elf-'):
  if shutil.which(name+'gcc'):prefix=name;break
if not prefix:
 candidates=sorted((Path.home()/'.espressif/tools/riscv32-esp-elf').glob('*/riscv32-esp-elf/bin/riscv32-esp-elf-gcc'))
 if candidates:prefix=str(candidates[-1])[:-3]
if not prefix:raise SystemExit('Set RISCV_PREFIX to a RISC-V GCC toolchain prefix')
subprocess.run([prefix+'gcc','--version'],check=True)
subprocess.run([prefix+'gcc','-march=rv32i','-mabi=ilp32','-Os','-ffreestanding','-fno-builtin','-nostdlib','-fno-pic','-msmall-data-limit=0',*({'legacy':['-DFW_LEGACY_UPLOAD'],'hoisted':['-DFW_HOISTED_UPLOAD'],'packed':[]}[os.environ.get('FW_VARIANT','packed')]),'-Ibuild','-Wl,--no-relax','-Wl,-T,firmware/link.ld','-Wl,-Map,build/firmware.map','firmware/start.S','firmware/main.c','-o','build/firmware.elf'],check=True)
subprocess.run([prefix+'objcopy','-O','binary','build/firmware.elf','build/firmware.bin'],check=True)
data=Path('build/firmware.bin').read_bytes()
assert len(data)<6144
print('Firmware variant:',os.environ.get('FW_VARIANT','packed'));print('Firmware bytes:',len(data))
data=data.ljust(8192,b'\0')
Path('build/firmware.hex').write_text(''.join(f'{int.from_bytes(data[i:i+4],"little"):08x}\n' for i in range(0,len(data),4)))
