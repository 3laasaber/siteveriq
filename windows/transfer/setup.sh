#!/bin/bash
# Puts the project in its place on this computer, then lets its own script do the rest.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
target="${IRONEYE_HOME:-$HOME/IronEye}"
if [ -e "$target" ]; then
  [ -f "$target/linux/ironeye.sh" ] || { echo "$target exists and is not IronEye. Set IRONEYE_HOME to another folder."; exit 1; }
  echo "Using the project that is already in $target"
else
  echo "Copying the project to $target"
  cp -r "$here/IronEye" "$target"
fi
exec bash "$target/linux/ironeye.sh" setup "$here" "$@"
