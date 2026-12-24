#!/bin/sh
set -e
for f in src/*.js test/*.js; do node --check "$f"; done
if grep -rn "console.log" src; then echo "lint: console.log is not allowed in src"; exit 1; fi
