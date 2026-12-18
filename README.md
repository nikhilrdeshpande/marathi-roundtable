# marathi-roundtable

A harness for moderated roundtable discussions (परिसंवाद) among language models from different
vendors, in Marathi. Python standard library only.

## How a roundtable runs
1. **Open**: the moderator's opening (written in advance, one per table) sets a scene and a question;
   every panelist answers independently and in parallel.
2. **Debate**: 14 turns. A panelist can hand the floor to another by ending with a line
   `पुढे: <नाव>`; otherwise an automated moderator call picks the next speaker and may speak briefly.
   Each panelist speaks 2–4 times, never twice in a row; at most two handoffs in a row.
3. **Close**: a fixed closing question, one or two sentences each.
4. **Wrap**: the moderator's summary, with no verdict.

Every model gets one chance per turn; calls are retried only on errors or empty replies. The published
runs have one exception: in table 01, Sarvam's closing answer lapsed into Latin and Chinese script and
invented names, and it was regenerated once with the same context. The transcript records this in
`rerun_reason`.

## Use
```
cp .env.example .env            # API keys for the panel you use
python3 marathi_roundtable/roundtable.py prompts/roundtables/04-vel-kunasathi.toml all --out runs/04
python3 marathi_roundtable/roundtable.py prompts/roundtables/04-vel-kunasathi.toml all --out runs/04-nd --variant no-disagree
python3 -m unittest discover -s marathi_roundtable/tests
```
`RT_ENV=/path/to/.env` points at a key file elsewhere.

- `prompts/common.toml`: the shared panelist and moderator prompts and the per-phase instructions.
- `prompts/roundtables/*.toml`: one file per table: the opening, word limits and the moderator's
  checklist of angles.
- `--variant no-disagree` drops the two panelist-prompt lines that ask panelists to disagree and to
  say who changed their mind (the rule against misattributing others is kept).

## Where the text goes
Every call sends the prompt and the discussion so far to that panelist's provider. A full roundtable sends the
text to OpenAI, Google, Anthropic (also the moderator), Sarvam, and OpenRouter, which routes it to Z.AI. Resuming
an output directory sends the turns already saved in it. So use only material you may share with all five
providers, use a fresh private output directory for each run, and keep keys in `.env`, which is gitignored, or in
a file named by `RT_ENV`. OpenAI calls set `store: false`. Each provider's own retention terms still apply.
A failed call records only its HTTP status and a short category, never the provider's response body. API keys
are sent as headers that are not forwarded on redirects.

## Experiments
- `experiments/open_resample.py OUT [N]`: the no-peer baseline. Resamples each panelist's opening
  answer N times with no other panelist present.
- `experiments/run_ablation.sh OUT [RUNS]`: reruns every table with `--variant no-disagree`.

## Paper data
`paper-data/` holds everything behind *When LLMs Talk in Marathi: An Open-Source Harness for Moderated
Multi-Model Roundtables, and What the Discussion Changes* (SAQC 2027): the published and experiment
transcripts, the codebook, the human and LLM codes, and the scripts that produce every number in the
paper. See `paper-data/README.md`.

## Citing
Cite the tagged release `v1.0-saqc2027`, the state of the repository used for the paper.

## Licence
MIT.
