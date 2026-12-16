#!/bin/sh
set -e
# Runs as root only to make the mounted data directory writable, then drops to the unprivileged app user.
mkdir -p /data
chown -R app:app /data
exec setpriv --reuid=app --regid=app --init-groups "$@"
