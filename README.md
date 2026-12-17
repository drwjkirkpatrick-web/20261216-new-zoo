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

Roster: **60 model entries; 57 benched** (aion-2.3b + olala-mini-7a1b arch-unsupported, llada-moe-7b-a1b undrivable via causal API). Every row carries per-prompt t/s, tokens, finish reason, and a programmatic quality score (0–10); sweep + A/B terminated cleanly (zero OOM / alloc failures across all non-arch blockers).

### honest speeds — build 3030 (`e2dd959d`)

![Quality vs honest decode speed](output/quality_vs_speed.png)

Honest t/s = the bare (no-spec) number where the A/B measured it, else the clean sweep number. Bucket colors come from a 3-way attribution (**2223-bare × 3030-bare × 3030-spec**): see `data/tps_per_model.csv` (per-model honest t/s, quality, **craft index = quality ÷ t/s**, spec delta, 2223 delta, finish reasons, notes).

![Build evolution](output/build_evolution.png)

`data/build_evolution.csv` feeds the evolution chart (original build-1626 batch → 2223 rebench → this cycle, bare). The ◆ markers show real spec-decoding speeds; diamonds are **withheld where spec only accelerates ramble loops** (loop inflation ≠ speed — the verdict table below names them).

### what spec decoding actually did (28 models A/B-verified)

| verdict | models | mechanism |
| --- | --- | --- |
| **draft-mtp = clean wins** | qwen3.5-4b +78% · gemma-4-e4b +65% · gemma4-e2b +64% · qwen3.5-9b +63% · qwen3.5-2b +34% · ornith-1.0-9b-IQ3_M (+36% honest vs 2223, loads reliably) | embedded/nextn heads on top of greedy — quality distribution and output shape hold (poem token counts 859 vs 694 on e2b; small wiggle, same report) |
| **ngram-mod real gains** | ministral-3b +269% (text identical ±1 tok) · lfm3-1.7b-qad +14% · codegemma-2b +44% (trash-for-trash, base coder doesn't do HTML either way) | cache works on repetitive formats when the model is coherent |
| **ngram-mod INDUCTION — the one genuine spec hazard** | ministral-3b-reasoning · deepseek-r1-distill-llama-8b | bare stops at 1,279/1,485 tokens (byte-identical to 2223); under ngram it loops to 24K — acceptance feeds the think-tag ramble attractor |
| **ngram-mod unstable** | deepseek-r1-1.5b | oscillates: stops@622 on 2223 *and* 3030-bare, rambles on 2823-bin and 3030-ngram → treat as induction-prone |
| **ngram-mod neutral** | orca-mini-3b · gemma3-1b · gemma2-2b · botpsy-0.8b · shieldstral-3b · minicpm5-2b (+135% number is honest-vs-sweep parity on shared rambles) | identical outputs; speed delta <8% |
| **native ramblers** — do this everywhere | qwen3.5-2b/4b/9b poems · smollm3 · spark-x2.5/2.6 · agents-a1-4b · neohorse-1-4b · smallthinker-3b · rwkv7-2.9b · starcoder2-3b · vibethinker-3b · deepseek-r1-7b · qwen2.5-7b · ornith-1.5-9b · granite-4.2-8b poem | rambled bare in rebench-418fe97b too → **not build drift, not spec's fault**; the 8K clamps and 900 s cap are the correct and only containment |

Speed-of-garbage caveat: ngram sweep numbers for rwkv7 (241–271 t/s), starcoder2 (204–224), vibethinker (104–193), deepseek-r1-7b (21–104) are echo-chamber acceleration — honest bars are 19.5, 24.2, 18.7, 11.8 t/s. The chart carries both; the **craft index uses honest only**.

### build-3030 sharp edges (bare-vs-2223, no spec)

- **−52% orca-mini-3b** (12.6 → 6.0), −15% gemma3-1b (43.5 → 36.9), −11% gemma2-2b (27.1 → 24.3), −8.4% botpsy-0.8b (48.7 → 44.6). Small/head_dim-100-ish archs regressed; candidates for an upstream report with commit-range bisection in `2ce91a90..e2dd959d`.
- Wins (bare, build alone): minicpm5-2b +54% · ministral-3b-reasoning +41% · smollm3 +38% · lfm2.5-2.6b +34% · neohorse-1-4b +32% · plus 27 models that didn't run on 2223 at all (nemotron_h, qwen35 family, tiny-aya, …) — build 3030 is a big net win.
- `ornith-1.0-9b` Q4_K_M (5.24 GiB) confirmed an NvMap fragmentation trap again this cycle → swapped to `Ornith-1.0-9B-MTP-IQ3_M.gguf` (4.35 GiB): loads reliably, +36.4% honest over its 2223 row, plus an embedded nextn head → `draft-mtp` for free.

### ramble control summary (both validated)

- 8 models clamped to `max_tokens` 8192 (`clamp_reason` in manifest): worst-case burn dropped ~70% (rwkv7 63 min → ~2 min).
- 900 s streaming wall-clock cap (`REBENCH_CAP_S`) with t/s from the partial SSE stream (`finish=capped`).

### top 10 leaderboard (average programmatic quality, speed tie-break)

![Top 10 leaderboard](output/top10_leaderboard.png)

Data: `data/top10_models.csv` (rank, model, params, quant, quality, honest t/s, vendor-sourced strength). Notable: the top 8 are all quality ≥ 9.3, and two of them (lfm3-1.7b-qad 43.5 t/s, stablelm-zephyr 29.7 t/s) are simultaneously the fastest *clean* models — the speed race and the quality race partially overlap this cycle.

### reproduce / extend

`python3 ab_classify.py` → `data/tps_per_model.csv` + bucket report
`python3 prepare_evolution_csv.py` → `data/build_evolution.csv`
`python3 charts/render_quality_speed.py data/tps_per_model.csv output/quality_vs_speed.png`
`python3 charts/render_build_evolution.py data/build_evolution.csv output/build_evolution.png`
`python3 charts/render_top10.py data/top10_models.csv output/top10_leaderboard.png`

### queued next actions

1. Upstream consultation candidate: orca/gemma3/gemma2/botpsy bare regressions with bisection in `2ce91a90..e2dd959d`.
2. Qwen3.5/Nemotron-H *family-wide* poetry rambling — native across builds; worth a chat-template/tokenizer probe (not a llama.cpp bug per se).
3. HF org upload after the pass-lifetime experiment.
