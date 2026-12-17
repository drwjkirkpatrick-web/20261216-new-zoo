# 20261216-new-zoo

**Full Jetson Model Zoo re-bench against llama.cpp `e2dd959d` (~build 3030, pulled 2026-12-16, 207 commits from 2823/2ce91a90)** — this cycle adds two upgrades over the [build-2223 rebench](../jetson-model-zoo/rebench-418fe97b/): **speculative decoding everywhere it is supported**, and **fully programmatic quality scoring**. 60 models × 3 timed prompts on a Jetson Orin Nano 8 GB (GDM off).

## What's new in this cycle

1. **Spec decoding per model** (fastest available recipe, user directive):
   - `draft-mtp` (embedded nextn head): **qwen3.5-2b, qwen3.5-4b**
   - `draft-mtp` (separate MTP draft): **gemma4-e2b** (98 MB draft), **gemma-4-e4b** (57 MB draft)
   - `ngram-mod` (zero-VRAM, n-match 24 / n-min 48 / n-max 64): the other 56 models
   - On any load failure the driver falls back `spec → ngram-mod → bare` and records the chain (`spec_used`, `spec_failures`).
   - Sampling stays greedy (temp 0.0, top_k 20, top_p 0.9, rp 1.1). Spec decoding is lossless against the target distribution, so generated content — and therefore quality scores — stay comparable with prior cycles. **t/s deltas vs build 2223 on enabled models mix build gains with spec gains**; for the pure build-vs-build regression verdict use the Granite 4.0-3B `llama-bench` parity number (see below).
2. **Streaming with a per-prompt wall-clock cap** (default 900 s, `REBENCH_CAP_S`): the previous sweep burned **12.95 h of 16.94 h (76%)** on `finish=length` rambling. A non-stopper's t/s is fully measurable from a partial stream, so at the cap the driver aborts, counts tokens from SSE deltas, and records `finish=capped`.
3. **Rambler clamps**: the 8 worst burners (deepseek-r1-7b 121 min, qwen2.5-7b 94, vibethinker-3b 83, rwkv7-2.9b 63, ornith-1.5-9b 44, ornith-1.0-9b 40, starcoder2-3b 40, qwen3.5-9b 39 in the 2223 cycle) run at `max_tokens 8192` (`max_tokens_orig` preserved in the manifest).
4. **Quality scoring, all-programmatic** (`scoring.py`, 0–10 per prompt — details in the module docstring):
   - *html_profiles*: doctype/close, tag balance (stdlib parser), brace balance, ≥3 cards, flexbox, circular avatar, `:hover`, `@media`, heading+paragraph structure. Legacy 4-check set still recorded.
   - *python_code*: AST parse, `process_grades` defined, summary-dict keys, type hints, docstring, example usage — plus an **actual subprocess execution** that verifies avg/top/bottom on sample data.
   - *iambic_pentameter*: exactly 6 lines, no preamble, 9–11 syllables per line (vowel-group count — stress is not auto-validated), terminal punctuation, storm/sea imagery, scope sanity. The `finish` field carries the truncation/rambling signal; the quality score intentionally does not duplicate it.

## Post-rebuild gates (run order)

1. Granite 4.0-3B Q4_K_M `llama-bench -p 512 -n 128` parity vs the recorded band (tg128 ≈ 22.1 ± 0.04 across builds 2706–2823; below ~21.5 = real regression) + zero `failed to allocate` lines.
2. Embedded-MTP probe (`llama-gguf` on every manifest model): discover any `nextn_predict_layers > 0` additions and promote them from ngram-mod to `draft-mtp` before the sweep.
3. Smoke: granite4.0-3b (f16) + hermes3-3b-q4 (q4_0) — expect `alloc_failures=0`, `finish=stop`, HTML checks pass — plus one forced cap (`REBENCH_CAP_S=30`) to exercise the abort path.
4. Full sweep as tracked background job (~7–8 h projected, down from ~17 h).

## Files

- `manifest.json` — 60 entries: file, ctx, KV type, max_tokens (+clamps), spec config
- `run_rebench.py` — driver (streaming + cap, spec fallback chain, quality scoring, systemd-run uncapped servers, GPU-release waits, incremental saves, resume)
- `scoring.py` — programmatic scorers + `--selftest`
- `compare_results.py` — 3-way join vs original `all_scores.csv` and the 2223 rebench → `comparison.csv`
- `results/` — per-model JSON, one per model, saved after every prompt

## Reproduce

```bash
/usr/bin/python3.10 scoring.py --selftest
/usr/bin/python3.10 run_rebench.py --list            # review the plan
/usr/bin/python3.10 run_rebench.py --only granite4.0-3b   # single model
/usr/bin/python3.10 run_rebench.py                    # full resumable sweep
/usr/bin/python3.10 compare_results.py                # after the sweep
```

## Findings

*Pending — sweep runs tonight; this section fills in with the per-model t/s tables, spec-decoding gains (E2B/E4B MTP vs prior non-spec), quality-score leaderboard, and the build-vs-build verdict.*
