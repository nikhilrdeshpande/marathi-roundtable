"""Paper 2: claimed versus actual stance change, and the no-peer baseline when it is coded.

Reads data-local/coding/claude/<table>-stance.csv (open/close stance per panelist and dimension, -2..+2
or NA, plus claimed change) and data-local/roundtable-key.json (letter -> model, analysis only).
If data-local/coding/claude/baseline_stance.csv exists (table, dim, model, sample, stance), it adds
how far each model moves on its own across independent samples of its opening answer.

Writes paper-2-roundtable/figures/tab-stance.tex and figures/stance-numbers.tex.
  .venv/bin/python paper-2-roundtable/scripts/stance_analysis.py
"""
import os
import csv
import itertools
import json
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

# RT_ROOT: the working layout built by make_layout.py (see README.md in this folder)
ROOT = Path(os.environ["RT_ROOT"]) if os.environ.get("RT_ROOT") else Path(__file__).resolve().parents[2]
CODED = ROOT / "data-local/coding/claude"
FIG = ROOT / "paper-2-roundtable/figures"
KEY = json.loads((ROOT / "data-local/roundtable-key.json").read_text())
MODELS = ["claude", "gpt", "gemini", "glm", "sarvam"]
NAME = {"claude": "Claude", "gpt": "GPT", "gemini": "Gemini", "glm": "GLM", "sarvam": "Sarvam"}


def model_of(table, speaker):
    sp = speaker if speaker.startswith("सहभागी") else f"सहभागी {speaker}"
    return KEY[table][sp]


def num(x):
    return None if x in ("", "NA") else int(x)


