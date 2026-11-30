/* Interactive display firmware: PicoRV32 draws its own state on the DVI text screen,
   reads the PmodKYPD and runs dot products on the INT8 accelerator, checking every result
   against an independent software multiply on the CPU (RV32I, no M extension).
   Keys: 0-9 enter length, A run, B self-test (32 random jobs), C clear entry,
         D worst case (-128*-128 x256), E rerun, F reset stats.
   UART (1 Mbaud) mirrors boot, keys and results as text lines for remote verification. */
#include <stdint.h>
#define ACC(o)  (*(volatile uint32_t *)(0x10000000u+(o)))
#define TIMER   (*(volatile uint32_t *)0x20000010u)
#define IO(o)   (*(volatile uint32_t *)(0x30000000u+(o)))
#define CELL(i) (*(volatile uint32_t *)(0x30001000u+4u*(i)))
#define COLS 40
#define HI 0x80u

typedef uint32_t __attribute__((may_alias)) word_alias;
static uint16_t pairs[256] __attribute__((aligned(4)));
static uint32_t rng;
static const char labels[17]="123A456B789C0FED";
static const uint32_t pow10[10]={1000000000u,100000000u,10000000u,1000000u,100000u,10000u,1000u,100u,10u,1u};

/* ---------- arithmetic without M extension ---------- */
static int32_t mul8(int32_t a,int32_t b) {         /* signed 8x8 -> 32, shift-add */
 if(b<0) { a=-a; b=-b; }
 int32_t r=0;
 while(b) { if(b&1) r+=a; a<<=1; b>>=1; }
 return r;
}
static uint32_t udiv(uint32_t n,uint32_t d) {      /* restoring division, d!=0 */
 uint32_t q=0,r=0;
 for(int i=31;i>=0;i--) { r=(r<<1)|((n>>i)&1u); if(r>=d) { r-=d; q|=1u<<i; } }
 return q;
}
static uint32_t xorshift(void) { rng^=rng<<13; rng^=rng>>17; rng^=rng<<5; return rng; }

/* ---------- text output ---------- */
static unsigned at(unsigned r,unsigned c) { return (r<<5)+(r<<3)+c; }
static void put(unsigned r,unsigned c,const char *s,unsigned attr) {
 unsigned i=at(r,c);
 while(*s && c<COLS) { CELL(i++)=(uint8_t)*s++|attr; c++; }
}
static void putc_(unsigned r,unsigned c,char ch,unsigned attr) { CELL(at(r,c))=(uint8_t)ch|attr; }
static void hex(unsigned r,unsigned c,uint32_t v,int digits,unsigned attr) {
 for(int k=digits-1;k>=0;k--) { unsigned d=v&15u; putc_(r,c+k,(char)(d<10?'0'+d:'A'+d-10),attr); v>>=4; }
}
static unsigned fmt_dec(char *buf,int32_t v,unsigned width) { /* right-aligned, returns length */
 char tmp[12]; unsigned n=0,started=0,neg=v<0; uint32_t u=neg?0u-(uint32_t)v:(uint32_t)v;
 for(int i=0;i<10;i++) { unsigned d=0; while(u>=pow10[i]) { u-=pow10[i]; d++; }
  if(d||started||i==9) { tmp[n++]=(char)('0'+d); started=1; } }
 unsigned len=n+neg,o=0;
 while(o+len<width) buf[o++]=' ';
 if(neg) buf[o++]='-';
 for(unsigned i=0;i<n;i++) buf[o++]=tmp[i];
 buf[o]=0; return o;
}
static void dec(unsigned r,unsigned c,int32_t v,unsigned width,unsigned attr) {
 char b[16]; fmt_dec(b,v,width); put(r,c,b,attr);
}

/* ---------- UART mirror ---------- */
static void tx(char ch) { while(IO(12)&1u) {} IO(12)=(uint8_t)ch; }
static void txs(const char *s) { while(*s) tx(*s++); }
static void txd(int32_t v) { char b[16]; fmt_dec(b,v,0); txs(b); }

