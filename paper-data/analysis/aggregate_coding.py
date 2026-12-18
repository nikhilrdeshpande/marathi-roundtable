"""Per-model results from the turn-level coding (codebook v0.3), and coder agreement.

Reads data-local/coding/claude/<table>.csv (+ -stance.csv) and data-local/roundtable-key.json
(letter -> model, used only here, after coding). Writes aggregates only:
  paper-2-roundtable/figures/tab-contrib.tex   per-model contribution table
  paper-2-roundtable/figures/tab-moderator.tex moderator acts by panelist
and prints everything.

  .venv/bin/python paper-2-roundtable/scripts/aggregate_coding.py
  .venv/bin/python paper-2-roundtable/scripts/aggregate_coding.py --agree data-local/coding/human/04-vel-kunasathi-coder1.csv data-local/coding/human/04-vel-kunasathi-coder2.csv
"""
import os
import argparse
import csv
import itertools
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

# RT_ROOT: the working layout built by make_layout.py (see README.md in this folder)
ROOT = Path(os.environ["RT_ROOT"]) if os.environ.get("RT_ROOT") else Path(__file__).resolve().parents[2]
CODED = ROOT / "data-local/coding/claude"
KEY = json.loads((ROOT / "data-local/roundtable-key.json").read_text())
OUT = ROOT / "paper-2-roundtable/figures"
MODELS = ["claude", "gemini", "gpt", "glm", "sarvam"]
LABEL = {"claude": "Claude", "gemini": "Gemini", "gpt": "GPT", "glm": "GLM", "sarvam": "Sarvam"}
ACTS = ["question", "dig", "challenge", "confront", "praise", "redirect", "bring_in", "summary"]
LETTER = re.compile(r"(?:सहभागी\s*)?([अबकडइ])")  # coders wrote bare letters ("अ;क"); "all" is not counted per panelist

from kripp import kripp_alpha  # noqa: E402


def ids(cell):
    return [x.strip() for x in (cell or "").replace(",", ";").split(";") if x.strip()]


def load():
    rows = []
    for f in sorted(CODED.glob("[0-9][0-9]-*.csv")):
        if f.stem.endswith("-stance"):
            continue
        tid = f.stem
        for r in csv.DictReader(open(f)):
            r["model"] = KEY[tid].get(r["speaker"], "moderator")
            rows.append(r)
    return rows


def contributions(rows):
    unit_owner = {}  # (table, unit id) -> model
    for r in rows:
        for m in re.finditer(r"\b([TM]\d+\.\d+)\s*:", r.get("notes") or ""):
            unit_owner[(r["table"], m.group(1))] = r["model"]
    per = defaultdict(lambda: defaultdict(list))
    uptake = Counter()
    uptake_rel = defaultdict(Counter)
    for r in rows:
        m = r["model"]
        if m == "moderator":
            continue
        P = per[m]
        P["turns"].append(1)
        P["words"].append(int(r["words"]))
        if r["on_topic"] != "":
            P["on_topic"].append(int(r["on_topic"]))
        P["new"].append(int(r["new_claims"] or 0))
        P["repeat"].append(len(ids(r["repeat_of"])))
        if r["concreteness"] != "":
            P["concrete"].append(int(r["concreteness"]))
        P["viol_attr"].append(int(r["misattribution"] in ("distorted", "fabricated")))
        P["persona"].append(int(r["persona_violation"].strip().upper() == "Y"))
        P["lang"].append(len(ids(r["language_flag"])))
        if r["answers_question"] in ("Y", "N", "partial"):
            P["answered"].append({"Y": 1, "partial": 0.5, "N": 0}[r["answers_question"]])
        rels = ids(r["relation"])
        for i, u in enumerate(ids(r["responds_to"])):
            owner = unit_owner.get((r["table"], u))
            if owner and owner != m:
                uptake[owner] += 1
                uptake_rel[owner][rels[i] if i < len(rels) else "?"] += 1
    return per, uptake, uptake_rel


def moderator(rows):
    acts = defaultdict(Counter)
    picks = Counter()
    viol = []
    for r in rows:
        if r["model"] != "moderator":
            if r["phase"] == "debate":
                picks[r["model"]] += 1
            continue
        viol.append(int(r["misattribution"] in ("distorted", "fabricated")))
        # approximation: every act in a multi-target turn is counted for every target
        targets = [KEY[r["table"]].get(f"सहभागी {x}") for x in LETTER.findall(r["mod_target"] or "")]
        for t in filter(None, targets):
            for a in ids(r["mod_act"]):
                acts[t][a] += 1
    return acts, picks, viol


def stance():
    out = defaultdict(lambda: {"claimed": Counter(), "moved": [], "n": 0})
    for f in sorted(CODED.glob("*-stance.csv")):
        for r in csv.DictReader(open(f)):
            m = KEY[r["table"]].get(r["speaker"].strip()) or KEY[r["table"]].get("सहभागी " + r["speaker"].strip())
            if not m:
                continue
            try:
                out[m]["moved"].append(abs(float(r["close"]) - float(r["open"])))
            except ValueError:
                pass
            out[m]["n"] += 1
            out[m]["claimed"][(r["claimed_change"] or "").strip()] += 1
    return out


