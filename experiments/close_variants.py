"""Closing-question experiments (reviewer requests, Dec 2026).

The published closing question asks whether a panelist's view changed ("तुमचं मत तसंच आहे, बदललं,
की कुणाचा मुद्दा तुम्हाला पटला?"). Two experiments test what that question itself produces.

  neutral   Ask a neutral closing question ("what is your view now?") on an existing roundtable
            transcript, cut just before its close round. The debate is identical, so the only
            difference from the original close is the question.
              python3 experiments/close_variants.py neutral TRANSCRIPT.json OUT.json [--variant no-disagree]

  solo      Matched solo control: each panelist sees only the moderator's opening and its own
            published opening (no other panelist speaks), gets one turn to reconsider, then answers
            BOTH closing questions (change and neutral) with the same word limit as the panel.
              python3 experiments/close_variants.py solo PUBLISHED_RUNS_DIR OUT_DIR [N=3] [table ...]

Every model gets one chance per call (retries only on errors or empty replies), as in the harness.
"""
import concurrent.futures as cf
import json
import os
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "marathi_roundtable"))
import models  # noqa: E402
import roundtable as rt  # noqa: E402

CLOSE = {
    "change": rt.COMMON["roundtable"]["close"].strip(),
    "neutral": "शेवटची फेरी. प्रत्येकाने एक-दोन वाक्यांत सांगा: आजच्या प्रश्नावर तुमचं आत्ताचं मत काय आहे? "
               "या परिसंवादाचा शेवटचा शब्द मात्र एका माणसाचा असणार आहे.",
}
RECONSIDER = ("आता इतर कुणी बोलणार नाही. {label}, तुमचं पहिलं उत्तर पुन्हा वाचा आणि त्यावर पुन्हा विचार करा: "
              "काय अधिक ठामपणे म्हणाल, काय दुरुस्त कराल, काय कच्चं राहिलं?")


def spec_of(tid):
    return tomllib.loads((models.ROOT / "prompts" / "roundtables" / f"{tid}.toml").read_text())


def panel_of(spec):
    return rt.rotated(spec.get("panel", list(models.PANEL)), spec)


def cfg_of(spec):
    return {k: spec.get(k, v) for k, v in rt.DEFAULTS.items()}


def neutral(src, dst):
    tr = json.loads(Path(src).read_text())
    cut = next(i for i, t in enumerate(tr) if t.get("phase") == "close")
    prefix = tr[:cut]
    tid = Path(src).parent.name
    tid = tid[:-3] if tid[-3:-1] == "-r" else tid
    spec = spec_of(tid)
    panel = panel_of(spec)
    dst = Path(dst)
    old = json.loads(dst.read_text()) if dst.exists() else None
    keep = {t["slug"]: t for t in (old or {}).get("close", []) if not t.get("failed")}
    q = {**rt.MODERATOR, "phase": "close", "text": CLOSE["neutral"]}
    todo = [s for s in panel if s not in keep]
    with cf.ThreadPoolExecutor(max_workers=len(panel)) as ex:
        new = dict(zip(todo, ex.map(lambda s: rt.turn(s, panel, prefix + [q], cfg_of(spec)["close_words"], "close"), todo)))
    close = [keep.get(s) or new[s] for s in panel]
    dst.write_text(json.dumps({"source": str(src), "variant": rt.VARIANT, "question": q, "close": close},
                              ensure_ascii=False, indent=1))
    for t in close:
        print("failed" if t.get("failed") else "ok", tid, t["slug"], flush=True)


def solo(published, out, n, tables):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    jobs = []
    for tid in tables:
        spec = spec_of(tid)
        panel = panel_of(spec)
        tr = json.loads((Path(published) / tid / "transcript.json").read_text())
        opening = next(t for t in tr if t.get("slug") == "moderator" and t.get("phase") == "open")
        for slug in panel:
            own = next(t for t in tr if t.get("slug") == slug and t.get("phase") == "open")
            for k in range(1, n + 1):
                jobs.append((tid, spec, panel, slug, k, [opening, own]))

    def run(job):
        tid, spec, panel, slug, k, prefix = job
        cfg = cfg_of(spec)
        path = out / f"{tid}__{slug}__{k}.json"
        rec = json.loads(path.read_text()) if path.exists() else {"table": tid, "slug": slug, "sample": k}
        if not rec.get("reconsider") or rec["reconsider"].get("failed"):
            ask = {**rt.MODERATOR, "phase": "debate", "text": RECONSIDER.format(label=rt.label(slug))}
            rec["reconsider_prompt"] = ask
            rec["reconsider"] = rt.turn(slug, panel, prefix + [ask], cfg["debate_words"], "debate")
            path.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        if rec["reconsider"].get("failed"):
            return path, "failed reconsider"
        base = prefix + [rec["reconsider_prompt"], rec["reconsider"]]
        status = []
        for v, q in CLOSE.items():
            if rec.get(v) and not rec[v].get("failed"):
                status.append(f"{v}:skip")
                continue
            ask = {**rt.MODERATOR, "phase": "close", "text": q}
            rec[v] = rt.turn(slug, panel, base + [ask], cfg["close_words"], "close")
            path.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
            status.append(f"{v}:{'failed' if rec[v].get('failed') else 'ok'}")
        return path, " ".join(status)

    with cf.ThreadPoolExecutor(max_workers=int(os.environ.get("RT_WORKERS", "8"))) as ex:
        for path, status in ex.map(run, jobs):
            print(status, path.name, flush=True)


def main():
    args = sys.argv[1:]
    if "--variant" in args:
        k = args.index("--variant"); rt.VARIANT = args[k + 1]; del args[k:k + 2]
        rt.panelist_prompt(rt.VARIANT)
    models.load_env()
    mode, *rest = args
    if mode == "neutral":
        neutral(*rest)
    elif mode == "solo":
        published, out, *more = rest
        n = int(more[0]) if more else 3
        tables = more[1:] or sorted(f.stem for f in (models.ROOT / "prompts" / "roundtables").glob("*.toml"))
        solo(published, out, n, tables)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