/* ---------- accelerator ---------- */
static void upload(const uint16_t *src,unsigned n) {   /* packed upload, Experiment 1 */
 volatile uint32_t *dst=&ACC(0x1000);
 const word_alias *w=(const word_alias *)src;           /* pairs[] is 4-byte aligned */
 while(n>=2) { uint32_t v=*w++; dst[0]=v; dst[1]=v>>16; dst+=2; n-=2; }
 if(n) *dst=*(const uint16_t *)w;
}
struct job { int32_t acc,sw; uint32_t kernel,load,launch,swcyc; unsigned len,ok; };
static void run(struct job *j,unsigned len) {
 j->len=len;
 uint32_t t0=TIMER;
 upload(pairs,len); ACC(8)=len;
 uint32_t t1=TIMER;
 ACC(0)=1;
 unsigned timeout=10000;
 while(!(ACC(4)&2u) && --timeout) {}
 uint32_t t2=TIMER;
 j->acc=(int32_t)ACC(12); j->kernel=ACC(16);
 unsigned err=(ACC(4)&4u) || !timeout;
 ACC(0)=2;
 uint32_t t3=TIMER;
 int32_t s=0;
 for(unsigned i=0;i<len;i++) s+=mul8((int8_t)(pairs[i]&255u),(int8_t)(pairs[i]>>8));
 uint32_t t4=TIMER;
 j->sw=s; j->load=t1-t0; j->launch=t2-t1; j->swcyc=t4-t3; j->ok=!err && s==j->acc;
}
static void fill_random(unsigned len) { for(unsigned i=0;i<len;i++) pairs[i]=(uint16_t)xorshift(); }
static void fill_const(unsigned len,int a,int b) { for(unsigned i=0;i<len;i++) pairs[i]=(uint16_t)((a&255)|((b&255)<<8)); }

/* ---------- screen ---------- */
static void draw_static(unsigned lanes) {
 for(unsigned i=0;i<1000;i++) CELL(i)=' ';
 put(0,0," PICORV32 RV32I + INT8 ACCELERATOR SoC  ",HI);
 put(1,1,"iCEBreaker UP5K  CPU 12 MHz  LANES",0); dec(1,36,(int32_t)lanes,1,0);
 put(3,0," CPU STATE (LIVE)                       ",HI);
 put(4,1,"PC",0); put(4,14,"CYCLES",0); put(4,30,"FR",0);
 put(5,1,"RA",0); put(5,14,"SP",0); put(5,27,"GP",0);
 put(6,1,"TP",0); put(6,14,"T0",0); put(6,27,"T1",0);
 put(7,1,"T2",0); put(7,14,"S0",0); put(7,27,"S1",0);
 put(8,1,"A0",0); put(8,14,"A1",0); put(8,27,"A2",0);
 put(9,1,"A3",0); put(9,14,"A4",0); put(9,27,"A5",0);
 put(11,0," ACCELERATOR JOB                        ",HI);
 put(12,1,"LENGTH",0); put(12,14,"ENTRY",0);
 put(13,1,"ACCEL RESULT",0); put(13,27,"KERNEL",0);
 put(14,1,"CPU   RESULT",0); put(14,27,"SW",0);
 put(15,1,"LOAD",0); put(15,12,"LAUNCH",0); put(15,24,"SPEEDUP",0);
 put(16,1,"SELF TEST  PASS",0); put(16,24,"FAIL",0);
 put(18,0," KEYPAD                                 ",HI);
 put(19,20,"0-9 LENGTH  A RUN",0);
 put(20,20,"B SELF TEST (32)",0);
 put(21,20,"C CLEAR  D WORST",0);
 put(22,20,"E RERUN  F RESET",0);
 put(24,1,"LAST KEY",0); put(24,13,"PRESSES",0);
}
static void draw_job(const struct job *j) {
 dec(12,8,(int32_t)j->len,3,0);
 dec(13,14,j->acc,9,0); dec(13,34,(int32_t)j->kernel,5,0);
 dec(14,14,j->sw,9,0);  dec(14,30,(int32_t)j->swcyc,9,0);
 dec(15,6,(int32_t)j->load,5,0); dec(15,19,(int32_t)j->launch,4,0);
 uint32_t hw=j->load+j->launch; uint32_t sp=hw?udiv(j->swcyc,hw):0;
 dec(15,32,(int32_t)sp,4,0); putc_(15,36,'X',0);
 put(15,37,j->ok?" OK":"BAD",j->ok?HI:HI);
}
static void report(const char *tag,const struct job *j) {
 txs(tag); txs(" len="); txd((int32_t)j->len); txs(" acc="); txd(j->acc); txs(" sw="); txd(j->sw);
 txs(" kernel="); txd((int32_t)j->kernel); txs(" load="); txd((int32_t)j->load);
 txs(" swcyc="); txd((int32_t)j->swcyc); txs(j->ok?" OK\n":" MISMATCH\n");
}

