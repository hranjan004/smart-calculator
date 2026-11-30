#!/usr/bin/env python3
"""Drive the smart calculator over the USB UART (keys are ASCII, same as the PmodKYPD) and save
every screen the board mirrors back ("SCR <2000 hex>" = the 40x25 text RAM written by the CPU).
Usage: demo_capture.py PORT OUT.jsonl  (resets the FPGA with iceprog -t first)"""
import os,sys,termios,fcntl,struct,select,time,json,subprocess
port,out=sys.argv[1],sys.argv[2]
fd=os.open(port,os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK)
a=termios.tcgetattr(fd);a[0]=0;a[1]=0;a[2]=termios.CS8|termios.CREAD|termios.CLOCAL;a[3]=0;a[4]=a[5]=termios.B9600
a[6][termios.VMIN]=0;a[6][termios.VTIME]=0;termios.tcsetattr(fd,termios.TCSANOW,a)
fcntl.ioctl(fd,0x80045402,struct.pack('I',1000000));termios.tcflush(fd,termios.TCIOFLUSH)
buf=b'';log=open(out+'.uart.log','w');f=open(out,'w')
def lines(timeout):
    global buf
    end=time.time()+timeout
    while time.time()<end:
        if select.select([fd],[],[],0.1)[0]: buf+=os.read(fd,65536)
        while b'\n' in buf:
            l,buf=buf.split(b'\n',1);s=l.decode(errors='replace');log.write(s+'\n');log.flush();yield s
def wait_screen(timeout):
    for s in lines(timeout):
        if s.startswith('SCR '): return s[4:]
    return None
def send_key(k):
    for attempt in range(5):                       # wait for the firmware's K:<key> echo; resend if lost
        os.write(fd,k.encode())
        for s in lines(1.5):
            if s=='K:'+k: return attempt
    raise SystemExit(f'key {k!r} not acknowledged')
def shot(name,keys,timeout=120):
    scr=None
    for k in keys:
        retries=send_key(k)
        if retries: print(f'  key {k} resent {retries}x',flush=True)
        scr=wait_screen(timeout)
        if scr is None: raise SystemExit(f'no screen after key {k!r} in {name}')
    f.write(json.dumps({'name':name,'keys':keys,'screen':scr})+'\n');f.flush();print('captured',name,flush=True)
subprocess.run(['iceprog','-d','s:0x0403:0x6010:ib0K3xH8','-t'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
boot=wait_screen(20);assert boot,'no boot screen'
f.write(json.dumps({'name':'01-boot','keys':'','screen':boot})+'\n')
shot('02-enter-first-32bit','4294967295')
shot('03-enter-second-with-suggestion','D17')
shot('04-command-menu','D')
shot('05-add-overflow','1')
shot('06-multiply-64bit','3')
shot('07-overflow-underflow-report','8')
shot('08-bitwise','9')
shot('09-divide-modulo','4')
shot('10-shift-right','6')
shot('11-primes-between','C100D200D7')
shot('12-suggestions','E')
shot('13-gpt-long-multiplication','C123D45D3A',timeout=240)
shot('14-gpt-subtract','2A',timeout=120)
shot('15-gpt-self-test','D',timeout=300)
print('done')
