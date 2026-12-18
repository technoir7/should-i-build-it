import unittest

from trial import ASI_RELAY, TRIAL_ANSWERS, paywall, step, trial_key


class Key(unittest.TestCase):
    def test_an_agent_is_counted_by_its_address(self):
        self.assertEqual(trial_key("agent1abc", "s1"), trial_key("agent1abc", "s2"))

    def test_asi_one_users_are_counted_per_chat(self):
        # ASI:One relays every user through one address; one shared count would lock everyone out.
        self.assertNotEqual(trial_key(ASI_RELAY, "s1"), trial_key(ASI_RELAY, "s2"))


class Step(unittest.TestCase):
    def test_three_free_answers_then_used_up(self):
        state, seen = {}, []
        for _ in range(TRIAL_ANSWERS + 1):
            kind, left, state = step(state, "k")
            seen.append((kind, left))
        self.assertEqual(seen, [("answer", 2), ("answer", 1), ("answer", 0), ("used_up", 0)])

    def test_each_sender_has_their_own_trial(self):
        state = {}
        for _ in range(TRIAL_ANSWERS):
            _, _, state = step(state, "a")
        self.assertEqual(step(state, "b")[:2], ("answer", 2))


class Wording(unittest.TestCase):
    def test_paywall_names_listing_price_and_link_from_one_setting(self):
        text = paywall({"listing": "Pro Picks", "url": "https://x.example/m", "credits": 15})
        self.assertTrue(text.startswith("Your free trial has ended."))
        for part in ("Pro Picks", "15 credits", "https://x.example/m", "FET", "testnet"):
            self.assertIn(part, text)


if __name__ == "__main__":
    unittest.main()
