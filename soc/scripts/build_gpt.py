#!/usr/bin/env python3
"""Build the GPT-2 smart-calculator system: boot ROM, app image (firmware + INT8 model), native
bit-exactness test, optional full-system RTL simulation, and the board bitstream.
Inputs: gpt/out/{gpt_weights.c,gpt_model.h,int-reference-answers.tsv} from gpt/quantize.py.
Outputs: build/gpt/{boot.hex,app-flash.bin}; evidence in $HW_EVIDENCE_DIR (default evidence/gpt-2026-11-29).
Does not program hardware."""
import argparse,subprocess,json,hashlib,os,re,shutil,struct
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
ap=argparse.ArgumentParser();ap.add_argument('--model-dir',default='gpt/out');ap.add_argument('--sim',action='store_true')
ap.add_argument('--no-board',action='store_true');ap.add_argument('--native-stride',type=int,default=1);ap.add_argument('--skip-native',action='store_true');a=ap.parse_args()
e=Path(os.environ.get('HW_EVIDENCE_DIR','evidence/gpt-2026-11-29'));e.mkdir(parents=True,exist_ok=True)
b=Path('build/gpt');b.mkdir(parents=True,exist_ok=True);m=Path(a.model_dir)
def run(cmd,name,timeout=3600,cwd=None):
 p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout,cwd=cwd)
 (e/(name+'.log')).write_text(p.stdout)
 if p.returncode:raise RuntimeError(f'{name} failed\n'+p.stdout[-4000:])
 return p.stdout
prefix=os.environ.get('RISCV_PREFIX')
if not prefix:
 c=sorted((Path.home()/'.espressif/tools/riscv32-esp-elf').glob('*/riscv32-esp-elf/bin/riscv32-esp-elf-gcc'))
 prefix=str(c[-1])[:-3] if c else 'riscv32-unknown-elf-'
run(['python3','scripts/gen_font.py'],'gpt-font')
for f in ('gpt_weights.c','gpt_model.h'): shutil.copy(m/f,b/f)
CF=[*os.environ.get('EXTRA_CFLAGS','').split(),'-march=rv32i','-mabi=ilp32','-Os','-ffreestanding','-fno-builtin','-nostdlib','-fno-pic','-msmall-data-limit=0','-Wall','-Wl,--no-relax',f'-I{b}','-Ifirmware/gpt']
fw='firmware/gpt'
# boot ROM (2 KiB EBR)
run([prefix+'gcc',*CF,'-Wl,-T,'+fw+'/boot.ld','-Wl,-Map,'+str(b/'boot.map'),fw+'/boot_start.S',fw+'/boot.c','-o',str(b/'boot.elf')],'gpt-boot-compile')
run([prefix+'objcopy','-O','binary',str(b/'boot.elf'),str(b/'boot.bin')],'gpt-boot-objcopy')
boot=(b/'boot.bin').read_bytes();assert len(boot)<=2048,len(boot)
img=boot.ljust(8192,b'\0');(b/'boot.hex').write_text(''.join('%08x\n'%int.from_bytes(img[i:i+4],'little') for i in range(0,8192,4)))
# app image in SPRAM
run([prefix+'gcc',*[f.replace('rv32i','rv32im') if f=='-march=rv32i' else f for f in CF],'-mno-div','-Wl,-T,'+fw+'/app.ld','-Wl,-Map,'+str(b/'app.map'),fw+'/app_start.S',fw+'/calc.c',fw+'/gpt_infer.c',fw+'/rt.c',str(b/'gpt_weights.c'),'-o',str(b/'app.elf')],'gpt-app-compile')
run([prefix+'objcopy','-O','binary','-R','.bss','-R','.ebr',str(b/'app.elf'),str(b/'app.bin')],'gpt-app-objcopy')
size=run([prefix+'size','-A',str(b/'app.elf')],'gpt-app-size')
app=(b/'app.bin').read_bytes();app=app.ljust((len(app)+3)&~3,b'\0')
c=0
for i in range(0,len(app),4):
 w=int.from_bytes(app[i:i+4],'little');c=((c<<1)|(c>>31))&0xffffffff;c^=w
