"""Offer page v2 (index.html): text, order, the one button, nothing made up."""

import os
import re
import shutil
import subprocess
import unittest

from helpers import ROOT, page_text, read, squash, tags

import kitconfig

SECTION_ORDER = [
    "headline", "price", "steps", "files", "music", "languages",
    "money-back", "who", "samples", "limits", "faq",
]
FAQ_IDS = [
    "faq-song", "faq-hd", "faq-label", "faq-photos", "faq-prints",
    "faq-gst", "faq-refund", "faq-otp", "faq-where",
]


def offer_sentences():
    """The reference offer text as two lists of sentences: English, Hinglish."""
    body = read("docs", "offer_v2.txt").split("-" * 70, 1)[1]
    english, hinglish = body.split("HINGLISH VERSION", 1)
    hinglish = hinglish.split("\n", 1)[1]
    out = []
    for part in (english, hinglish):
        sentences = []
        for line in part.splitlines():
            line = line.strip()
            if not line:
                continue
            bare = re.sub(r"\(.*?\)", "", line).strip()
            if bare.isupper():
                continue  # a heading such as WHAT YOU GET
            line = re.sub(r"^(-|\d+\.)\s+", "", line)
            line = re.sub(r"\[[^\]]+\]", "{}", line)
            sentences.extend(s for s in re.split(r"(?<=[.!?])\s+", line) if s)
        out.append(sentences)
    return out


class OfferText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")
        cls.english = page_text(cls.html, skip_class="hi")
        cls.hinglish = page_text(cls.html, skip_class="en")
        cls.en_sentences, cls.hi_sentences = offer_sentences()

    def test_reference_text_was_parsed(self):
        self.assertGreater(len(self.en_sentences), 70)
        self.assertGreater(len(self.hi_sentences), 35)

    def test_english_offer_is_on_the_page_word_for_word(self):
        missing = [s for s in self.en_sentences if s not in self.english]
        self.assertEqual(missing, [], "English offer sentences not found word for word")

    def test_hinglish_offer_is_on_the_page_word_for_word(self):
        missing = [s for s in self.hi_sentences if s not in self.hinglish]
        self.assertEqual(missing, [], "Hinglish offer sentences not found word for word")

    def test_each_language_view_hides_the_other(self):
        self.assertIn("Kaise hota hai:", self.hinglish)
        self.assertNotIn("Kaise hota hai:", self.english)
        self.assertIn("Honest limits", self.english)
        self.assertNotIn("Honest limits", self.hinglish)

    def test_says_ai_assisted_in_both_languages(self):
        self.assertIn("The film is AI-assisted.", self.english)
        self.assertIn("The narrator is an AI voice.", self.english)
        self.assertIn("Film AI ki madad se banti hai.", self.hinglish)
        self.assertIn("narration AI ki awaaz mein hota hai", self.hinglish)

    def test_hard_refusals_are_stated(self):
        self.assertIn("We do not make a person who has died speak or move.", self.english)
        self.assertIn("No film songs. No copied voices.", self.english)
        self.assertIn("Jo log ab nahi rahe, unhe bolta ya hilta hua nahi dikhate.", self.hinglish)
        self.assertIn("Hum kisi ki awaaz copy nahi karte.", self.hinglish)

    def test_otp_line_in_both_languages(self):
        self.assertIn("We never ask for an OTP or PIN.", self.english)
        self.assertIn("Hum kabhi OTP ya PIN nahi maangte.", self.hinglish)


