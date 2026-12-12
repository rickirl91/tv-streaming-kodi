#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"
if [ "$#" -gt 0 ]; then
    case "$1" in
        backup|log) exec python3 petflix_checkpoint.py "$@" ;;
        *) exec python3 petflix_audit.py "$@" ;;
    esac
fi
printf 'PETFLIX read-only maintenance\n1. Xbox inventory and baseline\n2. Watch native profile switches (five minutes)\n'
read -r -p 'Choose 1 or 2: ' choice
case "$choice" in
    1) exec python3 petflix_audit.py snapshot ;;
    2) exec python3 petflix_audit.py watch ;;
    *) exit 2 ;;
esac
