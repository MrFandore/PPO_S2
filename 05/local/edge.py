from mapper import parse
import subprocess,sys
def sample(field):
    return f'user1 - - [26/Dec/2026:17:36:00] "{field}" 200 2028'
for field,value in [('GET /home?x=1 HTTP/1.1',('/home',200)),('GET /about HTTP/1.0',('/about',200)),('POST /login HTTP/1.1',None),('GET /x HTTP/...',None)]:
    assert parse(sample(field))==value
    print(field, value)
for row in ['', 'bad', 'prefix '+sample('GET /home HTTP/1.1')]:
    assert parse(row) is None
    print(repr(row),'SKIP')
def check(s,result,bad=0):
    p=subprocess.run([sys.executable,'reducer.py'],input=s,text=True,capture_output=True,check=True)
    assert p.stdout==result and p.stderr.count('BadPair')==bad
    print(repr(s),repr(result),bad)
check('','')
check('/bad\tx\n/error\t2\t3\n/home\t1\n','/home\t1\n',2)
rows=['/home\t1\n','/about\t1\n','/home\t1\n']
check(''.join(rows),''.join(rows))
check(''.join(sorted(rows)),'/about\t1\n/home\t2\n')
