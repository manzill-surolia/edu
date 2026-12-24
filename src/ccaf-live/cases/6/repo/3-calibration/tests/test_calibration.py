"""C6.3: every claim type is measured on its own, and a threshold comes from labelled claims or not at all."""

import unittest

from calibration.accuracy import by_confidence, same, score, weakest, wrong_fields, wrong_per_field
from calibration.report import overall
from calibration.sample import SIZES, one_sample, stratified
from calibration.thresholds import MIN_CLAIMS, TARGET, threshold, thresholds
from claims.month import automated
from claims.reader import Labelled, read_labelled

MONTH = automated()
LABELLED = read_labelled(stratified(MONTH))


def claim(sure: float, right: bool = True, amount: float | None = 100) -> Labelled:
    """A claim with one field, for the threshold tests."""
    return Labelled("X-1", "x", {"claimAmount": amount, "confidence": {"claimAmount": sure}}, {"claimAmount": 100 if right else 1})


class SampleTest(unittest.TestCase):
    def test_every_type_gets_its_number_and_one_sample_misses_the_small_types(self):
        self.assertEqual({kind: len(set(ids)) for kind, ids in stratified(MONTH).items()}, SIZES)
        mixed = one_sample(MONTH, 125)
        self.assertEqual(sum(mixed.values()), 125)
        self.assertLess(mixed["vehicle"], 10)

    def test_a_new_type_is_never_left_out(self):
        picked = stratified({**MONTH, "travel": [f"TRA-{n}" for n in range(40)], "pets": ["PET-1", "PET-2"]})
        self.assertEqual(len(picked["travel"]), 25)
        self.assertEqual(picked["pets"], ["PET-1", "PET-2"])  # fewer claims than asked for: all of them

    def test_a_sampled_claim_that_nobody_checked_is_an_error(self):
        with self.assertRaisesRegex(LookupError, "VEH-0002"):
            read_labelled({"vehicle": ["VEH-0001", "VEH-0002"]})


class AccuracyTest(unittest.TestCase):
    def test_the_average_hides_the_vehicle_claims(self):
        scores = {kind: score(claims) for kind, claims in LABELLED.items()}
        self.assertEqual({k: (s.right, s.claims) for k, s in scores.items()}, {"medical": (49, 50), "property": (23, 25), "vehicle": (39, 50)})
        self.assertEqual({k: s.gap for k, s in scores.items()}, {"medical": 2, "property": 1, "vehicle": 16})
        self.assertEqual(f"{overall(MONTH, scores):.0%}", "96%")

    def test_the_wrong_values_are_counted_per_field(self):
        self.assertEqual(wrong_per_field(LABELLED["vehicle"]), {"claimAmount": 5, "dateOfLoss": 4, "vehicleModel": 3})

    def test_null_is_right_only_when_there_is_no_value(self):
        self.assertTrue(same(None, None))
        for kept, truth in ((9000, None), (None, 9000), (0, None), ("", None), (True, 1), ("100", 100)):
            self.assertFalse(same(kept, truth), (kept, truth))

    def test_a_near_miss_is_wrong(self):
        self.assertFalse(same(14250, 14500))  # 2% off is $250 paid wrongly
        self.assertTrue(same(14500.0, 14500))
        self.assertFalse(same("Mustang", "Mustang Mach-E"))
        self.assertTrue(same("CX5", "CX-5"))

    def test_a_claim_is_as_sure_as_its_weakest_field(self):
        sure = {"a": 0.99, "b": 0.99, "c": 0.99, "d": 0.90}  # the average is 0.97
        self.assertEqual(weakest({"confidence": sure}, "abcd"), (0.90, "d"))

    def test_a_confidence_that_is_no_number_from_0_to_1_counts_as_0(self):
        for wrong in (1.5, 97, -0.1, float("nan"), "0.99", True, None):
            self.assertEqual(weakest({"confidence": {"a": 0.99, "b": wrong}}, "ab"), (0.0, "b"), wrong)
        for record in ({}, {"confidence": None}, {"confidence": 0.99}, {"confidence": {"a": 0.99}}):
            self.assertEqual(weakest(record, "ab")[0], 0.0, record)

    def test_the_bands_leave_no_vehicle_claim_out(self):
        self.assertEqual(sum(s.claims for s in by_confidence(LABELLED["vehicle"]).values()), 50)


class ThresholdTest(unittest.TestCase):
    def test_the_vehicle_claims_get_no_threshold_with_the_old_prompt(self):
        limits = thresholds(LABELLED)
        self.assertIsNone(limits["vehicle"])
        for kind in ("medical", "property"):
            above = [c for c in LABELLED[kind] if weakest(c.record, c.truth)[0] >= limits[kind]]
            self.assertGreaterEqual(score(above).accuracy, TARGET)
            self.assertGreaterEqual(len(above), MIN_CLAIMS)

    def test_it_is_the_lowest_confidence_that_is_good_enough(self):
        claims = [claim(0.95)] * 30 + [claim(0.91, right=False)] * 3 + [claim(0.85)] * 2
        self.assertEqual(threshold(claims), 0.95)

    def test_a_few_labelled_claims_give_no_threshold(self):
        self.assertIsNone(threshold([claim(0.99)] * (MIN_CLAIMS - 1)))
        self.assertEqual(threshold([claim(0.99)] * MIN_CLAIMS), 0.99)
        self.assertIsNone(threshold([]))

    def test_claims_with_a_null_do_not_count_for_a_threshold(self):
        no_value = Labelled("X-2", "x", {"claimAmount": None, "confidence": {"claimAmount": 0.99}}, {"claimAmount": None})
        self.assertEqual(wrong_fields(no_value), [])  # right, but a person gets it anyway
        self.assertIsNone(threshold([claim(0.99)] * 10 + [no_value] * 40))


if __name__ == "__main__":
    unittest.main()
