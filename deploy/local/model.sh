#!/bin/bash
# Runs inside the Ollama image: has NAME | pull NAME | list
set -e
name="${2:-}"
case "$1" in
  list) cd /root/.ollama/models/manifests/registry.ollama.ai 2>/dev/null || exit 0
        find . -type f | sed -E 's#^\./(library/)?##; s#/([^/]+)$#:\1#' ; exit 0 ;;
esac
if ! [[ "$name" =~ ^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)?(:[A-Za-z0-9._-]+)?$ ]]; then echo "Not a model name: $name"; exit 2; fi
[[ "$name" == *:* ]] || name="$name:latest"
path="${name%%:*}"; [[ "$path" == */* ]] || path="library/$path"
case "$1" in
  has) test -f "/root/.ollama/models/manifests/registry.ollama.ai/$path/${name##*:}" ;;
  pull)
    export OLLAMA_NOPRUNE=1
    ollama serve >/dev/null 2>&1 &
    sleep 4
    # A download that breaks continues from where it stopped.
    for try in 1 2 3 4 5; do ollama pull "$name" && exit 0; echo "Trying again ($try)."; sleep 5; done
    exit 1 ;;
esac
