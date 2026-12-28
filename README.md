# IronEye

Checks a website you own the way a customer uses it, explains each problem in Arabic and English, gives the fix,
then scans again to show what changed. Everything runs on one computer with Docker, at no cost.

The Python package is still called `siteveriq`, the project's first name.

## Run it on Windows or Linux

Open the `windows` folder and double-click:

| File | What it does |
|---|---|
| `Start IronEye` | Starts the app at http://localhost:3000. The first start also downloads the free AI model |
| `Start demo` | Starts a separate copy at http://localhost:3100/demo with a synthetic shop and sample accounts |
| `Stop IronEye` | Stops everything and keeps the data |
| `Backup`, `Restore` | Save the data to `backups`, or bring a saved copy back |
| `Setup IronEye` | Installs everything on a new computer |
| `Export to new computer` | Puts data, accounts, settings, models and images in one folder for another computer |
| `AI model` | Downloads another local model, to choose in Settings |
| `Update IronEye` | Backs up, rebuilds from this folder and restarts |

On Linux the same commands are in one script: `bash linux/ironeye.sh start` (also `setup`, `stop`, `demo`, `backup`, `restore`, `export`, `model`, `update`, `status`).

The model uses an NVIDIA card when Docker can reach one, and the processor when not.

Full guide in Arabic: [deploy/local/README.md](deploy/local/README.md). Moving to another computer: [deploy/local/MOVE.md](deploy/local/MOVE.md).

## What is inside

- **Scans:** a real browser (Playwright) opens pages, follows links and fills forms. It checks function, security settings and speed.
- **Fixes:** plain explanations, with reviewed code when the fix is code.
- **Before and after:** two scans compared on the run page, in the dashboard and in the PDF report.
- **Assistant:** a local model through Ollama, or Anthropic if you add a key. Facts come from the scan. Without a model it answers from fixed rules and says so.
- **Monitoring and scheduled scans:** they run while IronEye is running.
- **Accounts:** confirmation mail appears in the local inbox at `/inbox`, so no mail service is needed.

Measured results and known limits: [PROJECT_STATUS.md](PROJECT_STATUS.md). What is proven and where: [docs/release-gates.md](docs/release-gates.md). Design notes: [docs/architecture.md](docs/architecture.md).
Pitch deck and business plan: [competition](competition).

## Safety and integrity
External targets: passive diagnostics and consented, bounded non-destructive functional QA only. Intrusive security experiments only in isolated local intentionally vulnerable fixtures; no arbitrary exploitation or unauthorized load testing. Enforce network scope, SSRF defenses, tenant isolation, untrusted content handling and resource limits outside AI prompts. Never commit credentials or real customer data. No production deployment, paid purchase, real payment activation or customer defense changes without explicit owner approval. No fabricated metrics, findings or completed features.

## Development

The tests need Linux, so run them in a container or WSL.

```bash
make setup            # backend venv + Playwright Chromium, web deps
make dev-shop         # synthetic shop on http://127.0.0.1:8100
make dev-api          # API on http://127.0.0.1:8000 (the shop is the only private target allowed)
make dev-web          # UI on http://127.0.0.1:3000
make test             # unit, real-browser and UI tests
```
