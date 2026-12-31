"""The page for buyers abroad (abroad.html) and the two locks.

Lock 1, card_route_live: everything for buyers abroad stays shut until a person
sets it to true. Lock 2, english_voice_checked_by: no mention of narration in
English while it is empty. Every bad kit here is a throwaway copy. No network.
"""

import contextlib
import io
import os
import re
import shutil
import tempfile
import unittest

from helpers import ROOT, page_text, read, tags

import check_pages
import fill_pack
import kitconfig
import tracker

KIT_FILES = ("config.js", "index.html", "abroad.html", os.path.join("whatsapp", "message_pack.txt"),
             os.path.join("docs", "ad_drafts.txt"))


def copy_kit(test):
    """A throwaway copy of the files the locks cover. Returns its folder."""
    folder = tempfile.mkdtemp(prefix="kit_lock_test_")
    test.addCleanup(shutil.rmtree, folder, ignore_errors=True)
    for name in KIT_FILES:
        os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
        shutil.copy(os.path.join(ROOT, name), os.path.join(folder, name))
    return folder


def edit(folder, name, old, new, count=1):
    path = os.path.join(folder, name)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if old not in text:
        raise AssertionError("%s does not contain %r" % (name, old))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text.replace(old, new, count))


def lock_lines(folder):
    return [str(problem) for problem in check_pages.lock_problems(check_pages.load_kit(folder))]


class AbroadPageText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("abroad.html")
        cls.text = page_text(cls.html)
        cls.cfg = kitconfig.load_config()

    def test_dollar_prices_by_card_as_the_decision_says(self):
        for wanted in (
            "60-second film: $49.", "2-minute film: $69.",
            "$49 for 60 seconds, $69 for 2 minutes, by card.",
            "Prices are in US dollars. Your bank converts and may add a fee.",
            "One payment. No subscription. No paid extras.",
            "Pay by card on the payment page of {}. The name on your card statement will be {}.",
            "We never ask for card details, an OTP or a PIN in the chat.",
            "Full refund to the same card. We start the refund the same day. How soon it shows depends on your card.",
        ):
            with self.subTest(wanted):
                self.assertIn(wanted, self.text)
        self.assertEqual(sorted(set(re.findall(r"\$(\d+)", self.text))), ["49", "69"])
        self.assertNotRegex(self.text, r"\bRs\b|₹|\bUPI\b")
        self.assertEqual(tracker.OFFER_PRICES_INR, {60: 999, 120: 1499})     # India's prices are untouched

    def test_it_is_written_from_offer_v3(self):
        for wanted in (
            "A 60-second or 2-minute film for your parents in India, made from your family photos. "
            "Watch the whole film before you pay.",
            "You get your whole film to watch. You pay nothing for this.",
            'a soft voice that says "preview" about every 20 seconds',
            "You can ask us to fix four things: a name, a fact, a photo or the music.",
            "if the film misses the date and time we wrote in the chat, you get a full refund, and you still get the film.",
            "tell us within 3 days of getting the clean film.",
            "What we never do: make a face move or speak. Copy anyone's voice.",
            "We do not make a person who has died speak or move.",
            "This film is AI-assisted. Software writes the script, makes the narrator's voice and builds the film.",
            "You talk to one person: {}, in {}, India.",
            "{} answers 9 am to 9 pm India time. That is night in the US and Canada. Write at any hour.",
            "You are buying from a seller in India: {}, {}.",
            "All photos and answers in by 6 pm India time: the preview reaches you by 10 am India time the next day.",
            "If the albums are in India, someone there can photograph the pages and send them straight to us.",
            "We are a new team in India and have no customer reviews yet.",
        ):
            with self.subTest(wanted):
                self.assertIn(wanted, self.text)

    def test_delete_periods_are_said_as_on_the_india_page(self):
        unpaid = "we delete your photos within %d days of the day they arrive" % self.cfg["unpaid_delete_days"]
        self.assertEqual(self.text.lower().count(unpaid), 3)
        self.assertIn("If you buy, we delete your photos within %d days of the day we send the clean film, "
                      "or sooner if you ask." % self.cfg["paid_delete_days"], self.text)
        india = page_text(read("index.html"), skip_class="hi")
        self.assertEqual(india.lower().count(unpaid), 3)

    def test_narration_is_hindi_or_hinglish_only(self):
        self.assertIn("A narrator tells their story in Hindi or Hinglish", self.text)
        self.assertIn("The narration is in Hindi or Hinglish only today.", self.text)
        self.assertNotRegex(self.text, r"(?i)or English|English narration|in English")

    def test_blanks_for_the_team_are_marked(self):
        self.assertEqual(self.text.count("[TEAM:"), 3)
        self.assertIn("[TEAM: the lawyer decides what this page must tell buyers in the UK and the EU", self.text)
        for key in ("card_provider", "card_statement_name", "tax_line_abroad"):
            self.assertRegex(self.cfg[key], r"^\[[A-Z ]+\]$")
            self.assertIn('data-cfg="%s"' % key, self.html)
        self.assertEqual(self.cfg["card_consent_line"], "")

    def test_no_reviews_no_counts_and_ai_is_said(self):
        self.assertIn("AI-assisted", self.text)
        self.assertNotRegex(self.text, r"(?i)testimonial|\d[\d,]*\+?\s*(happy\s+)?(families|customers)")
        self.assertNotIn("data-count", self.html)
        for tag, _ in tags(self.html):
            self.assertNotIn(tag, ("form", "textarea", "select", "button", "iframe", "video", "audio", "img"))


