"""Snap hooks against published examples, CalculiX runs and answers worked out by hand."""
import contextlib
import io
import math
import re
import unittest

from core import clip
from core.__main__ import main

GOOD = {"--beam": "12.2,1.2,5", "--fillet": "0.8", "--overlap": "0.8", "--play": "0.15", "--lead": "30", "--catch": "45",
        "--arms": "2", "--layers": "along"}


def run(material="PLA", **change):
    out = io.StringIO()
    options = GOOD | {f"--{k}": v for k, v in change.items()}
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        main(["clip", material, *[x for k, v in options.items() if v is not None for x in (k, str(v))]])
    return out.getvalue()


def newtons(said, what):
    return [float(v) for v in re.search(rf"{what}: ([\d.]+) to ([\d.]+) N", said).groups()]


class Formulas(unittest.TestCase):
    def test_bayer_example(self):
        # Snap-Fit Joints for Plastics, example I: polycarbonate, 32.5 N sideways, 58.5 N to push in at 30 degrees.
        side = clip.sideways(19, 3.28, 9.5, 1815, .02)
        self.assertAlmostEqual(side, 32.5, delta=.1)
        self.assertAlmostEqual(side * clip.ramp(.6, 30), 58.5, delta=.6)

    def test_machine_design_example(self):
        # Inches and pounds: 0.05 in of bend is 1.5% strain once Q = 2 is allowed for, and 8.1 lb sideways is 7.1 lb to push.
        # Its 8.1 itself is not used: 1.5% strain needs 16.25 lb by statics, and the article divides by Q a second time.
        self.assertAlmostEqual(clip.strain(.5, .1, .05) / (1 + clip.GIVES * .1 / .5), .015)
        self.assertAlmostEqual(8.1 * clip.ramp(.2, 30), 7.1, delta=.05)

    def test_calculix_runs_lie_inside_the_range(self):
        # CalculiX 2.23, 2 mm wide hooks, 3000 MPa, 1 N sideways: (length, thickness, fillet, mm moved, strain per mm).
        # The last three stand on a wall held 5 mm away, 2, 1.2 and 1.2 mm thick.
        for length, thick, fillet, moved, real in (
                (12.2, 1.2, .8, .69477, .01303), (12.2, 1.2, .3, .75238, .01537), (12.2, 1.2, .1, .77432, .02251),
                (9.6, 1.2, .6, .35406, .02244), (6, 1.2, .6, .08977, .05128), (6, 1.2, .3, .09812, .05753),
                (24, 1.2, .6, 5.40058, .00361), (12, 2.4, 1.2, .08985, .0261),
                (12.2, 1.2, .8, .71231, .01327), (12.2, 1.2, .8, .77073, .0121), (6, 1.2, .6, .11101, .04364)):
            with self.subTest(length=length, thick=thick, fillet=fillet):
                plain = clip.strain(length, thick, 1)
                soft = 1 / (1 + clip.GIVES * thick / length)
                self.assertTrue(plain * soft < real < plain * clip.corner(fillet, thick))
                force = clip.sideways(length, thick, 2, 3000, plain)
                self.assertTrue(force * soft < 1 / moved < force * 1.05)

    def test_ramp_by_hand(self):
        self.assertAlmostEqual(clip.ramp(0, 45), 1)
        self.assertAlmostEqual(clip.ramp(.5, 45), 3)
        self.assertAlmostEqual(clip.ramp(.3, 0), .3)
        self.assertEqual(clip.ramp(.5, 64), math.inf)  # tan 64 = 2.05
        self.assertEqual(clip.ramp(0, 90), math.inf)


