#!/usr/bin/env bash
# kleos-entrypoint.sh — Docker entrypoint for kleos-cli
#
# If a volume is mounted at /data, use it as KLEOS_DATA_DIR.
# On first run, seed it from the bundled dataset so `kleos init --force`
# updates persist across container restarts.
set -e

if [ -d /data ] && [ -w /data ]; then
    if [ ! -f /data/master/kleos_master.tsv.gz ]; then
        if [ -d /usr/local/share/kleos/data ]; then
            echo "Seeding /data from bundled KLEOS dataset..." >&2
            cp -r /usr/local/share/kleos/data/. /data/
            echo "Seed complete." >&2
        fi
    fi
    export KLEOS_DATA_DIR=/data
fi

exec kleos "$@"
