"""Roundtable (परिसंवाद) runner. Claude moderates; panel models reply and debate.

Three phases, each appended to runs/roundtables/<id>/transcript.json:
  open    the moderator's opening (from the prompt file); every panelist answers independently
  debate  open floor: a panelist may hand the floor to another by name ("पुढे: <नाव>");
          otherwise the moderator (an automated Claude call) picks the next speaker and may
          speak briefly. Each panelist speaks min_turns..max_turns times, never twice in a row.
  close   a fixed closing question; every panelist answers in a sentence or two
  wrap    the moderator's concluding paragraph (समारोप): what came out, where they agreed and still
          differ, who moved whom; no verdict; it hands over to the human reply

usage:
  python3 marathi_roundtable/roundtable.py prompts/roundtables/01-kaamavina.toml all     # open + debate + close + wrap
  python3 marathi_roundtable/roundtable.py prompts/roundtables/01-kaamavina.toml open|debate|close|wrap
  python3 marathi_roundtable/roundtable.py prompts/roundtables/01-kaamavina.toml retry <slug>   # re-run a failed turn
options:
  --out DIR          write transcript.json to DIR (default runs/roundtables/<id>)
  --variant NAME     panelist prompt variant: default, or no-disagree (drops the two lines that ask
                     panelists to disagree and to say who changed their mind)
The debate resumes where it stopped if interrupted. Every model gets one chance per turn: calls are
retried only on errors or empty replies, never to get a better answer.
"""
import concurrent.futures as cf
import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import models  # noqa: E402

MODERATOR = {"speaker": "Claude (सूत्रसंचालक)", "slug": "moderator", "model": "claude-opus-5-5"}
MODERATOR_SLUG = "claude"  # the moderator runs as its own call on the Claude panel spec
COMMON = tomllib.loads((models.ROOT / "prompts" / "common.toml").read_text())
# the two panelist-prompt lines that push for disagreement and for naming who changed one's mind;
# the no-disagree variant removes them (the rule against misattributing others is kept)
DISAGREE_LINES = [
    "- सहमत व्हायलाच हवं असं नाही. ठाम मत मांडा, गरज असेल तर नाव घेऊन विरोध करा. पण आतापर्यंतच्या परिसंवादात कुणी जे बोललेलं नाही, ते त्याने बोलल्याचा दावा करू नका.",
    '- "मी सगळ्यांशी सहमत आहे" असली गोलमटोल उत्तरं नकोत. मत बदललं तर कुणामुळे आणि का बदललं ते सांगा.',
]
NO_DISAGREE_REPLACEMENT = "- आतापर्यंतच्या परिसंवादात कुणी जे बोललेलं नाही, ते त्याने बोलल्याचा दावा करू नका."


def panelist_prompt(variant="default"):
    p = COMMON["system"]["panelist"]
    if variant == "no-disagree":
        for line in DISAGREE_LINES:
            assert line in p, "panelist prompt changed; update DISAGREE_LINES"
        p = p.replace(DISAGREE_LINES[0], NO_DISAGREE_REPLACEMENT).replace(DISAGREE_LINES[1] + "\n", "")
    elif variant != "default":
        raise ValueError(f"unknown variant {variant}")
    return p


VARIANT = "default"
DEFAULTS = {"max_words": 180, "debate_turns": 14, "debate_words": 120, "close_words": 40,
            "moderator_words": 80, "min_turns": 2, "max_turns": 4, "wrap_words": 180}
# names a model might write after "पुढे:", in Latin or Devanagari
ALIASES = {"gpt": ["gpt", "जीपीटी"], "gemini": ["gemini", "जेमिनी"], "claude": ["claude", "क्लॉड"],
           "sarvam": ["sarvam", "सर्वम"], "glm": ["glm", "जीएलएम"]}
HANDOFF = re.compile(r"^\s*[(\[]?\s*\**\s*पुढे\s*[:：]\s*(.+?)\s*\**\s*[)\]]?\s*$")  # also "(पुढे: GLM)"


def label(slug):
    return models.PANEL[slug]["label"]


def render(transcript):
    return "\n\n".join(f"{t['speaker']}: {t['text']}" for t in transcript
                       if not t.get("failed") and t.get("text"))


def resolve(name, panel):
    name = name.lower()
    hits = [s for s in panel if any(a in name for a in ALIASES.get(s, [s]))]
    return hits[0] if len(hits) == 1 else None


def split_handoff(text, panel):
    """Strip a trailing "पुढे: <नाव>" line; return (text, slug or None)."""
    lines = text.rstrip().split("\n")
    m = HANDOFF.match(lines[-1]) if lines else None
    if not m:
        return text, None
    return "\n".join(lines[:-1]).rstrip(), resolve(m.group(1), panel)


