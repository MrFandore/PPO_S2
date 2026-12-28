import os,sys,subprocess as sp,time,requests,itertools,threading
from http.server import BaseHTTPRequestHandler,HTTPServer
from collections import Counter
pool=[18101,18102]
cycle=itertools.cycle(pool)
class LB(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        for _ in pool:
            p=next(cycle)
            try:
                r=requests.get(f'http://127.0.0.1:{p}/',timeout=5)
            except requests.ConnectionError: continue
            self.send_response(r.status_code)
            for k in ['X-Node','X-DB']: self.send_header(k,r.headers.get(k,'-'))
            self.end_headers()
            self.wfile.write(r.content)
            return
        self.send_error(502)
def probe(n,status=200):
    counts=Counter()
    for _ in range(n):
        r=requests.get('http://127.0.0.1:18100/',timeout=7)
        counts[r.status_code,r.headers['X-Node'],r.headers['X-DB']]+=1
        assert r.status_code==status,r.text
    print(counts,r.text[:57],flush=True)
def start(p):
    return sp.Popen([sys.executable,'app.py'],env=dict(os.environ,NODE=str(p)),stdout=sp.DEVNULL)
def stop(proc):
    proc.terminate()
    proc.wait()
def pg(*args):
    sp.run(['pg_ctl',*args],check=True)
import psycopg2,psutil
from contextlib import closing
def database(port):
    return psycopg2.connect(host='127.0.0.1',port=port,user='postgres',dbname='app_db')
with closing(database(15541)) as db:
    with db, db.cursor() as c:
        c.execute("CREATE TABLE mark(id int primary key)")
        c.execute("INSERT INTO mark VALUES(721)")
def check(port,role):
    with closing(database(port)) as db, db.cursor() as c:
        c.execute('SELECT pg_is_in_recovery(),id FROM mark')
        actual=c.fetchone()
        assert actual==(role,721)
        print('port, recovery, id:',port,*actual,flush=True)
for i in range(100):
    try:
        check(15542,True)
        break
    except (psycopg2.Error,AssertionError): time.sleep(.05)
else: raise RuntimeError('replication timeout')

s=HTTPServer(('127.0.0.1',18100),LB)
threading.Thread(target=s.serve_forever,daemon=True).start()
a,b=map(start,pool)
try:
    time.sleep(1)
    probe(20)
    stop(a)
    probe(20)
    t=time.monotonic()
    pg('-D','primary' ,'-m','fast','stop')
    probe(1,503)
    pg('-D','standby','promote','-w')
    check(15542,False)
    probe(1)
    print('stop to first 200, seconds:',round(time.monotonic()-t,3),flush=True)
    probe(20)
    a=start(pool[0])
    time.sleep(1)
    probe(20)
finally:
    stop(a)
    stop(b)
    s.shutdown()
