import os, time, subprocess, psutil, requests, sys, statistics
ports=[18201,18202]
children=[]
def start(p,load):
    child=subprocess.Popen([sys.executable,'worker.py'],env=dict(os.environ,NODE=str(p),LOAD=str(load)))
    children.append(child)
    for _ in range(100):
        try:
            if requests.get(f'http://127.0.0.1:{p}/live',timeout=1).ok:return
        except requests.RequestException: pass
        time.sleep(.1)
    raise RuntimeError('start failed')
try:
    for p in ports:start(p,1)
    meters=[psutil.Process(c.pid) for c in children]
    for m in meters:m.cpu_percent()
    samples=[]
    for i in range(6):
        time.sleep(30)
        values=[m.cpu_percent() for m in meters]
        print(30*(i+1),*values,flush=True)
        samples.extend(values)
    avg=statistics.mean(samples)
    print('mean',round(avg,2),flush=True)
    if avg>60 and len(ports)<4:
        start(18203,0)
        ports.append(18203)
    for p in ports:
        r=requests.get(f'http://127.0.0.1:{p}/',timeout=5)
        print(p,r.status_code,r.headers.get('X-DB'),flush=True)
        r.raise_for_status()
finally:
    for c in children:c.terminate()
    for c in children:c.wait()