hdr=struct.pack('<4I',0x43545047,len(app),c,1)
(b/'app-flash.bin').write_bytes(hdr+app)
(b/'app-flash.hexb').write_text(''.join('%02x\n'%x for x in hdr+app))
print('boot ROM bytes',len(boot),'| app image bytes',len(app),'checksum %08x'%c,flush=True)
# native bit-exactness test of the same inference source
cc=shutil.which('cc') or 'gcc'
if not a.skip_native:
 run([cc,'-O2','-std=c99','-Wall',f'-I{b}','-Ifirmware/gpt',fw+'/native_test.c',fw+'/gpt_infer.c',str(b/'gpt_weights.c'),'-o',str(b/'native_test')],'gpt-native-compile')
 out=run([str(b/'native_test'),str(m/'int-reference-answers.tsv'),str(a.native_stride)],'gpt-native-test')
 print(out.strip().splitlines()[-1],flush=True)
src=['vendor/picorv32/picorv32.v','rtl/int8_dot.v','rtl/accelerator.v','rtl/spram128k.v','rtl/soc.v','board/uart.v','board/font8x8.v','board/keypad.v','board/display.v','board/top_gpt.v']
if a.sim:
 cells=Path(subprocess.run(['yosys-config','--datdir'],stdout=subprocess.PIPE,text=True).stdout.strip())/'ice40/cells_sim.v'
 run(['iverilog','-g2012','-DDISPLAY_SIM','-DNO_ICE40_DEFAULT_ASSIGNMENTS','-s','gpt_tb','-o',str(b/'gpt-sim'),*src,str(cells),'tests/spiflash_model.v','tests/gpt_tb.v'],'gpt-sim-compile')
 o=run(['vvp',str(b/'gpt-sim')],'gpt-simulation',timeout=7200)
 assert 'GPT_SIM_DONE' in o and 'BOOT OK' in o
 q=re.search(r'Q P017= GPT=(\S+) ALU=19 (MATCH|MISMATCH)',o);assert q,'query line missing'
 ref=[l.split('\t')[3].strip() for l in (m/'int-reference-answers.tsv').read_text().splitlines() if l.startswith('P\t17\t')][0]
 assert q[1]==ref,f'RTL GPT tokens {q[1]} != Python reference {ref}'
 print(f'Full-system RTL simulation PASS: NEXT PRIME(17) tokens {q[1]} == Python integer reference ({q[2]})',flush=True)
if a.no_board: raise SystemExit(0)
n='gpt-8'
run(['yosys','-p',f'read_verilog {" ".join(src)}; synth_ice40 -dsp -top gpt_top -json build/{n}.json; check -assert'],n+'-synth')
Path('build/gpt-clocks.py').write_text('ctx.addClock("clk", 12)\n')
run(['nextpnr-ice40','--up5k','--package','sg48','--json',f'build/{n}.json','--pcf','board/icebreaker_gpt.pcf','--pre-pack','build/gpt-clocks.py','--seed','1','--asc',f'build/{n}.asc','--report',str(e/(n+'-timing.json'))],n+'-route')
run(['icepack',f'build/{n}.asc',str(e/(n+'.bin'))],n+'-pack')
route=(e/(n+'-route.log')).read_text()
res={k:'/'.join(re.findall(rf'{k}:\s+(\d+)/\s*(\d+)',route)[-1]) for k in ('ICESTORM_LC','ICESTORM_RAM','ICESTORM_DSP','ICESTORM_PLL','ICESTORM_SPRAM')}
fmax=re.findall(r"Max frequency for clock '([^']+)': ([\d.]+) MHz \((PASS|FAIL) at ([\d.]+) MHz\)",route)
shutil.copy(b/'app-flash.bin',e/'app-flash.bin')
r={'build':'GPT-2 smart calculator','resources':res,'fmax_estimates':[{'clock':cl,'mhz':float(mh),'result':pf,'target_mhz':float(tg)} for cl,mh,pf,tg in fmax],
 'bitstream_sha256':hashlib.sha256((e/(n+'.bin')).read_bytes()).hexdigest(),'app_image_sha256':hashlib.sha256((b/'app-flash.bin').read_bytes()).hexdigest(),
 'app_image_bytes':len(app),'boot_rom_bytes':len(boot),
 'source_sha256':{s:hashlib.sha256(Path(s).read_bytes()).hexdigest() for s in src+['board/icebreaker_gpt.pcf',fw+'/calc.c',fw+'/gpt_infer.c',fw+'/boot.c',str(b/'gpt_weights.c')]},
 'provenance':'native C test + RTL simulation + Yosys/nextpnr estimates; not a physical measurement'}
(e/(n+'-build.json')).write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps({k:r[k] for k in ('resources','fmax_estimates','bitstream_sha256','app_image_bytes')},indent=2))
final={cl:pf for cl,_,pf,_ in fmax}   # nextpnr prints placement then post-route estimates; the last per clock is final
if any(v=='FAIL' for v in final.values()):raise SystemExit('timing FAIL (post-route)')
