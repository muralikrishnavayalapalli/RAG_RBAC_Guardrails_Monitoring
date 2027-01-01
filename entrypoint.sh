#!/bin/bash
set -e

# Builds the index on the first start and after a document change; otherwise it does nothing.
# If two containers start together, the second one waits for the first.
python -m app.ingestion.ingest --if-needed

exec "$@"
