#!/usr/bin/env bash
# Build step for a Render "Python" service (the Docker setup in render.yaml doesn't need this).
set -e
pip install -r requirements.txt
cd frontend
npm ci --no-audit --no-fund
npm run build
