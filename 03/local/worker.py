from app import app
import os,time,threading
def work():
    end=time.monotonic()+200
    while time.monotonic()<end:
        sum(i*i for i in range(10000))
if os.environ['LOAD']=='1':threading.Thread(target=work,daemon=True).start()
app.run(port=int(os.environ['NODE']))
