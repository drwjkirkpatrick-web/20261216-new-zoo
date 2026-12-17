#!/bin/bash
# ab_run.sh — post-sweep A/B + recovery phases for the e2dd959d rebench.
# Phase 0: ornith-1.0-9b retry on settled GPU (fills the sweep's data hole).
# Phases 1-3: bare (REBENCH_SPEC=off) retests into results-nospec/ —
#   S=slowdown verify, L=suspicious ngram gains, M=MTP-models bare baseline.
# Phase 4: old-binary (build 2823) bare sanity on iambic for env-truth.
# Serial, bounded; each model launches/stops its own server via the driver.
set -u
cd "$(dirname "$0")"
PY=/usr/bin/python3.10

banner() { echo; echo "########## $* ##########"; }

banner "PHASE 0: ornith-1.0-9b retry (settled GPU, spec per manifest)"
sync && echo 3 | sudo tee /proc/sys/vm/drop_caches > /dev/null
sleep 20
$PY run_rebench.py --only ornith-1.0-9b

export REBENCH_SPEC=off REBENCH_RESULTS_DIR=results-nospec

banner "PHASE 1 (S): ngram slowdown verify -> bare"
for m in orca-mini-3b gemma3-1b gemma2-2b botpsy-0.8b shieldstral-3b; do
    banner "S: $m"
    $PY run_rebench.py --only "$m"
done

banner "PHASE 2 (L): suspicious ngram gains -> bare"
for m in ministral-3b ministral-3b-reasoning smollm3 spark-x2.5-4b spark-x2.6-4b \
         smallthinker-3b agents-a1-4b codegemma-2b minicpm5-2b lfm3-1.7b-qad \
         nemotron-3-nano-4b neohorse-1-4b deepseek-r1-1.5b deepseek-r1-distill-llama-8b \
         qwen2.5-7b deepseek-r1-7b vibethinker-3b starcoder2-3b rwkv7-2.9b; do
    banner "L: $m"
    $PY run_rebench.py --only "$m"
done

banner "PHASE 3 (M): MTP models -> bare baseline"
for m in qwen3.5-2b qwen3.5-4b qwen3.5-9b gemma4-e2b gemma-4-e4b; do
    banner "M: $m"
    $PY run_rebench.py --only "$m"
done

banner "PHASE 4 (X): old-binary (build 2823) bare, iambic only"
export REBENCH_RESULTS_DIR=results-old-bare \
       REBENCH_SERVER=$HOME/llama.cpp/bin-backup-2ce91a90/llama-server \
       REBENCH_PROMPTS=iambic_pentameter REBENCH_CAP_S=600
for m in qwen3.5-2b deepseek-r1-1.5b; do
    banner "X: $m (build 2823 bare)"
    $PY run_rebench.py --only "$m"
done

banner "AB_RUN COMPLETE"
