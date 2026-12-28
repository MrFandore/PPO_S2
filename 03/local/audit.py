import time,threading,subprocess as sp,os,sys,requests,psycopg2,csv
from datetime import datetime,timezone
from contextlib import closing
from http.server import HTTPServer,BaseHTTPRequestHandler
def now():return datetime.now(timezone.utc).isoformat(timespec='milliseconds')
def event(*args):print(now(),*args,flush=True)
def db(port):return psycopg2.connect(host='127.0.0.1',port=port,user='postgres',dbname='app_db')
def query(port,sql):
    with closing(db(port)) as conn,conn,conn.cursor() as c:
        c.execute(sql)
        return c.fetchone() if c.description else None
def pg(*args):
    event('pg_ctl',*args)
    sp.run(['pg_ctl',*args],check=True)
def start(p):
    return sp.Popen([sys.executable,'app.py'],env=dict(os.environ,NODE=str(p)),stdout=sp.DEVNULL)
def stop(p):
    p.terminate();p.wait()
def get(port,path='/'):
    return requests.get(f'http://127.0.0.1:{port}{path}',timeout=5,allow_redirects=False)
def ready(port):
    for _ in range(100):
        try:
            if get(port,'/live').status_code==200:return
        except requests.ConnectionError:pass
        time.sleep(.05)
    raise RuntimeError('web timeout')
class Proxy(BaseHTTPRequestHandler):
    counter=0
    targets=[18101,18102]
    def log_message(self,*args):pass
    def do_GET(self):
        p=self.targets[Proxy.counter%len(self.targets)]
        Proxy.counter+=1
        try:
            r=get(p)
            code=r.status_code;body=r.content;hdr=r.headers
        except requests.RequestException:
            code=502;body=b'unavailable';hdr={}
        self.send_response(code)
        self.send_header('X-Target',str(p))
        for k in ('X-Node','X-DB'):self.send_header(k,hdr.get(k,'-'))
        self.end_headers();self.wfile.write(body)
def probe(stage,n,status):
    for i in range(n):
        ts=now();t=time.perf_counter()
        r=get(18100)
        row=[ts,stage,i+1,r.headers['X-Target'],r.headers['X-Node'],r.headers['X-DB'],r.status_code,round(1000*(time.perf_counter()-t),3),0,0,r.text[:60]]
        writer.writerow(row);output.flush()
        assert r.status_code==status,row
if __name__=='__main__':
    sql='SELECT pg_is_in_recovery(),id FROM mark'
    event('replication',query(15541,'select state,sync_state from pg_stat_replication'))
    query(15541,'CREATE TABLE mark(id int primary key); INSERT INTO mark VALUES(721)')
    event('commit 721 on 15541')
    for j in range(100):
        try:
            if query(15542,sql)==(True,721):break
        except psycopg2.Error:pass
        time.sleep(.05)
    else:raise RuntimeError('WAL timeout')
    event('standby',query(15542,sql))
    s=HTTPServer(('127.0.0.1',18100),Proxy)
    threading.Thread(target=s.serve_forever,daemon=True).start()
    a,b=start(18101),start(18102)
    try:
        ready(18101);ready(18102)
        with open(os.environ['AUDIT'],'w',newline='') as output:
            writer=csv.writer(output)
            writer.writerow('UTC phase index target X-Node X-DB status ms client_retries proxy_retries response'.split())
            probe('normal',20,200)
            stop(a);event('A stopped')
            probe('before_exclusion',1,502)
            Proxy.targets=[18102];event('A excluded manually')
            probe('B_only',20,200)
            a=start(18101);ready(18101);Proxy.targets=[18101,18102]
            event('A restored manually')
            probe('restored',20,200)
            t=time.monotonic()
            pg('-D','primary','-m','fast','stop')
            for p in Proxy.targets:
                r=get(p,'/live')
                event('live',p,r.status_code);assert r.ok
            probe('no_master',2,503)
            pg('-D','standby','promote','-w')
            assert query(15542,sql)==(False,721)
            event('promoted',query(15542,sql))
            probe('first',1,200)
            event('elapsed',round(time.monotonic()-t,3))
            probe('new_master',20,200)
    finally:
        stop(a);stop(b);s.shutdown()
