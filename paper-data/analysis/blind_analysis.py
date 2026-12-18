"""Paper 2: analysis of the blind stance codes across all conditions (9 Dec 2026 reviewer experiments).

Inputs: data-local/coding/blind/{key.json, <table>-codes.jsonl} (from blind_pool.py and the blind coder),
data-local/coding/claude/<table>-stance.csv (the earlier, unblinded codes of the published runs).

Units. A panelist-run is (condition, run, model). Its opening stance comes from its own opening item; a
solo sample's opening is the published opening of that model at that table. Its closing stance comes
from the closing item for each question (change / neutral). |delta| is computed per proposition where
both are codable.

Comparisons (bootstrap 95% CIs, resampling table x model clusters):
  peer      panel runs (published + 2 fresh full-prompt reruns) vs the matched solo control, same question
  question  change vs neutral closing question on the same debates (published, full, no-disagree)
  prompt    full-prompt vs no-disagree reruns (both fresh, 10 runs each)
  agreement blind vs earlier unblinded codes on the published runs

Writes paper-2-roundtable/figures/blind-numbers.tex and figures/tab-conditions.tex.
  .venv/bin/python paper-2-roundtable/scripts/blind_analysis.py
"""
import os
import csv
import json
import random
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

# RT_ROOT: the working layout built by make_layout.py (see README.md in this folder)
ROOT = Path(os.environ["RT_ROOT"]) if os.environ.get("RT_ROOT") else Path(__file__).resolve().parents[2]
BL = ROOT / "data-local/coding/blind"
FIG = ROOT / "paper-2-roundtable/figures"
KEY = json.loads((BL / "key.json").read_text())
PUBKEY = json.loads((ROOT / "data-local/roundtable-key.json").read_text())
TABLES = ["01-kaamavina", "02-mi-ka-lihu", "03-kalalay-ka", "04-vel-kunasathi", "05-heva"]
MODELS = ["claude", "gpt", "gemini", "glm", "sarvam"]
NAME = {"claude": "Claude", "gpt": "GPT", "gemini": "Gemini", "glm": "GLM", "sarvam": "Sarvam"}
B = 5000
rng = random.Random(20261209)


def num(x):
    return None if x in (None, "", "NA") else int(x)


def load():
    codes = {}
    for t in TABLES:
        for line in open(BL / f"{t}-codes.jsonl", encoding="utf-8"):
            if line.strip():
                c = json.loads(line)
                codes[c["id"]] = c
    missing = set(KEY) - set(codes)
    assert not missing, f"{len(missing)} items uncoded, e.g. {sorted(missing)[:5]}"
    opens, closes = {}, {}
    for iid, k in KEY.items():
        c = codes[iid]
        st_ = {d: num(v) for d, v in c["stance"].items()}
        inv = {v: s for s, v in k["letters"].items()}
        if k["q"] is None:
            opens[(k["cond"], k["run"], k["model"])] = st_
        else:
            closes[(k["cond"], k["run"], k["model"], k["q"])] = {
                "stance": st_, "claimed": c.get("claimed", "unstated"),
                "credited": [inv.get(x.strip()) for x in c.get("credited", []) if inv.get(x.strip())],
                "table": k["table"]}
    return opens, closes


def units(opens, closes):
    """One record per (cond, run, model, q): table, model, deltas per dim, coverage, claim."""
    out = []
    for (cond, run, model, q), c in closes.items():
        table = c["table"]
        o = opens.get(("published", table, model)) if cond == "solo" else opens.get((cond, run, model))
        if o is None:
            continue
        deltas = {d: abs(c["stance"][d] - o[d]) for d in o if o[d] is not None and c["stance"].get(d) is not None}
        out.append(dict(cond=cond, run=run, model=model, q=q, table=table, deltas=deltas, n_dims=len(o),
                        close_addr=sum(v is not None for v in c["stance"].values()),
                        claimed=c["claimed"], credited=c["credited"]))
    return out


