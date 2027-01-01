#!/usr/bin/python3
"""Unprivileged transaction for three Y700 modes. Calls a root-owned, fixed-value helper."""
import sys, json, subprocess, fcntl
from pathlib import Path

state=Path.home()/'.local/state/y700-side'
selected=state/'profile'
weights={'save':15,'balanced':30,'fast':30}
def run(*args):
    return subprocess.check_output(args, text=True,timeout=9,stderr=subprocess.STDOUT).strip()
def weight():
    return int(run('systemctl','--user','show','-p','CPUWeight','--value','background.slice'))
def hardware(mode):
    from limits import read,presets
    run('/usr/bin/sudo','-n','/usr/local/libexec/my-y700-limits',mode)
    if read()!=presets[mode]:raise RuntimeError('CPU/GPU readback')
def background(v):
    run('systemctl','--user','set-property','--runtime','background.slice','CPUWeight='+str(v))
    if weight()!=v:raise RuntimeError('weight readback')
def saved():
    mode=selected.read_text().strip() if selected.exists() else 'balanced'
    return mode if mode in weights else 'balanced'
def store(mode):
    tmp=selected.with_suffix('.new')
    tmp.write_text(mode+'\n')
    tmp.replace(selected)
def apply(name):
    from limits import read,presets
    if name not in (*presets,'restore'):raise ValueError('invalid mode')
    state.mkdir(exist_ok=True,parents=True)
    with (state/'power.lock').open('w') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        before=read()
        prior=next((k for k,v in presets.items() if v==before),None)
        if prior is None:raise RuntimeError('硬件频率上限不属于已知档位，已保留现有温控或外部限制')
        oldweight=weight()
        mode='fast' if name=='restore' else name
        target=weights[mode]
        undo=[]
        try:
            if mode!=prior:
                undo.append((hardware,prior))
                hardware(mode)
            if target!=oldweight:
                undo.append((background,oldweight))
                background(target)
            if name=='restore':selected.unlink(missing_ok=True)
            else:store(name)
        except Exception:
            for fn,arg in reversed(undo):
                try:fn(arg)
                except Exception as e:print('rollback:',e,file=sys.stderr)
            raise
        return dict(profile=name,weight=target,limits=read())
if __name__=='__main__':
    print(json.dumps(apply(sys.argv[1] if len(sys.argv)>1 else saved())))
