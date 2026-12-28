from flask import Flask
import os, psycopg2
from contextlib import closing
app=Flask(__name__)
@app.get('/live')
def live():
    return 'ok'
@app.get('/')
def index():
    try:
        with closing(psycopg2.connect(connect_timeout=2,target_session_attrs='read-write')) as db:
            with db.cursor() as c:
                c.execute('SELECT version(),inet_server_port()')
                v,p=c.fetchone()
                return f'Hello from Yandex Cloud! DB version: {v}',200,{'X-DB':str(p),'X-Node':os.getenv('NODE','web')}
    except psycopg2.Error:
        return 'Database unavailable',503,{'X-Node':os.getenv('NODE','web')}
if __name__=='__main__':
    app.run(port=int(os.environ['NODE']))
