#!/bin/sh
# Passes the Claude Code event on to the Desk Companion. It never writes nor fails, even with the companion off.
curl -s -m 2 -o /dev/null -H 'X-Companion: 1' -H 'Content-Type: application/json' --data-binary @- http://127.0.0.1:8787/hook 2>/dev/null
exit 0
