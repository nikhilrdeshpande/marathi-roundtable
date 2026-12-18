# Paper data: *When LLMs Talk in Marathi* (SAQC 2027)

This supplement holds the transcripts, prompts, codes and analysis scripts behind the paper. All text the models produced is in Marathi. The JSON files are UTF-8.

## What is included

| Folder | Contents |
|---|---|
| `prompts/` | The shared panelist and moderator prompts (`common.toml`) and the five table prompts (opening, angles, settings) |
| `transcripts/published/` | The five published roundtables. Each is the one run of its table under the final protocol, and none was selected among alternatives. The same text appeared in print. |
| `transcripts/full-rerun/` | 10 fresh reruns with the full prompt (5 tables × 2) |
| `transcripts/no-disagree/` | 10 reruns without the two lines asking panelists to disagree and to say who changed their mind |
| `transcripts/neutral-close/` | The neutral closing question ("what is your view now?") asked on the same debates: published, full-rerun and no-disagree |
| `transcripts/solo/` | The matched solo control. Each file holds one panelist and sample: one reconsideration turn, then the change question and the neutral question |
| `transcripts/open-resample/` | Three peer-free resamples of every opening answer |
| `harness-experiments/` | Scripts that produced the experiment runs. The harness itself is in `marathi_roundtable/` at the top of this repository. |
| `coding/codebook.md` | Turn-level and stance codebook |
| `coding/turn-codes/` | LLM turn codes for all five tables, and the two human coders' codes for table 04 |
| `coding/stance-blind-llm/` | The blind pool: shuffled, masked items per table (`*-items.jsonl`), the propositions (`*-props.json`), the LLM coder's codes (`*-codes.jsonl`) and the key joining each item to condition, run, model and question (`key.json`) |
| `coding/stance-human/` | The joint human check of the published runs, coders A and B. They agreed standards first, then coded separately. |
| `coding/stance-unblinded-llm/` | The earlier, unblinded LLM stance codes, kept for comparison |
| `coding/masks/` | The letter-to-model keys (सहभागी अ–इ) |
| `analysis/` | Scripts that produce the paper's numbers, and the outputs they produced (`analysis/outputs/`). See *Reproducing the numbers* below |
| `examples.md` | Worked examples of matching closing answers to propositions and claimed change |

## Transcript format

A transcript is a list of turns, each with `speaker`, `slug` (`claude`, `gpt`, `gemini`, `glm`, `sarvam` or `moderator`), `phase` (`open`, `debate`, `close` or `wrap`) and `text`.

Debate turns also record `picked_by`, which is either `handoff` or `moderator`, and any `handoff` target. The `meta` field records:
- the provider, the requested and served model;
- token usage;
- the stop reason;
- the attempt number;
- the generation time.

Calls were retried only on errors or empty replies, with one exception. In the published table 01, Sarvam's closing answer broke into Latin and Chinese script and invented names, and it was regenerated once with the same context. The record carries a `rerun_reason`. The paper reports this in Section 4.

Failed calls are kept with `"failed": true`. One GLM opening in `full-rerun/05-heva-r1` was regenerated from the moderator's opening alone after an API error, and it carries a `note` saying so.

## Models

| Panel | Model | Provider |
|---|---|---|
| GPT-6 Astra | `gpt-6-astra` | OpenAI |
| Gemini 4 Argon | `gemini-4-argon` | Google |
| Claude Opus 5.5 | `claude-opus-5-5` | Anthropic; also the moderator, run as a separate call |
| Sarvam-105B | `sarvam-105b` | Sarvam |
| GLM 5.3 | `z-ai/glm-5.3` | OpenRouter, routed to Z.AI |

All models used default sampling and no tools. Word limits: 180 for the opening, 120 per debate turn and 40 for the close. Each panelist speaks 2–4 times in a 14-turn debate.

## What is not included

- **Transcripts of the two earlier protocol versions.** The paper reports only keyword counts from them (`analysis/revision_drift.py`, outputs in `analysis/outputs/revision-numbers.tex`).
- **Ten reruns that failed when API credit ran out.** They were discarded and repeated.

## Reproducing the numbers

The scripts expect the layout of the authors' working repository; paths are set at the top of each script.

1. `blind_pool.py` builds the blind pool.
2. `blind_analysis.py` produces Table 2 and the experiment numbers.
3. `robustness.py` produces the turn-allocation, uptake and same-proposition numbers.
4. `human_stance.py` compares the human and LLM stance codes.
5. `aggregate_coding.py` produces Table 1.

## Reproducing the numbers

```
pip install -r paper-data/analysis/requirements.txt      # numpy; Python 3.11+
sh paper-data/analysis/reproduce.sh
```

The scripts were written against the authors' working folders. `make_layout.py` rebuilds those paths, as
copies, in a temporary directory, and the scripts read it through `RT_ROOT`. `reproduce.sh` reruns
`blind_analysis`, `human_stance`, `robustness`, `sensitivity_p2` and `aggregate_coding`. It then checks that
`blind-numbers.tex`, `human-numbers.tex`, `robust-numbers.tex`, `sens2-numbers.tex`, `tab-conditions.tex` and
`tab-contrib.tex` come out byte for byte the same as the released files. No API calls are made.

Three outputs cannot be regenerated from this release:
- **`revision-numbers.tex`** comes from the two earlier protocol versions, which are not released.
- **`blind_pool.py`** shows how the blind pool was built and shuffled. The pool it produced is released as `coding/stance-blind-llm/`.
- **`prepare_annotation.py`** shows how the transcripts were masked for coding.

## Changes since the first upload (18 Dec 2026)
- Two failed GLM debate turns (`full-rerun/02-mi-ka-lihu-r1`, `full-rerun/04-vel-kunasathi-r1`) contained the provider's raw HTTP 402 response. They now read `HTTP 402 (out of credits)`, with a `note`. Their positions and `failed` flags are unchanged, and no analysis uses their text.
- The edit times were removed from the first line of the two human stance files.
- The analysis scripts now read `RT_ROOT`. `sensitivity_p2.py`, the `kripp.py` helper and the reproduction scripts were added.

