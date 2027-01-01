#!/usr/bin/python3 -I
"""Y700 TB321FU only. Apply one preset, no arbitrary paths/values or config files."""
from pathlib import Path
import sys, os, fcntl, time

cpu=Path('/sys/devices/system/cpu/cpufreq')
gpu=Path('/sys/class/devfreq/3d00000.gpu')
policies=[cpu/('policy'+i) for i in '0257']
files=[d/'scaling_max_freq' for d in policies]+[gpu/'max_freq']
# The two installed kernels expose different stock GPU maxima.
# Never raise an unknown ceiling or infer the stock maximum from a thermal cap.
def stock_gpu():
    rates=[int(f) for f in (gpu/'available_frequencies').read_text().split()]
    top=max(rates)
    if top not in (834000000,903000000):
        raise RuntimeError('unrecognized GPU frequency table')
    return top
presets={
    'save':     (1459200,1708800,1612800,1593600,422000000),
    'balanced': (1920000,2515200,2380800,2438400,680000000),
    'fast':     (2265600,3148800,2956800,3052800,stock_gpu()),
}
def read():
    return tuple(int(p.read_text()) for p in files)
def apply(mode):
    if mode not in presets: raise ValueError('unknown profile')
    if 'TB321FU' not in Path('/proc/device-tree/model').read_text():raise RuntimeError('unsupported board')
    for directory in policies:
        if (directory/'scaling_driver').read_text().strip()!='qcom-cpufreq-hw':
            raise RuntimeError('unexpected driver')
    available=[d/'scaling_available_frequencies' for d in policies]+[gpu/'available_frequencies']
    target=presets[mode]
    for n,src in zip(target,available):
        if str(n) not in src.read_text().split():raise RuntimeError('frequency not available')
    prev=read()
    # Never overwrite an unknown external limit (including a thermal ceiling).
    if prev not in presets.values():raise RuntimeError('external frequency limit active')
    changed=[]
    try:
        for i,(p,n) in enumerate(zip(files,target)):
            if prev[i]!=n:
                changed.append(i)
                p.write_text(str(n)+'\n')
        for _ in range(15):
            time.sleep(.025)
            if read()==target:break
        else:raise RuntimeError('readback failed: '+str(read()))
    except BaseException:
        for i in reversed(changed):
            try:files[i].write_text(str(prev[i])+'\n')
            except OSError:pass
        raise
if __name__=='__main__':
    if os.geteuid()!=0 or len(sys.argv)!=2:raise SystemExit(2)
    fd=os.open('/run/y700-limits.lock',os.O_CREAT|os.O_NOFOLLOW|os.O_WRONLY,0o600)
    fcntl.flock(fd,fcntl.LOCK_EX)
    apply(sys.argv[1])
    print(*read())
