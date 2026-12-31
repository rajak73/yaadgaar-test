"""Offer page for India (index.html), offer v3: what it says, in what order, and what it must not say."""

import os
import re
import shutil
import subprocess
import unittest

from helpers import ROOT, page_text, read, squash, tags

import kitconfig
import tracker

SECTION_ORDER = ["headline", "ai", "price", "steps", "promise", "film", "who", "faq"]
FAQ_IDS = [
    "faq-preview", "faq-free", "faq-family", "faq-change", "faq-length", "faq-voice", "faq-late",
    "faq-song", "faq-sibling", "faq-prints", "faq-photos", "faq-ai", "faq-pay", "faq-refund",
    "faq-new", "faq-self", "faq-hall", "faq-gst", "faq-where",
]
# Words of the first plan. None may be left on the page or in config.js.
FIRST_PLAN = (
    r"\$\s?\d", r"\b29\b", r"\b39\b", r"15[- ]second", r"15 sec", r"face movement", r"chehre mein movement",
    r"razorpay", r"6 (licensed )?(tracks|dhun)", r"1 of 6", r"vertical cut", r"status (video|cut)",
    r"one tap", r"seedha chalne wala", r"voice message", r"names? recording", r"naamon ki recording",
    r"round of changes", r"baar badlav", r"parents' number", r"within 1 hour", r"1 ghante",
    r"Indian bank account", r"Indian account", r"watermark",
)


def view(html, lang):
    """The text one language's reader sees: 'hi' or 'en'."""
    return page_text(html, skip_class="en" if lang == "hi" else "hi")


