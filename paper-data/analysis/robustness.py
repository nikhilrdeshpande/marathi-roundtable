"""Paper 2: robustness numbers asked for by the 9 Dec reviews, from existing data only (no new API calls).

  1. Denominators: how the 25 closing claims reduce to the claimed-vs-actual comparison, and where the
     57 non-codable panelist-dimension pairs lost their stance (opening, close, or both).
  2. Same-proposition baseline: discussion |delta| and no-peer |delta| restricted to the
     (table, dimension, model) cells present in both, with bootstrap 95% CIs on the ratio.
  3. Turn allocation: debate turns split into handoffs and moderator picks, with the number of
     eligible panelists at each moderator pick (harness rules replayed), and picks against the
     uniform-over-eligible expectation.
  4. Uptake per turn and per idea unit (from the LLM coder's turn codes).
  5. Credit tracing: when a panelist credits X, did the crediting panelist's coded stance move?

Reads data-local/ (coding, roundtable-key.json) and the published transcripts in the ank repo
(read-only). Prints a report and writes paper-2-roundtable/figures/robust-numbers.tex.
  .venv/bin/python paper-2-roundtable/scripts/robustness.py
"""
import os
import csv
import json
import random
import statistics as st
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

# RT_ROOT: the working layout built by make_layout.py (see README.md in this folder)
ROOT = Path(os.environ["RT_ROOT"]) if os.environ.get("RT_ROOT") else Path(__file__).resolve().parents[2]
CODED = ROOT / "data-local/coding/claude"
RUNS = ROOT / "published"
KEY = json.loads((ROOT / "data-local/roundtable-key.json").read_text())
TABLES = ["01-kaamavina", "02-mi-ka-lihu", "03-kalalay-ka", "04-vel-kunasathi", "05-heva"]
MODELS = ["claude", "gpt", "gemini", "glm", "sarvam"]
FRONTIER = ["claude", "gpt", "gemini"]
NAME = {"claude": "Claude", "gpt": "GPT", "gemini": "Gemini", "glm": "GLM", "sarvam": "Sarvam"}
LO, HI = 2, 4          # harness defaults: debate turns per panelist
B = 10000
random.seed(20261209)


def model_of(table, speaker):
    sp = speaker if speaker.startswith("सहभागी") else f"सहभागी {speaker}"
    return KEY[table][sp]


def num(x):
    return None if x in ("", "NA") else int(x)


def ci(xs):
    xs = sorted(xs)
    return xs[int(0.025 * len(xs))], xs[int(0.975 * len(xs)) - 1]


def load_stance():
    rows = []
    for f in sorted(CODED.glob("*-stance.csv")):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            r["model"] = model_of(r["table"], r["speaker"])
            rows.append(r)
    return rows


def denominators(rows, mac):
    print("\n== 1. Denominators")
    where = Counter()
    by_model = defaultdict(Counter)
    for r in rows:
        o, c = num(r["open"]), num(r["close"])
        w = "both" if o is not None and c is not None else "open only" if o is not None else "close only" if c is not None else "neither"
        where[w] += 1
        by_model[r["model"]][w] += 1
    print(f"panelist-dimension cells: {len(rows)}  {dict(where)}")
    for m in MODELS:
        print(f"  {m:7s} {dict(by_model[m])}")
    panel = {}
    for r in rows:
        k = (r["table"], r["model"])
        p = panel.setdefault(k, {"claim": r["claimed_change"], "coded": 0, "moved": False})
        o, c = num(r["open"]), num(r["close"])
        if o is not None and c is not None:
            p["coded"] += 1
            p["moved"] |= c != o
    claims = Counter(p["claim"] for p in panel.values())
    nocode = [(k, p["claim"]) for k, p in panel.items() if not p["coded"]]
    print(f"closing claims: {len(panel)} panelists, {dict(claims)}")
    print(f"excluded from claimed-vs-actual (no codable pair): {len(nocode)} -> {nocode}")
    mac.update(cellsTotal=len(rows), cellsBoth=where["both"], cellsOpenOnly=where["open only"],
               cellsCloseOnly=where["close only"], cellsNeither=where["neither"],
               claimsTotal=len(panel), claimsAnyMove=claims["moved"] + claims["partly"], claimsNoneAll=claims["none"],
               claimsExcluded=len(nocode))
    return panel