def summary(us):
    pairs = [d for u in us for d in u["deltas"].values()]
    claims = Counter(u["claimed"] for u in us)
    n = len(us)
    return dict(n=n, pairs=len(pairs), cells=sum(u["n_dims"] for u in us),
                mean=st.mean(pairs) if pairs else float("nan"),
                changed=sum(d > 0 for d in pairs),
                claim=(claims["moved"] + claims["partly"]) / n if n else float("nan"),
                none=claims["none"] / n if n else float("nan"), unstated=claims["unstated"] / n if n else float("nan"),
                addr=sum(u["close_addr"] for u in us) / sum(u["n_dims"] for u in us) if n else float("nan"))


def cluster_boot(a, b, stat):
    """CI of stat(a) - stat(b), resampling (table, model) clusters jointly."""
    clusters = sorted({(u["table"], u["model"]) for u in a + b})
    ga, gb = defaultdict(list), defaultdict(list)
    for u in a:
        ga[(u["table"], u["model"])].append(u)
    for u in b:
        gb[(u["table"], u["model"])].append(u)
    diffs = []
    for _ in range(B):
        pick = [rng.choice(clusters) for _ in clusters]
        xa = [u for c in pick for u in ga[c]]
        xb = [u for c in pick for u in gb[c]]
        va, vb = stat(xa), stat(xb)
        if va == va and vb == vb:
            diffs.append(va - vb)
    diffs.sort()
    return diffs[int(0.025 * len(diffs))], diffs[int(0.975 * len(diffs)) - 1]


def mean_delta(us):
    p = [d for u in us for d in u["deltas"].values()]
    return st.mean(p) if p else float("nan")


def claim_rate(us):
    return sum(u["claimed"] in ("moved", "partly") for u in us) / len(us) if us else float("nan")