class OfferStructure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")
        cls.tags = tags(cls.html)
        cls.cfg = kitconfig.load_config()

    def ids(self):
        return [a["id"] for _, a in self.tags if "id" in a]

    def test_sections_come_in_the_planned_order(self):
        ids = self.ids()
        places = [ids.index(name) for name in SECTION_ORDER]
        self.assertEqual(places, sorted(places))

    def test_price_box_is_near_the_top_in_both_languages(self):
        before = self.html.split('id="price"', 1)[0]
        for skip in ("hi", "en"):
            text = page_text(before + ">", skip_class=skip)
            self.assertLess(len(text), 420, "too much text above the price box")
        price = self.html.split('id="price"', 1)[1].split('id="price-more"', 1)[0]
        self.assertIn("Rs 999", page_text("<div " + price, skip_class="hi"))
        self.assertIn("Rs 1,499", page_text("<div " + price, skip_class="en"))
        self.assertIn("$29", price)
        self.assertIn("$39", price)

    def test_hinglish_first_with_an_english_switch(self):
        html_tag = [a for t, a in self.tags if t == "html"][0]
        self.assertEqual(html_tag.get("lang"), "hi-Latn")
        box = [a for t, a in self.tags if t == "input"]
        self.assertEqual(len(box), 1, "the language switch is the only input")
        self.assertEqual(box[0].get("id"), "lang-en")
        self.assertNotIn("checked", box[0])
        self.assertTrue(any(t == "label" and a.get("for") == "lang-en" for t, a in self.tags))
        self.assertIn("#lang-en:not(:checked) ~ .wrap .en{display:none}", self.html)
        self.assertIn("#lang-en:checked ~ .wrap .hi{display:none}", self.html)

    def test_one_whatsapp_button_and_no_form(self):
        self.assertEqual(self.html.count("wa.me/"), 1)
        self.assertNotIn("api.whatsapp.com", self.html)
        self.assertEqual(self.ids().count("wa"), 1)
        links = [a for t, a in self.tags if t == "a"]
        self.assertEqual(len([a for a in links if a.get("id") == "wa"]), 1)
        for attrs in links:
            if attrs.get("id") != "wa":
                self.assertNotIn("wa.me", attrs.get("href", ""))
        for tag, _ in self.tags:
            self.assertNotIn(tag, ("form", "textarea", "select", "button", "iframe"))

    def test_button_message_carries_a_source_tag_from_the_url(self):
        script = self.html.rsplit("<script>", 1)[1]
        self.assertIn("sourceTag(window.location.search)", script)
        self.assertIn('" (code: " + tag + ")"', script)
        self.assertIn("encodeURIComponent(msg)", script)
        for kind in ('"ref-"', '"ad-"', '"organic"'):
            self.assertIn(kind, script)

    def test_six_music_slots_and_no_audio_until_config_names_one(self):
        slots = [a for _, a in self.tags if "data-slot" in a]
        self.assertEqual([a["data-slot"] for a in slots], list("123456"))
        self.assertNotIn("audio", [t for t, _ in self.tags])

    def test_sample_section_ships_hidden_and_empty(self):
        section = [a for t, a in self.tags if a.get("id") == "samples"][0]
        self.assertIn("hidden", section)
        for tag, _ in self.tags:
            self.assertNotIn(tag, ("video", "img", "picture", "source"))
        self.assertEqual(self.cfg["samples"], [])
        script = self.html.rsplit("<script>", 1)[1]
        self.assertIn("filled(x.public_consent_date)", script)

    def test_faq_answers_the_panel_questions(self):
        ids = self.ids()
        for name in FAQ_IDS:
            self.assertIn(name, ids)
        gst = self.html.split('id="faq-gst"', 1)[1].split("</details>", 1)[0]
        self.assertIn('data-cfg="tax_line_en"', gst)
        self.assertIn('data-cfg="tax_line_hinglish"', gst)

    def test_who_we_are_reads_everything_from_config(self):
        who = self.html.split('id="who"', 1)[1].split("</section>", 1)[0]
        for key in ("founder_name", "city", "business_name", "whatsapp_display"):
            self.assertIn('data-cfg="%s"' % key, who)
        self.assertIn('id="founder-photo"', who)

    def test_every_config_key_the_page_uses_exists(self):
        for _, attrs in self.tags:
            if "data-cfg" in attrs:
                self.assertIn(attrs["data-cfg"], self.cfg)
        script = self.html.rsplit("<script>", 1)[1]
        for key in set(re.findall(r"\bC\.([a-z_]+)", script)):
            self.assertIn(key, self.cfg)

    def test_no_framework_no_outside_file(self):
        scripts = [a.get("src") for t, a in self.tags if t == "script" and "src" in a]
        self.assertEqual(scripts, ["config.js"])
        self.assertNotIn("link", [t for t, _ in self.tags])
        outside = re.findall(r"https?://[^\s\"'<>)]+", self.html)
        self.assertEqual(outside, ["https://wa.me/"])

    def test_page_is_under_200_kb_without_media(self):
        size = sum(
            os.path.getsize(os.path.join(ROOT, name))
            for name in ("index.html", "config.js")
        )
        self.assertLess(size, 200 * 1024)

    def test_no_countdown_no_reviews_no_customer_counts(self):
        low = re.sub(r"<!--.*?-->", "", self.html, flags=re.S).lower()
        for word in ("countdown", "setinterval", "settimeout", "testimonial",
                     "offer ends", "hurry", "limited time", "trustpilot", "★"):
            self.assertNotIn(word, low)
        for _, attrs in self.tags:
            for key in ("id", "class"):
                self.assertNotRegex(attrs.get(key) or "", r"review|rating|star|testimon")
        visible = squash(page_text(self.html))
        self.assertNotRegex(
            visible,
            r"(?i)\d[\d,]*\+?\s*(happy\s+)?(families|customers|parivar|khush)",
        )

    def test_team_note_exists_and_ships_hidden_until_script_runs(self):
        note = [a for _, a in self.tags if a.get("id") == "team-note"][0]
        self.assertIn("hidden", note)
        self.assertIn("this page is not ready to go live", self.html)


def run_source_tag(query):
    """Run the page's own sourceTag() with node, if node is on this machine."""
    script = read("index.html").rsplit("<script>", 1)[1]
    body = script.split("function sourceTag(query) {", 1)[1].split("window.kitSourceTag", 1)[0]
    code = "function sourceTag(query) {" + body + "\nconsole.log(sourceTag(process.argv[1]));"
    done = subprocess.run(
        ["node", "-e", code, query], capture_output=True, text=True, timeout=30
    )
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    return done.stdout.strip()


def node_works():
    if not shutil.which("node"):
        return False
    try:
        return subprocess.run(["node", "-e", "0"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@unittest.skipUnless(node_works(), "no working node here; the page script is checked by text only")
class SourceTagInTheBrowserScript(unittest.TestCase):
    """Optional: uses node only to run the page's plain JavaScript. No network."""

    def test_source_tags(self):
        cases = {
            "": "organic",
            "?lang=en": "organic",
            "?src=ad-meta1": "ad-meta1",
            "?src=AD-Meta1": "ad-meta1",
            "?utm_source=meta&utm_medium=cpc": "ad-meta",
            "?utm_medium=paid_social": "ad",
            "?utm_medium=paid": "ad",
            "?src=alumni-group": "organic-alumni-group",
            "?utm_source=insta": "organic-insta",
            "?ref=K7Q2": "ref-k7q2",
            "?ref=K7Q2&src=ad-meta1": "ref-k7q2",
            "?src=<script>alert(1)</script>": "organic-scriptalert1script",
            "?src=" + "x" * 80: "organic-" + "x" * 20,
        }
        for query, want in cases.items():
            self.assertEqual(run_source_tag(query), want, query)


if __name__ == "__main__":
    unittest.main()