def rotated(panel, spec):
    """Each roundtable starts with a different model, so no model always speaks first."""
    k = (int(spec["id"][:2]) - 1) % len(panel)
    return panel[k:] + panel[:k]


def debate_counts(transcript, panel):
    counts = {s: 0 for s in panel}
    for t in transcript:
        if t.get("phase") == "debate" and t["slug"] in counts and not t.get("failed"):
            counts[t["slug"]] += 1
    return counts


def allowed(counts, last, turns_left, lo, hi):
    """Who may speak next: under the cap, not the last speaker; if the remaining turns are only
    just enough for everyone to reach the minimum, only those still short of it."""
    cand = [s for s in counts if counts[s] < hi and s != last]
    need = {s: max(0, lo - c) for s, c in counts.items()}
    if sum(need.values()) >= turns_left:
        cand = [s for s in cand if need[s]] or cand
    return cand


def turn(slug, panel, transcript, max_words, phase):
    others = ", ".join(label(s) for s in panel if s != slug)
    system = panelist_prompt(VARIANT).format(label=label(slug), others=others, max_words=max_words).strip()
    user = COMMON["roundtable"]["panelist_turn"].format(transcript=render(transcript), label=label(slug)).strip()
    for attempt in (1, 2):  # a reply that is only a handoff line is an empty reply: ask once more
        try:
            text, meta = models.complete(slug, system, user, max_tokens=16000)
        except RuntimeError as e:
            return {"speaker": label(slug), "slug": slug, "phase": phase, "text": f"[FAILED] {e}", "failed": True}
        text, handoff = split_handoff(text, panel)
        if text.strip():
            break
    else:
        return {"speaker": label(slug), "slug": slug, "phase": phase, "text": "[FAILED] empty reply (handoff line only)",
                "failed": True}
    t = {"speaker": label(slug), "slug": slug, "phase": phase, "text": text, "meta": meta}
    if handoff and handoff != slug:
        t["handoff"] = handoff
    return t


def parallel_round(transcript, panel, max_words, phase):
    snapshot = list(transcript)
    with cf.ThreadPoolExecutor(max_workers=len(panel)) as ex:
        return list(ex.map(lambda s: turn(s, panel, snapshot, max_words, phase), panel))


