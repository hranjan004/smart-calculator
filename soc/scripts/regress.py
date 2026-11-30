#!/usr/bin/env python3
import subprocess,json,re,hashlib,os,shutil
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
EV=os.environ.get('EVIDENCE_DIR','evidence');Path(EV).mkdir(parents=True,exist_ok=True)
def run(args,log=None):
 p=subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
 if log: Path(EV,log).write_text(p.stdout)
 if p.returncode: raise RuntimeError(f'{args}\n{p.stdout[-6000:]}')
 return p.stdout
run(['python3','scripts/vectors.py'])
vs=json.loads(Path('build/vectors.json').read_text())
tb=Path('tests/mmio_base.v').read_text()
for i,v in enumerate(vs):
 for j,(a,b) in enumerate(zip(v['a'],v['b'])):tb+=f"  wr(16'h{0x1000+4*j:04x},16'h{((a&255)|((b&255)<<8)):04x});\n"
 tb+=f"  wr(8,{len(v['a'])});wr(0,1);wait_done;check_status(7,2);\n"
 tb+=f"  rd(12);if(value!==32'h{v['expected']&0xffffffff:08x})$fatal(1,\"case {i} result %h\",value);\n"
 tb+=f"  rd(16);if(value!=({len(v['a'])}+LANES-1)/LANES+3)$fatal(1,\"cycle count\");\n"
 tb+=f'  $display("DOT case={i} lanes=%0d cycles=%0d",LANES,value);\n'
tb+="  for(int k=0;k<4;k++) wr(16'h1000+4*k,32'hdead0000|16'h7f81);wr(8,4);wr(0,1);wait_done;check_status(7,2);rd(12);if(value!==32'hffff03fc)$fatal(1,\"upper-half ignore %h\",value);\n  $display(\"UPPER_HALF_IGNORED\");\n"
tb+='  $display("MMIO_PASS");$finish;\n end\n initial begin #10000000;$fatal(1,"timeout");end\nendmodule\n'
Path('build/mmio_tb.v').write_text(tb)
results=[]
for lanes in (1,2,4,8):
 run(['iverilog','-g2012','-s','mmio_tb',f'-Pmmio_tb.LANES={lanes}','-o','build/mmio','rtl/int8_dot.v','rtl/accelerator.v','build/mmio_tb.v'])
 out=run(['vvp','build/mmio'],f'mmio-{lanes}.log');assert 'MMIO_PASS' in out and 'UPPER_HALF_IGNORED' in out
 results.append({'lanes':lanes,'oracle_cases':len(vs),'dot_256_cycles':int(re.search(r'case=10 lanes=\d+ cycles=(\d+)',out)[1])})
 print(f'MMIO {lanes} lanes: {len(vs)} oracle cases and fault/reset tests PASS',flush=True)
run(['python3','scripts/build_firmware.py'],'firmware-build.log')
for row in results:
 lanes=row['lanes']
 run(['iverilog','-g2012','-s','soc_tb',f'-Psoc_tb.LANES={lanes}','-o','build/soc','vendor/picorv32/picorv32.v','rtl/int8_dot.v','rtl/accelerator.v','rtl/soc.v','tests/soc_tb.v'])
 out=run(['vvp','build/soc'],f'soc-{lanes}.log')
 reports=[int(x) for x in re.findall(r'REPORT (\d+)',out)]
 assert len(reports)==15*5
 workloads=[]
 for i in range(15):
  ix,val,cycles,upload,poll=reports[i*5:i*5+5]
  assert ix==i and val==vs[i]['expected']&0xffffffff
  assert cycles==(len(vs[i]['a'])+lanes-1)//lanes+3
  workloads.append({'case':i,'length':len(vs[i]['a']),'result':vs[i]['expected'],'kernel_cycles':cycles,'load_and_config_cycles':upload,'launch_and_poll_cycles':poll})
 row['soc_cycles']=int(re.search(r'SOC_PASS lanes=\d+ cycles=(\d+)',out)[1]);row['firmware_workloads']=workloads
 print(f'CPU+firmware {lanes} lanes: 15 workloads PASS; {row["soc_cycles"]} cycles',flush=True)
Path(EV,'results.json').write_text(json.dumps({'provenance':'Icarus RTL simulation; not physical hardware','seed':142,'firmware_variant':os.environ.get('FW_VARIANT','packed'),'variants':results},indent=2)+'\n')
