import unittest

from watchtower.news.feeds import Item
from watchtower.news.filters import KeywordRule, parse_verdict


class KeywordTests(unittest.TestCase):
    def test_include_exclude(self):
        rule = KeywordRule(include=["launch(es)?", "robot"], exclude=["opinion"])
        self.assertEqual(rule.match(Item("u", "Apple launches a robot")), "launches")
        self.assertIsNone(rule.match(Item("u", "Opinion: the robot launch was bad")))
        self.assertIsNone(rule.match(Item("u", "Weather today")))

    def test_whole_words_only(self):
        self.assertIsNone(KeywordRule(include=["AI"]).match(Item("u", "Rain in Spain")))
        self.assertEqual(KeywordRule(include=["AI"]).match(Item("u", "New AI lab")), "AI")

    def test_empty_include_passes_everything(self):
        self.assertEqual(KeywordRule().match(Item("u", "anything")), "*")


class VerdictTests(unittest.TestCase):
    def test_parses_structured_output(self):
        payload = {"output": [{"type": "reasoning"}, {"type": "message", "content": [
            {"type": "output_text", "text": '{"keep": true, "reason": "A new product."}'}]}]}
        verdict = parse_verdict(payload)
        self.assertTrue(verdict.keep)
        self.assertEqual(verdict.reason, "A new product.")


if __name__ == "__main__":
    unittest.main()
