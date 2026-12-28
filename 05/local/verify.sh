#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export LC_ALL=C PYTHONUTF8=1
python edge.py > edge.log
python run.py > result.log
python job.py -r local --num-cores 3 web_logs.txt >check.tsv 2>job.log
diff -u <(sort results.tsv) <(sort check.tsv)
echo "MRJob diff=$?"
for name in control opt; do
 diff -u base.tsv "$name.tsv"
 echo "$name diff=$?"
done
wc -c web_logs.txt
sha256sum web_logs.txt
