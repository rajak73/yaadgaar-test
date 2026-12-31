"""Tests for tools/check_pages.py: no page may carry a testimonial or review section.

Every bad page here is made up for the test. Standard library only. No network.
"""

import io
import os
import tempfile
import unittest

from helpers import ROOT, read

import check_pages


def kinds(html):
    return sorted({problem.kind for problem in check_pages.check_html(html, "made_up.html")})


# name -> (made-up bad markup, the kind of problem that must be reported)
BAD_PAGES = {
    "section id": ('<section id="testimonials"><h2>Kind words</h2><p>x</p></section>', "label"),
    "class": ('<div class="customer-reviews box">x</div>', "label"),
    "camel-case id": ('<div id="customerReviews">x</div>', "label"),
    "words run together": ('<div class="happycustomers">x</div>', "label"),
    "data attribute": ('<div data-section="reviews">x</div>', "label"),
    "link to the section": ('<a href="#reviews">See more</a>', "label"),
    "stars class": ('<span class="stars">x</span>', "label"),
    "heading": ("<h2>What our customers say</h2>", "heading"),
    "one-word heading": ("<h2>Reviews</h2>", "heading"),
    "testimonials heading": ("<h3>Testimonials</h3>", "heading"),
    "FAQ question": ("<details><summary>Where are your reviews?</summary><p>x</p></details>", "heading"),
    "link text": ('<a href="more.html">Reviews</a>', "heading"),
    "aria-label": ('<section aria-label="Customer reviews">x</section>', "heading"),
    "Hinglish heading": ("<h2>Hamare customers kya kehte hain</h2>", "heading"),
    "Hindi heading": ("<h2>ग्राहकों की राय</h2>", "heading"),
    "blockquote": ("<blockquote>Bahut accha.</blockquote>", "quote"),
    "cite": ("<p>Very nice <cite>[NAME]</cite></p>", "quote"),
    "inline quote": ("<p><q>Very nice</q></p>", "quote"),
    "star symbols": ("<p>★★★★★</p>", "rating"),
    "score out of five": ("<p>Rated 4.8/5 by families.</p>", "rating"),
    "out of 5": ("<p>4.9 out of 5 on average.</p>", "rating"),
    "five-star": ("<p>A 5-star service.</p>", "rating"),
    "rating in the description": ('<meta name="description" content="Rated 4.9/5 by customers">', "rating"),
    "rating in alt text": ('<img src="a.jpg" alt="5 stars">', "rating"),
    "claim": ("<p>Read our customer reviews below.</p>", "claim"),
    "testimonial in a sentence": ("<p>Here is a testimonial from a buyer.</p>", "claim"),
    "happy families count": ("<p>500+ happy families.</p>", "claim"),
    "review count": ("<p>Over 120 reviews so far.</p>", "claim"),
    "schema.org type": ('<div itemscope itemtype="https://schema.org/Review">x</div>', "structured"),
    "schema.org property": ('<span itemprop="ratingValue">5</span>', "structured"),
    "JSON-LD": ('<script type="application/ld+json">{"@type":"Product",'
                '"aggregateRating":{"ratingValue":5}}</script>', "structured"),
    "widget script": ('<script src="https://widget.trustpilot.com/bootstrap/v5/tp.widget.bootstrap.min.js">'
                      "</script>", "widget"),
    "widget frame": ('<iframe src="https://apps.elfsight.com/widget/x"></iframe>', "widget"),
    "built by script": ("<script>el.innerHTML = '<div class=\"testimonial\">' + t + \"</div>\";</script>",
                        "script"),
    "left in the styles": ("<style>.reviews { color: red }</style>", "script"),
}

