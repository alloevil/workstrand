#!/bin/sh
set -eu
cd "$(dirname "$0")"
export SERVER=fastapi
exec .venv-plus/bin/python server.py
