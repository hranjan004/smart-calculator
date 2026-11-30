#!/usr/bin/env python3
"""Measure attached board over UART; no programming and no dependencies."""
import argparse,os,termios,fcntl,select,struct,time,binascii,json,statistics,hashlib,sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
p=argparse.ArgumentParser();p.add_argument('--port',required=True);p.add_argument('--lanes',type=int,choices=[1,8],required=True);p.add_argument('--runs',type=int,default=200);p.add_argument('--warmups',type=int,default=5);a=p.parse_args()
assert a.runs>0 and a.warmups>=0
root=Path(os.environ.get('HW_EVIDENCE_DIR','evidence/hardware-2026-11-29'));root.mkdir(exist_ok=True)
vs=json.loads(Path('build/vectors.json').read_text())[:15]
fd=os.open(a.port,os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK)
old=termios.tcgetattr(fd)
try:
 attrs=termios.tcgetattr(fd);attrs[0]=0;attrs[1]=0;attrs[2]=termios.CS8|termios.CREAD|termios.CLOCAL;attrs[3]=0
 attrs[4]=attrs[5]=termios.B9600;attrs[6][termios.VMIN]=0;attrs[6][termios.VTIME]=0
 termios.tcsetattr(fd,termios.TCSANOW,attrs)
 if sys.platform=='darwin':fcntl.ioctl(fd,0x80045402,struct.pack('I',1000000)) # IOSSIOSPEED
 else:
  attrs[4]=attrs[5]=termios.B1000000;termios.tcsetattr(fd,termios.TCSANOW,attrs)
 termios.tcflush(fd,termios.TCIOFLUSH)
 samples=[]
 for trial in range(a.runs+a.warmups):
  start=time.perf_counter_ns();os.write(fd,b'R');data=bytearray();deadline=time.monotonic()+3
  while len(data)<330:
   left=deadline-time.monotonic()
   if left<=0:raise RuntimeError(f'UART timeout at run {trial}: {len(data)} bytes; {data[:40].hex()}')
   if select.select([fd],[],[],left)[0]:data.extend(os.read(fd,330-len(data)))
  elapsed=time.perf_counter_ns()-start
  assert data[:4]==b'SCR1',data[:16].hex()
  assert binascii.crc_hqx(data[:-2],65535)==int.from_bytes(data[-2:],'little'),'CRC mismatch'
  words=struct.unpack('<82I',data[:-2]);magic,lanes,hz,count,cycles,exitcode,trap=words[:7]
  assert (lanes,hz,count,exitcode,trap)==(a.lanes,12000000,75,0,0),words[:7]
  workloads=[]
  for i,v in enumerate(vs):
   ix,result,kernel,upload,poll=words[7+i*5:12+i*5]
   assert ix==i and result==(sum(x*y for x,y in zip(v['a'],v['b']))&0xffffffff),(trial,i,result)
   assert kernel==(len(v['a'])+lanes-1)//lanes+3,(trial,i,kernel)
   workloads.append({'case':i,'length':len(v['a']),'result':result if result<2**31 else result-2**32,'kernel_cycles':kernel,'load_and_config_cycles':upload,'launch_and_poll_cycles':poll})
  sample={'trial':trial,'warmup':trial<a.warmups,'host_roundtrip_ns':elapsed,'soc_cycles':cycles,'workloads':workloads,'raw_frame_hex':data.hex()}
  samples.append(sample)
  # Incremental evidence survives interruption or a later failing transaction.
  with (root/f'measurements-{a.lanes}.jsonl').open('w' if trial==0 else 'a') as out:out.write(json.dumps(sample)+'\n')
  if (trial+1)%50==0:print(f'{trial+1} verified runs',flush=True)
 measured=samples[a.warmups:];lat=[s['host_roundtrip_ns']/1e6 for s in measured]
 summary={'provenance':'physical iCEBreaker V1.1a UART capture; embedded hardware cycle counters','board_serial':'ib0K3xH8','port':a.port,'lanes':a.lanes,'clock_hz_nominal':12000000,'oscillator_independently_measured':False,'baud':1000000,'warmups':a.warmups,'measured_runs':a.runs,'validated_dot_products':15*(a.runs+a.warmups),'host_roundtrip_ms_median':statistics.median(lat),'host_roundtrip_ms_p95':sorted(lat)[max(0,int(.95*len(lat))-1)],'host_roundtrip_ms_min':min(lat),'host_roundtrip_ms_max':max(lat),'soc_cycles_unique':sorted(set(s['soc_cycles'] for s in measured)),'representative_workloads':measured[0]['workloads'],'bitstream_sha256':hashlib.sha256((root/f'board-{a.lanes}.bin').read_bytes()).hexdigest(),'power_measured':False}
 (root/f'summary-{a.lanes}.json').write_text(json.dumps(summary,indent=2)+'\n')
 print(json.dumps({k:v for k,v in summary.items() if k!='representative_workloads'},indent=2))
finally:
 termios.tcsetattr(fd,termios.TCSANOW,old);os.close(fd)
