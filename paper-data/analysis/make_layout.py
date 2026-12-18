"""Build the working layout the analysis scripts expect from the released paper-data/ folder.

The scripts were written against the authors' working folders; this recreates those paths (as copies) in a
fresh directory, so the released scripts run unchanged:
  python3 paper-data/analysis/make_layout.py /tmp/rt-work
  RT_ROOT=/tmp/rt-work python3 paper-data/analysis/blind_analysis.py
or run everything and compare with the released outputs: sh paper-data/analysis/reproduce.sh
"""
import shutil
import sys
from pathlib import Path

PD = Path(__file__).resolve().parents[1]
TABLES = ["01-kaamavina", "02-mi-ka-lihu", "03-kalalay-ka", "04-vel-kunasathi", "05-heva"]


def cp(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, dst)


def main(work):
    W = Path(work)
    if W.exists():
        shutil.rmtree(W)
    D, T, C = W / "data-local", PD / "transcripts", PD / "coding"
    E = D / "roundtable-exp"
    for t in TABLES:
        cp(T / "published" / f"{t}.json", W / "published" / t / "transcript.json")
        cp(PD / "prompts/roundtables" / f"{t}.toml", W / "ank/prompts/roundtables" / f"{t}.toml")
        cp(T / "published" / f"{t}.json", W / "ank/runs/roundtables" / t / "transcript.json")
        cp(C / "turn-codes/llm" / f"{t}.csv", D / "coding/claude" / f"{t}.csv")
        cp(C / "stance-unblinded-llm" / f"{t}.csv", D / "coding/claude" / f"{t}-stance.csv")
        for kind in ("items.jsonl", "codes.jsonl", "props.json"):
            cp(C / "stance-blind-llm" / f"{t}-{kind}", D / "coding/blind" / f"{t}-{kind}")
    for cond in ("full-rerun", "no-disagree"):
        for f in sorted((T / cond).glob("*.json")):
            cp(f, E / cond / f.stem / "transcript.json")
    for sub in ("published", "full-rerun", "no-disagree"):
        for f in sorted((T / "neutral-close" / sub).glob("*.json")):
            cp(f, E / "neutral-close" / sub / f.name)
    for sub in ("solo", "open-resample"):
        for f in sorted((T / sub).glob("*.json")):
            cp(f, E / sub / f.name)
    cp(C / "masks/no-disagree-letters.json", E / "no-disagree-mask-key.json")
    cp(C / "masks/published-letters.json", D / "roundtable-key.json")
    cp(C / "stance-blind-llm/key.json", D / "coding/blind/key.json")
    cp(C / "stance-unblinded-llm/open-resample.csv", D / "coding/claude/baseline_stance.csv")
    cp(C / "stance-unblinded-llm/no-disagree.csv", D / "coding/claude/nodisagree_stance.csv")
    for n in ("1", "2"):
        cp(C / f"turn-codes/human/04-vel-kunasathi-coder{n}.csv", D / f"coding/human/04-vel-kunasathi-coder{n}.csv")
    for x in ("A", "B"):
        cp(C / f"stance-human/coder{x}.txt", D / f"coding/human-stance/coder{x}.txt")
    (W / "paper-2-roundtable/figures").mkdir(parents=True, exist_ok=True)
    print("layout ready:", W)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "rt-work")
