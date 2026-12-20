#!/bin/bash
# IronEye on Linux. The same commands as windows/ironeye.ps1:
#   setup [transfer folder] | start | stop | update | status | backup | restore [file] | export [folder] | model [name]
#   demo | demo-stop | demo-reset | share | share-stop
# Add --yes to skip the questions and --no-images to export without the Docker images.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
local_dir="$root/deploy/local"; env_file="$local_dir/.env"; backups="$root/backups"
command="${1:-}"; [ $# -gt 0 ] && shift
yes=""; images=1; arg=""
for a in "$@"; do case "$a" in --yes) yes=1 ;; --no-images) images="" ;; *) arg="$a" ;; esac; done

say() { printf '\n%s\n' "$*"; }
fail() { printf '\n%s\n' "$*" >&2; exit 1; }
confirm() { [ -n "$yes" ] && return 0; local x; read -rp "$1  Type YES to continue: " x; [ "$x" = YES ]; }
setting() { # an environment variable first, then deploy/local/.env, then the default
  local v="${!1:-}"
  if [ -z "$v" ] && [ -f "$env_file" ]; then v="$(sed -nE "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\"?([^\"]*)\"?[[:space:]]*$/\1/p" "$env_file" | tr -d '\r' | tail -1)"; fi
  printf '%s' "${v:-$2}"
}
model="$(setting SITEVERIQ_OLLAMA_MODEL gemma3:4b)"; prefix="$(setting IRONEYE_PREFIX ironeye)"
app_url="http://localhost:$(setting IRONEYE_PORT 3000)"; demo_url="http://localhost:$(setting IRONEYE_DEMO_PORT 3100)"
files=(-f "$local_dir/compose.yaml")
dc() { docker compose "${files[@]}" "$@"; }
has_image() { [ -n "$(docker images -q "$1")" ]; }
open_url() { if [ -z "$yes" ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null; then xdg-open "$1" >/dev/null 2>&1 || true; fi; }
wait_url() {
  local i code
  for ((i = 0; i < $2; i += 2)); do
    code="$(curl -s -o /dev/null -m 4 -w '%{http_code}' "$1/api/health" || true)"
    if [ "$code" = 200 ] || [ "$code" = 401 ]; then return 0; fi
    sleep 2
  done
  return 1
}

need_docker() {
  command -v docker >/dev/null || fail "Docker is not installed. Run: bash linux/ironeye.sh setup"
  docker info >/dev/null 2>&1 || fail "Docker is not reachable. Start it (sudo systemctl start docker). If it says 'permission denied', run: sudo usermod -aG docker \$USER, then sign out and in."
  docker compose version >/dev/null 2>&1 || fail "The Docker Compose plugin is missing. Install docker-compose-plugin (or docker-compose-v2)."
}

install_docker() {
  command -v docker >/dev/null && docker compose version >/dev/null 2>&1 && return
  command -v apt-get >/dev/null || fail "Install Docker Engine and its Compose plugin: https://docs.docker.com/engine/install/ then run setup again."
  confirm "Install Docker from your distribution with apt (sudo asks for your password)?" || fail "Install Docker, then run setup again."
  sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2
  sudo usermod -aG docker "$USER"
  say "Docker is installed. Sign out and in once, then run setup again."; exit 0
}

prepare() {
  [ -f "$env_file" ] || cp "$local_dir/.env.example" "$env_file"
  chmod 600 "$env_file" # it can hold an API key
  docker volume create "$prefix-ollama" >/dev/null
  # Limits that fit this computer: Docker refuses a service that asks for more processors than there are.
  local cpus mem
  cpus="$(docker info --format '{{.NCPU}}')"; mem="$(docker info --format '{{.MemTotal}}')"
  export IRONEYE_APP_CPUS IRONEYE_DEMO_CPUS IRONEYE_AI_CPUS IRONEYE_AI_MEMORY
  IRONEYE_APP_CPUS="$(setting IRONEYE_APP_CPUS "$((cpus < 3 ? cpus : 3)).0")"
  IRONEYE_DEMO_CPUS="$(setting IRONEYE_DEMO_CPUS "$((cpus < 2 ? cpus : 2)).0")"
  IRONEYE_AI_CPUS="$(setting IRONEYE_AI_CPUS "$((cpus > 2 ? cpus - 1 : 1)).0")" # whole processors: a fraction makes the model slower
  IRONEYE_AI_MEMORY="$(setting IRONEYE_AI_MEMORY "$(awk -v m="$mem" 'BEGIN{x=m/1048576*0.6; printf "%dm", (x<4500?4500:x)}')")"
}

has_gpu() { # IRONEYE_GPU in deploy/local/.env: auto (default), on, off
  [ "$(setting IRONEYE_GPU auto)" != off ] || return 1
  docker run --rm --network none --gpus all --entrypoint nvidia-smi ollama/ollama:latest >/dev/null 2>&1
}
model_tool() {
  local only=()
  if [ "$1" = pull ]; then # the fixed name allows one download at a time: two would write to the same files
    only=(--name "$prefix-model-download")
    if [ -n "$(docker ps -q --filter "name=^$prefix-model-download\$")" ]; then echo "Another window is already downloading a model. Wait for it to finish."; return 1; fi
  fi
  docker run --rm "${only[@]}" --security-opt label=disable -v "$prefix-ollama:/root/.ollama" -v "$local_dir/model.sh:/model.sh:ro" --entrypoint bash ollama/ollama:latest /model.sh "$@"
}

start_ai() { # the app works without the model, so a failed download never stops anything else
  if [ "$(setting IRONEYE_AI on)" = off ]; then say "The local AI model is switched off in deploy/local/.env."; return 0; fi
  if ! has_image ollama/ollama:latest; then
    say "Downloading the free local AI engine (about 3.4 GB, one time only). IronEye already works in the meantime."
    docker pull ollama/ollama:latest || { echo "Not downloaded. Run start again later to retry."; return 0; }
  fi
  if ! model_tool has "$model"; then
    say "Downloading the free AI model $model (one time only)."
    model_tool pull "$model" || echo "The model was not downloaded. The app works; the assistant uses its built-in answers."
  fi
  if has_gpu; then
    if docker compose "${files[@]}" -f "$local_dir/compose.gpu.yaml" up -d ollama >/dev/null 2>&1; then say "AI model: $model, on the graphics card where it fits."; return 0; fi
    echo "The graphics card could not be used. The model runs on the processor."
  elif command -v nvidia-smi >/dev/null; then
    echo "An NVIDIA card is present, but Docker cannot use it. Install nvidia-container-toolkit to speed up the model."
  fi
  dc up -d ollama
  say "AI model: $model, on the processor."
}

save_backup() {
  dc exec -T app python -m siteveriq.backup create /backups --keep 7 >/dev/null
  mkdir -p "$backups"; chmod 700 "$backups"
  local name; name="$(dc exec -T app sh -c 'ls -1 /backups/ironeye-*.tar.gz | tail -1 | xargs basename' | tr -d '\r')"
  docker cp "$(dc ps -q app):/backups/$name" "$backups/$name" >/dev/null
  ls -1r "$backups"/ironeye-*.tar.gz | tail -n +8 | while read -r old; do rm -f -- "$old"; done
  echo "$backups/$name"
}

start_app() {
  need_docker; prepare
  has_image ironeye-app || { say "First start: building the app. This takes several minutes."; dc build app; }
  dc up -d app
  say "Waiting for IronEye to be ready."
  wait_url "$app_url" 150 || fail "IronEye did not become ready. See: docker compose -f deploy/local/compose.yaml logs app"
  say "IronEye is ready: $app_url"; open_url "$app_url"
  start_ai
}

start_demo() {
  need_docker; prepare
  has_image ironeye-app || dc build app
  has_image ironeye-demo || dc --profile demo build demo
  dc --profile demo up -d demo
  say "Waiting for the demo. The first start runs a real scan of the test shop and takes about a minute."
  wait_url "$demo_url" 300 || fail "The demo did not become ready. See: docker compose -f deploy/local/compose.yaml logs demo"
}
demo_account() { echo "Demo accounts (they exist only in the demo):"; dc --profile demo exec -T demo cat /data/demo-credentials.txt; }
stop_share() {
  dc --profile share rm -s -f tunnel
  unset DEMO_PUBLIC_URL DEMO_GATE_PASSWORD DEMO_COOKIE_SECURE
  if [ -n "$(dc --profile demo ps -q demo)" ]; then dc --profile demo up -d demo; fi # back to the private settings
  say "The public address is closed."
}
transfer() { # FOLDER MODE ACTION [OWNER]
  docker run --rm --security-opt label=disable --network none --user 0 -v "$prefix-data:/v/data" -v "$prefix-backups:/v/backups" -v "$prefix-demo-data:/v/demo" \
    -v "$prefix-ollama:/v/models" -v "$1:/move:$2" -v "$local_dir/transfer.sh:/transfer.sh:ro" ironeye-app bash /transfer.sh "${@:3}"
}

export_all() {
  need_docker; prepare
  has_image ironeye-app || fail "The app was never built here, so there is nothing to move."
  local parent="$arg" out need free i list=() running
  if [ -z "$parent" ] && [ -z "$yes" ]; then read -rp "Folder to save to (Enter: $HOME): " parent; fi
  parent="${parent:-$HOME}"; [ -d "$parent" ] || fail "There is no folder $parent"
  parent="$(cd "$parent" && pwd)"
  [ "$(stat -f -c %T "$parent")" != msdos ] || fail "That drive is FAT32, which cannot hold files over 4 GB. Use exFAT, NTFS or ext4."
  need=$((images ? 19 : 5)); free=$(($(df -Pk "$parent" | awk 'NR==2{print $4}') / 1048576))
  [ "$free" -ge "$need" ] || fail "$parent needs about $need GB free and has $free GB."
  out="$parent/IronEye-Transfer-$(date +%Y%m%d-%H%M%S)"
  (umask 077; mkdir -p "$out/data" "$out/settings")
  mapfile -t running < <(dc --profile demo ps --services --status running)
  say "Stopping the services, so that nothing changes while it is copied."
  dc --profile demo --profile share stop
  local ok=1; transfer "$out" rw pack "$(id -u):$(id -g)" || ok=""
  if [ "${#running[@]}" -gt 0 ]; then dc --profile demo up -d --no-recreate "${running[@]}"; fi
  [ -n "$ok" ] || fail "The data could not be copied. The original is unchanged."
  say "Copying the project and its settings."
  mkdir "$out/IronEye"
  tar -C "$root" --exclude=node_modules --exclude=.venv --exclude=.next --exclude=__pycache__ --exclude=.pytest_cache --exclude=test-results -cf - . | tar -C "$out/IronEye" -xf -
  cp "$env_file" "$out/settings/local.env"; cp "$root/windows/transfer/"* "$out/"
  if [ -n "$images" ]; then
    say "Saving the Docker images, so the other computer needs no downloads. This is the long part."
    for i in ironeye-app ironeye-demo ollama/ollama:latest cloudflare/cloudflared:latest; do
      if [[ "$i" == ollama/* ]] && [ "$(setting IRONEYE_AI on)" = off ]; then continue; fi
      if has_image "$i"; then list+=("$i"); fi
    done
    docker save -o "$out/images.part" "${list[@]}" && mv "$out/images.part" "$out/images.tar"
  fi
  say "Ready: $out ($(du -sh "$out" | cut -f1))"
  grep -E '^data (users|orgs|runs|findings|domains) ' "$out/data/rows.txt" || true
  echo "Copy the whole folder to the other computer, then run 'bash setup.sh' inside it (Windows: open 'Setup IronEye')."
  echo "It holds accounts, password hashes and any API key in your settings. Keep it private, and delete it after the move."
}

import_all() {
  local from; from="$(cd "$arg" && pwd)"
  [ -f "$from/data/complete.txt" ] || fail "$from is not a finished transfer folder."
  if [ -f "$from/images.tar" ]; then
    say "Loading the Docker images. This takes several minutes."
    docker load -i "$from/images.tar" || fail "The images are damaged. Copy the transfer folder again."
  fi
  if [ -f "$from/settings/local.env" ] && ! cmp -s "$from/settings/local.env" "$env_file"; then
    [ -f "$env_file" ] && mv "$env_file" "$env_file.$(date +%Y%m%d-%H%M%S)"
    cp "$from/settings/local.env" "$env_file"; chmod 600 "$env_file"
  fi
  prepare
  has_image ironeye-app || { say "Building the app."; dc build app; }
  has_image ironeye-demo || dc --profile demo build demo
  local used; used="$(docker volume ls -q --filter "name=^$prefix-data\$")"
  if [ -n "$used" ]; then
    confirm "IronEye already has data on this computer. The transferred data replaces it. The current data is backed up first." || fail "Nothing was changed."
    dc up -d app; wait_url "$app_url" 150 || fail "The current data could not be backed up. Nothing was changed."
    save_backup
  fi
  dc --profile demo create --no-build app demo # creates the volumes on a new computer
  dc --profile demo --profile share down
  local ok=1; transfer "$from" ro unpack || ok=""
  if [ -z "$ok" ] && [ -n "$used" ]; then dc up -d app; fi
  [ -n "$ok" ] || fail "The transfer did not finish. Copy the folder again and repeat setup. The old computer still has everything."
  say "Everything arrived."
}

case "$command" in
  setup)
    install_docker; need_docker
    if [ -n "$arg" ]; then import_all; fi
    start_app
    has_image ironeye-demo || dc --profile demo build demo
    say "Setup is complete. Daily use: bash $root/linux/ironeye.sh start | stop | demo | backup" ;;
  start) start_app ;;
  stop) need_docker; prepare; dc --profile demo --profile share down; say "IronEye is stopped. Your data is kept." ;;
  update)
    need_docker; prepare
    if [ -n "$(dc ps -q app)" ]; then say "Backing up first."; save_backup; fi
    say "Rebuilding from this folder."
    dc build app; dc --profile demo build demo
    if [ -n "$(dc --profile demo ps -q demo)" ]; then dc --profile demo up -d demo; fi
    start_app ;;
  status) need_docker; prepare; dc --profile demo --profile share ps; docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}' ;;
  backup) need_docker; prepare; say "Backup saved: $(save_backup)"; echo "It holds account data and password hashes. Keep it private." ;;
  restore)
    need_docker; prepare
    if [ -z "$arg" ]; then
      mapfile -t all < <(ls -1r "$backups"/ironeye-*.tar.gz 2>/dev/null); [ "${#all[@]}" -gt 0 ] || fail "No backup found in $backups"
      for i in "${!all[@]}"; do echo "  $((i + 1))) $(basename "${all[$i]}")"; done
      pick=1; [ -n "$yes" ] || read -rp "Number of the backup to restore: " pick
      [[ "$pick" =~ ^[0-9]+$ ]] && [ "$pick" -ge 1 ] && [ "$pick" -le "${#all[@]}" ] || fail "No such backup."
      arg="${all[$((pick - 1))]}"
    fi
    [ -f "$arg" ] || fail "There is no file $arg"
    dir="$(cd "$(dirname "$arg")" && pwd)"; name="$(basename "$arg")"
    confirm "This replaces the current data with $name. The current data is backed up first." || { say "Nothing was changed."; exit 0; }
    if [ -n "$(dc ps -q app)" ]; then say "Backing up the current data first."; save_backup; fi
    dc stop app; ok=1
    # Root inside the container: the backup file belongs to this user, who is nobody in there.
    docker run --rm --security-opt label=disable --network none --user 0 -v "$prefix-data:/data" -v "$dir:/in:ro" -v "$local_dir/restore.sh:/restore.sh:ro" ironeye-app bash /restore.sh "$name" || ok=""
    dc up -d app
    [ -n "$ok" ] || fail "The restore failed. The earlier data was not replaced."
    wait_url "$app_url" 150 || fail "The data is restored, but IronEye did not become ready."
    say "Restored: $name" ;;
  export) export_all ;;
  model)
    need_docker; prepare
    has_image ollama/ollama:latest || fail "Run start first: it downloads the AI engine."
    echo "Installed models:"; model_tool list
    [ -n "$arg" ] || read -rp "Name of a model to download from ollama.com/library, for example qwen3:4b (Enter: none): " arg
    if [ -n "$arg" ]; then model_tool pull "$arg" || fail "The model was not downloaded."; say "Downloaded $arg. Choose it in IronEye: Settings, Assistant model."; fi ;;
  demo) start_demo; say "The demo is ready: $demo_url/demo"; demo_account; open_url "$demo_url/demo"; start_ai ;;
  demo-stop) need_docker; prepare; dc --profile demo --profile share rm -s -f demo tunnel; say "The demo is stopped. The main app was not touched." ;;
  demo-reset)
    need_docker; prepare
    confirm "This deletes the demo data and builds it again. The main app is not touched." || { say "Nothing was changed."; exit 0; }
    dc --profile demo --profile share rm -s -f demo tunnel; docker volume rm "$prefix-demo-data" >/dev/null
    start_demo; say "The demo is fresh: $demo_url/demo"; demo_account ;;
  share)
    need_docker
    echo "This opens the DEMO to the internet at a temporary Cloudflare address, until you stop it."
    echo "Visitors need a password. The main app, its database and the AI model are not reachable."
    confirm "Open the demo to the internet now?" || { say "Nothing was opened."; exit 0; }
    DEMO_GATE_PASSWORD="$(od -An -N12 -tx1 /dev/urandom | tr -d ' \n')"; export DEMO_GATE_PASSWORD
    start_demo # the password is in place before any address exists
    [ "$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$demo_url/")" = 401 ] || fail "The password gate is not active. Nothing was opened."
    dc --profile demo --profile share up -d --no-deps tunnel
    url=""; for _ in $(seq 30); do sleep 2; url="$(dc --profile share logs tunnel 2>&1 | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | head -1 || true)"; [ -z "$url" ] || break; done
    [ -n "$url" ] || { stop_share; fail "Cloudflare gave no address. Nothing is open."; }
    export DEMO_PUBLIC_URL="$url" DEMO_COOKIE_SECURE=true
    dc --profile demo up -d demo
    wait_url "$demo_url" 120 || { stop_share; fail "The demo did not restart. The address was closed."; }
    say "The demo is online: $url/demo"; echo "Password for the first window (any user name): $DEMO_GATE_PASSWORD"; demo_account
    say "Close it with: bash linux/ironeye.sh share-stop" ;;
  share-stop) need_docker; prepare; stop_share ;;
  *) sed -n '2,5p' "${BASH_SOURCE[0]}" | sed 's/^# //'; exit 2 ;;
esac
