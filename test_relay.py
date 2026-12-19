import unittest

from relay import ASI_RELAY, outgoing


class Outgoing(unittest.TestCase):
    def test_asi_one_gets_the_whole_report_so_far_each_time(self):
        # ASI:One's chat page shows only the last message of a turn, so each one must carry everything.
        parts, text = outgoing([], "Hiring", ASI_RELAY)
        parts, text = outgoing(parts, "NO-GO", ASI_RELAY)
        self.assertEqual(parts, ["Hiring", "NO-GO"])
        self.assertEqual(text, "Hiring\n\n---\n\nNO-GO")

    def test_everyone_else_gets_each_message_once(self):
        parts, text = outgoing(["Hiring"], "NO-GO", "agent1qsomeoneelse")
        self.assertEqual((parts, text), (["Hiring", "NO-GO"], "NO-GO"))


if __name__ == "__main__":
    unittest.main()
