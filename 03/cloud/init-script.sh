#!/bin/bash
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y curl ca-certificates nginx gunicorn python3-flask python3-psycopg2
install -d -m 755 /opt/web /etc/web
install -d -o www-data -g www-data -m 750 /var/lib/ppo03
cat >/opt/web/app.py <<'APP'
from flask import Flask
import os, psycopg2
from contextlib import closing
from pathlib import Path

app=Flask(__name__)
marker=Path('/var/lib/ppo03/ready')
node=os.environ['NODE']

def check_sql():
    with closing(psycopg2.connect(connect_timeout=2,target_session_attrs='read-write')) as db:
        with db.cursor() as c:
            c.execute('''SELECT version(), inet_server_addr(),
                pg_is_in_recovery(), current_user, current_database(),
                (SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid())''')
            v,ip,recovery,user,database,tls=c.fetchone()
        protocol=db.info.ssl_attribute('protocol')
    if recovery or not tls or protocol is None:
        raise RuntimeError('expected writable server and TLS')
    return v,str(ip),user,database

@app.get('/live')
def live():
    return 'ok',200,{'X-Node':node}

@app.get('/ready')
def ready():
    # Only admit a freshly provisioned VM after its first successful SQL.
    # Once admitted, keep the health check independent of a shared DB outage.
    if not marker.exists():
        try:
            v,ip,user,database=check_sql()
            print(f'FIRST_SQL node={node} ip={ip} role=primary tls=true user={user} db={database}',flush=True)
            marker.touch()
        except (psycopg2.Error,RuntimeError):
            return 'initial SQL not ready',503,{'X-Node':node}
    return 'ready',200,{'X-Node':node}

@app.get('/')
def index():
    try:
        v,ip,user,database=check_sql()
        return f'Hello from Yandex Cloud! DB version: {v}',200,{
            'X-Node':node,'X-DB':ip,'X-DB-Role':'primary','X-DB-TLS':'true'}
    except (psycopg2.Error,RuntimeError):
        return 'Database unavailable',503,{'X-Node':node}
APP
cat >/etc/systemd/system/web.service <<'UNIT'
[Unit]
Wants=network-online.target
After=network-online.target
[Service]
User=www-data
WorkingDirectory=/opt/web
EnvironmentFile=/etc/web.env
ExecStart=/usr/bin/gunicorn -w 2 -b 127.0.0.1:5000 app:app
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
cat >/etc/nginx/sites-available/default <<'CONF'
server {
 listen 80 default_server;
 location / { proxy_pass http://127.0.0.1:5000; }
}
CONF
curl --fail --retry 4 -sS https://storage.yandexcloud.net/cloud-certs/CA.pem -o /etc/web/ca.pem
# IDs only, never put passwords and tokens into user-data.
export SECRET_ID='REPLACE_SECRET_ID' CLUSTER_ID='REPLACE_CLUSTER_ID'
python3 - <<'EOF_PY'
import json,os,urllib.request as u
head={'Metadata-Flavor':'Google'}
base='http://169.254.169.254/computeMetadata/v1/instance/'
req=u.Request(base+'service-accounts/default/token',headers=head)
token=json.load(u.urlopen(req,timeout=8))['access_token']
node=u.urlopen(u.Request(base+'id',headers=head),timeout=8).read().decode().strip()
url='https://payload.lockbox.api.cloud.yandex.net/lockbox/v1/secrets/'+os.environ['SECRET_ID']+'/payload'
req=u.Request(url,headers={'Authorization':'Bearer '+token})
entries=json.load(u.urlopen(req,timeout=10))['entries']
pw=next(e['textValue'] for e in entries if e['key']=='password')
assert pw and not any(x in pw for x in '\r\n\0')
os.umask(0o077)
with open('/etc/web.env','w') as f:
    print('PGHOST=c-'+os.environ['CLUSTER_ID']+'.rw.mdb.yandexcloud.net',file=f)
    print('PGPORT=6432\nPGUSER=app_user\nPGDATABASE=app_db\nPGSSLMODE=verify-full\nPGSSLROOTCERT=/etc/web/ca.pem',file=f)
    print('NODE='+node,file=f)
    print('PGPASSWORD="'+pw.replace('\\','\\\\').replace('"','\\"')+'"',file=f)
EOF_PY
nginx -t
systemctl daemon-reload
systemctl enable web nginx
systemctl restart nginx
systemctl restart web
curl -fsS --retry 5 --retry-connrefused -i http://127.0.0.1/live
# This local readiness check corroborates the NLB check; it does not open traffic.
curl -fsS --retry 15 --retry-delay 2 -i http://127.0.0.1/ready
curl -fsS -i http://127.0.0.1/
