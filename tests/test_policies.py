"""Six policy drafts: each marked DRAFT, each from config.js, nothing invented."""

import os
import re
import unittest

from helpers import ROOT, page_text, read, tags

import kitconfig

PAGES = ["about", "contact", "delivery", "refund", "terms", "privacy"]
DRAFT_LINE = "DRAFT: a lawyer must review this before it goes live"


class PolicyPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = kitconfig.load_config()
        cls.html = {name: read("policies", name + ".html") for name in PAGES}
        cls.text = {name: page_text(html) for name, html in cls.html.items()}
        cls.tags = {name: tags(html) for name, html in cls.html.items()}

    def test_all_six_pages_exist(self):
        for name in PAGES:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "policies", name + ".html")))

    def test_draft_line_is_the_first_thing_on_every_page(self):
        for name in PAGES:
            self.assertTrue(
                self.text[name].startswith(DRAFT_LINE),
                "%s must start with the draft line" % name,
            )
            self.assertIn("DRAFT", self.html[name].split("<title>", 1)[1].split("</title>", 1)[0])

    def test_every_page_says_the_films_are_ai_assisted(self):
        for name in PAGES:
            self.assertIn("Every film we make is AI-assisted.", self.text[name])
            self.assertIn("The narrator is an AI voice.", self.text[name])

    def test_names_addresses_and_numbers_come_from_config(self):
        for name in PAGES:
            for _, attrs in self.tags[name]:
                if "data-cfg" in attrs:
                    self.assertIn(attrs["data-cfg"], self.cfg, name)
            text = self.text[name]
            self.assertNotRegex(text, r"\d{7,}", "%s: a phone-like number is typed in" % name)
            self.assertNotRegex(text, r"[\w.]+@[\w.]+\.\w+", "%s: an email is typed in" % name)
            self.assertNotIn(self.cfg["brand_name"], self.html[name])
            scripts = [a.get("src") for t, a in self.tags[name] if t == "script"]
            self.assertEqual(scripts, ["../config.js", "policy.js"])

    def test_placeholders_only_as_config_slots_or_marked_team_notes(self):
        for name in PAGES:
            left = re.findall(r"\[[^\]]*\]", self.text[name])
            for item in left:
                self.assertRegex(
                    item,
                    r"^\[(TEAM|LAWYER|ACCOUNTANT) (TO|\.\.\.)",
                    "%s: unexpected placeholder %s" % (name, item),
                )

    def test_contact_page_uses_config_for_every_detail(self):
        html = self.html["contact"]
        for key in ("whatsapp_display", "email", "business_name", "business_address",
                    "founder_name", "city", "grievance_name"):
            self.assertIn('data-cfg="%s"' % key, html)
        self.assertIn("We never ask for an OTP or PIN.", self.text["contact"])

    def test_privacy_covers_the_five_points(self):
        text = self.text["privacy"]
        self.assertIn("We use them only for your film.", text)
        self.assertIn("We delete them within 30 days, or sooner if you ask.", text)
        self.assertIn("Sooner, on request.", text)
        self.assertIn("For photos of children we need a parent's consent.", text)
        self.assertIn("We show a film as a sample only with separate written consent.", text)

    def test_privacy_says_where_ai_services_get_data(self):
        text = self.text["privacy"]
        self.assertIn("AI writing service", text)
        self.assertIn("Your photos are not sent to it.", text)
        self.assertIn("AI voice service", text)
        self.assertIn('data-cfg="voice_service"', self.html["privacy"])
        self.assertIn("We do not copy anyone's voice.", text)

    def test_refund_page_keeps_the_promise_as_written(self):
        text = self.text["refund"]
        self.assertIn("Late: full refund, and you still get the film.", text)
        self.assertIn(
            "Not happy after the changes: tell us within 3 days of delivery. "
            "Full refund. We start it the same day.",
            text,
        )
        self.assertIn("You pay only after you have seen the preview of your own film.", text)
        self.assertIn("We never ask for an OTP or PIN.", text)

    def test_delivery_is_digital_on_whatsapp(self):
        text = self.text["delivery"]
        self.assertIn("Every film is a digital file.", text)
        self.assertIn("The film reaches you on WhatsApp within 24 hours of payment.", text)
        self.assertIn("Order at least 3 days before the function.", text)

    def test_terms_state_the_refusals(self):
        text = self.text["terms"]
        self.assertIn(
            "No film songs. No copied voices. No celebrity faces or voices. "
            "We do not make a person who has died speak or move.",
            text,
        )
        self.assertIn("HAAN or YES", text)

    def test_no_forms_no_outside_files_no_reviews(self):
        for name in PAGES:
            for tag, attrs in self.tags[name]:
                self.assertNotIn(tag, ("form", "input", "iframe", "img", "video", "link"))
                for key in ("id", "class"):
                    self.assertNotRegex(attrs.get(key) or "", r"review|rating|testimon")
            self.assertEqual(re.findall(r"https?://", self.html[name]), [], name)

    def test_pages_link_to_each_other_and_back(self):
        for name in PAGES:
            hrefs = [a.get("href") for t, a in self.tags[name] if t == "a"]
            self.assertIn("../index.html", hrefs)
            for other in PAGES:
                if other != name:
                    self.assertIn(other + ".html", hrefs, "%s does not link to %s" % (name, other))

    def test_offer_page_links_to_all_six(self):
        hrefs = [a.get("href") for t, a in tags(read("index.html")) if t == "a"]
        for name in PAGES:
            self.assertIn("policies/%s.html" % name, hrefs)

    def test_every_local_link_points_to_a_file_that_exists(self):
        pages = {"index.html": read("index.html")}
        pages.update({"policies/%s.html" % n: h for n, h in self.html.items()})
        for path, html in pages.items():
            base = os.path.dirname(os.path.join(ROOT, path))
            for tag, attrs in tags(html):
                target = attrs.get("href") if tag == "a" else attrs.get("src") if tag == "script" else None
                if not target or target.startswith("#"):
                    continue
                self.assertTrue(
                    os.path.isfile(os.path.normpath(os.path.join(base, target))),
                    "%s links to a missing file: %s" % (path, target),
                )

    def test_filler_script_writes_text_only(self):
        script = read("policies", "policy.js")
        self.assertIn("textContent", script)
        self.assertNotIn("innerHTML", script)


if __name__ == "__main__":
    unittest.main()