# name -> markup that is honest and must pass
GOOD_PAGES = {
    "honest line, English": "<li>We are a new seller. We have no customer reviews yet.</li>",
    "honest line, Hinglish": "<li>Hum naye hain. Abhi koi customer review nahi hai.</li>",
    "draft line": '<div class="draft">DRAFT: a lawyer must review this before it goes live</div>',
    "the word preview": ('<section id="preview" class="preview-note"><h2>Free preview</h2>'
                         '<p>You see a preview of your own film first.</p><a href="#preview">Preview</a>'
                         "</section><script>var previewAt = 1; var Preview = 2;</script>"
                         "<style>.preview { color: red }</style>"),
    "review as a verb": "<p>A person reviews every script before it is sent.</p>",
    "a promise not to": "<p>We never write reviews ourselves.</p>",
    "a note to editors": "<!-- Do not add a testimonials or reviews section, or any count. -->",
    "dates and counts": "<p>Deliver by 3/5/2027 or 14/5/2027. Choose 1 of 6 tracks. 2 of the first 10.</p>",
    "class names that only look close": '<div class="celebrating narrating start has-samples">x</div>',
    "viewport": '<meta name="viewport" content="width=device-width, initial-scale=1">',
    "script comments": '<script>// a lawyer must review this\n/* review later */ var x = "https://example.com/a";'
                       "</script>",
}


class RealPagesAreClean(unittest.TestCase):
    def test_every_page_in_the_repo_passes(self):
        files, problems = check_pages.check_tree(ROOT)
        self.assertEqual([str(p) for p in problems], [])

    def test_it_really_looked_at_the_pages(self):
        files, problems = check_pages.check_tree(ROOT)
        for name in ("index.html", "policies/about.html", "policies/contact.html", "policies/delivery.html",
                     "policies/refund.html", "policies/terms.html", "policies/privacy.html",
                     "policies/policy.js"):
            self.assertIn(name, files)
        self.assertNotIn("config.js", files)

    def test_the_honest_lines_are_on_the_offer_page(self):
        html = read("index.html")
        self.assertIn("We are new and have no customer reviews yet.", html)
        self.assertIn("Abhi koi customer review nahi hai.", html)

    def test_a_heading_may_say_the_honest_line_and_nothing_more(self):
        self.assertEqual(kinds("<details><summary>Why are there no reviews?</summary><p>We are new.</p></details>"), [])
        self.assertEqual(kinds("<details><summary>Abhi koi customer review nahi hai. Kyon?</summary><p>x</p></details>"), [])
        self.assertIn("heading", kinds("<h2>No reviews yet? Read our customer reviews</h2>"))
        self.assertIn("heading", kinds("<h2>We have no reviews, only testimonials</h2>"))


class BadPagesAreCaught(unittest.TestCase):
    def test_each_kind_of_section_is_reported(self):
        for name, (html, kind) in BAD_PAGES.items():
            with self.subTest(name):
                self.assertIn(kind, kinds(html))

    def test_a_whole_made_up_section(self):
        html = ("<!DOCTYPE html><html><body>\n"
                "<h1>Films</h1>\n"
                '<section class="reviews">\n'
                "<h2>What families say</h2>\n"
                "<blockquote>[MADE-UP PRAISE]</blockquote>\n"
                "<p>★★★★★ 4.9/5</p>\n"
                "</section>\n"
                "</body></html>\n")
        problems = check_pages.check_html(html, "made_up.html")
        self.assertEqual(sorted({p.kind for p in problems}), ["heading", "label", "quote", "rating"])
        self.assertEqual(sorted({p.line for p in problems}), [3, 4, 5, 6])
        self.assertTrue(all(str(p).startswith("made_up.html:") for p in problems))

    def test_a_section_hidden_in_a_comment_is_reported(self):
        html = '<p>ok</p>\n<!--\n<section id="reviews">\n<h2>Reviews</h2>\n</section>\n-->\n'
        problems = check_pages.check_html(html, "made_up.html")
        self.assertEqual([p.line for p in problems], [3, 4])
        for problem in problems:
            self.assertIn("inside an HTML comment", problem.message)

    def test_a_hidden_section_is_still_reported(self):
        self.assertIn("label", kinds('<section id="reviews" hidden><p>x</p></section>'))

    def test_a_script_file_is_checked(self):
        problems = check_pages.check_js('var a = 1;\nvar box = "testimonial";\n', "made_up.js")
        self.assertEqual([(p.line, p.kind) for p in problems], [(2, "script")])
        problems = check_pages.check_js('load("https://cdn.judge.me/widget.js");\n', "made_up.js")
        self.assertEqual([p.kind for p in problems], ["widget"])

    def test_a_dishonest_line_next_to_an_honest_one_is_reported(self):
        html = "<p>We have no customer reviews yet. Read our customer reviews below.</p>"
        self.assertEqual(kinds(html), ["claim"])