class Command(unittest.TestCase):
    def test_whole_answer_by_hand(self):
        # 10 x 1 x 6 mm, bends 0.5 to 1 mm: strain 1.5 x 1 x 1 / 100 = 1.5%, x 1.2 = 1.8% at worst.
        # One hook alone can move away by the play on both sides, 2 x 0.25. At best 0.75% / (1 + 5 / 10) = 0.5%.
        said = run(beam="10,1,6", fillet=.5, overlap=1, play=.25, lead=45, catch=45, arms=1)
        self.assertIn("stretches 0.5 to 1.8%", said)
        self.assertIn("takes 2.0 to 6.2%", said)
        self.assertIn("SURVIVES being pushed in once: 1.1 times", said)
        # Sideways: 6 x 1 / 6 / 10 = 0.1 x stiffness x strain: 0.1 x 3700 x .015 x 1.05 = 5.8275 and 0.1 x 1440 x .005 = 0.72.
        # Leaning: tan = 0.15 (8.531 degrees) at worst, 0.075 (4.289) at best.
        # Push: tan 53.531 = 1.3529, (.38 + 1.3529) / (1 - .5141) = 3.5664; (.08 + 1) / .92 = 1.1739.
        # Pull: (.38 + 1) / .62 = 2.2258; tan 40.711 = .8605, .9405 / .9312 = 1.0100.
        self.assertEqual(newtons(said, "Push in"), [.8, 20.8])
        self.assertEqual(newtons(said, "Pull out"), [.7, 13.0])
        twice = run(beam="10,1,6", fillet=.5, overlap=1, play=.5, lead=45, catch=45, arms=2)
        self.assertEqual(newtons(twice, "Push in"), [1.6, 41.6])  # 1.69 and 41.57: the low end is rounded down, the high end up
        # Standing up: 0.1 x 3020 x .015 x 1.05 x 3.5664 = 16.96 and 0.1 x 590 x .005 x 1.1739 = 0.346.
        self.assertEqual(newtons(run(beam="10,1,6", fillet=.5, overlap=1, play=.25, lead=45, catch=45, arms=1, layers="across"), "Push in"),
                         [.3, 17.0])

    def test_verdict_turns_at_the_limits(self):
        # Worst strain is .01 x overlap x 1.8: 1.96% at 1.0889 mm. Never fine at or past the limit.
        for overlap, words in ((1.08, "SURVIVES"), (1.09, "CANNOT TELL")):
            self.assertIn(words, run(beam="10,1,6", fillet=.5, overlap=overlap, play=.5), overlap)
        # Standing up, at best strain is .01 x bend: 1.64% at 1.64 mm.
        for overlap, words in ((1.63, "CANNOT TELL"), (1.65, "TOO FAR")):
            self.assertIn(words, run(beam="10,1,6", fillet=.5, overlap=overlap, play=0, layers="across"), overlap)
        self.assertNotIn("Push in:", run(beam="10,1,6", fillet=.5, overlap=1.65, play=0, layers="across"))

    def test_standing_up_is_worse(self):
        self.assertIn("SURVIVES", run())
        said = run(layers="across")
        self.assertIn("CANNOT TELL", said)
        self.assertIn("lying down", said)

    def test_following_the_advice_is_enough(self):
        for change in (dict(overlap=2), dict(overlap=2, fillet=.3), dict(overlap=2, fillet=0), dict(layers="across"),
                       dict(beam="8,1.6,5", overlap=1.5, fillet=.8)):
            with self.subTest(change=change):
                said = run(**change)
                length, overlap = re.search(r"beam ([\d.]+) mm long or the overlap ([\d.]+) mm", said).groups()
                _, *rest = (change.get("beam") or GOOD["--beam"]).split(",")
                rounded = change | {"fillet": float(rest[0]) / 2}
                self.assertIn("SURVIVES", run(**rounded | {"beam": ",".join([length, *rest])}))
                self.assertIn("SURVIVES", run(**rounded | {"overlap": overlap}))

    def test_advice_only_when_it_applies(self):
        rounded, tight, fine = run(overlap=2), run(overlap=2, fillet=.3), run()
        self.assertNotIn("round", rounded.split("To change")[1].split("\n")[0])
        self.assertNotIn("counts on the rounded root", rounded)
        self.assertIn("round the root by 0.6 mm", tight)
        self.assertIn("counts on the rounded root", tight)
        self.assertNotIn("To change", fine)
        self.assertNotIn("or the overlap", run(overlap=2, play=1.5))  # a smaller hook would not catch

    def test_sharp_root_is_never_called_fine(self):
        said = run(overlap=.2, fillet=0)
        self.assertIn("CANNOT TELL", said)
        self.assertIn("round the root by 0.6 mm", said)
        self.assertNotIn("mm long", said)
        self.assertIn("breaking: how the root", said)
        self.assertIn("SURVIVES", run(overlap=.2, fillet=.3))

    def test_steep_faces(self):
        self.assertIn("Pull out: it does not slide out", run(catch=90, overlap=.2, play=.1))
        # Bending 1 mm needs twice the push of 0.5 mm, but leans the hook 8.531 degrees and not 4.289. At 88 that opens it more:
        # tan 79.469 = 5.3794, (.08 + 5.3794) / (1 - .4304) = 9.5838, x 1.44 = 13.80 N. At 0.5 mm: 24.0 N.
        self.assertIn("Pull out: 13.8 N or more", run(beam="10,1,6", fillet=.5, overlap=1, play=.25, lead=45, catch=88, arms=1))
        self.assertRegex(run(catch=75), r"Pull out: [\d.]+ N or more")
        self.assertRegex(run(lead=70), r"Push in: [\d.]+ N or more")
        self.assertNotRegex(run(catch=90, lead=80), r"\b(inf|nan)\b")

    def test_says_what_it_leaves_out(self):
        said = run()
        self.assertIn("breaking: how far printed PLA stretches", said)
        self.assertIn("force: how stiff the print is", said)
        for words in ("many times", "creeps", "typed"):
            self.assertIn(words, said)

    def test_outside_the_formulas_it_refuses(self):
        for change, words in ((dict(beam="5.9,1.2,5"), "Cannot tell: the beam is only"), (dict(overlap=2.5), "Cannot tell: the hook bends"),
                              (dict(overlap=.15), "DOES NOT CATCH"), (dict(overlap=.3, arms=1), "DOES NOT CATCH: 0.3 mm of hook in 0.3"), (dict(beam="12,1.2"), "--beam"), (dict(beam="nan,1,5"), "--beam"),
                              (dict(fillet=-1), "--fillet"), (dict(play="x"), "--play"), (dict(lead=0), "--lead"), (dict(lead=81), "--lead"),
                              (dict(catch="nan"), "--catch"), (dict(catch=91), "--catch"), (dict(arms=0), "--arms")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, words):
                run(**change)
        with self.assertRaisesRegex(ValueError, "Only PLA"):
            run("PETG")
        for name in GOOD:
            with self.subTest(name), self.assertRaises(SystemExit):
                run(**{name[2:]: None})


if __name__ == "__main__":
    unittest.main()
