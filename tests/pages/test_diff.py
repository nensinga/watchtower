import unittest

from watchtower.pages.diff import compare, keyword_hits
from watchtower.pages.extract import Snapshot

BASE = ["Welcome to the shop", "Robot dog costs 199 dollars", "Robot cat costs 149 dollars", "Contact us anytime"]


class DiffTests(unittest.TestCase):
    def test_added_line_and_image(self):
        old = Snapshot(BASE, ["a.png"])
        new = Snapshot(BASE + ["Introducing the robot hamster"], ["a.png", "b.png"])
        change = compare(old, new, old.words, min_words=5)
        self.assertEqual(change.added_lines, ["Introducing the robot hamster"])
        self.assertEqual(change.new_images, ["b.png"])
        self.assertEqual(keyword_hits(change, ["hamster", "cat"]), ["hamster"])

    def test_incomplete_page_is_rejected(self):
        self.assertIsNone(compare(Snapshot(BASE), Snapshot(["Loading"]), set(), min_words=5))

    def test_noise_ignored(self):
        change = compare(Snapshot(BASE), Snapshot(BASE + ["12:45", "Updated 3 minutes ago", "$1,299"]),
                         set(), min_words=5)
        self.assertFalse(change)

    def test_new_words_only_skips_reshuffles(self):
        old = Snapshot(BASE)
        new = Snapshot(BASE + ["Robot cat costs 199 dollars"])
        self.assertTrue(compare(old, new, old.words, min_words=5))
        self.assertFalse(compare(old, new, old.words, min_words=5, new_words_only=True))


if __name__ == "__main__":
    unittest.main()