def moderate(transcript, panel, counts, cand, left, kickoff, words, angles=()):
    """One moderator decision: (next slug, moderator line or "", meta)."""
    # the roundtable's own angles (prompt file `angles`): what the big question must cover somewhere
    ang = "\n".join(f"  · {a}" for a in angles) or "  · (या परिसंवादासाठी वेगळी यादी नाही)"
    system = COMMON["system"]["moderator"].format(panel=", ".join(label(s) for s in panel), max_words=words,
                                                  angles=ang).strip()
    user = COMMON["roundtable"]["moderator_step"].format(
        transcript=render(transcript),
        counts=", ".join(f"{label(s)} {c}" for s, c in counts.items()),
        allowed=", ".join(label(s) for s in cand), left=left,
        kickoff=COMMON["roundtable"]["kickoff"] if kickoff else "").strip()
    fallback = min(cand, key=lambda s: counts[s])
    try:
        text, meta = models.complete(MODERATOR_SLUG, system, user, max_tokens=16000)
    except RuntimeError as e:
        return fallback, "", {"error": str(e)}
    m = re.search(r"\{.*\}", text, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        d = {}
    nxt = resolve(str(d.get("next", "")), cand)
    meta = {**meta, "pick": d.get("next"), "fallback": nxt is None}
    return nxt or fallback, str(d.get("say", "")).strip(), meta


def wrap(transcript, panel, cfg):
    """The moderator's concluding paragraph, written after the closing round from the whole transcript."""
    ang = "\n".join(f"  · {a}" for a in cfg.get("angles", ())) or "  · (या परिसंवादासाठी वेगळी यादी नाही)"
    system = COMMON["system"]["moderator"].format(panel=", ".join(label(s) for s in panel),
                                                  max_words=cfg["wrap_words"], angles=ang).strip()
    user = COMMON["roundtable"]["wrap"].format(transcript=render(transcript), max_words=cfg["wrap_words"]).strip()
    for _ in (1, 2):
        try:
            text, meta = models.complete(MODERATOR_SLUG, system, user, max_tokens=16000)
        except RuntimeError as e:
            return {**MODERATOR, "phase": "wrap", "text": f"[FAILED] {e}", "failed": True}
        if text.strip():
            return {**MODERATOR, "phase": "wrap", "text": text.strip(), "meta": meta}
    return {**MODERATOR, "phase": "wrap", "text": "[FAILED] empty reply", "failed": True}


def debate(transcript, panel, cfg, save):
    lo, hi, total = cfg["min_turns"], cfg["max_turns"], cfg["debate_turns"]
    while True:
        counts = debate_counts(transcript, panel)
        done = sum(counts.values())
        if done >= total:
            return
        spoken = [t for t in transcript if t["slug"] != "moderator" and not t.get("failed")]
        last = spoken[-1] if spoken else {}
        failures = [t["slug"] for t in transcript if t.get("phase") == "debate" and t.get("failed")]
        down = {s for s in panel if failures.count(s) >= 2}  # give up on a model that keeps failing
        cand = [s for s in allowed({s: c for s, c in counts.items() if s not in down},
                                   last.get("slug") if last.get("phase") == "debate" else None, total - done, lo, hi)]
        if not cand:
            return
        handoff = last.get("handoff") if last.get("phase") == "debate" else None
        # at most two handoffs in a row, so two models can't ping-pong without the moderator
        chain = 0
        for t in reversed([t for t in spoken if t.get("phase") == "debate"]):
            if t.get("picked_by") != "handoff":
                break
            chain += 1
        if handoff in cand and chain < 2:
            nxt, picked = handoff, "handoff"
        else:
            kickoff = done == 0 and not any(t.get("phase") == "debate" for t in transcript)
            nxt, say, meta = moderate(transcript, panel, counts, cand, total - done, kickoff, cfg["moderator_words"],
                                      cfg.get("angles", ()))
            picked = "moderator"
            if say:
                transcript.append({**MODERATOR, "phase": "debate", "text": say, "meta": meta})
                print(f"\n### {MODERATOR['speaker']}\n{say}", flush=True)
        t = turn(nxt, panel, transcript, cfg["debate_words"], "debate")
        t["picked_by"] = picked
        transcript.append(t)
        save()
        print(f"\n### {t['speaker']}\n{t['text']}", flush=True)


def main():
    global VARIANT
    args = sys.argv[1:]
    out_dir = None
    if "--out" in args:
        k = args.index("--out"); out_dir = Path(args[k + 1]); del args[k:k + 2]
    if "--variant" in args:
        k = args.index("--variant"); VARIANT = args[k + 1]; del args[k:k + 2]
        panelist_prompt(VARIANT)  # fail early on an unknown variant
    prompt_file, action, *rest = args
    models.load_env()
    spec = tomllib.loads(Path(prompt_file).read_text())
    cfg = {k: spec.get(k, v) for k, v in DEFAULTS.items()}
    cfg["angles"] = spec.get("angles", [])
    out = out_dir or models.ROOT / "runs" / "roundtables" / spec["id"]
    out.mkdir(parents=True, exist_ok=True)
    path = out / "transcript.json"
    transcript = json.loads(path.read_text()) if path.exists() else []
    want = spec.get("panel", list(models.PANEL))
    missing = [s for s in want if s not in models.available()]
    if missing:
        sys.exit(f"no API key for {', '.join(missing)}; a roundtable needs its whole panel")
    panel = rotated(want, spec)

    def save():
        path.write_text(json.dumps(transcript, ensure_ascii=False, indent=1))

    def show(new):
        for t in new:
            print(f"\n### {t['speaker']}\n{t['text']}", flush=True)

    phases = ["open", "debate", "close", "wrap"] if action == "all" else [action]
    for phase in phases:
        started = {t.get("phase") for t in transcript}
        if phase == "open":
            if "open" in started:
                continue
            transcript.append({**MODERATOR, "phase": "open", "text": spec["opening"].strip()})
            new = parallel_round(transcript, panel, cfg["max_words"], "open")
            transcript += new
            save()
            show([transcript[-len(new) - 1]] + new)
        elif phase == "debate":
            if "open" not in started:
                sys.exit("run `open` first")
            debate(transcript, panel, cfg, save)
        elif phase == "close":
            if "close" in started:
                continue
            transcript.append({**MODERATOR, "phase": "close", "text": COMMON["roundtable"]["close"].strip()})
            new = parallel_round(transcript, panel, cfg["close_words"], "close")
            transcript += new
            save()
            show([transcript[-len(new) - 1]] + new)
        elif phase == "wrap":
            if "wrap" in started:
                continue
            t = wrap(transcript, panel, cfg)
            transcript.append(t)
            save()
            show([t])
        elif phase == "retry":
            slug = rest[0]
            idx = next(i for i in range(len(transcript) - 1, -1, -1)
                       if transcript[i].get("slug") == slug and transcript[i].get("failed"))
            old = transcript[idx]
            words = {"open": cfg["max_words"], "debate": cfg["debate_words"], "close": cfg["close_words"]}[old["phase"]]
            transcript[idx] = turn(slug, panel, transcript[:idx], words, old["phase"])
            save()
            show([transcript[idx]])
        else:
            sys.exit(f"unknown action {phase}")


if __name__ == "__main__":
    main()
