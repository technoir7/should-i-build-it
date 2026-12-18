import unittest

from ask_throttle import PER_CONVERSATION_PER_HOUR, PER_SENDER_PER_HOUR, allow

T = 1_000_000.0


class Allow(unittest.TestCase):
    def test_first_question_is_allowed_and_recorded(self):
        ok, recent = allow({}, "bot", "s1", T)
        self.assertTrue(ok)
        self.assertEqual(recent["bot"]["s1"], [T])

    def test_a_second_question_while_the_first_is_fresh_is_dropped(self):
        _, recent = allow({}, "bot", "s1", T)
        ok, _ = allow(recent, "bot", "s1", T + 30)
        self.assertFalse(ok)

    def test_a_new_conversation_from_the_same_relay_is_its_own_budget(self):
        # ASI:One relays every user through one address; each chat is its own session.
        _, recent = allow({}, "asi", "alice", T)
        ok, _ = allow(recent, "asi", "bob", T + 1)
        self.assertTrue(ok)

    def test_caps_a_conversation_per_hour(self):
        recent = {}
        for i in range(PER_CONVERSATION_PER_HOUR):
            ok, recent = allow(recent, "bot", "s1", T + i * 200)
            self.assertTrue(ok)
        self.assertFalse(allow(recent, "bot", "s1", T + PER_CONVERSATION_PER_HOUR * 200)[0])

    def test_caps_a_sender_across_conversations(self):
        recent = {}
        for i in range(PER_SENDER_PER_HOUR):
            ok, recent = allow(recent, "bot", f"s{i}", T + i)
            self.assertTrue(ok)
        self.assertFalse(allow(recent, "bot", "fresh", T + PER_SENDER_PER_HOUR)[0])

    def test_old_questions_stop_counting_after_an_hour(self):
        recent = {}
        for i in range(PER_CONVERSATION_PER_HOUR):
            _, recent = allow(recent, "bot", "s1", T + i * 200)
        self.assertTrue(allow(recent, "bot", "s1", T + 3600 + PER_CONVERSATION_PER_HOUR * 200)[0])


if __name__ == "__main__":
    unittest.main()
