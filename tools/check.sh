#!/bin/sh
# Quick checks, a few seconds.
cd "$(dirname "$0")/.." && exec python3 -B -m unittest discover -s tests
