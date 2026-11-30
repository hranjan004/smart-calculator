#!/usr/bin/env python3
"""Synthesis and constrained characterization; never programs hardware."""
import subprocess,json,shutil,os
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
Path('build').mkdir(exist_ok=True);Path('evidence').mkdir(exist_ok=True)
def run(args,name,required=True):
 p=subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=300)
 Path('evidence',name+'.log').write_text(p.stdout)
 if required and p.returncode:raise RuntimeError(p.stdout[-4000:])
 return p.returncode
cells=Path(shutil.which('yosys')).resolve().parents[1]/'share/yosys/ice40/cells_sim.v'
report=[]
for lanes in (1,2,4,8):
 name=f'acc-{lanes}'
 script=f'read_verilog rtl/int8_dot.v rtl/accelerator.v; chparam -set LANES {lanes} accelerator; synth_ice40 -dsp -top accelerator -json build/{name}.json; check -assert; write_verilog -noattr build/{name}.v'
 run(['yosys','-p',script],name+'-synth')
 d=json.loads(Path(f'build/{name}.json').read_text());counts={}
 for c in d['modules']['accelerator']['cells'].values():counts[c['type']]=counts.get(c['type'],0)+1
 # Re-run the independent oracle and fault suite against mapped EBR/DSP RTL.
 tb=Path('build/mmio_tb.v').read_text().replace('accelerator #(.LANES(LANES)) dut','accelerator dut')
 Path('build/mapped_tb.v').write_text(tb)
 run(['iverilog','-g2012','-s','mmio_tb',f'-Pmmio_tb.LANES={lanes}','-o','build/mapped',str(cells),f'build/{name}.v','build/mapped_tb.v'],name+'-mapped-compile')
 run(['vvp','build/mapped'],name+'-mapped-test')
 timing=f'read_verilog rtl/int8_dot.v rtl/accelerator.v rtl/timing_top.v; chparam -set LANES {lanes} timing_top; synth_ice40 -dsp -top timing_top -json build/timing-{lanes}.json; check -assert'
 run(['yosys','-p',timing],name+'-timing-synth')
 Path(f'evidence/timing-{lanes}.json').unlink(missing_ok=True)
 rc=run(['nextpnr-ice40','--up5k','--package','sg48','--json',f'build/timing-{lanes}.json','--pcf-allow-unconstrained','--freq','20','--seed','1','--report',f'evidence/timing-{lanes}.json'],name+'-route',False)
 row={'lanes':lanes,'accelerator_cells':counts,'mapped_tests':'PASS','timing_target_mhz':20,'timing_harness_route_pass':rc==0}
 if Path(f'evidence/timing-{lanes}.json').exists():
  t=json.loads(Path(f'evidence/timing-{lanes}.json').read_text());row['harness_fmax']=t.get('fmax');row['harness_utilization']=t.get('utilization')
 report.append(row)
 print(json.dumps(row),flush=True)
Path('evidence/synthesis.json').write_text(json.dumps({'variants':report,'scope':'accelerator mapping and characterization harness timing'},indent=2)+'\n')
run(['python3','scripts/synth_soc.py'],'soc-synthesis-driver')
