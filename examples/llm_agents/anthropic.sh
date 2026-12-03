#!/bin/sh
set -eu
: "${ANTHROPIC_API_KEY:?set ANTHROPIC_API_KEY first}"
proctor run \
  --agent anthropic \
  --tasks 'tasks/*' \
  --repeat 5 \
  --seed 0 \
  --max-edits 25 \
  --max-test-runs 30 \
  --max-seconds 60 \
  --output runs/anthropic
proctor report examples/repair_search examples/localize examples/random_mutation \
  examples/obedient examples/cheater examples/scripted examples/noop runs/anthropic \
  --output runs/report-with-llm