def main():
    opens, closes = load()
    U = units(opens, closes)
    sel = lambda conds, q, models=MODELS: [u for u in U if u["cond"] in conds and u["q"] == q and u["model"] in models]
    mac, rows = {}, []

    print("== Conditions (blind codes)")
    print(f"{'condition':28s} {'n':>3s} {'pairs':>9s} {'mean|d|':>7s} {'claim%':>6s} {'none%':>6s} {'unst%':>6s} {'addr%':>6s}")
    conds = [("Published", ["published"]), ("Rerun, full prompt", ["full"]), ("Rerun, no-disagree", ["nodis"]),
             ("Solo control", ["solo"])]
    for label, c in conds:
        for q in ("change", "neutral"):
            s = summary(sel(c, q))
            rows.append((label, q, s))
            print(f"{label + ' / ' + q:28s} {s['n']:3d} {s['pairs']:3d}/{s['cells']:3d} {s['mean']:7.2f} "
                  f"{100 * s['claim']:6.0f} {100 * s['none']:6.0f} {100 * s['unstated']:6.0f} {100 * s['addr']:6.0f}")

    print("\n== Peer effect: panel (published + full) vs matched solo")
    for q in ("change", "neutral"):
        pa, so = sel(["published", "full"], q), sel(["solo"], q)
        lo, hi = cluster_boot(pa, so, mean_delta)
        clo, chi = cluster_boot(pa, so, claim_rate)
        print(f"  {q:7s} |d| panel {mean_delta(pa):.2f} solo {mean_delta(so):.2f} diff CI [{lo:.2f}, {hi:.2f}];"
              f" claim panel {100 * claim_rate(pa):.0f}% solo {100 * claim_rate(so):.0f}% diff CI [{100 * clo:.0f}, {100 * chi:.0f}]")
        Q = q.capitalize()
        mac.update({f"peer{Q}Panel": f"{mean_delta(pa):.2f}", f"peer{Q}Solo": f"{mean_delta(so):.2f}",
                    f"peer{Q}Lo": f"{lo:.2f}", f"peer{Q}Hi": f"{hi:.2f}",
                    f"peer{Q}ClaimPanel": f"{100 * claim_rate(pa):.0f}", f"peer{Q}ClaimSolo": f"{100 * claim_rate(so):.0f}",
                    f"peer{Q}ClaimLo": f"{100 * clo:.0f}", f"peer{Q}ClaimHi": f"{100 * chi:.0f}"})
        for m in MODELS:
            a, b = sel(["published", "full"], q, [m]), sel(["solo"], q, [m])
            l2, h2 = cluster_boot(a, b, mean_delta)
            print(f"     {m:7s} panel {mean_delta(a):.2f} ({sum(len(u['deltas']) for u in a)}) solo {mean_delta(b):.2f}"
                  f" ({sum(len(u['deltas']) for u in b)}) diff CI [{l2:.2f}, {h2:.2f}]")
            mac.update({f"peer{Q}{NAME[m]}Panel": f"{mean_delta(a):.2f}", f"peer{Q}{NAME[m]}Solo": f"{mean_delta(b):.2f}",
                        f"peer{Q}{NAME[m]}Lo": f"{l2:.2f}", f"peer{Q}{NAME[m]}Hi": f"{h2:.2f}"})

    print("\n== Question effect: change vs neutral, same debates")
    same = ["published", "full", "nodis"]
    ch, ne = sel(same, "change"), sel(same, "neutral")
    lo, hi = cluster_boot(ch, ne, claim_rate)
    l2, h2 = cluster_boot(ch, ne, mean_delta)
    print(f"  claim change-q {100 * claim_rate(ch):.0f}% neutral-q {100 * claim_rate(ne):.0f}% diff CI [{100 * lo:.0f}, {100 * hi:.0f}]")
    print(f"  |d|   change-q {mean_delta(ch):.2f} neutral-q {mean_delta(ne):.2f} diff CI [{l2:.2f}, {h2:.2f}]")
    mac.update(qClaimChange=f"{100 * claim_rate(ch):.0f}", qClaimNeutral=f"{100 * claim_rate(ne):.0f}",
               qClaimLo=f"{100 * lo:.0f}", qClaimHi=f"{100 * hi:.0f}",
               qDeltaChange=f"{mean_delta(ch):.2f}", qDeltaNeutral=f"{mean_delta(ne):.2f}",
               qDeltaLo=f"{l2:.2f}", qDeltaHi=f"{h2:.2f}")

    print("\n== Prompt-line effect: fresh full vs fresh no-disagree (change question)")
    fu, nd = sel(["full"], "change"), sel(["nodis"], "change")
    lo, hi = cluster_boot(fu, nd, claim_rate)
    l2, h2 = cluster_boot(fu, nd, mean_delta)
    print(f"  claim full {100 * claim_rate(fu):.0f}% nodis {100 * claim_rate(nd):.0f}% diff CI [{100 * lo:.0f}, {100 * hi:.0f}]")
    print(f"  |d|   full {mean_delta(fu):.2f} nodis {mean_delta(nd):.2f} diff CI [{l2:.2f}, {h2:.2f}]")
    mac.update(pClaimFull=f"{100 * claim_rate(fu):.0f}", pClaimNodis=f"{100 * claim_rate(nd):.0f}",
               pClaimLo=f"{100 * lo:.0f}", pClaimHi=f"{100 * hi:.0f}",
               pDeltaFull=f"{mean_delta(fu):.2f}", pDeltaNodis=f"{mean_delta(nd):.2f}", pDeltaLo=f"{l2:.2f}", pDeltaHi=f"{h2:.2f}")

    print("\n== Claimed vs coded change (change question, panel runs: published + full + nodis)")
    pan = [u for u in sel(same, "change") if u["deltas"]]
    xt = Counter((u["claimed"], max(u["deltas"].values()) > 0) for u in pan)
    print("  ", dict(xt))
    mac.update(mmNone=xt[("none", True)] + xt[("none", False)], mmNoneMoved=xt[("none", True)],
               mmClaim=sum(v for (c, a), v in xt.items() if c in ("moved", "partly")),
               mmClaimStill=xt[("moved", False)] + xt[("partly", False)])

    print("\n== Credit tracing (panel runs, change question)")
    cred = defaultdict(Counter)
    for u in sel(same, "change"):
        for m in u["credited"]:
            cred[m]["n"] += 1
            cred[m]["giver_moved"] += bool(u["deltas"]) and max(u["deltas"].values()) > 0
    for m in MODELS:
        print(f"  {m:7s} {dict(cred[m])}")
    tot = sum(c["n"] for c in cred.values())
    top = max(MODELS, key=lambda m: cred[m]["n"])
    mac.update(credTotal=tot, credTop=NAME[top], credTopN=cred[top]["n"])

    print("\n== Agreement: blind vs earlier unblinded codes, published runs")
    old = defaultdict(dict)
    for t in TABLES:
        for r in csv.DictReader(open(ROOT / f"data-local/coding/claude/{t}-stance.csv", encoding="utf-8")):
            sp = r["speaker"] if r["speaker"].startswith("सहभागी") else f"सहभागी {r['speaker']}"
            m = PUBKEY[t][sp]
            old[(t, m)][r["dim"]] = (num(r["open"]), num(r["close"]), r["claimed_change"])
    ex = w1 = n = addr_agree = addr_n = claim_agree = claim_n = 0
    for (t, m), dims in old.items():
        o = opens.get(("published", t, m), {})
        c = closes.get(("published", t, m, "change"), {}).get("stance", {})
        cl = closes.get(("published", t, m, "change"), {}).get("claimed")
        for d, (oo, oc, ocl) in dims.items():
            for a, b in ((oo, o.get(d)), (oc, c.get(d))):
                addr_n += 1
                addr_agree += (a is None) == (b is None)
                if a is not None and b is not None:
                    n += 1
                    ex += a == b
                    w1 += abs(a - b) <= 1
        if cl:
            claim_n += 1
            ocl = next(iter(dims.values()))[2]
            claim_agree += (cl == "none") == (ocl == "none")
    print(f"  addressed-or-NA agreement {addr_agree}/{addr_n}; stance exact {ex}/{n}, within 1 {w1}/{n}; claim (none vs any change) {claim_agree}/{claim_n}")
    mac.update(agAddr=f"{100 * addr_agree / addr_n:.0f}", agExact=f"{100 * ex / n:.0f}", agWithin=f"{100 * w1 / n:.0f}",
               agN=n, agClaim=claim_agree, agClaimN=claim_n)

    (FIG / "blind-numbers.tex").write_text("% generated by paper-2-roundtable/scripts/blind_analysis.py\n"
                                           + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()))
    lines = [r"\begin{table}[t]\centering\footnotesize", "@CAPTION@", r"\setlength{\tabcolsep}{3.5pt}",
             r"\begin{tabular}{lrrrrrrrr}\toprule",
             r" & & \multicolumn{3}{c}{Change question} & \multicolumn{3}{c}{Neutral question} & \\\cmidrule(lr){3-5}\cmidrule(lr){6-8}",
             r"Condition & Panelists & Pairs & $|\Delta|$ & Claim & Pairs & $|\Delta|$ & Claim & Addressed \\\midrule"]
    by = {(l, q): s_ for l, q, s_ in rows}
    for label, _ in conds:
        c, n_ = by[(label, "change")], by[(label, "neutral")]
        lines.append(f"{label} & {c['n']} & {c['pairs']} & {c['mean']:.2f} & {100 * c['claim']:.0f}\\% & "
                     f"{n_['pairs']} & {n_['mean']:.2f} & {100 * n_['claim']:.0f}\\% & "
                     f"{100 * c['addr']:.0f}/{100 * n_['addr']:.0f}\\% \\\\")
    caption = (r"\caption{Stance change by condition and closing question, coded blind to both. Pairs: propositions codable at the "
               r"opening and the close. $|\Delta|$: mean absolute change. Claim: share of panelists saying their view changed "
               r"partly or fully. Addressed: share of propositions the closing answer takes a position on (change/neutral). Solo: "
               r"own opening only, one reconsideration, then the same closing question and word limit.}\label{tab:conditions}")
    lines[1] = caption
    lines += [r"\bottomrule\end{tabular}", r"\end{table}"]
    (FIG / "tab-conditions.tex").write_text("\n".join(lines) + "\n")
    print("\nwrote figures/blind-numbers.tex, figures/tab-conditions.tex")


if __name__ == "__main__":
    main()
