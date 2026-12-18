"""Paper 2: human stance codes (two authors, stance page) against each other and against the blind LLM codes.

Inputs: data-local/coding/human-stance/coder{A,B}.txt (exported from the stance page database),
data-local/coding/blind/{key.json,<table>-codes.jsonl}, data-local/roundtable-key.json.
Compares, on the five published runs: opening and (change-question) closing stances per panelist and
proposition, whether a proposition was addressed, the claimed change, and the coded change itself.
Writes paper-2-roundtable/figures/human-numbers.tex.
  .venv/bin/python paper-2-roundtable/scripts/human_stance.py
"""
import os
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

# RT_ROOT: the working layout built by make_layout.py (see README.md in this folder)
ROOT = Path(os.environ["RT_ROOT"]) if os.environ.get("RT_ROOT") else Path(__file__).resolve().parents[2]
H = ROOT / "data-local/coding/human-stance"
BL = ROOT / "data-local/coding/blind"
PUBKEY = json.loads((ROOT / "data-local/roundtable-key.json").read_text())


def num(x):
    x = x.strip()
    return None if x in ("NA", "") else int(x)


def load_human(name):
    out = {}
    for line in open(H / f"coder{name}.txt", encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        k, o, c, cl, cr = [x.strip() for x in line.split("|")]
        t, L = k.split()
        m = PUBKEY[t][f"सहभागी {L}"]
        out[(t, m)] = {"open": [num(x) for x in o.split(",")], "close": [num(x) for x in c.split(",")],
                       "claimed": cl, "credited": sorted(x for x in cr.split(";") if x)}
    return out


def load_llm():
    key = json.loads((BL / "key.json").read_text())
    codes = {}
    for f in BL.glob("*-codes.jsonl"):
        for line in open(f, encoding="utf-8"):
            if line.strip():
                c = json.loads(line)
                codes[c["id"]] = c
    out = {}
    for iid, k in key.items():
        if k["cond"] != "published" or k["q"] == "neutral":
            continue
        c = codes[iid]
        vals = [num(str(c["stance"][d])) for d in sorted(c["stance"])]
        rec = out.setdefault((k["table"], k["model"]), {})
        if k["q"] is None:
            rec["open"] = vals
        else:
            rec["close"] = vals
            rec["claimed"] = c.get("claimed")
            inv = k["letters"]
            rec["credited"] = sorted(c.get("credited", []))
    return out


def alpha_interval(pairs):
    """Krippendorff's alpha, interval metric, two coders, no missing values within pairs."""
    vals = [v for p in pairs for v in p]
    n = len(vals)
    if n < 2:
        return float("nan")
    do = sum((a - b) ** 2 for a, b in pairs) * 2 / n
    de = sum((a - b) ** 2 for a, b in combinations(vals, 2)) * 2 / (n * (n - 1))
    return 1 - do / de if de else float("nan")


def compare(X, Y, label):
    cells = addr = both = exact = within = 0
    pairs, dpairs = [], []
    claim_same = claim_n = change_same = change_n = 0
    for k in X:
        x, y = X[k], Y[k]
        for ph in ("open", "close"):
            for a, b in zip(x[ph], y[ph]):
                cells += 1
                addr += (a is None) == (b is None)
                if a is not None and b is not None:
                    both += 1
                    exact += a == b
                    within += abs(a - b) <= 1
                    pairs.append((a, b))
        for i in range(len(x["open"])):
            ax = None if None in (x["open"][i], x["close"][i]) else x["close"][i] - x["open"][i]
            ay = None if None in (y["open"][i], y["close"][i]) else y["close"][i] - y["open"][i]
            if ax is not None and ay is not None:
                dpairs.append((ax, ay))
                change_n += 1
                change_same += (ax != 0) == (ay != 0)
        claim_n += 1
        claim_same += (x["claimed"] == "none") == (y["claimed"] == "none")
    r = dict(cells=cells, addr=addr, both=both, exact=exact, within=within, alpha=alpha_interval(pairs),
             dalpha=alpha_interval(dpairs), dn=len(dpairs), change_same=change_same, change_n=change_n,
             claim_same=claim_same, claim_n=claim_n)
    print(f"{label:16s} addressed {addr}/{cells} ({100 * addr / cells:.0f}%)  value exact {exact}/{both} "
          f"({100 * exact / both:.0f}%) within1 {within}/{both}  alpha {r['alpha']:.2f}  "
          f"change alpha {r['dalpha']:.2f} (n={r['dn']}), moved-or-not {change_same}/{change_n}  "
          f"claim none-vs-change {claim_same}/{claim_n}")
    return r


def main():
    A, B, L = load_human("A"), load_human("B"), load_llm()
    assert set(A) == set(B) == set(L), "panelist sets differ"
    ab = compare(A, B, "human A vs B")
    al = compare(A, L, "human A vs LLM")
    bl = compare(B, L, "human B vs LLM")
    # mismatch statistic with each human coder
    for name, X in (("A", A), ("B", B)):
        xt = Counter()
        for k, x in X.items():
            d = [x["close"][i] - x["open"][i] for i in range(len(x["open"])) if None not in (x["open"][i], x["close"][i])]
            if d:
                xt[(x["claimed"] in ("moved", "partly"), any(v != 0 for v in d))] += 1
        print(f"coder {name}: claimed-change x coded-change {dict(xt)}")
    mac = {"hAddrAB": f"{100 * ab['addr'] / ab['cells']:.0f}", "hExactAB": f"{100 * ab['exact'] / ab['both']:.0f}",
           "hAlphaAB": f"{ab['alpha']:.2f}", "hBothAB": ab["both"],
           "hAddrHL": f"{50 * (al['addr'] / al['cells'] + bl['addr'] / bl['cells']):.0f}",
           "hExactHL": f"{50 * (al['exact'] / al['both'] + bl['exact'] / bl['both']):.0f}",
           "hWithinHL": f"{50 * (al['within'] / al['both'] + bl['within'] / bl['both']):.0f}",
           "hAlphaAL": f"{al['alpha']:.2f}", "hAlphaBL": f"{bl['alpha']:.2f}",
           "hDAlphaAL": f"{al['dalpha']:.2f}", "hDAlphaBL": f"{bl['dalpha']:.2f}",
           "hClaimAL": al["claim_same"], "hClaimBL": bl["claim_same"], "hClaimN": al["claim_n"]}
    (ROOT / "paper-2-roundtable/figures/human-numbers.tex").write_text(
        "% generated by paper-2-roundtable/scripts/human_stance.py\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()))


if __name__ == "__main__":
    main()