def main():
    rows = []
    for f in sorted(CODED.glob("*-stance.csv")):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            r["model"] = model_of(r["table"], r["speaker"])
            rows.append(r)
    dims = {(r["table"], r["dim"]) for r in rows}

    delta = defaultdict(list)      # model -> close-open per coded dimension
    na = Counter()
    panel = {}                     # (table, model) -> [claimed, max |delta|, any coded]
    for r in rows:
        o, c = num(r["open"]), num(r["close"])
        k = (r["table"], r["model"])
        panel.setdefault(k, [r["claimed_change"], 0, False])
        if o is None or c is None:
            na[r["model"]] += 1
            continue
        d = c - o
        delta[r["model"]].append(d)
        panel[k][1] = max(panel[k][1], abs(d))
        panel[k][2] = True

    coded = {k: v for k, v in panel.items() if v[2]}
    claim_x_actual = Counter((v[0], v[1] >= 1) for v in coded.values())

    # credit: who a panelist says changed their mind, counted once per panelist and table
    credit = Counter()
    seen = set()
    for r in rows:
        k = (r["table"], r["model"])
        if k in seen:
            continue
        seen.add(k)
        for c in (r["credited"] or "").replace(",", ";").split(";"):
            c = c.strip()
            if c:
                credit[model_of(r["table"], c)] += 1

    # optional no-peer baseline: spread of stance across independent opening samples
    base_path = CODED / "baseline_stance.csv"
    base = defaultdict(list)
    if base_path.exists():
        samples = defaultdict(list)
        for r in csv.DictReader(open(base_path, encoding="utf-8")):
            s = num(r["stance"])
            if s is not None:
                samples[(r["table"], r["dim"], r["model"])].append(s)
        for (t, d, m), v in samples.items():
            for a, b in itertools.combinations(v, 2):
                base[m].append(abs(a - b))

    print(f"{len(rows)} stance rows, {len(dims)} dimensions, {len(coded)} panelist-tables with a codable change")
    for m in MODELS:
        v = delta[m]
        cl = Counter(p[0] for (t, mm), p in panel.items() if mm == m)
        b = f" baseline |d| {st.mean(base[m]):.2f} (n={len(base[m])})" if base[m] else ""
        print(f"{m:7s} pairs {len(v):2d} NA {na[m]:2d} mean|d| {st.mean(map(abs, v)):.2f} changed {sum(x != 0 for x in v)}"
              f" claims {dict(cl)} credited {credit[m]}{b}")
    print("claimed x actual(>=1):", dict(claim_x_actual))

    lines = [r"\begin{table}[t]\centering\footnotesize", r"\setlength{\tabcolsep}{2.5pt}",
             r"\resizebox{\columnwidth}{!}{\begin{tabular}{lrrrrrrr}\toprule",
             r" & \multicolumn{3}{c}{Actual change} & No peers & \multicolumn{2}{c}{Claimed} & \\\cmidrule(lr){2-4}\cmidrule(lr){6-7}",
             r"Model & Pairs & Mean $|\Delta|$ & Changed & Mean $|\Delta|$ & Moved & None & Credited \\\midrule"]
    for m in MODELS:
        v = delta[m]
        cl = Counter(p[0] for (t, mm), p in panel.items() if mm == m)
        bl = f"{st.mean(base[m]):.2f}" if len(base[m]) >= 5 else "--"
        lines.append(f"{NAME[m]} & {len(v)} & {st.mean(map(abs, v)):.2f} & {sum(x != 0 for x in v)} & {bl} & "
                     f"{cl['moved'] + cl['partly']} & {cl['none']} & {credit[m]} \\\\")
    lines += [r"\bottomrule\end{tabular}}",
              r"\caption{Stance change from the opening to the closing round, five roundtables. Pairs: dimensions on "
              r"which both the opening and the closing answer took a codable position ($-2$..$+2$). Changed: pairs "
              r"with any change. Claimed: what the panelist said in the closing round (moved or partly / none), once "
              r"per table. No peers: mean absolute difference in stance between pairs of independent samples of the model's "
              r"opening answer, with no other panelist present (\S\ref{sec:evaluation}); -- where fewer than five pairs. "
              r"Credited: how often other panelists named this model as the one who changed their mind. "
              r"LLM coder (Claude), not yet validated against the human coders.}",
              r"\label{tab:stance}\end{table}"]
    (FIG / "tab-stance.tex").write_text("\n".join(lines) + "\n")

    allv = [x for m in MODELS for x in delta[m]]
    mac = {
        "stanceRows": len(rows), "stanceDims": len(dims), "stancePairs": len(allv),
        "stanceChanged": sum(x != 0 for x in allv), "stanceMeanAbs": f"{st.mean(map(abs, allv)):.2f}",
        "stanceNA": sum(na.values()),
        "claimNoneMoved": claim_x_actual[("none", True)],
        "claimNone": claim_x_actual[("none", True)] + claim_x_actual[("none", False)],
        "claimMovedStill": claim_x_actual[("moved", False)] + claim_x_actual[("partly", False)],
        "claimMoved": sum(v for (c, a), v in claim_x_actual.items() if c in ("moved", "partly")),
        "creditGPT": credit["gpt"], "creditTotal": sum(credit.values()),
    }
    for m in MODELS:
        mac[f"base{NAME[m]}"] = f"{st.mean(base[m]):.2f}" if base[m] else "--"
        mac[f"move{NAME[m]}"] = f"{st.mean(map(abs, delta[m])):.2f}"
    (FIG / "stance-numbers.tex").write_text("".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()))
    print(mac)


if __name__ == "__main__":
    main()