class OfferText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")
        cls.english = view(cls.html, "en")
        cls.hinglish = view(cls.html, "hi")

    def test_each_language_view_hides_the_other(self):
        self.assertIn("Kaise hota hai", self.hinglish)
        self.assertNotIn("Kaise hota hai", self.english)
        self.assertIn("How it works", self.english)
        self.assertNotIn("How it works", self.hinglish)

    def test_prices_are_the_decisions_and_by_upi(self):
        self.assertIn("60-second film: Rs {:,}.".format(tracker.OFFER_PRICES_INR[60]), self.english)
        self.assertIn("2-minute film: Rs {:,}.".format(tracker.OFFER_PRICES_INR[120]), self.english)
        self.assertIn("Pay by UPI.", self.english)
        self.assertIn("60 second ki film: Rs 999.", self.hinglish)
        self.assertIn("2 minute ki film: Rs 1,499.", self.hinglish)
        self.assertIn("Payment UPI se.", self.hinglish)
        for text in (self.english, self.hinglish):
            self.assertEqual(sorted(set(re.findall(r"Rs (\d[\d,]*\d)", text))), ["1,499", "999"])
        self.assertIn("One payment. No subscription. No paid extras.", self.english)

    def test_whole_film_preview_before_payment_in_plain_words(self):
        for wanted in (
            "Watch the whole film before you pay.",
            "You get your whole film to watch. You pay nothing for this.",
            "small and a little blurry, like a video forwarded on WhatsApp",
            'a "PREVIEW" band that keeps moving across the picture',
            'a soft voice that says "preview" about every 20 seconds',
            "You pay only after you have watched your whole film.",
            'with no "PREVIEW" band and no spoken "preview"',
            "It reaches you in the chat within 24 hours of payment.",
        ):
            with self.subTest(wanted):
                self.assertIn(wanted, self.english)
        for wanted in (
            "Paisa dene se pehle poori film dekhiye.",
            "Aapko apni poori film dekhne ko milti hai. Iske liye kuch nahi dena.",
            'Us par "PREVIEW" ki patti chalti rehti hai',
            'lagbhag har 20 second par halki awaaz mein "preview" sunai deta hai',
            "Apni poori film dekhne ke baad hi paisa dena hai.",
        ):
            with self.subTest(wanted):
                self.assertIn(wanted, self.hinglish)
        # The pixel numbers are said once, in the FAQ.
        self.assertEqual(self.english.count("640x360"), 1)
        self.assertEqual(self.english.count("1080p"), 1)

    def test_the_four_fixed_change_types(self):
        line = ("You can ask us to fix four things: a name, a fact, a photo or the music. If a fact is wrong, "
                "we correct it or take it out. We do not reword the story. If the story does not feel right "
                "to you, do not pay. You owe nothing.")
        self.assertEqual(self.english.count(line), 2)             # the step and the FAQ
        self.assertIn("Aap chaar cheezein theek karwa sakte hain: naam, koi fact, photo ya music.", self.hinglish)
        self.assertEqual(tracker.CHANGE_TYPES, ("name", "fact", "photo", "track"))
        self.assertIn("We do not make other lengths.", self.english)

    def test_money_back_terms(self):
        for wanted in (
            "if the film misses the date and time we wrote in the chat, you get a full refund, "
            "and you still get the film.",
            "tell us within 3 days of getting the clean film. Full refund. We start the refund the same day.",
            "If you do not buy: nothing to pay, and we delete your photos",
        ):
            with self.subTest(wanted):
                self.assertIn(wanted, self.english)
        self.assertIn("poora paisa wapas, aur film bhi milegi.", self.hinglish)
        self.assertIn("saaf film milne ke 3 din ke andar bata dijiye. Poora paisa wapas.", self.hinglish)

    def test_one_delete_period_stated_the_same_way_every_time(self):
        cfg = kitconfig.load_config()
        self.assertEqual(cfg["unpaid_delete_days"], tracker.UNPAID_DELETE_AFTER_DAYS)
        self.assertEqual(cfg["paid_delete_days"], tracker.DELETE_AFTER_DAYS)
        unpaid_en = "we delete your photos within %d days of the day they arrive" % cfg["unpaid_delete_days"]
        unpaid_hi = ("hum aapki photos unke aane ke din se %d din ke andar delete kar dete hain"
                     % cfg["unpaid_delete_days"])
        self.assertEqual(self.english.lower().count(unpaid_en), 3)
        self.assertEqual(self.hinglish.lower().count(unpaid_hi), 3)
        self.assertIn("If you buy, we delete your photos within %d days of the day we send the clean film, "
                      "or sooner if you ask." % cfg["paid_delete_days"], self.english)
        self.assertIn("saaf film bhejne ke din se %d din ke andar photos delete kar dete hain"
                      % cfg["paid_delete_days"], self.hinglish)
        # Every number of days next to the word delete is one of the two periods, tagged for the page check.
        for text in (self.english, self.hinglish):
            for sentence in re.split(r"(?<=[.!?])\s+", text):
                if "delete" in sentence.lower():
                    for days in re.findall(r"(\d+) (?:days|din)\b", sentence):
                        self.assertIn(int(days), (cfg["unpaid_delete_days"], cfg["paid_delete_days"]), sentence)
        tagged = [(a["data-days"]) for _, a in tags(self.html) if "data-days" in a]
        self.assertEqual(tagged.count("unpaid"), 6)
        self.assertEqual(tagged.count("paid"), 2)
        self.assertEqual(len(re.findall(r'<span data-days="unpaid">7</span>', self.html)), 6)
        self.assertEqual(len(re.findall(r'<span data-days="paid">30</span>', self.html)), 2)

    def test_what_ai_does_and_does_not_do(self):
        for wanted in (
            "What AI does here: it writes the words and makes the voice. Nothing is done to faces.",
            "This film is AI-assisted. Software writes the script, makes the narrator's voice and builds the film.",
            "A person checks the script against your answers, listens to every name and watches every film.",
            'A small "AI-assisted" line stays on the film and on the end card. We do not remove it.',
            "A narrator's voice made by software. It is not a human narrator and not anyone in your family.",
        ):
            with self.subTest(wanted):
                self.assertIn(wanted, self.english)
        for wanted in (
            "AI yahan kya karta hai: kahani likhta hai aur awaaz banata hai. Chehron ke saath kuch nahi hota.",
            "Yeh film AI ki madad se banti hai (AI-assisted).",
            "Software script likhta hai, awaaz banata hai aur film jodta hai.",
            "Hum ise hatate nahi.",
        ):
            with self.subTest(wanted):
                self.assertIn(wanted, self.hinglish)

    def test_what_the_team_will_not_do(self):
        self.assertIn("What we never do: make a face move or speak. Copy anyone's voice. Make a voice for "
                      "someone who has died. Use film songs or celebrity faces. Show your film to anyone "
                      "without your separate written yes.", self.english)
        self.assertIn("We do not make a person who has died speak or move.", self.english)
        self.assertIn("We do not hold a licence for film songs, so we never put one in the file.", self.english)
        self.assertIn("Hum yeh kabhi nahi karte: chehre ko hilana ya bulwana. Kisi ki awaaz copy karna.",
                      self.hinglish)
        self.assertIn("unhe hum bolta ya hilta hua nahi dikhate", self.hinglish)
        self.assertIn("Your photos stay still, with slow zoom and pan.", self.english)
        self.assertIn("Aapki photos still rehti hain, bas halka zoom aur pan.", self.hinglish)

    def test_who_the_buyer_talks_to(self):
        self.assertIn("You talk to one person: {}, in {}.", self.english)
        self.assertIn("{} answers on WhatsApp from 9 am to 9 pm, India time.", self.english)
        self.assertIn("The name you see when you pay: {}.", self.english)
        self.assertIn("Aap ek hi insaan se baat karte hain: {}, {} se.", self.hinglish)
        self.assertIn("We never ask for an OTP, a PIN or a screen share. We never send a collect request.",
                      self.english)
        self.assertIn("Hum kabhi OTP, PIN ya screen share nahi maangte.", self.hinglish)

    def test_no_reviews_is_said_once_at_the_top_and_once_in_the_faq(self):
        self.assertEqual(self.english.count("We are new and have no customer reviews yet."), 1)
        self.assertEqual(self.english.count("Why are there no reviews?"), 1)
        self.assertEqual(len(re.findall(r"(?i)(?<!p)reviews?", self.english)), 2)
        self.assertEqual(self.hinglish.count("Abhi koi customer review nahi hai."), 2)
        self.assertEqual(len(re.findall(r"(?i)(?<!p)reviews?", self.hinglish)), 2)

    def test_photos_answer_says_only_what_the_tools_make_true_and_marks_the_rest(self):
        answer = self.html.split('id="en-faq-photos"', 1)[1].split("</details>", 1)[0]
        text = page_text("<div " + answer)
        self.assertIn("Our film tools do not send your photos to any AI service", text)
        self.assertIn("Two outside AI services get text only: {} gets your answers and the names", text)
        self.assertIn("Those services may keep that text for their own period. We cannot delete it there.", text)
        self.assertIn("[TEAM: say here, truthfully, where a buyer's photos are kept", text)
        self.assertIn("The small marked preview we sent you stays on your phone. We cannot take it back.", text)
        self.assertIn('data-cfg="writing_service"', answer)
        self.assertIn('data-cfg="voice_service"', answer)
        # The page never says, as a fact, where photos sit or that an outside service deletes anything.
        for text in (self.english, self.hinglish):
            self.assertNotRegex(text, r"(?i)photos stay in this (whatsapp )?chat")
            self.assertNotRegex(text, r"(?i)one work computer")
        # The script writer really is built for the service the config names.
        import script_writer
        self.assertIn("anthropic", script_writer.API_URL)
        self.assertIn("Anthropic", kitconfig.load_config()["writing_service"])

    def test_nothing_of_the_first_plan_is_left(self):
        for name in ("index.html", "config.js"):
            text = read(name)
            for pattern in FIRST_PLAN:
                if name == "config.js" and pattern == r"\$\s?\d":
                    continue          # config.js explains the abroad lock and names the abroad prices
                with self.subTest(name, pattern=pattern):
                    self.assertIsNone(re.search(pattern, text, re.I))
        # 30 days appears only for buyers who paid.
        for text in (self.english, self.hinglish):
            for sentence in re.split(r"(?<=[.!?])\s+", text):
                if re.search(r"\b30 (days|din)\b", sentence):
                    self.assertRegex(sentence, r"If you buy|film khareedte hain")
        self.assertFalse(os.path.exists(os.path.join(ROOT, "docs", "offer_v2.txt")))

    def test_no_english_narration_and_no_dollar_price_on_the_india_page(self):
        self.assertNotIn("$", self.english + self.hinglish)
        self.assertNotRegex(self.english, r"(?i)Hinglish or English|English narration|in English")
        self.assertNotRegex(self.hinglish, r"(?i)ya English|English mein")

    def test_hinglish_block_carries_the_native_speaker_note(self):
        block = self.html.split('id="page-hi"', 1)[1]
        first = page_text("<div " + block.split("</p>", 1)[0] + "</p>")
        self.assertTrue(first.startswith("[TEAM: this Hinglish text was written by AI. A native Hindi speaker "
                                         "on the team must read it before use."), first)

    def test_unclear_words_are_explained_once(self):
        self.assertEqual(self.english.count("Hinglish (Hindi with some English words, the way many families speak)"), 1)
        self.assertEqual(self.hinglish.count("Hinglish mein (Hindi-English mili-juli boli)"), 1)
        self.assertIn("Ek awaaz unki kahani sunati hai (software ki awaaz, kisi insaan ki nahi)", self.hinglish)
        self.assertNotIn("narrator", self.hinglish.lower())


