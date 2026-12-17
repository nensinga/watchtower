import unittest

from watchtower.pages.extract import extract

PAGE = """<html><head><title>x</title><script>var a = "hidden";</script></head><body>
<nav><a href="/">Home</a></nav>
<div id="main"><h1>Products</h1><p>Robot <b>dog</b> &amp; friends</p>
<img src="/img/dog.png" alt="Robot dog photo"><img src="data:image/png;base64,AAA"></div>
<footer>© 2026</footer></body></html>"""


class ExtractTests(unittest.TestCase):
    def test_visible_text_only(self):
        snap = extract(PAGE, "https://shop.test/")
        self.assertIn("Robot dog & friends", snap.lines)
        self.assertFalse(any("hidden" in line for line in snap.lines))
        self.assertEqual(snap.images, ["https://shop.test/img/dog.png"])

    def test_element_scope(self):
        snap = extract(PAGE, "https://shop.test/", element_id="main")
        self.assertNotIn("Home", snap.lines)
        self.assertNotIn("© 2026", snap.lines)
        self.assertIn("Products", snap.lines)


if __name__ == "__main__":
    unittest.main()
