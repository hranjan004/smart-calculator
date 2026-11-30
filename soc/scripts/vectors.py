"""Independent integer oracle; no RTL arithmetic or timing emulation."""
import random,json
from pathlib import Path
r=random.Random(142)
cases=[]
for n in (1,2,7,8,9,15,31,64,127,255,256):
 a=[r.randrange(-128,128) for _ in range(n)]
 b=[r.randrange(-128,128) for _ in range(n)]
 cases.append((a,b))
for a,b in ((-128,-128),(-128,127),(127,127),(0,-128)):
 cases.append(([a]*256,[b]*256))
for _ in range(25):
 n=r.randrange(1,257)
 cases.append(([r.randrange(-128,128) for _ in range(n)],[r.randrange(-128,128) for _ in range(n)]))
values=[{'a':a,'b':b,'expected':sum(x*y for x,y in zip(a,b))} for a,b in cases]
Path('build').mkdir(exist_ok=True)
Path('build/vectors.json').write_text(json.dumps(values,indent=2)+'\n')
# CPU RAM is 16 KiB; representative end-to-end subset, full set in direct RTL tests.
fw=values[:15]
h='#define CASES %d\n'%len(fw)
h+='static const unsigned lengths[CASES]={'+','.join(str(len(v['a'])) for v in fw)+'};\n'
h+='static const int32_t expected[CASES]={'+','.join(str(v['expected']) for v in fw)+'};\n'
offsets=[]
flat=[]
for v in fw:
 offsets.append(len(flat))
 flat.extend((a&255)|((b&255)<<8) for a,b in zip(v['a'],v['b']))
h+='static const unsigned offsets[CASES]={'+','.join(map(str,offsets))+'};\n'
h+='static const uint16_t pairs[]={'+','.join(map(str,flat))+'};\n'
Path('build/vectors.h').write_text(h)
