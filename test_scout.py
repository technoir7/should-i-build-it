import unittest

from scout import demand_index, relative_highs, relevant, shared_measures, supply_index, tool_complaints, verdict


class Verdict(unittest.TestCase):
    def test_the_plan_table(self):
        self.assertEqual(verdict(True, False, 0)["call"], "GO")
        self.assertEqual(verdict(True, False, 0)["why"], "Nobody has built it")
        self.assertEqual(verdict(True, True, 3)["why"], "Built, but badly")
        self.assertEqual(verdict(True, True, 3)["call"], "GO")
        self.assertEqual(verdict(False, True, 0)["why"], "Already solved")
        self.assertEqual(verdict(False, False, 0)["why"], "No real need (yet)")
        self.assertEqual(verdict(False, False, 0)["call"], "NO-GO")

    def test_wanted_and_well_served_is_already_solved(self):
        self.assertEqual(verdict(True, True, 0)["call"], "NO-GO")


class RelativeHighs(unittest.TestCase):
    def test_high_means_above_the_middle_of_this_run(self):
        self.assertEqual(relative_highs([5, 1, 2, 9]), [True, False, False, True])

    def test_all_equal_is_all_low(self):
        self.assertEqual(relative_highs([3, 3, 3]), [False, False, False])


class Indexes(unittest.TestCase):
    def test_demand_sums_signal_strength(self):
        posts = [{"text": "I would pay for this", "source": "GitHub"}, {"text": "is there a tool for it", "source": "GitHub"},
                 {"text": "hello", "source": "GitHub"}]
        self.assertEqual(demand_index(posts), 5)

    def test_supply_grows_with_every_kind_of_existing_tool(self):
        low = supply_index({"github_repos": 10, "agentverse_interactions": 0, "apify_users_30d": 0, "app_ratings": 0})
        high = supply_index({"github_repos": 10, "agentverse_interactions": 5000, "apify_users_30d": 0, "app_ratings": 0})
        self.assertGreater(high, low)

    def test_supply_is_not_dominated_by_one_huge_number(self):
        one_huge = supply_index({"github_repos": 10**7, "agentverse_interactions": 0, "apify_users_30d": 0, "app_ratings": 0})
        broad = supply_index({"github_repos": 1000, "agentverse_interactions": 1000, "apify_users_30d": 1000, "app_ratings": 1000})
        self.assertGreater(broad, one_huge)


class Relevant(unittest.TestCase):
    def test_needs_two_of_the_ideas_words(self):
        self.assertTrue(relevant("Shovler: Snow Removal OnDemand", "snow removal booking"))
        self.assertFalse(relevant("Booking Scraper for hotels", "snow removal booking"))
        self.assertFalse(relevant("image background remover", "snow removal booking"))

    def test_one_word_idea_needs_that_word(self):
        self.assertTrue(relevant("Invoices made easy", "invoice"))


class DemandSources(unittest.TestCase):
    def test_demand_counts_only_sources_every_idea_gets(self):
        posts = [{"text": "I would pay", "source": "Hacker News"}, {"text": "I would pay", "source": "community.n8n.io"}]
        self.assertEqual(demand_index(posts), 3)


class ToolComplaints(unittest.TestCase):
    def test_counts_findings_that_name_an_existing_tool(self):
        findings = [{"quote": "QuickBooks keeps losing my invoices", "workaround": "unknown"},
                    {"quote": "I do it by hand", "workaround": "spreadsheets"},
                    {"quote": "no idea", "workaround": "unknown"}]
        self.assertEqual(tool_complaints(findings, ["QuickBooks Online", "Xero"]), 1)


class MissingSource(unittest.TestCase):
    # A source that failed must not count as "nobody built it": compare ideas only on what every one has.
    def test_keeps_only_measures_every_idea_has(self):
        got = shared_measures([{"github_repos": 5, "app_ratings": 1}, {"app_ratings": 9}])
        self.assertEqual(got, ["app_ratings"])

    def test_supply_ignores_measures_left_out(self):
        full = {"github_repos": 10**6, "agentverse_interactions": 0, "apify_users_30d": 0, "app_ratings": 99}
        self.assertEqual(supply_index(full, ["app_ratings"]), supply_index({"app_ratings": 99}, ["app_ratings"]))

    def test_no_shared_measure_fails_loudly(self):
        with self.assertRaises(ValueError):
            shared_measures([{"github_repos": 5}, {"app_ratings": 9}])


if __name__ == "__main__":
    unittest.main()