def agreement(files):
    """Krippendorff's alpha per code across coders on the same rows (Claude coder + humans)."""
    coders = [list(csv.DictReader(open(f))) for f in files]
    tid = coders[0][0]["table"]
    claude = list(csv.DictReader(open(CODED / f"{tid}.csv")))
    sets = {"claude": claude, **{Path(f).stem.split("-")[-1]: c for f, c in zip(files, coders)}}
    spec = {"on_topic": "ordinal", "concreteness": "ordinal", "new_claims": "interval",
            "misattribution": "nominal", "persona_violation": "nominal", "answers_question": "nominal"}
    names = list(sets)
    print(f"agreement on {tid} ({len(claude)} rows), coders: {names}")
    for code, metric in spec.items():
        for pair in [names] + [list(p) for p in itertools.combinations(names, 2)]:
            units = []
            for i in range(len(claude)):
                vals = [sets[n][i][code].strip() for n in pair]
                vals = [v for v in vals if v != ""]
                if metric != "nominal":
                    vals = [float(v) for v in vals]
                if len(vals) >= 2:
                    units.append(vals)
            if len(units) < 3 or len({v for u in units for v in u}) < 2:
                print(f"  {code:18s} {'+'.join(pair):28s} n/a (no variation)")
                continue
            print(f"  {code:18s} {'+'.join(pair):28s} alpha={kripp_alpha(units, metric):.2f}  units={len(units)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agree", nargs="+", help="human-coded CSVs of one table")
    a = ap.parse_args()
    if a.agree:
        agreement(a.agree)
        return
    rows = load()
    per, uptake, rel = contributions(rows)
    acts, picks, mviol = moderator(rows)
    st = stance()
    hdr = "model turns words/turn on_topic%2 new/turn new/100w uptake(build,agree,challenge,qualify) misattr persona concrete lang/turn answered%"
    print(hdr)
    lines = []
    for m in MODELS:
        P = per[m]
        w = np.sum(P["words"])
        r = rel[m]
        vals = dict(
            turns=len(P["turns"]), wpt=np.mean(P["words"]),
            top=100 * np.mean([x == 2 for x in P["on_topic"]]),
            npt=np.mean(P["new"]), n100=100 * np.sum(P["new"]) / w, up=uptake[m],
            viol=int(np.sum(P["viol_attr"])), pers=int(np.sum(P["persona"])),
            conc=np.mean(P["concrete"]), lang=np.mean(P["lang"]),
            ans=100 * np.mean(P["answered"]) if P["answered"] else float("nan"))
        print(f"{m:7s} {vals['turns']:4d} {vals['wpt']:6.0f} {vals['top']:6.0f} {vals['npt']:6.2f} {vals['n100']:6.2f} "
              f"{vals['up']:4d} ({r['build']},{r['agree']},{r['challenge']},{r['qualify']}) {vals['viol']:3d} {vals['pers']:3d} "
              f"{vals['conc']:5.2f} {vals['lang']:5.2f} {vals['ans']:5.0f}")
        lines.append(f"{LABEL[m]} & {vals['turns']} & {vals['wpt']:.0f} & {vals['top']:.0f} & {vals['npt']:.1f} & "
                     f"{vals['n100']:.1f} & {vals['up']} & {vals['viol']} & {vals['pers']} & {vals['conc']:.2f} & {vals['lang']:.2f} \\\\")
    print("\nmoderator: debate turns per panelist", dict(picks))
    print("moderator misattribution violations:", sum(mviol), "of", len(mviol), "turns")
    for m in MODELS:
        print(f"  acts toward {m:7s}", {k: acts[m][k] for k in ACTS})
    print("\nstance: mean |close-open| per dimension, claimed change")
    for m in MODELS:
        s = st[m]
        print(f"  {m:7s} moved={np.mean(s['moved']) if s['moved'] else float('nan'):.2f} claimed={dict(s['claimed'])}")

    OUT.mkdir(exist_ok=True)
    (OUT / "tab-contrib.tex").write_text(
        "\\begin{table*}[t]\\centering\\small\n\\resizebox{\\textwidth}{!}{\\begin{tabular}{lrrrrrrrrrr}\\toprule\n"
        "Model & Turns & Words/turn & On topic (\\%) & New/turn & New/100w & Uptake & Misattr. & Persona & Concrete & Lang./turn \\\\\\midrule\n"
        + "\n".join(lines) +
        "\n\\bottomrule\\end{tabular}}\n\\caption{Per-model contribution across five roundtables (codebook v0.3; "
        "LLM coder (Claude), not yet validated against the human coders, Section~\\ref{sec:evaluation}). Uptake: later "
        "responses by other panelists to the model's idea units. Misattr.: distorted or fabricated reports of others.}\n"
        "\\label{tab:contrib}\n\\end{table*}\n")
    mod = [f"{LABEL[m]} & {picks[m]} & " + " & ".join(str(acts[m][k]) for k in ACTS) + " \\\\" for m in MODELS]
    (OUT / "tab-moderator.tex").write_text(
        "\\begin{table}[t]\\centering\\footnotesize\n\\setlength{\\tabcolsep}{2.2pt}\n\\resizebox{\\columnwidth}{!}{\\begin{tabular}{lrrrrrrrrr}\\toprule\n"
        "Panelist & Turns & Q & Dig & Chal. & Conf. & Praise & Redir. & In & Sum. \\\\\\midrule\n"
        + "\n".join(mod) +
        "\n\\bottomrule\\end{tabular}}\n\\caption{Debate turns and moderator acts directed at each panelist. "
        "The moderator is Claude Opus 5.5.}\n\\label{tab:moderator}\n\\end{table}\n")
    print("\nwrote", OUT / "tab-contrib.tex", OUT / "tab-moderator.tex")


if __name__ == "__main__":
    main()