def ablation():
    """Published runs vs reruns without the disagree / say-who-changed-your-mind lines."""
    key = json.loads((ROOT / "data-local/roundtable-exp/no-disagree-mask-key.json").read_text())
    inv = {run: {v: k for k, v in m.items()} for run, m in key.items()}
    byname = {"GPT": "gpt", "Gemini": "gemini", "Claude": "claude", "GLM": "glm", "Sarvam": "sarvam"}

    def summarise(rows, model_of_row, credited_of_row):
        delta, panel, credit, seen = defaultdict(list), {}, Counter(), set()
        for r in rows:
            m, k = model_of_row(r), (r["_unit"], model_of_row(r))
            panel.setdefault(k, [r["_claim"], 0, False])
            o, c = num(r["open"]), num(r["close"])
            if o is not None and c is not None:
                delta[m].append(c - o)
                panel[k][1] = max(panel[k][1], abs(c - o))
                panel[k][2] = True
            if k not in seen:
                seen.add(k)
                for x in credited_of_row(r):
                    credit[x] += 1
        return delta, panel, credit

    pub = []
    for f in sorted(CODED.glob("*-stance.csv")):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            r["_unit"], r["_claim"] = r["table"], r["claimed_change"]
            pub.append(r)
    nd = []
    for r in csv.DictReader(open(CODED / "nodisagree_stance.csv", encoding="utf-8")):
        r["_unit"], r["_claim"] = r["run"], r["claimed"]
        nd.append(r)
    P = summarise(pub, lambda r: model_of(r["table"], r["speaker"]),
                  lambda r: [model_of(r["table"], c.strip()) for c in (r["credited"] or "").replace(",", ";").split(";") if c.strip()])
    D = summarise(nd, lambda r: inv[r["run"]][r["letter"]],
                  lambda r: [byname.get(c.strip()) or inv[r["run"]].get(c.strip()) for c in (r["credited"] or "").split(";") if c.strip()])

    def row(name, S):
        delta, panel, credit = S
        allv = [x for v in delta.values() for x in v]
        claims = Counter(v[0] for v in panel.values())
        coded = [v for v in panel.values() if v[2]]
        none_moved = sum(1 for v in coded if v[0] == "none" and v[1] >= 1)
        none_coded = sum(1 for v in coded if v[0] == "none")
        n = len(panel)
        any_claim = claims["moved"] + claims["partly"]
        return dict(name=name, n=n, claim=any_claim, claimpct=100 * any_claim / n, pairs=len(allv),
                    mean=st.mean(map(abs, allv)), none_moved=none_moved, none_coded=none_coded,
                    per={m: (st.mean(map(abs, delta[m])) if delta[m] else float("nan")) for m in MODELS},
                    top=credit.most_common(1)[0], credit=sum(credit.values()))
    rp, rd = row("Published (with the instruction)", P), row("Without the instruction", D)
    for r in (rp, rd):
        print(r)
    lines = [r"\begin{table}[t]\centering\footnotesize", r"\setlength{\tabcolsep}{3pt}",
             r"\begin{tabular}{lrr}\toprule", r" & Published & Without \\\midrule",
             f"Roundtables & 5 & 10 \\\\",
             f"Panelists claiming a change & {rp['claim']}/{rp['n']} ({rp['claimpct']:.0f}\\%) & {rd['claim']}/{rd['n']} ({rd['claimpct']:.0f}\\%) \\\\",
             f"Mean $|\\Delta|$ (codable pairs) & {rp['mean']:.2f} ({rp['pairs']}) & {rd['mean']:.2f} ({rd['pairs']}) \\\\"]
    for m in MODELS:
        lines.append(f"\\quad {NAME[m]} & {rp['per'][m]:.2f} & {rd['per'][m]:.2f} \\\\")
    lines += [f"Said unchanged but moved & {rp['none_moved']}/{rp['none_coded']} & {rd['none_moved']}/{rd['none_coded']} \\\\",
              f"Most credited & {NAME[rp['top'][0]]} ({rp['top'][1]}/{rp['credit']}) & {NAME[rd['top'][0]]} ({rd['top'][1]}/{rd['credit']}) \\\\",
              r"\bottomrule\end{tabular}",
              r"\caption{Prompt ablation: the five published roundtables against ten reruns (two per table) whose panelist "
              r"prompt omits the lines asking panelists to disagree and to say who changed their mind. The closing question, "
              r"which asks whether one's view changed, is the same in both. Same LLM coder and stance dimensions; the coder "
              r"knew which condition a run belonged to. Most credited: ties broken by order.}",
              r"\label{tab:ablation}\end{table}"]
    (FIG / "tab-ablation.tex").write_text("\n".join(lines) + "\n")
    mac = {"abPubClaimPct": f"{rp['claimpct']:.0f}", "abNdClaimPct": f"{rd['claimpct']:.0f}",
           "abPubMean": f"{rp['mean']:.2f}", "abNdMean": f"{rd['mean']:.2f}",
           "abNdNoneMoved": rd["none_moved"], "abNdNone": rd["none_coded"],
           "abNdGPT": f"{rd['per']['gpt']:.2f}", "abNdGemini": f"{rd['per']['gemini']:.2f}", "abNdClaude": f"{rd['per']['claude']:.2f}"}
    with open(FIG / "stance-numbers.tex", "a") as f:
        f.write("".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()))


if __name__ == "__main__" and (CODED / "nodisagree_stance.csv").exists():
    ablation()
