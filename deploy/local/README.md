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

Once Tailscale is running on both your PC and iPhone:

1. Find your PC's Tailscale hostname:
   ```powershell
   tailscale status
   ```
   It will show something like `your-pc-name.tailnet-xxxx.ts.net`

2. On your iPhone browser, go to: `http://your-pc-name:3000`

Tailscale creates a private encrypted tunnel — no ports are exposed to the internet.

## Security Architecture

- **Port 3000** is the only exposed port, bound to localhost + Docker network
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
- Try `http://100.x.x.x:3000` using the PC's Tailscale IP (shown in `tailscale status`)
