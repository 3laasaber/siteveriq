#!/bin/bash
# Moves the Docker volumes between computers. Runs inside the app image, as root, while the services are stopped.
#   pack OWNER    /v/* -> /move/data/*.tar, with the checksum of every single file
#   unpack        /move/data/*.tar -> /v/*, and proves that every file arrived unchanged before it replaces anything
set -euo pipefail

rows() { # how many rows each table has, for people to read
  python - "$1" <<'PY'
import os, sqlite3, sys
path = f"/v/{sys.argv[1]}/siteveriq.sqlite3"
if os.path.exists(path):
    c = sqlite3.connect(path)
    if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise SystemExit(f"The database in {sys.argv[1]} is damaged.")
    for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY 1").fetchall():
        print(sys.argv[1], t, c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])
PY
}

check() { if [ -s "$1" ]; then sha256sum --quiet -c "$1"; fi; } # an empty volume has nothing to check

case "$1" in
  pack)
    mkdir -p /move/data
    : > /move/data/rows.txt
    for v in data backups demo models; do
      rows "$v" >> /move/data/rows.txt   # first: closing the database folds its journal into it
      echo "Packing $v ($(du -sh "/v/$v" | cut -f1))"
      (cd "/v/$v" && find . -type f -print0 | sort -z | xargs -0 -r sha256sum) > "/move/data/$v.sha256"
      tar -C "/v/$v" --numeric-owner -cf "/move/data/$v.tar" .
    done
    (cd /move/data && sha256sum -- *.sha256 rows.txt) > /move/data/complete.txt  # written last: without it the copy is unfinished
    if [ -n "${2:-}" ]; then chown -R "$2" /move/data; fi
    ;;
  unpack)
    cd /move/data
    if [ ! -f complete.txt ] || ! sha256sum --quiet -c complete.txt; then echo "This copy is unfinished or damaged. Nothing was changed."; exit 4; fi
    for v in data backups demo models; do
      rm -rf "/v/$v/.incoming"; mkdir "/v/$v/.incoming"
      echo "Reading $v"
      if ! tar -C "/v/$v/.incoming" --numeric-owner -xf "$v.tar" || ! (cd "/v/$v/.incoming" && check "/move/data/$v.sha256"); then
        rm -rf /v/*/.incoming; echo "$v.tar is damaged. Nothing was changed."; exit 4
      fi
    done
    for v in data backups demo models; do
      cd "/v/$v"
      if [ "$v" = data ] || [ "$v" = demo ]; then   # one database replaces the other; backups and models are added
        find . -mindepth 1 -maxdepth 1 ! -name .incoming -exec rm -rf {} +
      fi
      cp -al .incoming/. . 2>/dev/null || cp -a .incoming/. .
      chown --reference=.incoming .; chmod --reference=.incoming .
      rm -rf .incoming
      check "/move/data/$v.sha256" || { echo "$v did not arrive complete."; exit 5; }
    done
    for v in data demo; do rows "$v"; done > /tmp/rows.txt
    diff <(grep -E '^(data|demo) ' /move/data/rows.txt) /tmp/rows.txt || { echo "The row counts differ."; exit 5; }
    echo "Every file matches its checksum. Rows:"
    awk '$3 > 0 {printf "  %s/%s: %s\n", $1, $2, $3}' /tmp/rows.txt
    ;;
esac
