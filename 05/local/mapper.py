import sys,re
pattern=re.compile(
 r'user[1-4] - - \[\d{2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2}\] '
 r'"GET (/[^\s"]*) HTTP/1\.[01]" ([1-5][0-9]{2}) [0-9]+')
def parse(s):
    m=pattern.fullmatch(s.rstrip('\r\n'))
    if m:return m[1].split('?',1)[0],int(m[2])
if __name__=='__main__':
    for line in sys.stdin:
        item=parse(line)
        if item:print(item[0],1,sep='\t')
        else:print('reporter:counter:Input,Skipped,1',file=sys.stderr)
