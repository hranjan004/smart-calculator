#!/usr/bin/env python3
import subprocess,json,shutil,os
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
def run(args,name,required=True):
 p=subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=300)
 Path('evidence',name+'.log').write_text(p.stdout)
 if required and p.returncode:raise RuntimeError(p.stdout[-4000:])
 return p
src='vendor/picorv32/picorv32.v rtl/int8_dot.v rtl/accelerator.v rtl/soc.v'
run(['yosys','-p',f'read_verilog {src}; synth_ice40 -dsp -top soc -json build/soc.json; check -assert; write_verilog -noattr build/soc-mapped.v'],'soc-synth')
d=json.loads(Path('build/soc.json').read_text());counts={}
for c in d['modules']['soc']['cells'].values():counts[c['type']]=counts.get(c['type'],0)+1
cells=Path(shutil.which('yosys')).resolve().parents[1]/'share/yosys/ice40/cells_sim.v'
Path('build/soc-mapped-tb.v').write_text(Path('tests/soc_tb.v').read_text().replace('soc #(.LANES(LANES)) dut','soc dut'))
run(['iverilog','-g2012','-s','soc_tb','-o','build/soc-mapped',str(cells),'build/soc-mapped.v','build/soc-mapped-tb.v'],'soc-mapped-compile')
out=run(['vvp','build/soc-mapped'],'soc-mapped-test').stdout
meaningful=lambda text: [line for line in text.splitlines() if line.startswith(('REPORT ', 'SOC_PASS '))]
assert meaningful(out)==meaningful(Path('evidence/soc-8.log').read_text()), 'Mapped CPU/firmware differs from RTL'
run(['yosys','-p',f'read_verilog {src} rtl/soc_timing_top.v; synth_ice40 -dsp -top soc_timing_top -json build/soc-timing.json; check -assert'],'soc-timing-synth')
Path('evidence/soc-timing.json').unlink(missing_ok=True)
p=run(['nextpnr-ice40','--up5k','--package','sg48','--json','build/soc-timing.json','--pcf-allow-unconstrained','--freq','20','--seed','1','--report','evidence/soc-timing.json'],'soc-route',False)
report={'cells':counts,'mapped_cpu_firmware':'PASS: cycle-identical to RTL','target_mhz':20,'route_pass':p.returncode==0,'scope':'Full SoC with mailbox serialization harness, arbitrary pins; not board-validated'}
if Path('evidence/soc-timing.json').exists():
 t=json.loads(Path('evidence/soc-timing.json').read_text());report['fmax']=t.get('fmax');report['utilization']=t.get('utilization')
Path('evidence/soc-synthesis.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report),flush=True)