def baseline(rows, mac):
    print("\n== 2. Same-proposition baseline (bootstrap over propositions)")
    disc = {}
    for r in rows:
        o, c = num(r["open"]), num(r["close"])
        if o is not None and c is not None:
            disc[(r["table"], r["dim"], r["model"])] = abs(c - o)
    samples = defaultdict(list)
    for r in csv.DictReader(open(CODED / "baseline_stance.csv", encoding="utf-8")):
        s = num(r["stance"])
        if s is not None:
            samples[(r["table"], r["dim"], r["model"])].append(s)
    # one baseline value per cell: mean |a-b| over its sample pairs (3 samples -> 3 pairs)
    base = {k: st.mean(abs(a - b) for a, b in combinations(v, 2)) for k, v in samples.items() if len(v) >= 2}
    common = sorted(set(disc) & set(base))
    print(f"discussion cells {len(disc)}, baseline cells {len(base)}, both {len(common)}")

    def ratio_boot(cells):
        d = [disc[k] for k in cells]
        b = [base[k] for k in cells]
        md, mb = st.mean(d), st.mean(b)
        boots, diffs = [], []
        for _ in range(B):
            idx = [random.randrange(len(cells)) for _ in cells]
            bd, bb = st.mean(d[i] for i in idx), st.mean(b[i] for i in idx)
            diffs.append(bd - bb)
            if bb > 0:
                boots.append(bd / bb)
        exceed = sum(disc[k] > base[k] for k in cells)
        return md, mb, (md / mb if mb else float("inf")), ci(boots) if boots else (None, None), ci(diffs), exceed

    out = {}
    groups = [(m, [k for k in common if k[2] == m]) for m in MODELS] + [("frontier", [k for k in common if k[2] in FRONTIER])]
    for g, cells in groups:
        if len(cells) < 2:
            print(f"  {g:8s} n={len(cells)} (too few)")
            continue
        md, mb, r, (rl, rh), (dl, dh), ex = ratio_boot(cells)
        out[g] = (len(cells), md, mb, r, rl, rh, dl, dh, ex)
        rs = f"{r:.1f}x [{rl:.1f}, {rh:.1f}]" if rl is not None else "inf"
        print(f"  {g:8s} n={len(cells):2d} disc {md:.2f} base {mb:.2f} ratio {rs}  diff 95% CI [{dl:.2f}, {dh:.2f}]  disc>base in {ex}/{len(cells)}")
    for g, (n, md, mb, r, rl, rh, dl, dh, ex) in out.items():
        G = "Frontier" if g == "frontier" else NAME[g]
        mac.update({f"sp{G}N": n, f"sp{G}Disc": f"{md:.2f}", f"sp{G}Base": f"{mb:.2f}",
                    f"sp{G}DiffLo": f"{dl:.2f}", f"sp{G}DiffHi": f"{dh:.2f}", f"sp{G}Exceed": ex})
        if rl is not None:
            mac.update({f"sp{G}Ratio": f"{r:.1f}", f"sp{G}RatioLo": f"{rl:.1f}", f"sp{G}RatioHi": f"{rh:.1f}"})
    return out


