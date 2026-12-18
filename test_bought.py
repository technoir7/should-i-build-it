import unittest

from bought import (helper_fallback_note, helper_step, parse_redacted, parse_sitedoctor, parse_tester_report, redact_request, sitedoctor_request,
                    tester_request)

REDACTED = ("**Removed:** 1 email, 1 phone number\n\n```\nreq 7f3a\n[[1]] Email me at [EMAIL REMOVED] about it.\n"
            "[[2]] No good tool for this, call [PHONE REMOVED].\n[[3]] Nothing personal here.\n```")
TESTER_OK = ("✅ TEST REPORT\nTarget: agent1q03kav\nPrompt: invoice automation\nResponse time: 7.94s\n"
             "Acknowledgement received: no\n\nReply:\n**Unmet needs**")
TESTER_TIMEOUT = "⏱️ TEST REPORT\nTarget: agent1qzzz\nPrompt: hi\nTIMEOUT: no reply within 30 s"
DOCTOR = "## SiteDoctor Live Audit Report\n\n### Live GitHub Repo Audit — `n8n-io/n8n`\n**Repo Readiness Score: 85/100**\n"


class Redactor(unittest.TestCase):
    def test_round_trip_keeps_order_and_tag(self):
        text = redact_request("7f3a", ["Email me at a@b.com about it.", "No good tool, call 412-555-0147.", "Fine."])
        self.assertIn("req 7f3a", text)
        self.assertIn("[[2]] No good tool", text)
        tag, quotes = parse_redacted(REDACTED)
        self.assertEqual(tag, "7f3a")
        self.assertEqual(quotes[1], "No good tool for this, call [PHONE REMOVED].")
        self.assertEqual(len(quotes), 3)

    def test_newlines_inside_a_quote_cannot_break_the_numbering(self):
        self.assertNotIn("\nsecond", redact_request("x", ["first\nsecond"]))

    def test_not_a_redaction_reply(self):
        self.assertIsNone(parse_redacted("Hello! Paste some text."))


class AgentTester(unittest.TestCase):
    def test_request_format_is_the_sellers(self):
        self.assertEqual(tester_request("agent1qx", "invoice automation"), "test agent1qx : invoice automation")

    def test_report_with_reply(self):
        self.assertEqual(parse_tester_report(TESTER_OK), {"target": "agent1q03kav", "seconds": 7.94, "timeout": False})

    def test_report_with_timeout(self):
        self.assertEqual(parse_tester_report(TESTER_TIMEOUT), {"target": "agent1qzzz", "seconds": None, "timeout": True})

    def test_dispatch_notice_is_not_a_report(self):
        self.assertIsNone(parse_tester_report("Test dispatched to agent1qx. Waiting up to 30s for a reply"))


class SiteDoctor(unittest.TestCase):
    def test_request(self):
        self.assertEqual(sitedoctor_request("n8n-io/n8n"), "Audit github.com/n8n-io/n8n")

    def test_report(self):
        self.assertEqual(parse_sitedoctor(DOCTOR), {"repo": "n8n-io/n8n", "score": 85})

    def test_not_a_report(self):
        self.assertIsNone(parse_sitedoctor("Paste any live website URL"))


class CallAdapterRules(unittest.TestCase):
    # Retry a lookup once, then give up; an ack alone is not an answer.
    def test_waits_before_the_retry_point(self):
        self.assertEqual(helper_step(age=5, retried=False), "wait")

    def test_retries_once_when_the_first_try_goes_quiet(self):
        self.assertEqual(helper_step(age=12, retried=False), "retry")

    def test_never_retries_twice(self):
        self.assertEqual(helper_step(age=20, retried=True), "wait")

    def test_gives_up_after_the_retry_has_had_its_turn(self):
        self.assertEqual(helper_step(age=30, retried=True), "give_up")

    def test_gives_up_on_time_even_if_the_retry_never_went_out(self):
        self.assertEqual(helper_step(age=30, retried=False), "give_up")

    def test_fallback_says_reachable_but_slow_when_it_acked(self):
        self.assertIn("got the request but didn't answer", helper_fallback_note("Redactor", acked=True))

    def test_fallback_says_unreachable_when_it_never_acked(self):
        self.assertIn("didn't respond", helper_fallback_note("Redactor", acked=False))


if __name__ == "__main__":
    unittest.main()
