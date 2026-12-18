"""Roundtable flow with fake models.  Run: python3 -m unittest discover -s marathi_roundtable/tests"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import roundtable as rt  # noqa: E402

PANEL = ["gpt", "gemini", "claude", "sarvam", "glm"]
CFG = dict(rt.DEFAULTS)


class Parsing(unittest.TestCase):
    def test_handoff_stripped_and_resolved(self):
        text, to = rt.split_handoff("मला वाटतं उलट.\nपुढे: Gemini 4 Argon", PANEL)
        self.assertEqual((text, to), ("मला वाटतं उलट.", "gemini"))
        self.assertEqual(rt.split_handoff("काही.\n**पुढे: सर्वम**", PANEL)[1], "sarvam")
        self.assertEqual(rt.split_handoff("पुढे काय होईल कुणास ठाऊक.", PANEL)[1], None)  # not a marker line
        self.assertEqual(rt.split_handoff("x\nपुढे: कुणीतरी", PANEL), ("x", None))  # unknown name: stripped, ignored
        self.assertEqual(rt.split_handoff("(पुढे: GLM 5.3)", PANEL), ("", "glm"))  # bracketed, and nothing else said

    def test_rotation_gives_each_roundtable_a_new_first_speaker(self):
        firsts = [rt.rotated(PANEL, {"id": f"0{i}-x"})[0] for i in range(1, 6)]
        self.assertEqual(sorted(firsts), sorted(PANEL))

    def test_render_skips_failed_turns(self):
        tr = [{"speaker": "A", "text": "हो"}, {"speaker": "B", "text": "[FAILED] x", "failed": True}]
        self.assertEqual(rt.render(tr), "A: हो")

    def test_allowed_forces_minimum(self):
        counts = {"gpt": 4, "gemini": 3, "claude": 2, "sarvam": 1, "glm": 0}
        self.assertEqual(rt.allowed(counts, "gemini", 3, 2, 4), ["sarvam", "glm"])
        self.assertEqual(rt.allowed(counts, "glm", 10, 2, 4), ["gemini", "claude", "sarvam"])


class FakeModels:
    """Panelists hand off to the next model in a fixed cycle every other turn; moderator answers
    JSON (sometimes junk); `broken` slugs always fail."""

    def __init__(self, broken=()):
        self.n = 0
        self.broken = set(broken)
        self.moderator_calls = 0

    def complete(self, slug, system, user, max_tokens=0):
        if "सूत्रसंचालक" in system.split("\n")[0]:
            self.moderator_calls += 1
            if self.moderator_calls % 3 == 0:
                return "माफ करा, JSON नाही", {"slug": "claude"}
            name = user.split("आता बोलू शकतात: ")[1].split(".")[0].split(", ")[-1]
            return json.dumps({"next": name, "say": "दोघं समोरासमोर या."}, ensure_ascii=False), {"slug": "claude"}
        if slug in self.broken:
            raise RuntimeError(f"{slug}: down")
        self.n += 1
        nxt = PANEL[(PANEL.index(slug) + 2) % 5]
        tail = f"\nपुढे: {rt.label(nxt)}" if self.n % 2 else ""
        return f"{slug} बोलतो {self.n}{tail}", {"slug": slug}


class Debate(unittest.TestCase):
    def run_debate(self, broken=()):
        fake = FakeModels(broken)
        tr = [{**rt.MODERATOR, "phase": "open", "text": "प्रश्न"}]
        tr += [{"speaker": rt.label(s), "slug": s, "phase": "open", "text": "मत"} for s in PANEL]
        with mock.patch.object(rt.models, "complete", fake.complete), mock.patch("builtins.print"):
            rt.debate(tr, PANEL, CFG, lambda: None)
        return tr

    def test_constraints_hold(self):
        tr = self.run_debate()
        turns = [t for t in tr if t["phase"] == "debate" and t["slug"] != "moderator"]
        self.assertEqual(len(turns), CFG["debate_turns"])
        counts = rt.debate_counts(tr, PANEL)
        self.assertTrue(all(CFG["min_turns"] <= c <= CFG["max_turns"] for c in counts.values()), counts)
        for a, b in zip(turns, turns[1:]):
            self.assertNotEqual(a["slug"], b["slug"])
        self.assertTrue(any(t["picked_by"] == "handoff" for t in turns))
        self.assertTrue(all("पुढे:" not in t["text"] for t in turns))
        chain = 0
        for t in turns:
            chain = chain + 1 if t["picked_by"] == "handoff" else 0
            self.assertLessEqual(chain, 2)
        # the moderator opens the debate
        first = next(t for t in tr if t["phase"] == "debate")
        self.assertEqual(first["slug"], "moderator")

    def test_broken_model_is_dropped_not_looped(self):
        tr = self.run_debate(broken={"sarvam"})
        failed = [t for t in tr if t.get("failed")]
        self.assertEqual({t["slug"] for t in failed}, {"sarvam"})
        self.assertLessEqual(len(failed), 2)
        self.assertNotIn("FAILED", rt.render(tr))

    def test_resume_continues_count(self):
        tr = self.run_debate()
        before = len(tr)
        with mock.patch.object(rt.models, "complete", FakeModels().complete), mock.patch("builtins.print"):
            rt.debate(tr, PANEL, CFG, lambda: None)
        self.assertEqual(len(tr), before)


if __name__ == "__main__":
    unittest.main()


class Wrap(unittest.TestCase):
    def test_wrap_is_a_moderator_turn_from_the_whole_transcript(self):
        seen = {}

        def fake(slug, system, user, max_tokens=0):
            seen["slug"], seen["user"] = slug, user
            return "समारोपाचा परिच्छेद.", {"seconds": 0}

        orig = rt.models.complete
        rt.models.complete = fake
        try:
            tr = [{"speaker": "GPT-6 Astra", "slug": "gpt", "phase": "close", "text": "माझं मत तसंच."}]
            t = rt.wrap(tr, PANEL, dict(CFG, angles=["पैलू"]))
        finally:
            rt.models.complete = orig
        self.assertEqual((t["slug"], t["phase"], t["text"]), ("moderator", "wrap", "समारोपाचा परिच्छेद."))
        self.assertEqual(seen["slug"], rt.MODERATOR_SLUG)
        self.assertIn("माझं मत तसंच.", seen["user"])
