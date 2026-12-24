#!/bin/sh
# Apply pending migrations, then replace the shell with uvicorn so that it is
# PID 1, receives SIGTERM from `docker stop` and shuts down gracefully.
set -e
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log --timeout-graceful-shutdown 10
