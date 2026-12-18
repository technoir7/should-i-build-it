import unittest
from datetime import datetime, timezone

from gaps import parse_extractions, rank, signal, verify
from sources import parse_discourse, parse_github, parse_hn, parse_stackexchange

NOW = datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc)


def post(text, created_at="2026-12-01T00:00:00Z", url="https://x/1", source="hn"):
    return {"source": source, "url": url, "title": "", "text": text, "created_at": created_at}


class Signal(unittest.TestCase):
    def test_willingness_to_pay_is_strongest(self):
        self.assertGreater(signal("I would pay $20 a month for this"), signal("is there a tool that does this?"))

    def test_unmet_need_beats_a_plain_gripe(self):
        self.assertGreater(signal("Still no good way to do it"), signal("this is so annoying"))

    def test_nothing_for_neutral_text(self):
        self.assertEqual(signal("Here is how I set up my server."), 0)


class ParseExtractions(unittest.TestCase):
    def test_reads_json_inside_a_code_fence(self):
        out = parse_extractions('```json\n[{"post": 0, "need": "split invoices", "who": "bookkeepers", '
                                '"workaround": "by hand", "pays": true, "quote": "x"}]\n```')
        self.assertEqual(out[0]["need"], "split invoices")

    def test_drops_items_missing_fields(self):
        self.assertEqual(parse_extractions('[{"post": 0, "need": "x"}]'), [])

    def test_garbage_is_empty_not_an_error(self):
        # The model's answer is untrusted input: a malformed reply means "no findings", per the fixed format.
        self.assertEqual(parse_extractions("Sure! Here are the needs..."), [])


class Verify(unittest.TestCase):
    POSTS = [post("I keep splitting combined invoice PDFs by hand.  It takes hours every week.")]

    def item(self, quote, i=0):
        return {"post": i, "need": "split invoice pdfs", "who": "bookkeepers", "workaround": "by hand", "pays": False, "quote": quote}

    def test_keeps_a_word_for_word_quote_ignoring_spacing_and_case(self):
        found = verify([self.item("it takes hours every week")], self.POSTS)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["url"], "https://x/1")

    def test_drops_a_paraphrase(self):
        self.assertEqual(verify([self.item("splitting invoices takes hours")], self.POSTS), [])

    def test_drops_a_bad_post_index(self):
        self.assertEqual(verify([self.item("It takes hours every week.", i=5)], self.POSTS), [])


class Rank(unittest.TestCase):
    def finding(self, need, quote, created_at="2026-12-01T00:00:00Z"):
        return {"need": need, "who": "w", "workaround": "x", "pays": False, "quote": quote,
                "url": "u", "source": "hn", "created_at": created_at}

    def test_more_frequent_needs_rank_higher(self):
        found = [self.finding("split invoice pdfs", "a"), self.finding("Split invoice PDFs", "b"),
                 self.finding("track mileage", "c")]
        self.assertEqual(rank(found, NOW)[0]["need"], "split invoice pdfs")
        self.assertEqual(rank(found, NOW)[0]["count"], 2)

    def test_similar_wordings_of_one_need_group_together(self):
        found = [self.finding("Automatic email delivery of invoices per billing cycle", "a"),
                 self.finding("Bulk download and email delivery of invoices", "b")]
        self.assertEqual(rank(found, NOW)[0]["count"], 2)

    def test_different_needs_stay_apart(self):
        found = [self.finding("email delivery of invoices", "a"), self.finding("track mileage for taxes", "b")]
        self.assertEqual(len(rank(found, NOW)), 2)

    def test_strong_signal_beats_frequency_alone(self):
        found = [self.finding("track mileage", "meh"), self.finding("track mileage", "meh"),
                 self.finding("split invoice pdfs", "I would pay for a tool that does this")]
        self.assertEqual(rank(found, NOW)[0]["need"], "split invoice pdfs")

    def test_ai_saying_pays_without_the_words_counts_for_nothing(self):
        f = {**self.finding("download invoice", "Couldn't download the invoice."), "pays": True}
        g = rank([f], NOW)[0]
        self.assertEqual((g["strength"], g["pays"]), (0, 0))

    def test_recent_beats_old(self):
        found = [self.finding("track mileage", "a", "2019-01-01T00:00:00Z"),
                 self.finding("split invoice pdfs", "b", "2026-12-10T00:00:00Z")]
        self.assertEqual(rank(found, NOW)[0]["need"], "split invoice pdfs")


class Sources(unittest.TestCase):
    def test_hn_comment_uses_comment_text_without_html(self):
        posts = parse_hn({"hits": [{"objectID": "9", "comment_text": "I&#x27;d pay <p>for this", "story_title": "Ask HN",
                                     "created_at": "2026-01-01T00:00:00Z"}]})
        self.assertEqual(posts[0]["text"], "I'd pay for this")
        self.assertEqual(posts[0]["url"], "https://news.ycombinator.com/item?id=9")

    def test_github(self):
        posts = parse_github({"items": [{"title": "T", "body": None, "html_url": "h", "created_at": "c"}]})
        self.assertEqual(posts[0]["text"], "T")

    def test_stackexchange_converts_epoch(self):
        posts = parse_stackexchange({"items": [{"title": "T", "body": "<p>B</p>", "link": "l", "creation_date": 0}]})
        self.assertEqual(posts[0]["created_at"], "1970-01-01T00:00:00Z")
        self.assertEqual(posts[0]["text"], "T. B")

    def test_discourse_links_to_the_topic(self):
        data = {"posts": [{"blurb": "b", "created_at": "c", "topic_id": 7}], "topics": [{"id": 7, "title": "T", "slug": "s"}]}
        posts = parse_discourse(data, "community.n8n.io")
        self.assertEqual(posts[0]["url"], "https://community.n8n.io/t/s/7")
        self.assertEqual(posts[0]["text"], "T. b")


if __name__ == "__main__":
    unittest.main()
