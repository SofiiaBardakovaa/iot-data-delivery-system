# Laboratory Work No. 5. Software System Deployment and Demonstration

| Document | Contents |
|---|---|
| [REPORT.md](REPORT.md), [REPORT.pdf](REPORT.pdf), [REPORT.txt](REPORT.txt) | academic report (in Ukrainian) |
| [USER_GUIDE.md](USER_GUIDE.md), [USER_GUIDE.pdf](USER_GUIDE.pdf), [USER_GUIDE.txt](USER_GUIDE.txt) | **user guide**: startup, operation, tests, troubleshooting, demonstration |
| [DEPLOYMENT.md](DEPLOYMENT.md) | deployment of all components, backups, monitoring |
| [CONFIGURATION.md](CONFIGURATION.md) | environment variables, addresses, ESP32 and Android settings |
| [ARCHITECTURE.md](ARCHITECTURE.md) | system structure and rationale for the decisions |
| [BLE_PROTOCOL.md](BLE_PROTOCOL.md) | BLE Data Mule protocol |
| [TESTING.md](TESTING.md) | completed checks, scenarios 1–7, hardware checks |
| [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | requirements matrix |
| [AUDIT.md](AUDIT.md) | state of the repository before the work started |
| [DEMO_SCRIPT.md](DEMO_SCRIPT.md), [VIDEO_TIMESTAMPS.md](VIDEO_TIMESTAMPS.md) | video script and timeline |
| [CONTROL_QUESTIONS.md](CONTROL_QUESTIONS.md) | control questions |
| `diagrams/`, `screenshots/`, `evidence/` | diagrams (English versions in `diagrams/en/`), test stack screenshots, test logs |

## Quick start

```powershell
python scripts/init_env.py
```

```powershell
docker compose up -d --build --wait
```

Web client: <http://localhost:3000>, Swagger: <http://localhost:8000/docs>.

The images in `screenshots/` were taken on an isolated stack with **simulated** `SIM-*` devices.
