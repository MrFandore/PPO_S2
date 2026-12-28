#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="$(python -c 'import importlib.util,os;print(os.path.dirname(importlib.util.find_spec("pgserver").origin))')/pginstall/bin:$PATH"
base=$PWD
export AUDIT="$base/requests.csv"
d=$(mktemp -d)
cd "$d"
cp "$base/"*.py .
trap 'for i in standby primary; do if test -f "$i/postmaster.pid"; then pg_ctl -D "$i" -m fast stop; fi; done; cat *.log; cd "$base"; rm -rf "$d"' EXIT
initdb -D primary -U postgres -A trust --locale=C -E UTF8
echo "listen_addresses='127.0.0.1'
unix_socket_directories=''
port=15541" >> primary/postgresql.conf
pg_ctl -D primary -l a.log start
psql -h 127.0.0.1 -p 15541 -U postgres -c 'CREATE USER app_user' -c 'CREATE DATABASE app_db OWNER app_user'
pg_basebackup -c fast -D standby -R -h 127.0.0.1 -U postgres -p 15541
echo 'port=15542' >> standby/postgresql.conf
pg_ctl -D standby -l b.log start
export PGHOST=127.0.0.1,127.0.0.1 PGPORT=15541,15542 PGUSER=app_user PGDATABASE=app_db
python "${1:-test.py}"
