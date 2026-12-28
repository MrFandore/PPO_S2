"""Synthetic log MapReduce experiment, GitHub-hosted runners."""
import collections, datetime as dt, hashlib, json, locale, os, pathlib as pl
import random, re, socket, sys, time, zlib
P=pl.Path
EXPECTED_HASH='eb1f3ee05ef9cdf520b1341a76caaf6da71593fa7e56f37fcc5c52c751ecf9d5'
EXPECTED={'/about':1979,'/contact':2062,'/home':2062,'/login':1985,'/products':1912}
PATTERN=re.compile(r'user[1-4] - - \[\d{2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2}\] "GET (/[^\s"]*) HTTP/1\.[01]" ([1-5][0-9]{2}) [0-9]+')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def save(p, obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def metric(**kw):
    return dict(run_id=os.environ.get('GITHUB_RUN_ID','local'),attempt=os.environ.get('GITHUB_RUN_ATTEMPT','local'),
                runner=os.environ.get('RUNNER_NAME',socket.gethostname()),host=socket.gethostname(),
                python=sys.version.split()[0],runner_environment=os.environ.get('RUNNER_ENVIRONMENT','unknown'),
                boot_sha256=hashlib.sha256(P('/proc/sys/kernel/random/boot_id').read_bytes()).hexdigest(),**kw)
def pairs_text(pairs):return ''.join(f'{k}\t{v}\n' for k,v in pairs)
def prepare():
    locale.setlocale(locale.LC_TIME,'C')
    rng=random.Random(42)
    rows=[]
    for i in range(10000):
        t=dt.datetime(2026,12,28)-dt.timedelta(minutes=rng.randint(0,10080))
        u=rng.randint(1,4)
        k=rng.choice(['/home','/products','/about','/contact','/login'])
        s=rng.choice([200,404,500])
        rows.append(f'user{u} - - [{t:%d/%b/%Y:%H:%M:%S}] "GET {k} HTTP/1.1" {s} {rng.randint(200,5000)}\n')
    directory=P('input');directory.mkdir()
    f=directory/'web_logs.txt';f.write_bytes(''.join(rows).encode('utf-8'))
    assert sha(f)==EXPECTED_HASH
    m=metric(stage='prepare',input_sha256=sha(f),records=len(rows),bytes=f.stat().st_size,utc=now())
    save(directory/'input.json',m);print('PPO_METRIC',json.dumps(m))
def mapper(mode, shard):
    started=now();start=time.perf_counter()
    f=P('input/web_logs.txt');assert sha(f)==EXPECTED_HASH
    data=f.read_text(encoding='utf-8').splitlines()[shard*1000:(shard+1)*1000]
    assert len(data)==1000
    pairs=[]
    for line in data:
        m=PATTERN.fullmatch(line)
        assert m is not None
        pairs.append((m[1].split('?',1)[0],1))
    initial=len(pairs)
    n=1 if mode=='base' else 3
    if mode=='opt':
        counts=collections.Counter()
        for k,v in pairs:counts[k]+=v
        pairs=sorted(counts.items())
    bins=[[] for _ in range(n)]
    for k,v in pairs:bins[zlib.crc32(k.encode())%n].append((k,v))
    out=P('mapout');out.mkdir()
    sizes=[];records=[]
    for idx,items in enumerate(bins):
        f=out/f'part-{idx}.tsv'
        f.write_bytes(pairs_text(sorted(items)).encode('utf-8'))
        sizes.append(f.stat().st_size);records.append(len(items))
    m=metric(stage='map',mode=mode,shard=shard,input_sha256=EXPECTED_HASH,map_input=len(data),map_output=initial,
        combine_input=initial if mode=='opt' else 0,combine_output=len(pairs) if mode=='opt' else 0,
        shuffle_records=records,shuffle_bytes=sizes,started_utc=started,finished_utc=now(),seconds=time.perf_counter()-start)
    save(out/'metrics.json',m);print('PPO_METRIC',json.dumps(m))
def reducer(mode, partition):
    started=now();start=time.perf_counter()
    counts=collections.Counter();read_records=read_bytes=0
    files=sorted(P('maps').glob('map-*/part-'+str(partition)+'.tsv'))
    assert len(files)==10,files
    for f in files:
        read_bytes+=f.stat().st_size
        for line in f.read_text(encoding='utf-8').splitlines():
            k,v=line.split('\t');assert k in EXPECTED and v.isdigit()
            counts[k]+=int(v);read_records+=1
    n=1 if mode=='base' else 3
    assert all(zlib.crc32(k.encode())%n==partition for k in counts)
    out=P('reduceout');out.mkdir()
    (out/'part.tsv').write_bytes(pairs_text(sorted(counts.items())).encode('utf-8'))
    m=metric(stage='reduce',mode=mode,partition=partition,reduce_input=read_records,reduce_input_bytes=read_bytes,
             reduce_output=len(counts),started_utc=started,finished_utc=now(),seconds=time.perf_counter()-start)
    save(out/'metrics.json',m);print('PPO_METRIC',json.dumps(m))
def verify(mode):
    inp=json.loads(P('input/input.json').read_text());assert sha(P('input/web_logs.txt'))==EXPECTED_HASH
    n=1 if mode=='base' else 3
    maps=[json.loads(f.read_text()) for f in sorted(P('maps').glob('map-*/metrics.json'))]
    reducers=[json.loads(f.read_text()) for f in sorted(P('reducers').glob('reduce-*/metrics.json'))]
    assert len(maps)==10 and len(reducers)==n and {x['shard'] for x in maps}==set(range(10))
    assert {x['partition'] for x in reducers}==set(range(n))
    assert all(x['mode']==mode and x['input_sha256']==EXPECTED_HASH for x in maps)
    assert all(x['run_id']==inp['run_id'] for x in maps+reducers)
    assert all(x['runner_environment']=='github-hosted' for x in maps+reducers)
    print('Observed hostnames:',len({x['host'] for x in maps}))
    print('Observed kernel boot IDs:',len({x['boot_sha256'] for x in maps}))
    out={}
    for f in sorted(P('reducers').glob('reduce-*/part.tsv')):
        for line in f.read_text().splitlines():
            k,v=line.split('\t');assert k not in out
            out[k]=int(v)
    assert out==EXPECTED and sum(out.values())==10000
    counts=collections.Counter()
    for l in P('input/web_logs.txt').read_text().splitlines():
        m=PATTERN.fullmatch(l);assert m
        counts[m[1].split('?',1)[0]]+=1
    assert counts==out
    sumfield=lambda rows,k:sum(x[k] for x in rows)
    shufrec=[sum(x['shuffle_records'][j] for x in maps) for j in range(n)]
    shufbytes=[sum(x['shuffle_bytes'][j] for x in maps) for j in range(n)]
    assert sum(shufrec)==sumfield(reducers,'reduce_input')
    assert sum(shufbytes)==sumfield(reducers,'reduce_input_bytes')
    result_dir=P('evidence');result_dir.mkdir()
    result_file=result_dir/'result.tsv'
    result_file.write_bytes(pairs_text(sorted(out.items(),key=lambda t:(-t[1],t[0]))).encode('utf-8'))
    summary=metric(stage='verify',mode=mode,utc=now(),input_sha256=EXPECTED_HASH,map_jobs=len(maps),reduce_jobs=len(reducers),
                   map_input_records=sumfield(maps,'map_input'),map_output_records=sumfield(maps,'map_output'),
                   combine_input_records=sumfield(maps,'combine_input'),combine_output_records=sumfield(maps,'combine_output'),
                   shuffle_records=shufrec,shuffle_bytes=shufbytes,reduce_output_records=len(out),
                   result_sha256=sha(result_file),result=out,independent_check='equal',map_metrics=maps,reduce_metrics=reducers,
                   prepare=inp)
    save(result_dir/'summary.json',summary)
    print('PPO_SUMMARY',json.dumps(summary,separators=(',',':')))
    print(result_file.read_text())
if __name__=='__main__':
    stage=sys.argv[1]
    if stage=='prepare':prepare()
    elif stage=='map':mapper(sys.argv[2],int(sys.argv[3]))
    elif stage=='reduce':reducer(sys.argv[2],int(sys.argv[3]))
    elif stage=='verify':verify(sys.argv[2])
    else:raise ValueError(stage)
