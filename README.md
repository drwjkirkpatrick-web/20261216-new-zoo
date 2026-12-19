# 20261216-new-zoo — Jetson model zoo honest rebench, llama.cpp `e2dd959d` (b3030)

[![license](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
![platform](https://img.shields.io/badge/platform-Jetson%20Orin%20Nano%208GB-1565c0)
![llama.cpp](https://img.shields.io/badge/llama.cpp-e2dd959d%20%28b3030%29-2f86d6)
![models](https://img.shields.io/badge/models-57%2F60%20quality--scored-7fb4e3)
![python](https://img.shields.io/badge/python-3.10%20stdlib-blue)

**60-model Jetson Orin Nano 8 GB re-bench against llama.cpp `e2dd959d` (build 3030, pulled 2026-12-16, 207 commits from 2823).** Two upgrades over the [build-2223 rebench](../jetson-model-zoo/rebench-418fe97b/): **speculative decoding everywhere it is supported with a bare A/B to price it honestly**, and **fully programmatic quality scoring**. No LLM judges, no hand-picked cherry rows — every number on this page is reproducible from `results/*.json`.

---

## Top 10 leaderboard — average programmatic quality (0–10), speed tie-break

[![Top 10 leaderboard](output/top10_leaderboard.png)](output/top10_leaderboard.png)

Data: [`data/top10_models.csv`](data/top10_models.csv) (rank, model, params, quant, quality, honest t/s, vendor-sourced strength). Notable: the **top 8 all score ≥ 9.3**, and two of them (lfm3-1.7b-qad at 43.5 t/s, stablelm-zephyr at 29.7) are simultaneously the fastest *clean* models — speed and quality partially converge this cycle.

---

## Honest speeds across the full zoo

![Quality vs honest decode speed](output/quality_vs_speed.png)

**Honest t/s** = the bare (no-spec) number where the A/B measured it, else a sweep number with a clean stop. Points are bucket-colored by a 3-way attribution (**2223-bare × 3030-bare × 3030-spec**). Per-model table with **craft index = quality ÷ t/s**: [`data/tps_per_model.csv`](data/tps_per_model.csv).

![Build evolution](output/build_evolution.png)

Build-vs-build, bare only (original ~b1626 batch → 2223 → this cycle): [`data/build_evolution.csv`](data/build_evolution.csv). The ◆ diamonds mark **real** measured spec speeds — withheld where spec only accelerates ramble loops (loop inflation ≠ speed).

Chart UI refresh (2026-12-18): bigger type everywhere (11–12.5 pt model labels, 21 pt titles) and the charts now curate instead of cramming — the scatter labels the top 23 (top-21 quality + the 2 fastest) and dims the remaining 34 to context dots; the evolution chart shows 23 of 57 rows (top-10 by 3030 speed ∪ |Δ| ≥ 10% vs 2223 ∪ headline spec-gain models) with the one off-scale spec diamond drawn at the right edge. Full tables stay in the CSVs.

All 60 models × every build epoch in one spreadsheet: [`output/zoo_tps_over_time.xlsx`](output/zoo_tps_over_time.xlsx) — t/s at ~b1626 / 2223 / 3030 bare / 3030 spec, both deltas color-coded, plus a bucket-legend sheet.

---

## What spec decoding actually did (28 A/B-verified models)

| verdict | models | mechanism |
| --- | --- | --- |
| **draft-mtp = clean wins** | qwen3.5-4b +78% · gemma-4-e4b +65% · gemma4-e2b +64% · qwen3.5-9b +63% · qwen3.5-2b +34% · ornith-1.0-9b-IQ3_M (+36% honest vs 2223) | embedded/nextn heads on top of greedy; output shape and quality hold |
| **ngram-mod real gains** | ministral-3b +269% (poem 9,457 vs 9,334, same report) · lfm3-1.7b-qad +14% · codegemma-2b +44% | cache pays on repetitive formats when the model is coherent |
| **ngram-mod INDUCTION — the one genuine spec hazard** | ministral-3b-reasoning · deepseek-r1-distill-llama-8b | bare stops at 1,279/1,485 tokens (ministral case byte-identical to 2223); under ngram it loops to 24K — acceptance feeds the think-tag ramble attractor |
| **ngram-mod unstable** | deepseek-r1-1.5b | stops@622 on 2223 *and* 3030-bare, rambles on 2823-bin and 3030-ngram → induction-prone |
| **ngram-mod neutral** | orca-mini-3b · gemma3-1b · gemma2-2b · botpsy-0.8b · shieldstral-3b · minicpm5-2b | identical outputs; speed delta <8% |
| **native ramblers** | qwen3.5-2b/4b/9b poems · smollm3 · spark-x2.5/2.6 · agents-a1-4b · neohorse-1-4b · smallthinker-3b · rwkv7-2.9b · starcoder2-3b · vibethinker-3b · deepseek-r1-7b · qwen2.5-7b · ornith-1.5-9b · granite-4.2-8b poem | rambled bare in rebench-418fe97b too → **not build drift, not spec's fault**; clamps + cap are the correct containment |

**Speed-of-garbage caveat**: ngram sweep numbers for rwkv7 (241–271 t/s), starcoder2 (204–224), vibethinker (104–193), deepseek-r1-7b (21–104) are echo-chamber acceleration — the honest bars are 19.5, 24.2, 18.7 and 11.8 t/s. The craft index uses honest only.

---

## Build-3030 sharp edges (bare-vs-2223, no spec in the loop)

- **−52% orca-mini-3b** (12.6 → 6.0) · −15% gemma3-1b (43.5 → 36.9) · −11% gemma2-2b (27.1 → 24.3) · −8.4% botpsy-0.8b (48.7 → 44.6): small thick-headed archs regressed — upstream-report candidates with bisection range `2ce91a90..e2dd959d`.
- **Bare build wins**: minicpm5-2b +54% · ministral-3b-reasoning +41% · smollm3 +38% · lfm2.5-2.6b +34% · neohorse-1-4b +32% · plus **27 models that didn't run on 2223 at all** (nemotron_h, qwen35 family, tiny-aya, …) — build 3030 is a big net win.
- **ornith-1.0-9b**: Q4_K_M (5.24 GiB) re-triggered the NvMap fragmentation trap → swapped to `Ornith-1.0-9B-MTP-IQ3_M.gguf` (4.35 GiB): loads reliably, **+36.4% honest** over 2223, and carries an embedded nextn head → `draft-mtp` for free.

---

## How it was measured

- **Recipe**: greedy sampling (temp 0.0, top_k 20, top_p 0.9, rp 1.1), 3 prompts (`html_profiles`, `python_code`, `iambic_pentameter`), per-model ctx/KV from `manifest.json`, one server at a time with GPU-release waits.
- **Spec plan**: `draft-mtp` wherever a head exists (embedded `nextn_predict_layers` via `llama-gguf` probe, or separate MTP draft GGUF); `ngram-mod` (n-match 24 / n-min 48 / n-max 64, zero VRAM) for the rest; fallback `spec → ngram-mod → bare` recorded per run.
- **Ramble control** (both validated): 8 worst burners clamped to `max_tokens 8192` (~70% worst-case wall-time cut) and a 900 s streaming cap (`REBENCH_CAP_S`) that computes t/s from partial SSE streams (`finish=capped`) — the prior cycle's 13 h of ramble-burn cannot recur.
- **Quality scoring** (`scoring.py`, 0–10/prompt, all-programmatic): HTML structure checks (stdlib parser), Python AST + a real subprocess execution of `process_grades` on sample data, and per-line syllable counting for the pentameter prompt. `finish` carries the behavioral signal; score does not duplicate it.
- **Gates before the sweep**: Granite tg128 21.86 ± 0.09 (parity vs the 22.1 band), embedded-MTP probe sweep (found qwen3.5-9b's head — promoted), smokes on granite4-3b / hermes3-3b / the forced cap path.
- **Roster result**: 60 entries; **57 benched** (aion-2.3b + olala-mini-7a1b arch-unsupported, llada-moe-7b-a1b undrivable via the causal API). Zero OOM/alloc failures across all non-arch blockers.

## Files

- `manifest.json` — 60 entries: file, ctx, KV type, max_tokens (+clamps with reasons), spec config
- `run_rebench.py` — streaming driver: cap, spec fallback chain, quality scoring, incremental saves, resume
- `scoring.py` — programmatic scorers + `--selftest` · `ab_classify.py` — 3-way attribution → `data/tps_per_model.csv`
- `ab_run.sh` — the A/B phases (S/L/M/X) that priced all the deltas in this README
- `charts/` — three CSV→PNG renderers + `make_tps_xlsx.py` (Agg/openpyxl, `/usr/bin/python3.10`); `results*/` — per-model JSON incl. A/B arms

## Reproduce / extend

```bash
/usr/bin/python3.10 scoring.py --selftest
/usr/bin/python3.10 run_rebench.py                    # full resumable sweep (env: REBENCH_SPEC/CAP_S/RESULTS_DIR)
/usr/bin/python3.10 ab_classify.py                    # 3-way attribution → data/tps_per_model.csv
/usr/bin/python3.10 prepare_evolution_csv.py          # → data/build_evolution.csv
/usr/bin/python3.10 charts/render_quality_speed.py    data/tps_per_model.csv  output/quality_vs_speed.png
/usr/bin/python3.10 charts/render_build_evolution.py  data/build_evolution.csv output/build_evolution.png
/usr/bin/python3.10 charts/render_top10.py            data/top10_models.csv   output/top10_leaderboard.png
/usr/bin/python3.10 charts/make_tps_xlsx.py            # → output/zoo_tps_over_time.xlsx
```

## Queued next actions

1. Upstream consultation candidate: orca/gemma3/gemma2/botpsy bare regressions — bisect in `2ce91a90..e2dd959d`.
2. Qwen3.5 / Nemotron-H family-wide poetry rambling — native across builds; chat-template/tokenizer probe territory.
3. HF org upload after the pass-lifetime experiment.

## License

[GNU General Public License v3](LICENSE) — same as upstream `jetson-model-zoo`.