class AbroadPageIsLocked(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("abroad.html")
        cls.tags = tags(cls.html)
        cls.cfg = kitconfig.load_config()

    def test_both_locks_ship_shut(self):
        self.assertIs(self.cfg["card_route_live"], False)
        self.assertEqual(self.cfg["english_voice_checked_by"], "")

    def test_the_whole_offer_sits_in_one_hidden_locked_element(self):
        locked = [(t, a) for t, a in self.tags if "data-lock" in a]
        self.assertEqual(len(locked), 1)
        tag, attrs = locked[0]
        self.assertEqual((tag, attrs["id"], attrs["data-lock"]), ("div", "offer", "card_route_live"))
        self.assertIn("hidden", attrs)
        before = page_text(self.html.split('<div id="offer"', 1)[0] + "</div>")
        self.assertNotRegex(before, r"\$|card|49|69")
        self.assertIn("This page is not open yet.", before)
        after = self.html.split('<div id="offer"', 1)[1]
        for part in ("<main>", "<footer>", 'class="cta-bar"', 'id="price"', 'id="faq"'):
            self.assertIn(part, after)

    def test_only_the_config_value_true_opens_it(self):
        script = self.html.rsplit("<script>", 1)[1]
        self.assertIn("var live = C.card_route_live === true;", script)
        opens = script.split("if (live) {", 1)[1].split("}", 1)[0]
        self.assertIn('document.getElementById("offer").hidden = false;', opens)
        self.assertEqual(script.count('getElementById("offer").hidden = false'), 1)
        self.assertIn("if (numberOk && live) {", script)        # the button too
        button = [a for _, a in self.tags if a.get("id") == "wa"][0]
        self.assertEqual(button.get("aria-disabled"), "true")
        self.assertNotIn("href", button)

    def test_search_engines_are_told_not_to_list_it_and_no_page_links_to_it(self):
        self.assertIn('<meta name="robots" content="noindex">', self.html)
        for name in ["index.html"] + [os.path.join("policies", n) for n in os.listdir(os.path.join(ROOT, "policies"))]:
            self.assertNotIn("abroad.html", read(name), name)

    def test_the_real_kit_passes_and_the_check_names_what_is_locked(self):
        kit = check_pages.load_kit(ROOT)
        self.assertEqual([str(p) for p in check_pages.lock_problems(kit)], [])
        items = check_pages.locked_items(kit)
        for wanted in ("abroad.html", "message 01-ABROAD", "ad AB-1", "ad AB-2", "ad AB-3"):
            self.assertIn(wanted, items)
        out = io.StringIO()
        self.assertEqual(check_pages.main([], out=out), 0)
        self.assertIn("Both locks hold.", out.getvalue())


class CardLock(unittest.TestCase):
    def test_publishing_abroad_is_refused_while_the_value_is_false(self):
        out = io.StringIO()
        code = check_pages.main(["--publish", "abroad"], out=out)
        self.assertEqual(code, 1)
        text = out.getvalue()
        self.assertIn("REFUSED: card_route_live is false in config.js.", text)
        for wanted in ("abroad.html", "message 01-ABROAD", "ad AB-1"):
            self.assertIn(wanted, text)

    def test_only_true_opens_the_lock(self):
        for value in ('"yes"', '"true"', "1", "null"):
            folder = copy_kit(self)
            edit(folder, "config.js", '"card_route_live": false', '"card_route_live": %s' % value)
            kit = check_pages.load_kit(folder)
            with self.subTest(value):
                self.assertFalse(check_pages.card_route_open(kit["config"]))
                self.assertTrue(check_pages.publish_refusal(kit))
        folder = copy_kit(self)
        edit(folder, "config.js", '"card_route_live": false', '"card_route_live": true')
        kit = check_pages.load_kit(folder)
        self.assertTrue(check_pages.card_route_open(kit["config"]))
        self.assertEqual(check_pages.publish_refusal(kit), [])

    def test_a_link_to_the_abroad_page_is_caught(self):
        folder = copy_kit(self)
        edit(folder, "index.html", '<a href="policies/about.html">About</a>',
             '<a href="abroad.html">Abroad</a> <a href="policies/about.html">About</a>')
        self.assertTrue(any("links to abroad.html while card_route_live is false" in line
                            for line in lock_lines(folder)))

    def test_taking_hidden_off_the_locked_element_is_caught(self):
        folder = copy_kit(self)
        edit(folder, "abroad.html", '<div id="offer" data-lock="card_route_live" hidden>',
             '<div id="offer" data-lock="card_route_live">')
        lines = lock_lines(folder)
        self.assertTrue(any("must carry the hidden attribute" in line for line in lines), lines)

    def test_taking_the_lock_off_the_offer_is_caught(self):
        folder = copy_kit(self)
        edit(folder, "abroad.html", '<div id="offer" data-lock="card_route_live" hidden>', '<div id="offer">')
        lines = lock_lines(folder)
        self.assertTrue(any("the offer is not inside a hidden element" in line for line in lines), lines)
        self.assertTrue(any("is outside the card lock" in line for line in lines), lines)

    def test_a_script_that_opens_on_anything_else_is_caught(self):
        folder = copy_kit(self)
        edit(folder, "abroad.html", "C.card_route_live === true", "C.card_route_live")
        self.assertTrue(any("only when C.card_route_live === true" in line for line in lock_lines(folder)))

    def test_removing_noindex_while_locked_is_caught(self):
        folder = copy_kit(self)
        edit(folder, "abroad.html", '<meta name="robots" content="noindex">\n', "")
        self.assertTrue(any("noindex" in line for line in lock_lines(folder)))

    def test_a_dollar_price_on_the_india_page_is_caught(self):
        folder = copy_kit(self)
        edit(folder, "index.html", "<span>60-second film: Rs 999.</span>",
             "<span>60-second film: Rs 999. Abroad: $49 by card.</span>")
        lines = lock_lines(folder)
        self.assertTrue(any(line.startswith("index.html:") and "outside the card lock" in line for line in lines), lines)

    def test_a_dollar_price_written_as_usd_or_a_credit_card_is_caught_too(self):
        for added in ("Abroad: USD 49.", "Abroad: 49 US dollars.", "Abroad you can pay with a credit card.",
                      "Bahar se debit card chalega.", "विदेश से क्रेडिट कार्ड चलेगा।"):
            with self.subTest(added):
                folder = copy_kit(self)
                edit(folder, "index.html", "<span>60-second film: Rs 999.</span>",
                     "<span>60-second film: Rs 999. %s</span>" % added)
                lines = lock_lines(folder)
                self.assertTrue(any(line.startswith("index.html:") and "outside the card lock" in line
                                    for line in lines), lines)
        folder = copy_kit(self)
        edit(folder, os.path.join("whatsapp", "message_pack.txt"),
             "The price: Rs 999 for 60 seconds.", "The price: Rs 999 for 60 seconds, or USD 49 from abroad.")
        self.assertTrue(any("message 01 (english) is for buyers abroad (USD)" in line for line in lock_lines(folder)))

    def test_the_films_end_card_is_not_taken_for_card_payment(self):
        self.assertIn("end card", page_text(read("index.html")))
        self.assertEqual(lock_lines(ROOT), [])

    def test_an_abroad_message_or_ad_without_its_lock_line_is_caught(self):
        folder = copy_kit(self)
        edit(folder, os.path.join("whatsapp", "message_pack.txt"),
             "first reply to a new chat that came from an abroad ad or the dollar page ===\nLOCK: card_route_live\n",
             "first reply to a new chat that came from an abroad ad or the dollar page ===\n")
        edit(folder, os.path.join("docs", "ad_drafts.txt"), "=== AB-1 | ABROAD | sample film clip ===\nLOCK: card_route_live\n",
             "=== AB-1 | ABROAD | sample film clip ===\n")
        lines = lock_lines(folder)
        self.assertTrue(any("message 01-ABROAD (english) is for buyers abroad" in line for line in lines), lines)
        self.assertTrue(any("ad AB-1 is for buyers abroad" in line for line in lines), lines)

    def test_a_dollar_price_in_an_india_ad_is_caught(self):
        folder = copy_kit(self)
        edit(folder, os.path.join("docs", "ad_drafts.txt"), "Poori film dekhiye, phir Rs 999",
             "Poori film dekhiye, phir Rs 999 ya $49")
        self.assertTrue(any("ad IN-1 is for India but says" in line for line in lock_lines(folder)))

    def test_the_pack_tool_does_not_print_a_locked_message_for_sending(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fill_pack.main(["--show", "01-ABROAD", "--lang", "english"])
        self.assertEqual(code, fill_pack.EXIT_LOCKED)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("LOCKED: message 01-ABROAD", err.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(fill_pack.main([]), 0)
        self.assertNotIn("$49", out.getvalue())
        self.assertIn("LOCKED: message 01-ABROAD", out.getvalue())
        # With the lock opened in a throwaway config, the same message is shown.
        folder = copy_kit(self)
        edit(folder, "config.js", '"card_route_live": false', '"card_route_live": true')
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = fill_pack.main(["--show", "01-ABROAD", "--lang", "english",
                                   "--config", os.path.join(folder, "config.js")])
        self.assertEqual(code, 0)
        self.assertIn("The price: $49 for 60 seconds. $69 for 2 minutes. By card.", out.getvalue())

    def test_the_abroad_first_reply_keeps_the_readers_three_parts(self):
        message = fill_pack.find_message(fill_pack.load_pack(), "01-ABROAD")
        self.assertEqual(message["lock"], "card_route_live")
        english = message["text"]["english"]
        self.assertEqual(len(english.split("\n\n")), 3)
        self.assertIn("which city are you in? I will write every time in your local time as well as India time.",
                      english)
        self.assertIn("We are new and have no customer reviews yet. I reply between 9 am and 9 pm India time.", english)
        for lang in fill_pack.LANGS:
            self.assertIn("$49", message["text"][lang])
            self.assertIn("$69", message["text"][lang])
            self.assertIn("AI", message["text"][lang])
        self.assertTrue(any("native Hindi speaker" in note for note in message["notes"]))


class EnglishNarrationLock(unittest.TestCase):
    def test_nothing_in_the_kit_mentions_english_narration(self):
        kit = check_pages.load_kit(ROOT)
        self.assertFalse(check_pages.english_voice_open(kit["config"]))
        self.assertEqual([str(p) for p in check_pages.lock_problems(kit)], [])

    def test_the_gloss_of_hinglish_and_the_language_switch_are_not_mentions(self):
        self.assertEqual(check_pages.english_mention(
            "Hindi or Hinglish (Hindi with some English words, the way many families speak)"), "")
        self.assertEqual(check_pages.english_mention("Hinglish mein (Hindi-English mili-juli boli)"), "")
        self.assertEqual(check_pages.english_mention("Hindi, Hinglish or English"), "English")
        self.assertEqual(check_pages.english_mention("कहानी अंग्रेज़ी में भी"), "अंग्रेज़ी")
        page = check_pages.read_page('<label for="lang-en" class="lang"><span>English</span></label><p>Hindi</p>')
        self.assertEqual([block["text"] for block in page.blocks], ["Hindi"])

    def test_a_mention_on_a_page_in_a_message_or_in_an_ad_is_caught(self):
        cases = (
            ("abroad.html", "A narrator tells their story in Hindi or Hinglish (Hindi with some English words, "
             "the way many families speak).", "A narrator tells their story in Hindi, Hinglish or English.",
             "abroad.html:"),
            ("index.html", "The narration is in Hindi or Hinglish only today.",
             "The narration is in Hindi, Hinglish or English.", "index.html:"),
            (os.path.join("whatsapp", "message_pack.txt"), "Software writes the story and makes the narrator's voice.",
             "Software writes the story and makes the narrator's voice, in Hindi or English.", "message 01 (english)"),
            (os.path.join("docs", "ad_drafts.txt"), "A narrator tells the story in Hindi or Hinglish.",
             "A narrator tells the story in Hindi, Hinglish or English.", "ad IN-2"),
        )
        for name, old, new, where in cases:
            folder = copy_kit(self)
            edit(folder, name, old, new)
            lines = lock_lines(folder)
            with self.subTest(name):
                self.assertTrue(any(where in line and "english_voice_checked_by is empty" in line for line in lines),
                                lines)
            # Once a person has checked an English voice and written their name, the same text passes.
            edit(folder, "config.js", '"english_voice_checked_by": ""', '"english_voice_checked_by": "Test Person"')
            with self.subTest(name + " unlocked"):
                self.assertEqual([line for line in lock_lines(folder) if "english" in line.lower()], [])

    def test_a_placeholder_does_not_open_it(self):
        folder = copy_kit(self)
        edit(folder, "config.js", '"english_voice_checked_by": ""', '"english_voice_checked_by": "[NAME]"')
        self.assertFalse(check_pages.english_voice_open(check_pages.load_kit(folder)["config"]))


class AdDrafts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ads = check_pages.parse_ads(read("docs", "ad_drafts.txt"))
        cls.by_id = {ad["id"]: ad for ad in cls.ads}

    def test_three_for_india_and_three_locked_for_abroad(self):
        self.assertEqual([ad["id"] for ad in self.ads], ["IN-1", "IN-2", "IN-3", "AB-1", "AB-2", "AB-3"])
        for ad in self.ads:
            self.assertEqual(ad["lock"], "card_route_live" if ad["market"] == "ABROAD" else "", ad["id"])

    def test_prices_are_the_decisions(self):
        for ad in self.ads:
            text = ad["parts"]["PRIMARY TEXT"] + " " + ad["parts"]["HEADLINE"]
            if ad["market"] == "INDIA":
                self.assertEqual(sorted(set(re.findall(r"Rs (\d[\d,]*\d)", text))), ["1,499", "999"], ad["id"])
                self.assertNotIn("$", text)
            else:
                self.assertEqual(sorted(set(re.findall(r"\$(\d+)", text))), ["49", "69"], ad["id"])
                self.assertNotRegex(text, r"\bRs\b|UPI")

    def test_every_ad_says_ai_software_voice_and_new_and_claims_nothing(self):
        for ad in self.ads:
            text = ad["parts"]["PRIMARY TEXT"]
            with self.subTest(ad["id"]):
                self.assertRegex(text, r"AI-assisted|AI ki madad")
                self.assertRegex(text, r"(?i)software")
                self.assertRegex(text, r"Hum naye hain|New service|New team in India")
                self.assertNotRegex(text, r"(?i)review|testimonial|rated|guarantee|will be right|hurry|limited|"
                                          r"\d[\d,]*\+?\s*(happy\s+)?(families|customers)")
                self.assertRegex(text, r"(?i)whole film|poori film")
                self.assertIn("AI-assisted", ad["parts"]["PICTURE OR CLIP"])

    def test_hinglish_ads_carry_the_native_speaker_note(self):
        for name in ("IN-1", "IN-3"):
            self.assertTrue(any("A native Hindi speaker on the team must read it before use" in note
                                for note in self.by_id[name]["notes"]), name)
        head = read("docs", "ad_drafts.txt").split("===", 1)[0]
        self.assertIn("A native Hindi speaker on the team must read every Hinglish ad.", head)
        self.assertIn("written consent for PAID ADS", head)

    def test_a_broken_file_is_refused(self):
        good = "=== X-1 | INDIA | t ===\n--- PICTURE OR CLIP ---\na\n--- PRIMARY TEXT ---\nb\n--- HEADLINE ---\nc\n"
        self.assertEqual(len(check_pages.parse_ads(good)), 1)
        for bad in (good.replace("INDIA", "MARS"), good.replace("--- HEADLINE ---\nc\n", ""), good + good,
                    good.replace("\nb\n", "\nNOTE: team only\n")):
            with self.assertRaises(check_pages.AdsError):
                check_pages.parse_ads(bad)


if __name__ == "__main__":
    unittest.main()
