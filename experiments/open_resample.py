"""No-peer baseline: resample each panelist's opening answer with no other panelist in the room.

For every roundtable and panelist, the model gets exactly what it got in the published open round
(the shared panelist prompt and the moderator's opening, nothing else) and answers again, N times.
The spread of stances across these samples is how far a model moves on its own, without peers;
the open-to-close change in a real roundtable is compared against it.

  RT_ENV=/path/to/.env python3 experiments/open_resample.py OUT_DIR [N=3] [table ...]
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


def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    files = sorted((models.ROOT / "prompts" / "roundtables").glob("*.toml"))
    if len(sys.argv) > 3:
        files = [f for f in files if f.stem in sys.argv[3:]]
    models.load_env()
    jobs = []
    for f in files:
        spec = tomllib.loads(f.read_text())
        panel = rt.rotated(spec.get("panel", list(models.PANEL)), spec)
        opening = [{**rt.MODERATOR, "phase": "open", "text": spec["opening"].strip()}]
        words = spec.get("max_words", rt.DEFAULTS["max_words"])
        for slug in panel:
            for k in range(1, n + 1):
                jobs.append((spec["id"], slug, k, panel, opening, words))

    def run(job):
        tid, slug, k, panel, opening, words = job
        path = out / f"{tid}__{slug}__{k}.json"
        if path.exists() and not json.loads(path.read_text()).get("failed"):
            return path, "skip"
        t = rt.turn(slug, panel, opening, words, "open")
        t.update(table=tid, sample=k)
        path.write_text(json.dumps(t, ensure_ascii=False, indent=1))
        return path, "failed" if t.get("failed") else "ok"

    with cf.ThreadPoolExecutor(max_workers=int(os.environ.get("RT_WORKERS", "10"))) as ex:
        for path, status in ex.map(run, jobs):
            print(status, path.name, flush=True)


if __name__ == "__main__":
    main()
