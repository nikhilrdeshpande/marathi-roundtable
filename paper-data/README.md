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
| `analysis/` | Scripts that produce every number in the paper; their outputs are in `analysis/outputs/` |
| `examples.md` | Worked examples of matching closing answers to propositions and claimed change |

## Transcript format

A transcript is a list of turns, each with `speaker`, `slug` (`claude`, `gpt`, `gemini`, `glm`, `sarvam` or `moderator`), `phase` (`open`, `debate`, `close` or `wrap`) and `text`.

Debate turns also record `picked_by`, which is either `handoff` or `moderator`, and any `handoff` target. The `meta` field records:
- the provider, the requested and served model;
- token usage;
- the stop reason;
- the attempt number;
- the generation time.

Calls were retried only on errors or empty replies.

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
