#!/bin/bash
# Replaces /data with the backup /in/$1. Run by windows/ironeye.ps1 while the app is stopped.
# The archive is unpacked and checked beside the data; the swap happens only when the check passes.
set -e
rm -rf /data/.restore
python -m siteveriq.backup restore "/in/$1" /data/.restore
cd /data
if [ "$(id -u)" = 0 ]; then chown -R --reference=/data .restore; fi  # Linux runs this as root; the app does not
if [ -e .before-restore ]; then
  echo "An earlier restore stopped half way; its data is in /data/.before-restore"
  exit 3
fi
mkdir .before-restore
for f in siteveriq.sqlite3 siteveriq.sqlite3-wal siteveriq.sqlite3-shm artifacts logos; do
  if [ -e "$f" ]; then mv "$f" .before-restore/; fi
done
mv .restore/* .
rmdir .restore
rm -rf .before-restore