int main(void) {
 uint32_t regs[16];
 struct job j; unsigned len=64,entry=0,pass=0,fail=0,last_key=16;
 rng=0x2545F491u;
 unsigned lanes=ACC(0x14);
 draw_static(lanes);
 txs("\nDISPLAY BOOT lanes="); txd((int32_t)lanes); txs("\n");
 fill_random(len); run(&j,len); draw_job(&j); report("JOB",&j);
 dec(16,16,0,4,0); dec(16,29,0,4,0); put(12,20,"___",0);
 uint32_t last_report=TIMER;
 for(;;) {
  /* live CPU registers (snapshot of this loop point) */
  __asm__ volatile(
   "sw x1,4(%0)\n sw x2,8(%0)\n sw x3,12(%0)\n sw x4,16(%0)\n sw x5,20(%0)\n sw x6,24(%0)\n sw x7,28(%0)\n"
   "sw x8,32(%0)\n sw x9,36(%0)\n sw x10,40(%0)\n sw x11,44(%0)\n sw x12,48(%0)\n sw x13,52(%0)\n"
   "sw x14,56(%0)\n sw x15,60(%0)\n auipc t0,0\n sw t0,0(%0)\n" : : "r"(regs) : "t0","memory");
  uint32_t now=TIMER, frames=IO(8);
  hex(4,4,regs[0],8,0); hex(4,21,now,8,0); hex(4,33,frames,6,0);
  for(unsigned rr=0,k=1;rr<5;rr++) for(unsigned cc=4;cc<40;cc+=13,k++) hex(5+rr,cc,regs[k],8,0);
  /* live keypad map: pressed keys highlighted */
  uint32_t ks=IO(0);
  for(unsigned k=0;k<16;k++) {
   unsigned r=19+(k>>2),c=2+(k&3u)*4u,attr=(ks>>k)&1u?HI:0;
   putc_(r,c,' ',attr); putc_(r,c+1,labels[k],attr); putc_(r,c+2,' ',attr);
  }
  uint32_t ev=IO(4);
  dec(24,21,(int32_t)((ev>>16)&255u),3,0);
  if(now-last_report>=12000000u) { txs("ALIVE frames="); txd((int32_t)frames); txs("\n"); last_report=now; }
  if(!(ev>>31)) continue;
  unsigned key=ev&15u; char lab=labels[key];
  last_key=key; putc_(24,10,lab,HI);
  tx('K'); tx(':'); tx(lab); tx('\n');
  if(lab>='0' && lab<='9') {
   entry=(entry<<3)+(entry<<1)+(unsigned)(lab-'0');
   if(entry>256) entry=(unsigned)(lab-'0');
   dec(12,20,(int32_t)entry,3,0);
  } else if(lab=='A' || lab=='E') {
   if(lab=='A' && entry>=1 && entry<=256) len=entry;
   entry=0; put(12,20,"___",0);
   fill_random(len); run(&j,len); draw_job(&j); report("JOB",&j);
   if(j.ok) pass++; else fail++;
  } else if(lab=='B') {
   put(24,30,"RUNNING  ",HI);
   for(unsigned t=0;t<32;t++) {
    unsigned n=(xorshift()&255u)+1u; fill_random(n); run(&j,n);
    if(j.ok) pass++; else { fail++; report("FAIL",&j); }
    dec(16,16,(int32_t)pass,4,0); dec(16,29,(int32_t)fail,4,0);
   }
   draw_job(&j); put(24,30,"         ",0);
   txs("SELFTEST pass="); txd((int32_t)pass); txs(" fail="); txd((int32_t)fail); txs("\n");
  } else if(lab=='C') {
   entry=0; put(12,20,"___",0);
  } else if(lab=='D') {
   fill_const(256,-128,-128); run(&j,256); draw_job(&j); report("WORST",&j);
   if(j.ok && j.acc==4194304) pass++; else fail++;
  } else if(lab=='F') {
   pass=0; fail=0;
  }
  dec(16,16,(int32_t)pass,4,0); dec(16,29,(int32_t)fail,4,0);
  (void)last_key;
 }
}
