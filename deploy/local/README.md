# IronEye Local Docker Deployment

## Prerequisites

Your system: Windows 10 Pro, i7-7700, 16GB RAM, 57GB free disk.

### 1. Install WSL2 + Ubuntu

Open **PowerShell as Administrator** and run:

```powershell
wsl --install -d Ubuntu
```

This enables WSL2 and installs Ubuntu. **Restart your computer** when prompted.
After restart, Ubuntu will open and ask you to create a username and password.

### 2. Install Docker Desktop

1. Download Docker Desktop from https://docs.docker.com/desktop/setup/install/windows-install/
2. Run the installer — ensure **"Use WSL 2 instead of Hyper-V"** is checked
3. Restart if prompted
4. Open Docker Desktop and wait for it to start (whale icon in system tray turns steady)

Verify in PowerShell:
```powershell
docker --version
docker compose version
```

### 3. Install Tailscale

1. Download from https://tailscale.com/download/windows
2. Run the installer
3. Sign in with your preferred account (Google, Microsoft, GitHub, etc.)
4. Install Tailscale on your iPhone from the App Store too, sign in with the same account

## Start IronEye

Open PowerShell, navigate to the project, and build+start:

```powershell
cd "C:\Users\YB Store\Desktop\IronEye-Owl"
docker compose -f deploy/local/compose.yaml up -d --build
```

First build takes ~5-10 minutes (downloads Node.js, Python, Playwright images).

Check status:
```powershell
docker compose -f deploy/local/compose.yaml ps
docker compose -f deploy/local/compose.yaml logs -f app
```

**Local access:** http://localhost:3000

## Remote Access via Tailscale

The app listens on this computer only, so `http://pc-name:3000` does not work from a phone. Once Tailscale is
signed in on both devices:

1. Share the app inside your tailnet over HTTPS (never use `tailscale funnel`, which is public):
   ```powershell
   tailscale serve --bg 3000
   ```
2. Put the `https://...ts.net` address it prints in `deploy/local/.env` as `REMOTE_ORIGIN=https://...`, with no slash at the end.
3. Run `docker compose -f deploy/local/compose.yaml up -d` and open that address on the iPhone.

Anyone in your tailnet can read the demo inbox, so do not share the tailnet with other people.

## AI planner (optional, paid)

In `deploy/local/.env` set `ANTHROPIC_API_KEY=` to your key and `SITEVERIQ_AI_PROVIDER=anthropic`, then run the `up -d`
command again. It chooses the next scan step; the assistant page uses built-in answers and does not call the API.

## Security Architecture

- **Port 3000** is the only published port, bound to 127.0.0.1 (not reachable from the local network)
- **SQLite database** lives inside the `ironeye-data` Docker volume (not accessible from outside)
- **Internal API** (port 8000) listens only on 127.0.0.1 inside the container
- **No Caddy/HTTPS** needed for local — Tailscale handles encryption for remote access
- **Max 2 concurrent scans** to limit resource usage
- **Container runs as non-root** (`pwuser`) with `no-new-privileges` security option
- **4GB memory limit** prevents runaway Playwright processes from consuming all RAM

## Persistent Data

Data survives container rebuilds via named Docker volumes:

| Volume | Purpose |
|--------|---------|
| `ironeye-data` | SQLite database, scan results, uploaded files |
| `ironeye-backups` | Daily automatic backups (last 14 kept) |

### Manual Backup

```powershell
docker compose -f deploy/local/compose.yaml exec app python -m siteveriq.backup create /backups
```

### Restore from Backup

```powershell
docker compose -f deploy/local/compose.yaml exec app python -m siteveriq.backup restore /backups/FILENAME.tar.gz /tmp/check
```

### Copy Backups to Host

```powershell
docker cp $(docker compose -f deploy/local/compose.yaml ps -q app):/backups ./my-backups
```

## Shutdown and Restart

**Stop:**
```powershell
docker compose -f deploy/local/compose.yaml down
```

**Restart:**
```powershell
docker compose -f deploy/local/compose.yaml up -d
```

**Rebuild after code changes:**
```powershell
docker compose -f deploy/local/compose.yaml up -d --build
```

**Auto-restart:** The container has `restart: unless-stopped`, so it starts automatically after a reboot (as long as Docker Desktop is set to start on login).

## Keep Running While Screen Is Locked

Open PowerShell as Administrator:
```powershell
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
```

This prevents the PC from sleeping while plugged in. The screen can lock/turn off — Docker and Tailscale keep running.

## Troubleshooting

### Container won't start
```powershell
docker compose -f deploy/local/compose.yaml logs app
```
Look for preflight check errors (the app validates its configuration on startup).

### Health check failing
```powershell
docker compose -f deploy/local/compose.yaml ps
# If "unhealthy", check:
docker compose -f deploy/local/compose.yaml exec app curl -s http://127.0.0.1:3000/api/health
```

### Out of disk space
```powershell
docker system prune -a
```

### Reset everything (deletes all data)
```powershell
docker compose -f deploy/local/compose.yaml down -v
docker compose -f deploy/local/compose.yaml up -d --build
```

### Tailscale not connecting from iPhone
- Ensure both devices are signed into the same Tailscale account
- Check `tailscale status` on the PC — both devices should appear
- Check `tailscale serve status` and that `REMOTE_ORIGIN` matches the address exactly