class OfferStructure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")
        cls.tags = tags(cls.html)
        cls.cfg = kitconfig.load_config()

    def ids(self):
        return [a["id"] for _, a in self.tags if "id" in a]

    def test_sections_come_in_the_same_order_in_both_languages(self):
        ids = self.ids()
        for lang in ("hi", "en"):
            places = [ids.index("%s-%s" % (lang, name)) for name in SECTION_ORDER]
            self.assertEqual(places, sorted(places), lang)
            for name in FAQ_IDS:
                self.assertIn("%s-%s" % (lang, name), ids)
        self.assertLess(ids.index("page-hi"), ids.index("page-en"))

    def test_sample_block_is_above_all_other_text_and_ships_hidden_and_empty(self):
        main = self.html.split("<main>", 1)[1]
        first = re.search(r"<(section|div|p|h1|h2)\b[^>]*>", main).group(0)
        self.assertEqual(first, '<section id="sample-top" hidden>')
        for tag, _ in self.tags:
            self.assertNotIn(tag, ("video", "audio", "img", "picture", "source"))
        self.assertEqual(self.cfg["samples"], [])
        script = self.html.rsplit("<script>", 1)[1]
        self.assertIn("filled(x.video) && filled(x.page_consent_date)", script)
        block = main.split("</section>", 1)[0]
        self.assertIn("Listen first. This is the software voice your film will have. This sample is of our "
                      "own parents, shown with their written consent.", block)
        # No count of films anywhere, true or not.
        self.assertNotIn("data-count", self.html)
        self.assertNotRegex(page_text(self.html), r"(?i)there are \S+ of them")

    def test_price_box_is_near_the_top_in_both_languages(self):
        for lang, skip in (("hi", "en"), ("en", "hi")):
            before = self.html.split('id="%s-price"' % lang, 1)[0]
            text = page_text(before + ">", skip_class=skip)
            text = re.sub(r"\[TEAM:[^\]]*\]", "", text)
            self.assertLess(len(text), 1500, "too much text above the price box")
            box = self.html.split('id="%s-price"' % lang, 1)[1].split('id="%s-steps"' % lang, 1)[0]
            self.assertIn("Rs 999", box)
            self.assertIn("Rs 1,499", box)

    def test_the_main_content_reads_with_javascript_off(self):
        """Every sentence of the offer is plain HTML. The script only fills names, media and the button."""
        text = page_text(self.html)       # leaves out script, style and noscript
        for wanted in ("Rs 999", "Rs 1,499", "Pay by UPI.", "Watch the whole film before you pay.",
                       "You can ask us to fix four things", "Money back", "What we never do",
                       "What happens to my photos?", "within 7 days of the day they arrive",
                       "This film is AI-assisted.", "Kaise hota hai", "Paisa wapas", "Sawaal-jawab"):
            with self.subTest(wanted):
                self.assertIn(wanted, text)
        script = self.html.rsplit("<script>", 1)[1]
        for banned in ("innerHTML", "insertAdjacentHTML", "document.write", "fetch(", "XMLHttpRequest"):
            self.assertNotIn(banned, script)
        # The language switch is a plain checkbox and two CSS rules: it works without the script.
        self.assertIn("#lang-en:not(:checked) ~ .wrap .en{display:none}", self.html)
        self.assertIn("#lang-en:checked ~ .wrap .hi{display:none}", self.html)
        # Nothing but the team note, the sample block, the music list and three optional lines starts hidden.
        hidden = sorted({a.get("id") or a.get("class") for t, a in self.tags if "hidden" in a})
        self.assertEqual(hidden, ["has-samples", "has-tracks", "music", "sample-top",
                                  "takes-calls", "team-note"])
        self.assertIn("<noscript>", self.html)

    def test_hinglish_first_with_an_english_switch(self):
        html_tag = [a for t, a in self.tags if t == "html"][0]
        self.assertEqual(html_tag.get("lang"), "hi-Latn")
        box = [a for t, a in self.tags if t == "input"]
        self.assertEqual(len(box), 1, "the language switch is the only input")
        self.assertEqual(box[0].get("id"), "lang-en")
        self.assertNotIn("checked", box[0])
        self.assertTrue(any(t == "label" and a.get("for") == "lang-en" for t, a in self.tags))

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

    def test_optional_lines_show_only_when_config_makes_them_true(self):
        script = self.html.rsplit("<script>", 1)[1]
        self.assertIn("C.front_takes_calls === true", script)
        self.assertIs(self.cfg["front_takes_calls"], False)
        self.assertEqual(self.cfg["music_tracks"], [])
        call = [a for _, a in self.tags if a.get("class") == "takes-calls"]
        self.assertEqual(len(call), 2)
        self.assertTrue(all("hidden" in a for a in call))
        self.assertTrue(all("hidden" in a for _, a in self.tags if a.get("class") == "has-tracks"))

    def test_gst_answer_comes_from_config(self):
        self.assertIn('data-cfg="tax_line_en"', self.html.split('id="en-faq-gst"', 1)[1].split("</details>", 1)[0])
        self.assertIn('data-cfg="tax_line_hinglish"',
                      self.html.split('id="hi-faq-gst"', 1)[1].split("</details>", 1)[0])

    def test_who_section_reads_everything_from_config(self):
        for lang in ("hi", "en"):
            who = self.html.split('id="%s-who"' % lang, 1)[1].split("</section>", 1)[0]
            for key in ("founder_name", "city", "business_name", "business_address", "payment_name",
                        "whatsapp_display"):
                self.assertIn('data-cfg="%s"' % key, who)
            self.assertIn("founder-photo", who)

    def test_every_config_key_the_page_uses_exists(self):
        for _, attrs in self.tags:
            if "data-cfg" in attrs:
                self.assertIn(attrs["data-cfg"], self.cfg)
        script = self.html.rsplit("<script>", 1)[1]
        for key in set(re.findall(r"\bC\.([a-z_]+)", script)):
            self.assertIn(key, self.cfg)
        for key in re.findall(r'\["([a-z_]+)", "', script):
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
                     "offer ends", "hurry", "limited time", "limited number", "trustpilot", "★"):
            self.assertNotIn(word, low)
        for _, attrs in self.tags:
            for key in ("id", "class"):
                self.assertNotRegex(attrs.get(key) or "", r"(?<!p)review|rating|star|testimon")
        visible = squash(page_text(self.html))
        self.assertNotRegex(
            visible,
            r"(?i)\d[\d,]*\+?\s*(happy\s+)?(families|customers|parivar|khush|films made|filmein ban)",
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
