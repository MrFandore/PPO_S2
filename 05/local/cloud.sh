#!/bin/bash
# Optional Hadoop alternative. Must run inside an authorized cluster.
set -euo pipefail
: "${BUCKET:?export BUCKET}" "${JAR:?export JAR}"
cd "$(dirname "$0")"
export LC_ALL=C
export JAR="$(realpath "$JAR")"
id="$(date -u +%Y%m%dT%H%M%S)-$(python3 -c 'import uuid;print(uuid.uuid4().hex[:12])')"
log="$PWD/evidence/$id"
mkdir -p "$log"
exec > >(tee "$log/run.log") 2>&1
hadoop version | tee "$log/hadoop-version.txt"
python3 - "$JAR" "$log/hadoop-version.txt" <<'EOF_PY'
import sys,zipfile,pathlib,re
jar,version_file=sys.argv[1:]
hadoop_version=re.search(r'^Hadoop (\S+)',pathlib.Path(version_file).read_text(),re.M).group(1)
with zipfile.ZipFile(jar) as z:
    assert 'org/apache/hadoop/streaming/HadoopStreaming.class' in z.namelist()
    p='META-INF/maven/org.apache.hadoop/hadoop-streaming/pom.properties'
    prop=z.read(p).decode()
version=re.search(r'^version=(\S+)',prop,re.M).group(1)
assert version==hadoop_version,(version,hadoop_version)
print('Streaming JAR:',jar,'version:',version)
EOF_PY
python3 --version; sha256sum web_logs.txt mapper.py reducer.py
yarn node -list -all | tee "$log/yarn-nodes.txt"
run="s3a://$BUCKET/runs/$id"
hadoop fs -mkdir -p "$run/input/logs" "$run/code"
hadoop fs -put web_logs.txt "$run/input/logs/"
hadoop fs -put mapper.py reducer.py "$run/code/"
hadoop fs -ls -R "$run" | tee "$log/input-list.txt"
hadoop fs -cat "$run/input/logs/web_logs.txt" | sha256sum | tee "$log/input-sha256.txt"
for mode in base opt; do
  opts=(-D mapreduce.job.reduces=1)
  comb=()
  if [[ $mode = opt ]]; then
    opts=(-D mapreduce.job.reduces=3 -D mapreduce.job.maps=10 -D mapreduce.map.memory.mb=2048)
    comb=(-combiner 'python3 reducer.py')
  fi
  date -u +%FT%T.%NZ > "$log/$mode.time"
  hadoop jar "$JAR" "${opts[@]}" -files "$run/code/mapper.py,$run/code/reducer.py" \
   -mapper 'python3 mapper.py' "${comb[@]}" -reducer 'python3 reducer.py' \
   -input "$run/input/logs/web_logs.txt" -output "$run/output/$mode" 2>&1 | tee "$log/$mode.hadoop.log"
  date -u +%FT%T.%NZ >> "$log/$mode.time"
  hadoop fs -ls "$run/output/$mode" | tee "$log/$mode.parts.txt"
  hadoop fs -cat "$run/output/$mode/part-*" | sort -k2,2nr -k1,1 > "$log/cloud-$mode.tsv"
  awk 'NF!=2 || seen[$1]++ || $2 !~ /^[0-9]+$/ {exit 1} {total+=$2} END {if (NR!=5 || total!=10000) exit 1}' "$log/cloud-$mode.tsv"
  app=$(grep -oE 'application_[0-9]+_[0-9]+' "$log/$mode.hadoop.log" | sort -u | tail -1)
  test -n "$app" && yarn application -status "$app" | tee "$log/$mode.yarn.txt"
done
diff -u "$log/cloud-base.tsv" "$log/cloud-opt.tsv"; echo 'base-opt diff=0'
diff -u base.tsv "$log/cloud-base.tsv"; echo 'local-cloud diff=0'
head -10 "$log/cloud-opt.tsv"
printf 'Output URI: %s\nEvidence directory: %s\n' "$run" "$log"
