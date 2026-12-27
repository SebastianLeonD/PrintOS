import random
import unittest

from core.routing import route


class RoutingTests(unittest.TestCase):
    def test_review(self):
        self.assertEqual(list(route("Review my design for print quality")),
                         ["skills/review/SKILL.md"])
        self.assertIn("skills/print/SKILL.md", list(route("Build a block and review it")))
        self.assertNotIn("skills/print/SKILL.md", list(route("Review only, no edits")))

    def test_fit_variants(self):
        rng = random.Random(73)
        for _ in range(60):
            term = rng.choice(["interlock", "interlocking", "snap-fit", "dovetails"])
            text = rng.choice(["Make", "Create", "Build"]) + " parts that " + term
            text = "".join(c.upper() if rng.randrange(2) else c for c in text)
            self.assertEqual(list(route(text)), ["skills/design/SKILL.md",
                                                "skills/fit/SKILL.md",
                                                "skills/print/SKILL.md"])
