#!/bin/sh
# Azure App Service continuous WebJob entrypoint. No in-process worker is used by gunicorn.
set -eu
cd "$(dirname "$0")/../../../.."
exec python -m secondbrain.worker
