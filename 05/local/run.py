import random,datetime as dt,subprocess as sp,sys,os,zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.dirname(os.path.abspath(__file__)))
import locale,time
locale.setlocale(locale.LC_TIME,"C")
rng=random.Random(42)
data=[]
ref=Counter()
ok=Counter()
for i in range(10000):
    t=dt.datetime(2026,12,28)-dt.timedelta(minutes=rng.randint(0,10080))
    u=rng.randint(1,4)
    k=rng.choice(['/home','/products','/about','/contact','/login'])
    s=rng.choice([200,404,500])
    data.append(f'user{u} - - [{t:%d/%b/%Y:%H:%M:%S}] "GET {k} HTTP/1.1" {s} {rng.randint(200,5000)}\n')
    ref[k]+=1
    ok[k]+=int(s==200)
with open('web_logs.txt','w',encoding='utf-8',newline='\n') as f:f.writelines(data)
def pipe(name,lines):
    return sp.check_output([sys.executable,name+'.py'],input=''.join(lines),text=True).splitlines(True)
def mapblock(i):
    return pipe('mapper',data[i:i+1000])
def reduce(lines):
    return pipe('reducer',sorted(lines))
with ThreadPoolExecutor(4) as ex:
    for name,n,comb in [('base',1,False),('control',3,False),('opt',3,True)]:
        ts=dt.datetime.now(dt.timezone.utc).isoformat()
        start=time.perf_counter()
        blocks=list(ex.map(mapblock,range(0,len(data),1000)))
        chunks=list(ex.map(reduce,blocks)) if comb else blocks
        buckets=[[] for _ in range(n)]
        for block in chunks:
            for row in block:
                buckets[zlib.crc32(row.split()[0].encode())%n].append(row)
        out={}
        for part in ex.map(reduce,buckets):
            for row in part:
                k,v=row.split()
                assert k not in out
                out[k]=int(v)
        assert out==ref
        elapsed=time.perf_counter()-start
        with open(name+'.tsv','w') as f:
            for k,v in sorted(out.items(),key=lambda t:(-t[1],t[0])):print(k,v,sep='\t',file=f)
        print(ts,name,"seconds",round(elapsed,4),"partitions",list(map(len,buckets)))
        print(n,sum(map(len,buckets)),sum(sum(len(x) for x in b) for b in buckets),out)
print(ok,sum(ok.values()))
with open('results.tsv','w') as f:
    for k,v in sorted(ref.items(),key=lambda t:(-t[1],t[0])):print(k,v,ok[k],sep='\t',file=f)
