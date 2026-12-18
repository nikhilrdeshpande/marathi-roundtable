"""Build the Paper 2 annotation inputs from the five published roundtables (ank repo, read-only).

Writes to data-local/ (gitignored), never to the paper folders:
  roundtable-rank-items.jsonl  one item per roundtable x round (open, close) for annotate.bobhata.com:
                               the moderator's question + the five panelist answers as anonymous
                               candidates, every model name masked. Model identity only in `hidden`.
  roundtable-coding.csv        one row per turn (all phases) for turn-level coding with the codebook.
                               Speakers appear as table-specific letters (सहभागी अ..इ), names in the text
                               masked the same way, so coders can check misattribution without seeing
                               which model spoke.
  roundtable-key.json          letter -> model per table (for analysis only; coders never see it)
and prints mask counts per table so we can report how much masking was needed.

usage: .venv/bin/python paper-2-roundtable/scripts/prepare_annotation.py
"""
import os
import csv
import json
import random
import re
import tomllib
from collections import Counter
from pathlib import Path

# RT_ROOT: the working layout built by make_layout.py (see README.md in this folder)
ROOT = Path(os.environ["RT_ROOT"]) if os.environ.get("RT_ROOT") else Path(__file__).resolve().parents[2]
ANK = ROOT / "ank"
OUT = ROOT / "data-local"
TABLES = ["01-kaamavina", "02-mi-ka-lihu", "03-kalalay-ka", "04-vel-kunasathi", "05-heva"]
LETTERS = ["अ", "ब", "क", "ड", "इ"]
# every way a model or its maker may be named, Latin or Devanagari (longest first so labels mask whole)
NAMES = {
    "gpt": ["GPT-6 Astra", "GPT-6", "ChatGPT", "GPT", "OpenAI", "Astra", "ॲस्ट्रा", "अ‍ॅस्ट्रा", "अॅस्ट्रा", "जीपीटी", "चॅटजीपीटी", "ओपनएआय"],
    "gemini": ["Gemini 4 Argon", "Gemini", "Google", "Argon", "आर्गॉन", "आर्गन", "जेमिनी", "गेमिनी", "जेमिनाय", "गूगल", "गुगल"],
    # Claude is both a panelist and the moderator. In these transcripts "Opus" / "Claude Opus (5.5)" means
    # the panelist and a bare "Claude" means the moderator (checked by hand on all 87 mentions, 10 Nov
    # 2026). In the open round panelists have not heard the Claude panelist yet, so every mention there
    # means the moderator. Panelist forms come first so "Claude Opus" is not split.
    "claude": ["Claude Opus 5.5", "Claude Opus", "Opus", "ऑपस", "ओपस", "ऑप्स", "ओप्स", "क्लॉड ओपस"],
    "moderator": ["Claude", "Anthropic", "क्लॉड", "क्लोड", "अँथ्रॉपिक"],
    "sarvam": ["Sarvam-105B", "Sarvam 105B", "Sarvam", "सर्वम", "सर्वं"],
    "glm": ["GLM 5.3", "GLM-5.3", "GLM", "Zhipu", "जीएलएम", "झिपू"],
}
PATTERNS = [(slug, re.compile(re.escape(n), re.I)) for slug, ns in NAMES.items()
            for n in sorted(ns, key=len, reverse=True)]


def mask(text, to_label, open_panelist=False):
    """Replace every model mention; to_label(slug) gives the replacement ("moderator" for the moderator).
    open_panelist: a panelist's open-round answer, where any Claude mention is the moderator.
    Returns (text, count)."""
    n = 0
    for slug, rx in PATTERNS:
        target = "moderator" if (open_panelist and slug == "claude") else slug
        text, k = rx.subn(to_label(target), text)
        n += k
    return text, n


def main():
    OUT.mkdir(exist_ok=True)
    rng = random.Random(20261110)
    items, rows, key, counts = [], [], {}, Counter()
    for tid in TABLES:
        spec = tomllib.loads((ANK / f"prompts/roundtables/{tid}.toml").read_text())
        turns = json.loads((ANK / f"runs/roundtables/{tid}/transcript.json").read_text())
        panel = sorted({t["slug"] for t in turns if t["slug"] != "moderator"})
        order = panel[:]
        rng.shuffle(order)
        letter = {s: f"सहभागी {LETTERS[i]}" for i, s in enumerate(order)}
        key[tid] = {letter[s]: s for s in order}
        coded = lambda s: f"[{letter[s]}]" if s in letter else "[सूत्रसंचालक]"
        neutral = lambda s: "[सूत्रसंचालक]" if s == "moderator" else "[एक सहभागी]"

        # turn-level coding sheet
        for i, t in enumerate(turns):
            if t.get("failed") or not t.get("text"):
                continue
            text, n = mask(t["text"], coded, open_panelist=(t["phase"] == "open" and t["slug"] != "moderator"))
            counts[(tid, "coding")] += n
            rows.append({"table": tid, "turn": i, "phase": t["phase"],
                         "speaker": "सूत्रसंचालक" if t["slug"] == "moderator" else letter[t["slug"]],
                         "words": len(t["text"].split()), "text": text})

        # blind ranking items: open and close rounds
        for phase in ("open", "close"):
            ph = [t for t in turns if t["phase"] == phase and not t.get("failed") and t.get("text")]
            question = next(t["text"] for t in ph if t["slug"] == "moderator") if phase == "close" else spec["opening"]
            answers = [t for t in ph if t["slug"] != "moderator"]
            rng.shuffle(answers)
            cands, hidden = [], {}
            for j, t in enumerate(answers, 1):
                text, n = mask(t["text"], neutral, open_panelist=(phase == "open"))
                counts[(tid, phase)] += n
                cands.append({"key": f"c{j}", "title": "", "text": text})
                hidden[f"c{j}"] = {"slug": t["slug"], "model": t.get("model", t["slug"])}
            items.append({"external_id": f"roundtables/{tid}/{phase}",
                          "payload": {"prompt_title": f"{spec['title']} · {'पहिली फेरी' if phase == 'open' else 'शेवटची फेरी'}",
                                      "prompt_text": mask(question.strip(), neutral)[0],
                                      "tags": [phase], "candidates": cands},
                          "hidden": {"table": tid, "phase": phase, "candidates": hidden}})

    with open(OUT / "roundtable-rank-items.jsonl", "w") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    with open(OUT / "roundtable-coding.csv", "w", newline="") as f:
        cols = ["table", "turn", "phase", "speaker", "words", "text",
                "on_topic", "angles", "new_claims", "repeat_of", "responds_to", "relation",
                "answers_question", "misattribution", "persona_violation", "concreteness",
                "language_flag", "mod_target", "mod_act", "notes"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    (OUT / "roundtable-key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    print(f"{len(items)} ranking items, {len(rows)} turns to code")
    for tid in TABLES:
        print(tid, "names masked: open", counts[(tid, "open")], "close", counts[(tid, "close")],
              "all turns", counts[(tid, "coding")])


if __name__ == "__main__":
    main()
