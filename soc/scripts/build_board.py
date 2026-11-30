#!/usr/bin/env python3
import argparse,subprocess,json,hashlib,os
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
ap=argparse.ArgumentParser();ap.add_argument('--lanes',type=int,choices=[1,8],default=8);a=ap.parse_args()
e=Path(os.environ.get('HW_EVIDENCE_DIR','evidence/hardware-2026-11-29'));e.mkdir(exist_ok=True)
def run(cmd,name,timeout=300):
 p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout)
 (e/(name+'.log')).write_text(p.stdout)
 if p.returncode:raise RuntimeError(p.stdout[-4000:])
 return p.stdout
src=['vendor/picorv32/picorv32.v','rtl/int8_dot.v','rtl/accelerator.v','rtl/soc.v','board/uart.v','board/top.v']
n=f'board-{a.lanes}'
run(['iverilog','-g2012','-s','board_tb',f'-Pboard_tb.LANES={a.lanes}','-o','build/board-test',*src,'tests/board_tb.v'],n+'-compile')
out=run(['vvp','build/board-test'],n+'-simulation');assert 'BOARD_PASS' in out
# Validate framing, CRC, and every report against prior CPU RTL outputs.
import re,binascii,struct
raw=bytes(int(x,16) for x in re.findall(r'BYTE ([0-9a-f]{2})',out))
expected=[int(x) for x in re.findall(r'REPORT (\d+)',Path(os.environ.get('EVIDENCE_DIR','evidence'),f'soc-{a.lanes}.log').read_text())]
for frame in (raw[:330],raw[330:]):
 assert len(frame)==330 and frame[:4]==b'SCR1'
 assert binascii.crc_hqx(frame[:-2],65535)==int.from_bytes(frame[-2:],'little')
 words=struct.unpack('<82I',frame[:-2]);assert words[1:4]==(a.lanes,12000000,75) and words[5:7]==(0,0)
 assert list(words[7:])==expected
print('Pin-level UART two-run test PASS',flush=True)
run(['yosys','-p',f'read_verilog {" ".join(src)}; chparam -set LANES {a.lanes} board_top; synth_ice40 -dsp -top board_top -json build/{n}.json; check -assert'],n+'-synth')
run(['nextpnr-ice40','--up5k','--package','sg48','--json',f'build/{n}.json','--pcf','board/icebreaker.pcf','--freq','12','--seed','1','--asc',f'build/{n}.asc','--report',str(e/(n+'-timing.json'))],n+'-route')
run(['icepack',f'build/{n}.asc',str(e/(n+'.bin'))],n+'-pack')
r={'lanes':a.lanes,'firmware_variant':os.environ.get('FW_VARIANT','packed'),'clock_hz_nominal':12000000,'baud':1000000,'bitstream_sha256':hashlib.sha256((e/(n+'.bin')).read_bytes()).hexdigest(),'source_sha256':{s:hashlib.sha256(Path(s).read_bytes()).hexdigest() for s in src+['board/icebreaker.pcf','build/firmware.hex']}}
(e/(n+'-build.json')).write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps(r),flush=True)
