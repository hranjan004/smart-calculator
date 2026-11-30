"""Calculator task definition shared by training, quantization, export and verification.

Prompts (operands zero-padded to 3 digits, MSB first):
  binary  a OP b =    OP in + - * < >      e.g. 123+045=
  unary   OP a =      OP in E O P L U      e.g. P017=
Answers:
  numeric: sign ('#' >=0, '~' <0) then |r| as 5 digits LSB first   e.g. 168 -> # 8 6 1 0 0
  U      : 8 binary digits of a, LSB first
Ranges: a in 0..255; b in 0..255 for + -, 0..15 for *, 0..7 for << >>.
"""
VOCAB=list('0123456789')+['+','-','*','<','>','E','O','P','U','L','=','#','~','.']
TOK={c:i for i,c in enumerate(VOCAB)}
PAD=TOK['.']
BINARY='+-*<>'
UNARY='EOPLU'
CTX=16
B_MAX={'+':255,'-':255,'*':15,'<':7,'>':7}

def is_prime(n):
    if n<2: return False
    i=2
    while i*i<=n:
        if n%i==0: return False
        i+=1
    return True

def alu(op,a,b=0):
    if op=='+': return a+b
    if op=='-': return a-b
    if op=='*': return a*b
    if op=='<': return a<<b
    if op=='>': return a>>b
    if op=='E': return a+1 if a%2 else a+2
    if op=='O': return a+2 if a%2 else a+1
    if op=='P':
        n=a+1
        while not is_prime(n): n+=1
        return n
    if op=='L':
        s=0
        for i in range(1,a+1): s+=i        # the loop the CPU also runs
        return s
    if op=='U': return a
    raise ValueError(op)

def d3(n): return f'{n:03d}'

def prompt(op,a,b=0):
    return (d3(a)+op+d3(b)+'=') if op in BINARY else (op+d3(a)+'=')

def answer(op,a,b=0):
    r=alu(op,a,b)
    if op=='U': return ''.join(str((a>>i)&1) for i in range(8))
    s='~' if r<0 else '#'
    m=abs(r)
    return s+''.join(str((m//10**i)%10) for i in range(5))

def decode_answer(op,text):
    """Inverse of answer(); returns int or None if malformed."""
    if op=='U':
        if len(text)!=8 or any(c not in '01' for c in text): return None
        return sum(int(c)<<i for i,c in enumerate(text))
    if len(text)!=6 or text[0] not in '#~' or any(c not in '0123456789' for c in text[1:]): return None
    m=sum(int(c)*10**i for i,c in enumerate(text[1:]))
    return -m if text[0]=='~' else m

def all_cases():
    for op in BINARY:
        for a in range(256):
            for b in range(B_MAX[op]+1): yield op,a,b
    for op in UNARY:
        for a in range(256): yield op,a,0

def encode(s): return [TOK[c] for c in s]
