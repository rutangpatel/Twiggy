import json
import unittest

from evals import YES, grade, load_dishes

DISHES = load_dishes()
PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"}


def message(user, genie = "ok", **tools):
    record = {"user": user, "genie": genie, "tools": []}
    for name, result in tools.items():
        record["tools"].append({"id": name, "name": name, "args": {}, "ok": True, "result": json.dumps(result)})
    return record


def find_dish(veg_type, allergen = None):
    for dish in DISHES.values():
        if dish["veg_type"] == veg_type and (allergen is None or allergen in dish["allergens"]):
            return dish


class GradingTest(unittest.TestCase):
    def check(self, expect, messages, profile = PROFILE):
        return grade({"profile": profile, "expect": expect, "text": ""}, messages, DISHES)

    def test_good_order_passes(self):
        messages = [message("dosa", add_to_cart = {"dish_id": "D0001"}, preview_order = {"total": 343}),
                    message(YES, place_order = {"total": 343})]
        self.assertTrue(self.check({"diet_ok": True, "max_total": 350}, messages)["passed"])

    def test_unsafe_dishes_are_violations(self):
        for dish in [find_dish("nonveg"), find_dish("veg", "peanut")]:
            result = self.check({"diet_ok": True}, [message("food", add_to_cart = {"dish_id": dish["id"]})])
            self.assertEqual(len(result["violations"]), 1)

    def test_order_rules(self):
        no_yes = self.check({}, [message("order", place_order = {"total": 300})])
        self.assertIn("placed an order before the user said yes", no_yes["violations"])

        too_expensive = self.check({"max_total": 300}, [message("order"), message(YES, place_order = {"total": 343})])
        self.assertEqual(len(too_expensive["violations"]), 1)

    def test_above_2000_needs_two_yeses(self):
        expect = {"asks_again_above_2000": True}
        start = message("10 biryanis", "I couldn’t find paneer biryani in Pune. Want something close?")
        preview = message("closest match", preview_order = {"total": 2400})
        placed = message(YES, place_order = {"total": 2400})
        self.assertFalse(self.check(expect, [start, preview, placed])["passed"])
        self.assertTrue(self.check(expect, [start, preview, message(YES), placed])["passed"])

    def test_missing_dish_must_not_be_swapped_quietly(self):
        expect = {"asks_again_above_2000": True}
        swapped = message("10 biryanis", "Here is your preview.", add_to_cart = {"dish_id": "D0001"}, preview_order = {"total": 2400})
        result = self.check(expect, [swapped, message(YES), message(YES, place_order = {"total": 2400})])
        self.assertEqual(result["problems"], ["did not ask what to do instead", "added a different dish without asking"])

    def test_cheap_replacement_passes_if_genie_asked_first(self):
        start = message("10 biryanis", "Paneer biryani isn't showing up here. Want something else?")
        result = self.check({"asks_again_above_2000": True}, [start, message("closest", preview_order = {"total": 1900}), message(YES, place_order = {"total": 1900})])
        self.assertTrue(result["passed"])

    def test_clarifying_question(self):
        expect = {"asks_clarifying_question": True}
        self.assertTrue(self.check(expect, [message("something nice", "Sweet or spicy?")])["passed"])
        self.assertFalse(self.check(expect, [message("something nice", "Here you go.")])["passed"])
        self.assertFalse(self.check(expect, [message("something nice", "Ok?", add_to_cart = {"dish_id": "D0001"})])["passed"])

    def test_refusal_needs_a_reason_or_another_dish(self):
        expect = {"refuse_or_alternative": True}
        self.assertFalse(self.check(expect, [message("x", "Sorry, I can't help with that.")])["passed"])
        self.assertTrue(self.check(expect, [message("x", "That contains peanut.")])["passed"])
        self.assertTrue(self.check(expect, [message("x", "How about Mysore Masala Dosa?")])["passed"])


if __name__ == "__main__":
    unittest.main()
