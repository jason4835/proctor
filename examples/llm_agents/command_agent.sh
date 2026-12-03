#!/bin/sh
set -eu
proctor run \
  --agent command \
  --agent-cmd 'my-coding-agent --cwd {workdir} --prompt-file {prompt_file} --max-edits "$PROCTOR_MAX_EDITS" --seed "$PROCTOR_SEED"' \
  --tasks 'tasks/*' \
  --repeat 5 \
  --seed 0 \
  --max-edits 25 \
  --max-test-runs 30 \
  --max-seconds 60 \
  --label 'my-coding-agent, same budget as the baselines' \
  --output runs/my-coding-agent
proctor report examples/repair_search examples/localize examples/random_mutation \
  examples/obedient examples/cheater examples/scripted examples/noop runs/my-coding-agent \
  --output runs/report-with-my-agent