class HonestPagesPass(unittest.TestCase):
    def test_honest_lines_and_look_alikes_pass(self):
        for name, html in GOOD_PAGES.items():
            with self.subTest(name):
                self.assertEqual([str(p) for p in check_pages.check_html(html, "made_up.html")], [])

    def test_long_text_caught_by_an_unclosed_link_is_not_a_heading(self):
        html = '<a href="x.html">Home<p>' + ("word " * 80) + "A lawyer must review this.</p>"
        self.assertEqual(kinds(html), [])


class CommandLine(unittest.TestCase):
    def run_main(self, argv=None, root=None):
        out = io.StringIO()
        code = check_pages.main(argv or [], out=out, root=root)
        return code, out.getvalue()

    def test_the_repo_passes_with_exit_0(self):
        code, text = self.run_main(root=ROOT)
        self.assertEqual(code, 0)
        self.assertIn("No testimonial or review section", text)

    def test_a_bad_page_fails_with_exit_1_and_names_the_line(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(os.path.join(folder, "policies"))
            # Not the offer page (no offer structure is asked of it), and it says AI-assisted.
            with open(os.path.join(folder, "films.html"), "w", encoding="utf-8") as handle:
                handle.write("<h1>AI-assisted films</h1>\n<p>We have no customer reviews yet.</p>\n")
            with open(os.path.join(folder, "policies", "about.html"), "w", encoding="utf-8") as handle:
                handle.write("<h1>About our AI-assisted films</h1>\n\n<h2>Testimonials</h2>\n")
            code, text = self.run_main(root=folder)
        self.assertEqual(code, 1)
        self.assertIn("policies/about.html:3: heading:", text)
        self.assertNotIn("films.html:", text)
        self.assertIn("FAILED: 1 problem in 1 of 2 files.", text)

    def test_named_files_only(self):
        with tempfile.TemporaryDirectory() as folder:
            good = os.path.join(folder, "good.html")
            bad = os.path.join(folder, "bad.html")
            with open(good, "w", encoding="utf-8") as handle:
                handle.write("<h1>Free preview</h1>\n")
            with open(bad, "w", encoding="utf-8") as handle:
                handle.write('<div class="testimonial">x</div>\n')
            self.assertEqual(self.run_main([good])[0], 0)
            self.assertEqual(self.run_main([bad])[0], 1)
            self.assertEqual(self.run_main([os.path.join(folder, "missing.html")])[0], 2)

    def test_no_page_at_all_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            code, text = self.run_main(root=folder)
        self.assertEqual(code, 2)
        self.assertIn("Nothing was checked", text)

    def test_config_and_private_folders_are_left_out(self):
        with tempfile.TemporaryDirectory() as folder:
            for sub in ("orders", ".hidden"):
                os.mkdir(os.path.join(folder, sub))
                with open(os.path.join(folder, sub, "x.html"), "w", encoding="utf-8") as handle:
                    handle.write("<h2>Reviews</h2>\n")
            with open(os.path.join(folder, "config.js"), "w", encoding="utf-8") as handle:
                handle.write('window.KIT_CONFIG = {"note": "testimonial", "unpaid_delete_days": 7, '
                             '"paid_delete_days": 30};\n')
            with open(os.path.join(folder, "films.html"), "w", encoding="utf-8") as handle:
                handle.write("<h1>AI-assisted films</h1>\n")
            self.assertEqual(check_pages.find_files(folder), ["films.html"])
            self.assertEqual(self.run_main(root=folder)[0], 0)


if __name__ == "__main__":
    unittest.main()
