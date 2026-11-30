#!/usr/bin/env python3
"""Build and verify the interactive display/keypad board image (board/top_display.v).
Firmware -> full-system simulation -> Yosys -> nextpnr (12 MHz CPU + 25.125 MHz pixel clock) -> icepack.
Evidence goes to $HW_EVIDENCE_DIR (default evidence/display-2026-11-29). Does not program hardware."""
import argparse,subprocess,json,hashlib,os,re,shutil
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
ap=argparse.ArgumentParser();ap.add_argument('--lanes',type=int,choices=[1,2,4,8],default=8)
ap.add_argument('--skip-sim',action='store_true');a=ap.parse_args()
e=Path(os.environ.get('HW_EVIDENCE_DIR','evidence/display-2026-11-29'));e.mkdir(parents=True,exist_ok=True)
Path('build').mkdir(exist_ok=True)
def run(cmd,name,timeout=1200):
 p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout)
 (e/(name+'.log')).write_text(p.stdout)
 if p.returncode:raise RuntimeError(f'{name} failed\n'+p.stdout[-4000:])
 return p.stdout
prefix=os.environ.get('RISCV_PREFIX')
if not prefix:
 for n in ('riscv32-unknown-elf-','riscv64-unknown-elf-','riscv32-esp-elf-'):
  if shutil.which(n+'gcc'):prefix=n;break
if not prefix:
 c=sorted((Path.home()/'.espressif/tools/riscv32-esp-elf').glob('*/riscv32-esp-elf/bin/riscv32-esp-elf-gcc'))
 if c:prefix=str(c[-1])[:-3]
if not prefix:raise SystemExit('Set RISCV_PREFIX')
run(['python3','scripts/gen_font.py'],'display-font')
run([prefix+'gcc','-march=rv32i','-mabi=ilp32','-Os','-ffreestanding','-fno-builtin','-nostdlib','-fno-pic','-msmall-data-limit=0',
 '-Wall','-Wl,--no-relax','-Wl,-T,firmware/link.ld','-Wl,-Map,build/display.map','firmware/start.S','firmware/display.c','-o','build/display.elf'],'display-firmware')
run([prefix+'objcopy','-O','binary','build/display.elf','build/display.bin'],'display-objcopy')
data=Path('build/display.bin').read_bytes();assert len(data)<6144,len(data)
size=run([prefix+'size','build/display.elf'],'display-size')
print('Display firmware bytes:',len(data),flush=True)
Path('build/display.hex').write_text(''.join(f'{int.from_bytes(data.ljust(8192,b"\0")[i:i+4],"little"):08x}\n' for i in range(0,8192,4)))
src=['vendor/picorv32/picorv32.v','rtl/int8_dot.v','rtl/accelerator.v','rtl/soc.v','board/uart.v','board/font8x8.v','board/keypad.v','board/display.v','board/top_display.v']
if not a.skip_sim:
 run(['iverilog','-g2012','-DDISPLAY_SIM','-s','display_tb',f'-Pdisplay_tb.dut.LANES={a.lanes}','-o','build/display-sim',*src,'tests/display_tb.v'],'display-compile')
 out=run(['vvp','build/display-sim'],'display-simulation',timeout=3000)
 assert 'DISPLAY_PASS' in out
 assert re.search(r'WORST len=256 acc=4194304 sw=4194304 kernel=\d+ .* OK',out),'UART mirror missing worst-case line'
 assert 'SELFTEST pass=34 fail=0' in out
 print('Display full-system simulation PASS',flush=True)
n=f'display-{a.lanes}'
run(['yosys','-p',f'read_verilog {" ".join(src)}; chparam -set LANES {a.lanes} display_top; synth_ice40 -dsp -top display_top -json build/{n}.json; check -assert'],n+'-synth')
Path('build/display-clocks.py').write_text('ctx.addClock("clk", 12)\n')
run(['nextpnr-ice40','--up5k','--package','sg48','--json',f'build/{n}.json','--pcf','board/icebreaker_display.pcf',
 '--pre-pack','build/display-clocks.py','--seed','1','--asc',f'build/{n}.asc','--report',str(e/(n+'-timing.json'))],n+'-route')
run(['icepack',f'build/{n}.asc',str(e/(n+'.bin'))],n+'-pack')
route=(e/(n+'-route.log')).read_text()
res={k:re.findall(rf'{k}:\s+(\d+)/\s*(\d+)',route)[-1] for k in ('ICESTORM_LC','ICESTORM_RAM','ICESTORM_DSP','ICESTORM_PLL')}
fmax=re.findall(r"Max frequency for clock '([^']+)': ([\d.]+) MHz \((PASS|FAIL) at ([\d.]+) MHz\)",route)
r={'build':'interactive display/keypad board image','lanes':a.lanes,'cpu_clock_hz_nominal':12000000,'pixel_clock_hz_nominal':25125000,
 'resources':{k:f'{u}/{t}' for k,(u,t) in res.items()},'fmax_estimates':[{'clock':c,'mhz':float(m),'result':p,'target_mhz':float(tg)} for c,m,p,tg in fmax],
 'bitstream_sha256':hashlib.sha256((e/(n+'.bin')).read_bytes()).hexdigest(),
 'source_sha256':{s:hashlib.sha256(Path(s).read_bytes()).hexdigest() for s in src+['board/icebreaker_display.pcf','firmware/display.c','build/display.hex']},
 'firmware_bytes':len(data),'provenance':'simulation + Yosys/nextpnr estimates; not a physical measurement'}
(e/(n+'-build.json')).write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps({k:r[k] for k in ('resources','fmax_estimates','bitstream_sha256','firmware_bytes')},indent=2))
if any(p=='FAIL' for _,_,p,_ in fmax):raise SystemExit('timing FAIL')
