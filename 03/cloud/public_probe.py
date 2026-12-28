"""One public HTTP GET per interval, with no redirects or retry."""
from datetime import datetime,timezone
import ipaddress,csv,sys,time,requests
ip=ipaddress.IPv4Address(sys.argv[1]);phase=sys.argv[2]
path=sys.argv[4] if len(sys.argv)>4 else '/'
assert path in ('/','/live','/ready')
w=csv.writer(sys.stdout)
w.writerow(['start_utc','ip','stage','id','path','X-Node','X-DB','X-DB-Role','X-DB-TLS','status','ms','client_retries','result'])
for i in range(int(sys.argv[3])):
    ts=datetime.now(timezone.utc).isoformat(timespec='milliseconds')
    t=time.perf_counter()
    try:
        r=requests.get(f'http://{ip}{path}',headers={'Connection':'close'},timeout=5,allow_redirects=False)
        fields=[r.headers.get(h,'-') for h in ('X-Node','X-DB','X-DB-Role','X-DB-TLS')]+[r.status_code]
        msg=r.text[:160] if r.status_code==200 else 'HTTP error'
    except requests.RequestException as e:
        fields=['-','-','-','-',0];msg=type(e).__name__
    w.writerow([ts,ip,phase,i+1,path,*fields,round(1000*(time.perf_counter()-t),3),0,msg])
    sys.stdout.flush()
    time.sleep(1)
