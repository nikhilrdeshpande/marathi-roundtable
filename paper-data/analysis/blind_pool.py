"""Paper 2: blind stance-coding pool for every condition (reviewer request: coder blind to condition).

Every opening and closing answer from every condition goes into one shuffled pool per table, with model
names masked as सहभागी अ-इ (letters assigned per run). The coder sees only an item id, whether it is an
opening or a closing answer, the text, and the table's propositions. The key (condition, run, model,
closing question) stays in data-local/coding/blind/key.json and is joined only after coding.

Conditions:
  published     the five published roundtables (change question)
  published-N   the same debates, neutral closing question (A3)
  full          fresh reruns with the full prompt (A2), change question; full-N: neutral question
  nodis         reruns without the disagree / who-changed-your-mind lines, change question; nodis-N: neutral
  solo          matched solo control (A1): own opening, one reconsider turn, then the change (solo) or
                neutral (solo-N) question. Its opening is the published opening, coded once.

  .venv/bin/python paper-2-roundtable/scripts/blind_pool.py
"""
import os
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from prepare_annotation import mask  # noqa: E402

# RT_ROOT: the working layout built by make_layout.py (see README.md in this folder)
ROOT = Path(os.environ["RT_ROOT"]) if os.environ.get("RT_ROOT") else Path(__file__).resolve().parents[2]
EXP = ROOT / "data-local/roundtable-exp"
PUB = ROOT / "published"
OUT = ROOT / "data-local/coding/blind"
TABLES = ["01-kaamavina", "02-mi-ka-lihu", "03-kalalay-ka", "04-vel-kunasathi", "05-heva"]
LETTERS = ["अ", "ब", "क", "ड", "इ"]
SLUGS = ["claude", "gpt", "gemini", "glm", "sarvam"]
rng = random.Random(20261209)


def letters_for(run):
    order = SLUGS[:]
    rng.shuffle(order)
    return {s: LETTERS[i] for i, s in enumerate(order)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pubkey = json.loads((ROOT / "data-local/roundtable-key.json").read_text())
    ndkey = json.loads((EXP / "no-disagree-mask-key.json").read_text())
    items, key = {t: [] for t in TABLES}, {}

    def add(table, kind, text, meta, letters):
        if not text or meta.get("failed"):
            return
        lab = lambda s: f"[सहभागी {letters[s]}]" if s in letters else "[सूत्रसंचालक]"
        masked, _ = mask(text, lab, open_panelist=(kind == "open"))
        items[table].append({"kind": kind, "text": masked, "_key": meta})

    def from_transcript(table, cond, run, tr, letters, neutral_close=None):
        for t in tr:
            if t.get("slug") == "moderator" or t.get("failed"):
                continue
            if t.get("phase") == "open":
                add(table, "open", t["text"], {"cond": cond, "run": run, "model": t["slug"], "q": None,
                                                "letters": letters}, letters)
            elif t.get("phase") == "close":
                add(table, "close", t["text"], {"cond": cond, "run": run, "model": t["slug"], "q": "change",
                                                 "letters": letters}, letters)
        if neutral_close and neutral_close.exists():
            for t in json.loads(neutral_close.read_text())["close"]:
                if not t.get("failed"):
                    add(table, "close", t["text"], {"cond": cond, "run": run, "model": t["slug"], "q": "neutral",
                                                     "letters": letters}, letters)

    for table in TABLES:
        L = {s: sp.split()[-1] for sp, s in pubkey[table].items()}
        from_transcript(table, "published", table, json.loads((PUB / table / "transcript.json").read_text()), L,
                        EXP / f"neutral-close/published/{table}.json")
        for r in (1, 2):
            run = f"{table}-r{r}"
            p = EXP / f"no-disagree/{run}/transcript.json"
            if p.exists():
                from_transcript(table, "nodis", run, json.loads(p.read_text()), ndkey[run],
                                EXP / f"neutral-close/no-disagree/{run}.json")
            p = EXP / f"full-rerun/{run}/transcript.json"
            if p.exists():
                from_transcript(table, "full", run, json.loads(p.read_text()), letters_for(run),
                                EXP / f"neutral-close/full-rerun/{run}.json")
        for f in sorted((EXP / "solo").glob(f"{table}__*.json")):
            d = json.loads(f.read_text())
            run = f"{table}-solo-{d['slug']}-{d['sample']}"
            Ls = letters_for(run)
            for q in ("change", "neutral"):
                t = d.get(q) or {}
                add(table, "close", t.get("text"), {"cond": "solo", "run": run, "model": d["slug"], "q": q,
                                                    "letters": Ls, "failed": t.get("failed")}, Ls)

    n = 0
    for table in TABLES:
        props = [(r["dim"], r["proposition_mr"], r["proposition_en"]) for r in
                 csv.DictReader(open(ROOT / f"data-local/coding/claude/{table}-stance.csv", encoding="utf-8"))]
        props = list(dict.fromkeys(props))
        pool = items[table]
        rng.shuffle(pool)
        with open(OUT / f"{table}-items.jsonl", "w", encoding="utf-8") as f:
            for i, it in enumerate(pool, 1):
                iid = f"{table[:2]}-{i:03d}"
                key[iid] = {"table": table, **it.pop("_key")}
                f.write(json.dumps({"id": iid, **it}, ensure_ascii=False) + "\n")
        (OUT / f"{table}-props.json").write_text(json.dumps(
            [{"dim": d, "mr": mr, "en": en} for d, mr, en in props], ensure_ascii=False, indent=1))
        print(table, len(pool), "items,", len(props), "propositions")
        n += len(pool)
    (OUT / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    print(n, "items; key in", (OUT / "key.json").relative_to(ROOT))


if __name__ == "__main__":
    main()
