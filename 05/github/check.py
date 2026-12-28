"""Offline verification of original GitHub artifact ZIPs and preserved job logs."""
from pathlib import Path
from zipfile import ZipFile
import hashlib, json, collections, datetime, re, zlib
P=Path(__file__).resolve().parent
sha=lambda data:hashlib.sha256(data).hexdigest()
load=lambda p:json.loads(p.read_text())
input_ref=(P.parent/'local'/'web_logs.txt').read_bytes()
base_ref=(P.parent/'local'/'base.tsv').read_bytes()
EXPECTED='99dd8c44431919263382dfc314903f3d32ad3c2a'
joint=[]
for mode,rid,n in [('base',52285147468,1),('opt',52285147474,3)]:
    d=P/mode; run=load(d/'run.json'); jobs=load(d/'jobs.json'); arts=load(d/'artifacts.json')
    assert run['id']==rid and run['status']=='completed' and run['conclusion']=='success'
    assert len(jobs)==12+n and all(j['run_id']==rid and j['status']=='completed' and j['conclusion']=='success' for j in jobs)
    z={}
    for a in arts:
        name=a['name']; f=d/'artifacts'/('proof.zip' if name.startswith('proof-') else name+'.zip')
        b=f.read_bytes()
        assert a['digest']=='sha256:'+sha(b) and len(b)==a['size_in_bytes']
        assert a['workflow_run']['id']==rid and a['workflow_run']['head_sha']==EXPECTED
        with ZipFile(f) as zp:
            assert zp.testzip() is None
            z[name]={k:zp.read(k) for k in zp.namelist() if not k.endswith('/')}
    assert len(z)==12+n
    inp=z['input']; assert inp['web_logs.txt']==input_ref
    s=json.loads(z['proof-'+mode]['summary.json'])
    assert s==load(d/'summary.json') and s['prepare']==json.loads(inp['input.json'])
    assert s['runner_environment']=='github-hosted' and s['input_sha256']==sha(input_ref)
    assert s['map_jobs']==10 and s['reduce_jobs']==n and s['map_input_records']==s['map_output_records']==10000
    metrics=[]
    for j in jobs:
        lines=(d/(str(j['id'])+'.log')).read_text(encoding='utf-8-sig').splitlines()
        key='PPO_SUMMARY ' if j['name']=='verify' else 'PPO_METRIC '
        vals=[json.loads(l.split(key,1)[1]) for l in lines if re.search(re.escape(key)+r'\{',l)]
        assert len(vals)==1,(j['name'],len(vals))
        metrics.append(vals[0])
    assert s in metrics and s['prepare'] in metrics
    parts=[collections.Counter() for _ in range(n)]
    rec=[0]*n; sizes=[0]*n
    for i in range(10):
        a=z['map-'+str(i)]
        met=json.loads(a['metrics.json']); assert met in metrics and met in s['map_metrics']
        assert met['shard']==i and met['map_input']==1000 and met['runner_environment']=='github-hosted'
        expected=collections.Counter(re.search(rb'"GET ([^ ]+) HTTP/',line)[1].decode() for line in input_ref.splitlines()[i*1000:(i+1)*1000])
        observed=collections.Counter()
        for k in range(n):
            b=a[f'part-{k}.tsv']
            rows=[l.split('\t') for l in b.decode().splitlines()]
            assert len(rows)==met['shuffle_records'][k] and len(b)==met['shuffle_bytes'][k]
            rec[k]+=len(rows); sizes[k]+=len(b)
            for key,v in rows:
                assert zlib.crc32(key.encode())%n==k
                observed[key]+=int(v); parts[k][key]+=int(v)
        assert observed==expected
    assert len({m['boot_sha256'] for m in s['map_metrics']})==10
    assert len({m['host'] for m in s['map_metrics']})==4
    assert rec==s['shuffle_records'] and sizes==s['shuffle_bytes']
    out={}
    for k in range(n):
        a=z['reduce-'+str(k)]; met=json.loads(a['metrics.json'])
        assert met in metrics and met in s['reduce_metrics']
        assert met['partition']==k and met['reduce_input']==rec[k] and met['reduce_input_bytes']==sizes[k]
        rows=[x.split('\t') for x in a['part.tsv'].decode().splitlines()]
        assert dict((key,int(v)) for key,v in rows)==dict(parts[k])
        for key,v in rows:
            assert key not in out
            out[key]=int(v)
    assert len(out)==5 and sum(out.values())==10000 and out==s['result']
    result=''.join(f'{k}\t{v}\n' for k,v in sorted(out.items(),key=lambda x:(-x[1],x[0]))).encode()
    assert result==z['proof-'+mode]['result.tsv']==(d/'result.tsv').read_bytes()==base_ref
    assert sha(result)==s['result_sha256']
    duration=(datetime.datetime.fromisoformat(s['utc'])-datetime.datetime.fromisoformat(s['prepare']['utc'])).total_seconds()
    joint.append(result)
    print(mode, rid, 'success', len(jobs),'jobs',len(z),'original ZIPs: metadata digest equals actual ZIP SHA-256')
    print('input',len(input_ref),'bytes',sha(input_ref))
    print('distinct map boot IDs = 10; hostnames = 4; all logs and artifact metrics match')
    print('map input/output',s['map_input_records'],s['map_output_records'],'combine input/output',s['combine_input_records'],s['combine_output_records'])
    print('shuffle records',rec,'serialized bytes',sizes,'duration (s)',duration)
    print('all result parts match',len(out),'unique keys;',sum(out.values()),'GET;',sha(result))
    print(result.decode(),end='')
assert joint[0]==joint[1]==base_ref
print('base-opt diff=0; local-cloud diff=0; all assertions passed')