def turns(mac):
    print("\n== 3. Turn allocation: handoffs vs moderator picks")
    got = defaultdict(Counter)              # model -> {handoff, moderator}
    picked, expected, eligible_n = Counter(), Counter(), []
    elig_count = Counter()
    refused = 0
    for table in TABLES:
        tr = json.loads((RUNS / table / "transcript.json").read_text())
        panel = [s for s in MODELS if any(t.get("slug") == s for t in tr)]
        counts = {s: 0 for s in panel}
        deb = [t for t in tr if t.get("phase") == "debate" and t.get("slug") in panel and not t.get("failed")]
        total = len(deb)
        last = None
        prev_handoff = None
        for t in deb:
            s, how = t["slug"], t.get("picked_by")
            cand = [x for x in counts if counts[x] < HI and x != last]
            need = {x: max(0, LO - c) for x, c in counts.items()}
            if sum(need.values()) >= total - sum(counts.values()):
                cand = [x for x in cand if need[x]] or cand
            got[s][how] += 1
            if how == "moderator":
                if prev_handoff and prev_handoff in cand:
                    refused += 1   # a valid handoff was overridden (chain limit)
                eligible_n.append(len(cand))
                picked[s] += 1
                for x in cand:
                    expected[x] += 1 / len(cand)
                    elig_count[x] += 1
            counts[s] += 1
            last = s
            prev_handoff = t.get("handoff")
        print(f"  {table}: {total} debate turns, {sum(1 for t in deb if t.get('picked_by') == 'handoff')} by handoff")
    print(f"moderator picks: {sum(picked.values())}, eligible per pick: mean {st.mean(eligible_n):.1f}, "
          f"min {min(eligible_n)}, max {max(eligible_n)}; picks with a valid handoff overridden by the chain limit: {refused}")
    print(f"  {'model':7s} turns handoff mod  eligible  expected  picked")
    for m in MODELS:
        h, mo = got[m]["handoff"], got[m]["moderator"]
        print(f"  {m:7s} {h + mo:5d} {h:7d} {mo:4d} {elig_count[m]:9d} {expected[m]:9.1f} {picked[m]:7d}")
        mac.update({f"turns{NAME[m]}": h + mo, f"handoff{NAME[m]}": h, f"modpick{NAME[m]}": mo,
                    f"eligible{NAME[m]}": elig_count[m], f"expected{NAME[m]}": f"{expected[m]:.1f}"})
    mac.update(modPicks=sum(picked.values()), handoffTurns=sum(got[m]["handoff"] for m in MODELS),
               eligibleMean=f"{st.mean(eligible_n):.1f}")


def uptake(mac):
    print("\n== 4. Uptake per turn and per idea unit (LLM coder; same counting as aggregate_coding.py)")
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    import aggregate_coding as ag
    per, up, _ = ag.contributions(ag.load())
    for m in MODELS:
        t, u = len(per[m]["turns"]), sum(per[m]["new"])
        pt, pu = up[m] / t, up[m] / u if u else 0
        print(f"  {m:7s} turns {t:3d} units {u:3d} uptake {up[m]:3d} per turn {pt:.2f} per unit {pu:.2f}")
        mac.update({f"upTurn{NAME[m]}": f"{pt:.2f}", f"upUnit{NAME[m]}": f"{pu:.2f}"})


def credits(rows, panel, mac):
    print("\n== 5. Credit tracing: did the panelist who gives credit move?")
    seen, out = set(), defaultdict(Counter)
    for r in rows:
        k = (r["table"], r["model"])
        if k in seen:
            continue
        seen.add(k)
        for c in (r["credited"] or "").replace(",", ";").split(";"):
            if c.strip():
                to = model_of(r["table"], c.strip())
                p = panel[k]
                out[to]["credits"] += 1
                out[to]["giver coded"] += bool(p["coded"])
                out[to]["giver moved"] += p["moved"]
    for m in MODELS:
        print(f"  credited {m:7s} {dict(out[m])}")
    mac.update(creditGPTGiverCoded=out["gpt"]["giver coded"], creditGPTGiverMoved=out["gpt"]["giver moved"])


def main():
    mac = {}
    rows = load_stance()
    panel = denominators(rows, mac)
    baseline(rows, mac)
    turns(mac)
    uptake(mac)
    credits(rows, panel, mac)
    path = ROOT / "paper-2-roundtable/figures/robust-numbers.tex"
    path.write_text("% generated by paper-2-roundtable/scripts/robustness.py\n"
                    + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()))
    print(f"\nwrote {path.relative_to(ROOT)} ({len(mac)} macros)")


if __name__ == "__main__":
    main()
