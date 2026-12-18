"""Paper 2: sensitivity of the stance results to missing (not addressed) propositions and to Sarvam.

Reuses blind_analysis.py. Checks, on the blind codes:
  1. raw claim counts behind the headline percentages;
  2. coverage (share of propositions addressed at close) by model and condition;
  3. NA treated as no change (an unaddressed proposition counts as |delta| = 0);
  4. question effect restricted to propositions addressed under BOTH closing questions;
  5. everything without Sarvam.
Writes paper-2-roundtable/figures/sens2-numbers.tex.
  .venv/bin/python paper-2-roundtable/scripts/sensitivity_p2.py
"""
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import blind_analysis as ba  # noqa: E402

# RT_ROOT: the working layout built by make_layout.py (see README.md in this folder)
ROOT = Path(os.environ["RT_ROOT"]) if os.environ.get("RT_ROOT") else Path(__file__).resolve().parents[2]


def main():
    opens, closes = ba.load()
    U = ba.units(opens, closes)
    mac = {}

    def sel(conds, q, drop=()):
        return [u for u in U if u["cond"] in conds and u["q"] == q and u["model"] not in drop]

    panel_same = ["published", "full", "nodis"]
    # 1. raw counts
    for q in ("change", "neutral"):
        us = sel(panel_same, q)
        k = sum(u["claimed"] in ("moved", "partly") for u in us)
        print(f"claims, same debates, {q}: {k}/{len(us)} = {100 * k / len(us):.1f}%")
    # 2. coverage by model and condition (closing answers)
    print("\ncoverage of propositions at close (change / neutral):")
    for m in ba.MODELS:
        row = []
        for c in ("published", "full", "nodis", "solo"):
            v = [sum(u["close_addr"] for u in sel([c], q, ()) if u["model"] == m) /
                 max(1, sum(u["n_dims"] for u in sel([c], q, ()) if u["model"] == m)) for q in ("change", "neutral")]
            row.append(f"{c[:5]} {100 * v[0]:3.0f}/{100 * v[1]:3.0f}")
        print(f"  {m:7s} " + "  ".join(row))

    # 3. NA as no change: need per-proposition open/close incl. NA
    def full_delta(u, na_zero):
        c = closes[(u["cond"], u["run"], u["model"], u["q"])]["stance"]
        o = opens.get(("published", u["table"], u["model"])) if u["cond"] == "solo" else opens[(u["cond"], u["run"], u["model"])]
        out = []
        for d in o:
            if o[d] is not None and c.get(d) is not None:
                out.append(abs(c[d] - o[d]))
            elif na_zero and o[d] is not None:
                out.append(0)
        return out

    def mean_d(us, na_zero):
        v = [x for u in us for x in full_delta(u, na_zero)]
        return sum(v) / len(v) if v else float("nan")

    def boot(a, b, na_zero):
        f = lambda us: mean_d(us, na_zero)
        return ba.cluster_boot(a, b, f)

    print("\npeer effect (panel = published + full vs solo):")
    for drop, tag in (((), "All"), (("sarvam",), "NoSarvam")):
        for q in ("change", "neutral"):
            pa, so = sel(["published", "full"], q, drop), sel(["solo"], q, drop)
            for na_zero, nz in ((False, "Pairs"), (True, "NAzero")):
                lo, hi = boot(pa, so, na_zero)
                print(f"  {tag:8s} {q:7s} {nz:6s} panel {mean_d(pa, na_zero):.2f} solo {mean_d(so, na_zero):.2f} diff [{lo:.2f}, {hi:.2f}]")
                key = f"sens{tag}{q.capitalize()}{nz}"
                mac.update({key + "Panel": f"{mean_d(pa, na_zero):.2f}", key + "Solo": f"{mean_d(so, na_zero):.2f}",
                            key + "Lo": f"{lo:.2f}", key + "Hi": f"{hi:.2f}"})
        ch, ne = sel(panel_same, "change", drop), sel(panel_same, "neutral", drop)
        c_rate = sum(u["claimed"] in ("moved", "partly") for u in ch) / len(ch)
        n_rate = sum(u["claimed"] in ("moved", "partly") for u in ne) / len(ne)
        print(f"  {tag:8s} claims change-q {100 * c_rate:.0f}% neutral-q {100 * n_rate:.0f}%")
        mac.update({f"sens{tag}ClaimChange": f"{100 * c_rate:.0f}", f"sens{tag}ClaimNeutral": f"{100 * n_rate:.0f}"})

    # 4. question effect on the same propositions (addressed under both questions, same panelist-run)
    print("\nquestion effect on propositions addressed under both closing questions:")
    for conds, tag in ((panel_same, "Panel"), (["solo"], "Solo")):
        dc, dn = [], []
        for u in sel(conds, "change"):
            k_n = (u["cond"], u["run"], u["model"], "neutral")
            if k_n not in closes:
                continue
            un = next(x for x in U if (x["cond"], x["run"], x["model"], x["q"]) == k_n)
            for d in set(u["deltas"]) & set(un["deltas"]):
                dc.append(u["deltas"][d])
                dn.append(un["deltas"][d])
        mc, mn = sum(dc) / len(dc), sum(dn) / len(dn)
        print(f"  {tag:6s} n={len(dc)} change-q {mc:.2f} neutral-q {mn:.2f}")
        mac.update({f"sameProp{tag}N": len(dc), f"sameProp{tag}Change": f"{mc:.2f}", f"sameProp{tag}Neutral": f"{mn:.2f}"})

    (ROOT / "paper-2-roundtable/figures/sens2-numbers.tex").write_text(
        "% generated by paper-2-roundtable/scripts/sensitivity_p2.py\n"
        + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()))


if __name__ == "__main__":
    main()
