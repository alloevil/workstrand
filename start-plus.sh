#!/bin/sh
set -eu
cd "$(dirname "$0")"
export SERVER=fastapi AGENT_RUNTIME=microsoft
exec .venv-plus/bin/python server.py
