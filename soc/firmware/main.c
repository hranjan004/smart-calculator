#include <stdint.h>
#include "vectors.h"
#define REG(off) (*(volatile uint32_t *)(0x10000000u+(off)))
#define REPORT (*(volatile uint32_t *)0x20000000u)
#define EXIT (*(volatile uint32_t *)0x20000004u)
#define TIMER (*(volatile uint32_t *)0x20000010u)
/* Operand upload. ABI unchanged: one pair per aligned word store at 0x10001000+4*i,
   pair in bits 15:0; the accelerator ignores bits 31:16 (rtl/accelerator.v write_data=wdata[15:0]).
   FW_LEGACY_UPLOAD = original inline indexed loop (byte-identical baseline image);
   FW_HOISTED_UPLOAD = same indexed loop in a helper (isolates offset hoisting). */
#if defined(FW_HOISTED_UPLOAD)
static void upload(const uint16_t *src,unsigned n) {
 for(unsigned i=0;i<n;i++) REG(0x1000+4*i)=src[i];
}
#elif !defined(FW_LEGACY_UPLOAD)
typedef uint32_t __attribute__((may_alias)) word_alias;
static void upload(const uint16_t *src,unsigned n) {
 volatile uint32_t *dst=&REG(0x1000);
 if(n && ((uintptr_t)src&2)) { *dst++=*src++; n--; }   /* align source to 4 bytes */
 const word_alias *w=(const word_alias *)src;
 while(n>=8) {                                         /* 4 loads feed 8 stores */
  uint32_t w0=w[0],w1=w[1],w2=w[2],w3=w[3];
  dst[0]=w0;dst[1]=w0>>16;dst[2]=w1;dst[3]=w1>>16;
  dst[4]=w2;dst[5]=w2>>16;dst[6]=w3;dst[7]=w3>>16;
  w+=4;dst+=8;n-=8;
 }
 while(n>=2) { uint32_t v=*w++; dst[0]=v;dst[1]=v>>16;dst+=2;n-=2; }
 if(n) *dst=*(const uint16_t *)w;                      /* odd tail: never reads past pairs[] */
}
#endif
int main(void) {
 for(unsigned t=0;t<CASES;t++) {
  uint32_t begin=TIMER;
 #ifdef FW_LEGACY_UPLOAD
  for(unsigned i=0;i<lengths[t];i++) REG(0x1000+4*i)=pairs[offsets[t]+i];
#else
  upload(&pairs[offsets[t]],lengths[t]);
#endif
  REG(8)=lengths[t];
  uint32_t loaded=TIMER;
  REG(0)=1;
  unsigned timeout=10000;
  while(!(REG(4)&2) && --timeout) {}
  uint32_t end=TIMER;
  int32_t value=(int32_t)REG(12);
  if(!timeout || (REG(4)&4) || value!=expected[t]) { EXIT=1+t;return 1; }
  REPORT=t;REPORT=(uint32_t)value;REPORT=REG(16);
  REPORT=loaded-begin;REPORT=end-loaded;
 }
 EXIT=0;
 return 0;
}
