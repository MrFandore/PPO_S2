from mrjob.job import MRJob
from mrjob.protocol import RawValueProtocol,RawProtocol
import re
class Pages(MRJob):
    INPUT_PROTOCOL=RawValueProtocol
    OUTPUT_PROTOCOL=RawProtocol
    def mapper(self,_,line):
        m=re.fullmatch(r'user[1-4] - - \[\d{2}/[a-zA-Z]{3}/\d{4}:\d{2}:\d{2}:\d{2}\] "GET (/[^\s"]*) HTTP/1\.[01]" ([1-5][0-9]{2}) [0-9]+',line)
        if m:
            self.increment_counter('HTTP',m[2])
            yield m[1].split('?')[0],(1,int(m[2]=='200'))
    def combiner(self,key,pairs):
        yield key,tuple(map(sum,zip(*pairs)))
    def reducer(self,key,pairs):
        total,ok=map(sum,zip(*pairs))
        yield key,f'{total}\t{ok}'
if __name__=='__main__':Pages.run()
