#!/usr/bin/env python3
"""Check a UART capture from the GPT calculator board against the host integer reference.
Every 'Q <prompt> GPT=<tokens> ALU=<v> ...' line must carry exactly the tokens that
gpt/quantize.py's bit-exact integer model produces for that prompt, and ALU must equal tasks.alu.
Usage: check_gpt_uart.py uart.log gpt/out/int-reference-answers.tsv"""
import re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'gpt'))
import tasks as T
log,tsv=sys.argv[1],sys.argv[2]
ref={}
for l in Path(tsv).read_text().splitlines():
 op,a,b,t=l.split('\t');ref[(op,int(a),int(b))]=t
n=bad=match=0
for l in Path(log).read_text(errors='replace').splitlines():
 m=re.search(r'Q (\S+) GPT=(\S+) ALU=(-?\d+) (MATCH|MISMATCH)',l)
 if not m: continue
 p,toks,alu,verdict=m.groups()
 if p[0] in 'PEO': key=(p[0],int(p[1:-1]),0)
 else:
  i=next(j for j,ch in enumerate(p) if not ch.isdigit()); key=(p[i],int(p[:i]),int(p[i+1:-1]))
 n+=1;ok=ref.get(key)==toks and int(alu)==T.alu(*key) and (verdict=='MATCH')==(T.decode_answer(key[0],toks)==T.alu(*key))
 match+=verdict=='MATCH'
 if not ok: bad+=1;print('DIFF',l.strip(),'reference',ref.get(key))
print(f'{n} hardware GPT queries; {n-bad} identical to the host integer reference; {match} matched the ALU')
sys.exit(1 if bad else 0)
