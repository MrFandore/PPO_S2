import sys,itertools
def rows():
    for line in sys.stdin:
        row=line.rstrip('\r\n').split('\t')
        if (len(row)!=2 or not row[0].startswith('/') or
            not row[1].isascii() or not row[1].isdigit() or len(row[1])>18):
            print('reporter:counter:Input,BadPair,1',file=sys.stderr)
            continue
        yield row[0],int(row[1])
for key,group in itertools.groupby(rows(),lambda x:x[0]):
    print(key,sum(v for k,v in group),sep='\t')
