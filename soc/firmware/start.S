.section .text.start
.global _start
_start:
  li sp, 8192
  call main
1: j 1b
