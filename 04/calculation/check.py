from openpyxl import load_workbook
from decimal import Decimal as D
from pathlib import Path
w=load_workbook(Path(__file__).with_name('Yandex.xlsx'),data_only=True)
s=w['Calculation']
assert [s.cell(i,4).value for i in range(2,8)]==[11520,2880,180000,720,100,924]
raw=[D(str(s.cell(i,6).value)) for i in range(2,8)]
assert sum(raw)==D('12456.6144')
m=sum((x*730/720).quantize(D('0.01')) for x in raw[:4])+sum(raw[4:])
assert m==D('12611.40')
a=198529
o=3550*12+60000+19853
for n in (1,3):
 x=(1+(n==3))*a+o*n
 b=(m+2000)*12*n
 print(n,x,b,x-b,x+950*12*n)
 assert (x,b)=={1:(320982,D('175336.80')),3:(764417,D('526010.40'))}[n]
for x in [764417,565888]:
 print(1024+(D(x)/36-m-2000)/D('1.42'))
# CVoS: published pricing, see CVoS.txt and screenshot
from decimal import ROUND_HALF_UP
q=lambda x:x.quantize(D('0.01'),rounding=ROUND_HALF_UP)
for period,cpu,ram in [(6,D('1.12'),D('0.2988')),(12,D('1.05'),D('0.28'))]:
    monthly=q(cpu*4*730)+q(ram*16*730)+D('3631.75')+D('192.37')+D('1312.08')+D('2000')
    saving=m+D('2000')-monthly
    print('CVoS',period,'months, monthly',monthly,'saving',saving,'term',monthly*period)
    assert monthly=={6:D('13896.58'),12:D('13472.60')}[period]
cpu_only=D('14611.40')-4*730*(D('1.24')-D('1.05'))
print('CVoS CPU only, monthly',cpu_only,'year',cpu_only*12,'36 months (conditional)',cpu_only*36)
assert cpu_only*12==D('168679.20') and cpu_only*36==D('506037.60')
assert D('13472.60')*12==D('161671.20')
assert D('13472.60')*36==D('485013.60')
assert D('526010.40')-D('438088')==D('87922.40')
