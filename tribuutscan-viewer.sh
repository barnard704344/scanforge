#!/bin/sh
# ScanForge compatibility launcher for existing installations (Creality Ferret Pro).
repo=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit
cd -- "$repo" && exec python3 -m tribuutscan.webapp "$@"
