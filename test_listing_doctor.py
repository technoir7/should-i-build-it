import unittest
from datetime import datetime, timedelta, timezone

from listing_doctor import draft_listing, evidence, format_report, parse_rewrite, resolve

NOW = datetime(2026, 12, 18, 22, 0, tzinfo=timezone.utc)


def item(id_, name, buyers=0, price=5, type_="agent", creator="c"):
    return {"id": id_, "name": name, "description": f"{name} does things", "buyer_count": buyers, "price": price,
            "points": buyers * (1 + price), "type": type_, "creator_label": creator,
            "created_at": (NOW - timedelta(hours=2)).isoformat()}


LISTINGS = [item("11111111-2222-3333-4444-555555555555", "Agent Tester: check any agent before you buy it", 3, 3),
            item("b", "Joke bot", 0, 5), item("c", "Shelf Elf: find an agent and test it live", 4, 0),
            item("d", "Pricing helper for your listing", 0, 5)]


class Resolve(unittest.TestCase):
    def test_finds_by_marketplace_link_id(self):
        got = resolve("https://hackathons.crewbasecollective.com/marketplace?l=11111111-2222-3333-4444-555555555555", LISTINGS)
        self.assertEqual(got["name"], LISTINGS[0]["name"])

    def test_finds_by_unique_name_part(self):
        self.assertEqual(resolve("joke bot", LISTINGS)["id"], "b")

    def test_long_text_that_matches_nothing_is_a_draft(self):
        got = resolve("An agent that turns meeting notes into a task list, for teams. I'd charge 10 credits.", LISTINGS)
        self.assertIsNone(got["id"])
        self.assertEqual(got["price"], 10)

    def test_short_text_that_matches_nothing_is_none(self):
        self.assertIsNone(resolve("zzz", LISTINGS))


class Evidence(unittest.TestCase):
    def test_sold_titles_exclude_the_listing_itself_and_unsold_ones(self):
        ev = evidence(LISTINGS[0], LISTINGS, NOW)
        names = [l["name"] for l in ev["sold"]]
        self.assertEqual(names, ["Shelf Elf: find an agent and test it live"])

    def test_has_price_bands(self):
        bands = {b["band"]: b for b in evidence(LISTINGS[1], LISTINGS, NOW)["bands"]}
        self.assertEqual(bands["free"]["buyers"], 4)


class ParseRewrite(unittest.TestCase):
    def test_reads_json_inside_prose(self):
        got = parse_rewrite('Sure!\n```json\n{"title": "T: does X for you", "description": "D", "test_prompt": "P"}\n```')
        self.assertEqual(got, {"title": "T: does X for you", "description": "D", "test_prompt": "P"})

    def test_rejects_titles_the_site_would_refuse(self):
        self.assertIsNone(parse_rewrite('{"title": "' + "x" * 121 + '", "description": "D", "test_prompt": "P"}'))

    def test_rejects_missing_fields_and_junk(self):
        self.assertIsNone(parse_rewrite('{"title": "T"}'))
        self.assertIsNone(parse_rewrite("no json here"))


class Report(unittest.TestCase):
    def test_shows_rewrite_price_and_the_comparisons_behind_it(self):
        ev = evidence(LISTINGS[1], LISTINGS, NOW)
        text = format_report(LISTINGS[1], {"title": "New T", "description": "New D", "test_prompt": "New P"}, ev)
        for part in ("New T", "New D", "New P", "credits", "Shelf Elf", "free"):
            self.assertIn(part, text)

    def test_draft_label(self):
        self.assertEqual(draft_listing("x " * 30)["name"][:2], "x ")


if __name__ == "__main__":
    unittest.main()
