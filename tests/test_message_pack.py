"""WhatsApp message pack: every reply the plan lists, in three languages, nothing made up."""

import contextlib
import io
import json
import os
import re
import shutil
import tempfile
import unittest

from helpers import read

import check_pages
import fill_pack
import kitconfig

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
QUESTION_SETS = ("02A", "02B", "02C", "02D")

FILLED_CONFIG = (
    "window.KIT_CONFIG = {\n"
    '  "brand_name": "Test Brand",\n'
    '  "founder_name": "Test Person",\n'
    '  "city": "Test City",\n'
    '  "business_name": "Test Business",\n'
    '  "whatsapp_display": "+00 00000 00000",\n'
    '  "payment_name": "Test Payee",\n'
    '  "voice_service": "Test Voice Service",\n'
    '  "writing_service": "Test Writing Service",\n'
    '  "site_url": "https://example.invalid"\n'
    "};\n"
)


def run_cli(*argv):
    """Run the tool in-process. Returns (exit code, standard output, standard error)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fill_pack.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class PackContents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = read("whatsapp", "message_pack.txt")
        cls.messages = fill_pack.parse_pack(cls.raw)
        cls.by_id = {m["id"]: m for m in cls.messages}
        cls.cfg = kitconfig.load_config()

    def text(self, message_id, lang):
        return self.by_id[message_id]["text"][lang]

    def test_every_message_of_offer_v3_is_there(self):
        wanted = {
            "01": "GREETING", "01-ABROAD": "GREETING (ABROAD)",
            "02A": "ANNIVERSARY", "02B": "MILESTONE BIRTHDAY",
            "02C": "RETIREMENT", "02D": "WEDDING FUNCTION",
            "03": "SAY EACH NAME",
            "04A": "CONSENT", "04B": "SAMPLE CONSENT",
            "05A": "WRITTEN TIME", "05B": "WRITTEN TIME",
            "06": "PREVIEW",
            "07A": "PAYMENT", "07B": "PAYMENT BY CARD (ABROAD)",
            "08A": "DELIVERY",
            "09A": "CHANGES", "09B": "A CHANGE WE DO NOT MAKE",
            "10A": "REFUND", "10B": "REFUND",
            "11": "LANGUAGE NOT READY",
            "12A": "LATE RELATIVE", "12B": "FILM SONG", "12C": "CELEBRITY", "12D": "CANNOT TAKE",
            "13": "PARENT TO FORWARD",
            "14": "REMINDER",
            "15": "REFERRAL",
            "16A": "DELETION NOTICE", "16B": "DELETION NOTICE",
            "17": "A CALL ABOUT THE PREVIEW",
            "18": "BROTHER OR SISTER",
            "19": "SOMEONE ELSE WILL PAY",
            "20": "CAN I MAKE THIS MYSELF",
        }
        for message_id, word in wanted.items():
            self.assertIn(message_id, self.by_id)
            self.assertIn(word, self.by_id[message_id]["title"])

    def test_messages_of_the_first_plan_are_gone(self):
        # delivery to the parents' number at a set time is not part of offer v3
        self.assertNotIn("08B", self.by_id)
        self.assertNotIn("08C", self.by_id)

    def test_every_message_has_all_three_languages(self):
        for message in self.messages:
            for lang in fill_pack.LANGS:
                self.assertTrue(message["text"][lang].strip(), "%s %s" % (message["id"], lang))

    def test_hindi_is_in_devanagari_and_the_other_two_are_not(self):
        for message in self.messages:
            self.assertRegex(message["text"]["hindi"], DEVANAGARI, message["id"])
            self.assertNotRegex(message["text"]["hinglish"], DEVANAGARI, message["id"])
            self.assertNotRegex(message["text"]["english"], DEVANAGARI, message["id"])

    def test_every_message_says_its_hindi_and_hinglish_were_written_by_ai(self):
        for message in self.messages:
            self.assertTrue(
                any("written by AI" in note and "native Hindi speaker on the team must read" in note
                    for note in message["notes"]),
                message["id"])

    def test_question_sets_have_at_most_six_questions(self):
        for message_id in QUESTION_SETS:
            counts = []
            for lang in fill_pack.LANGS:
                lines = self.text(message_id, lang).splitlines()
                numbers = [int(m.group(1)) for m in (re.match(r"^(\d+)\. ", l) for l in lines) if m]
                self.assertEqual(numbers, list(range(1, len(numbers) + 1)), message_id)
                self.assertEqual(len(numbers), len([l for l in lines if l.strip()]), message_id)
                counts.append(len(numbers))
            self.assertEqual(len(set(counts)), 1, "%s: languages differ in question count" % message_id)
            self.assertLessEqual(counts[0], 6)
            self.assertGreaterEqual(counts[0], 3)

    def test_retirement_asks_about_service_department_and_colleagues(self):
        text = self.text("02C", "english")
        for word in ("years of service", "department", "colleagues"):
            self.assertIn(word, text)

    def test_greeting_is_short_and_states_price_preview_and_ai(self):
        for lang in fill_pack.LANGS:
            text = self.text("01", lang)
            self.assertIn("[BUYER NAME]", text)
            self.assertIn("[FOUNDER NAME]", text)
            self.assertIn("999", text)
            self.assertIn("1,499", text)
            self.assertIn("AI", text)
            self.assertIn('"PREVIEW"', text)
            self.assertIn("UPI", text)
            self.assertEqual(len([part for part in text.split("\n\n") if part.strip()]), 3, lang)
        english = self.text("01", "english")
        self.assertIn("You watch your whole film first, small and marked \"PREVIEW\". Pay by UPI only if you like it.",
                      english)
        self.assertIn("the film is AI-assisted", english)
        self.assertIn("Your photos stay as they are.", english)
        self.assertIn("We are new and have no customer reviews yet.", english)
        self.assertLess(len(english), 650)

    def test_names_are_heard_in_the_preview_and_no_separate_recording_is_promised(self):
        english = self.text("03", "english")
        self.assertIn("you hear every name in your preview before you pay", english)
        self.assertIn("how to address each person", english)
        self.assertIn("in which order to name the family", english)
        self.assertNotIn("recording", english)

    def test_consent_is_answered_with_haan_or_yes_and_covers_three_points(self):
        self.assertIn("HAAN", self.text("04A", "hinglish"))
        self.assertIn("HAAN", self.text("04A", "hindi"))
        english = self.text("04A", "english")
        self.assertIn("YES", english)
        self.assertIn("The photos are yours to share.", english)
        self.assertIn("Your family agrees", english)
        self.assertIn("For photos of children, a parent has given consent.", english)

    def test_consent_states_both_delete_periods_as_config_has_them(self):
        unpaid, paid = self.cfg["unpaid_delete_days"], self.cfg["paid_delete_days"]
        self.assertIn("If you do not buy, we delete your photos within %d days of the day they arrive." % unpaid,
                      self.text("04A", "english"))
        self.assertIn("If you buy, we delete your photos within %d days of the day we send the clean film, "
                      "or sooner if you ask." % paid, self.text("04A", "english"))
        self.assertIn("Agar aap film nahi khareedte, to hum aapki photos unke aane ke din se %d din ke andar "
                      "delete kar dete hain." % unpaid, self.text("04A", "hinglish"))
        self.assertIn("saaf film bhejne ke din se %d din ke andar photos delete kar dete hain" % paid,
                      self.text("04A", "hinglish"))
        self.assertIn("उनके आने के दिन से %d दिन के अंदर डिलीट कर देते हैं" % unpaid, self.text("04A", "hindi"))
        self.assertIn("साफ़ फ़िल्म भेजने के दिन से %d दिन के अंदर फ़ोटो डिलीट कर देते हैं" % paid,
                      self.text("04A", "hindi"))

    def test_consent_says_what_goes_to_outside_services_and_leaves_the_rest_blank(self):
        english = self.text("04A", "english")
        self.assertIn("Our film tools do not send your photos to any AI service", english)
        self.assertIn("Two outside AI services get text only: [WRITING SERVICE] gets your answers and the names",
                      english)
        self.assertIn("[VOICE SERVICE] gets the story text", english)
        self.assertIn("Those services may keep that text for their own period. We cannot delete it there.", english)
        self.assertIn("The small marked preview we send you stays on your phone. We cannot take it back.", english)
        self.assertNotRegex(english, r"(?i)face movement")
        for lang in fill_pack.LANGS:
            blanks = fill_pack.team_blanks(self.text("04A", lang))
            self.assertEqual(len(blanks), 2, lang)
            self.assertIn("people outside the family", blanks[0])
            self.assertIn("where the buyer's photos and voice notes are kept", blanks[1])
        # what the tools really send: the writing service named in config.js is the one the script writer calls
        self.assertIn("Anthropic", self.cfg["writing_service"])
        self.assertTrue(any("tracker note LEAD --tag consent-yes" in n for n in self.by_id["04A"]["notes"]))

    def test_sample_consent_is_separate_optional_and_asks_three_places_apart(self):
        english = self.text("04B", "english")
        self.assertIn("separate question", english)
        for line in ("A. on our page", "B. in our paid ads", "C. in our social media posts", "SAMPLE A B C"):
            self.assertIn(line, english)
        self.assertNotIn("SAMPLE", self.text("04A", "english"))
        self.assertIn("SAMPLE A B C", self.text("04B", "hinglish"))
        notes = " ".join(self.by_id["04B"]["notes"])
        self.assertIn("No reply means NO", notes)
        for key in ("page_consent_date", "ads_consent_date", "social_consent_date"):
            self.assertIn(key, notes)

    def test_written_time_promises_have_date_and_time_blanks(self):
        for message_id in ("05A", "05B"):
            for lang in fill_pack.LANGS:
                blanks = fill_pack.blanks_in(self.text(message_id, lang))
                self.assertIn("DATE", blanks)
                self.assertIn("TIME", blanks)

    def test_the_whole_film_preview_is_described_in_full(self):
        english = self.text("05A", "english")
        for part in (
            "The preview is your whole film, start to end.",
            "You pay nothing for it.",
            "small and a little blurry, like a video forwarded on WhatsApp",
            'a "PREVIEW" band that keeps moving across the picture',
            'a soft voice that says "preview" about every 20 seconds',
            "The clean film comes after payment",
        ):
            self.assertIn(part, english)
        self.assertIn("aapki poori film hai, shuru se ant tak", self.text("05A", "hinglish"))
        self.assertIn("आपकी पूरी फ़िल्म है, शुरू से अंत तक", self.text("05A", "hindi"))
        preview = self.text("06", "english")
        self.assertIn('your whole film, small and marked "PREVIEW"', preview)
        self.assertIn("You can forward the preview in the family before you decide.", preview)

    def test_the_four_fixed_change_types_and_no_number_of_rounds(self):
        line = ("You can ask us to fix four things: a name, a fact, a photo or the music. If a fact is wrong, "
                "we correct it or take it out. We do not reword the story. If the story does not feel right "
                "to you, do not pay. You owe nothing.")
        self.assertIn(line, self.text("06", "english"))
        self.assertIn(line, read("index.html"))                   # the same words as the offer page
        self.assertIn("We fix four things: a name, a fact, a photo or the music.", self.text("09A", "english"))
        self.assertIn("We do not reword the story.", self.text("09B", "english"))
        self.assertIn("If you have paid: tell us within 3 days of getting the clean film. Full refund.",
                      self.text("09B", "english"))
        for message_id in ("06", "08A", "09A", "09B"):
            for lang in fill_pack.LANGS:
                self.assertNotRegex(self.text(message_id, lang), r"(?i)\bround|baar badlav|\[1 OR 2\]",
                                    "%s %s" % (message_id, lang))

    def test_payment_message_has_the_otp_line_in_each_language(self):
        self.assertIn("Hum kabhi OTP ya PIN nahi maangte.", self.text("07A", "hinglish"))
        self.assertIn("हम कभी OTP या PIN नहीं माँगते।", self.text("07A", "hindi"))
        self.assertIn("We never ask for an OTP or PIN. We never send a collect request.", self.text("07A", "english"))
        for lang in fill_pack.LANGS:
            self.assertIn("[PAYMENT NAME]", self.text("07A", lang))
            self.assertIn("[AMOUNT]", self.text("07A", lang))
            self.assertIn("UPI", self.text("07A", lang))
        self.assertEqual(fill_pack.CONFIG_BLANKS["PAYMENT NAME"], "payment_name")

    def test_card_payment_message_is_for_abroad_and_locked(self):
        message = self.by_id["07B"]
        self.assertEqual(message["lock"], "card_route_live")
        self.assertTrue(fill_pack.is_locked(message, self.cfg))
        english = message["text"]["english"]
        for part in ("Price: $[AMOUNT].", "To pay by card: [CARD PAYMENT LINK]",
                     "The payment page is run by [CARD PROVIDER].",
                     "The name on your card statement will be: [CARD STATEMENT NAME].",
                     "The price is in US dollars.",
                     "We never ask for card details, an OTP or a PIN in the chat.",
                     "in your local time and in India time"):
            self.assertIn(part, english)
        self.assertNotIn("UPI", english)
        self.assertNotRegex(english, r"Rs|₹")
        self.assertTrue(any("$49 for 60 seconds, $69 for 2 minutes" in n for n in message["notes"]))

    def test_delivery_is_one_clean_film(self):
        english = self.text("08A", "english")
        self.assertIn('This is the clean film: sharp and full size (Full HD), with no "PREVIEW" band and no spoken '
                      '"preview". It is one file.', english)
        self.assertIn("because you have paid, we delete them within %d days of the day we send the clean film, "
                      "or sooner if you ask." % self.cfg["paid_delete_days"], english)
        self.assertIn("After that we cannot change the film or send it again", english)
        for lang in fill_pack.LANGS:
            self.assertNotRegex(self.text("08A", lang), r"(?i)three files|teen files|तीन फ़ाइलें|status|स्टेटस")

    def test_refund_messages_keep_the_offer_promise(self):
        self.assertIn("full refund, and you still get the film", self.text("05B", "english"))
        self.assertIn("you still get the film", self.text("10A", "english"))
        self.assertIn("We have started the refund today", self.text("10B", "english"))
        self.assertIn("tell us within 3 days of getting the clean film. Full refund. We start the refund the same day.",
                      self.text("08A", "english"))
        self.assertEqual(self.by_id["10B"]["when"], "asked within 3 days of getting the clean film")

    def test_language_not_ready_asks_for_the_waitlist_and_promises_no_date(self):
        english = self.text("11", "english")
        self.assertIn("only in Hindi and Hinglish", english)
        self.assertIn("May we put your number on the [LANGUAGE] list?", english)
        self.assertNotRegex(english, r"(?i)\b(next week|next month|soon|by \[DATE\])")
        self.assertTrue(any("count which languages were asked for" in n for n in self.by_id["11"]["notes"]))

    def test_refusals_say_no_plainly(self):
        self.assertIn(
            "we do not make a person who has died speak or move, and we do not copy anyone's voice",
            self.text("12A", "english"),
        )
        self.assertIn("still photo", self.text("12A", "english"))
        song = self.text("12B", "english")
        self.assertIn("We never put a film song in the film", song)
        self.assertNotRegex(song, r"\b6\b|no music")
        self.assertIn("We do not use any celebrity's face or voice", self.text("12C", "english"))
        late = self.text("12D", "english")
        self.assertIn("we cannot promise a film for this date", late)
        self.assertNotRegex(late, r"(?i)limited number|each day|hour")

    def test_messages_that_introduce_the_film_say_it_is_ai_assisted(self):
        for message_id in ("01", "01-ABROAD", "06", "13"):
            self.assertIn("AI", self.text(message_id, "hinglish"), message_id)
            self.assertIn("AI", self.text(message_id, "hindi"), message_id)
            self.assertIn("AI-assisted", self.text(message_id, "english"), message_id)

    def test_reminder_is_sent_once_and_offers_a_way_out(self):
        self.assertIn("just reply NO. We will not message you again.", self.text("14", "english"))
        self.assertTrue(any("Send once" in n for n in self.by_id["14"]["notes"]))

    def test_referral_line_uses_the_ref_code_and_promises_no_reward(self):
        for lang in fill_pack.LANGS:
            self.assertIn("[SITE URL]?ref=[REFERRAL CODE]", self.text("15", lang))
            self.assertNotRegex(self.text("15", lang), r"(?i)discount|cashback|free film|reward|Rs|₹|%")

    def test_deletion_notices_say_what_was_deleted_and_what_cannot_be_taken_back(self):
        self.assertEqual(
            self.text("16A", "english"),
            "Your photos, voice notes and film files were deleted from our computer and from our side of this "
            "chat today. The small marked preview stays on your phone; we cannot take it back.")
        after = self.text("16B", "english")
        self.assertIn("were deleted from our computer and from our side of this chat today", after)
        self.assertIn("The clean film we sent you stays with you. We cannot change it or send it again.", after)
        for message_id in ("16A", "16B"):
            notes = " ".join(self.by_id[message_id]["notes"])
            self.assertIn("do not send this", notes)
            self.assertIn("by hand", notes)
            self.assertIn("tracker photos-deleted", notes)

    def test_the_call_to_a_non_buyer_is_asked_once_and_sells_nothing(self):
        self.assertEqual(self.text("17", "english"),
                         "May I call you for three minutes about the preview? I am not selling anything. "
                         "If you would rather not, just reply NO.")
        notes = " ".join(self.by_id["17"]["notes"])
        self.assertIn("Ask once.", notes)
        self.assertIn("Do not sell", notes)

    def test_family_messages_match_the_offer_page(self):
        page = read("index.html")
        sibling = self.text("18", "english")
        self.assertIn("Photos can come from more than one person.", sibling)
        self.assertIn("Photos can come from more than one person.", page)
        self.assertIn("the next-morning time starts only when all photos and answers are in", sibling)
        self.assertTrue(any("their own HAAN or YES" in n for n in self.by_id["18"]["notes"]))
        payer = self.text("19", "english")
        self.assertIn("The person who pays can be someone else in the family.", payer)
        self.assertIn("The person who pays can be someone else in the family.", page)
        self.assertIn("[PAYMENT NAME]", payer)
        self.assertIn("We never ask anyone for an OTP or a PIN.", payer)
        myself = self.text("20", "english")
        self.assertIn(myself, page)                               # word for word the page's answer

    def test_only_the_decisions_prices_appear(self):
        for message in self.messages:
            for lang in fill_pack.LANGS:
                text = message["text"][lang]
                for amount in re.findall(r"(?:Rs\s?|₹)([\d,]+)", text):
                    self.assertIn(amount, ("999", "1,499"), "%s %s" % (message["id"], lang))
                for amount in re.findall(r"\$(\d+)", text):
                    self.assertIn(amount, ("49", "69"), "%s %s" % (message["id"], lang))
                    self.assertEqual(message["lock"], "card_route_live", message["id"])

    def test_no_phrase_of_the_first_plan_is_left(self):
        self.assertTrue(check_pages.FIRST_PLAN_PACK)
        kit = check_pages.load_kit()
        problems = [p for p in check_pages.first_plan_problems(kit) if p.path == check_pages.PACK_FILE]
        self.assertEqual([str(p) for p in problems], [])
        for message in self.messages:
            for lang in fill_pack.LANGS:
                self.assertNotRegex(message["text"][lang], r"(?i)\bFREE preview\b|watermark|15[- ]second",
                                    "%s %s" % (message["id"], lang))

    def test_blanks_are_known_and_the_same_in_each_language(self):
        self.assertEqual(fill_pack.check(self.messages), [])

    def test_nothing_made_up(self):
        for message in self.messages:
            for lang in fill_pack.LANGS:
                text = message["text"][lang]
                where = "%s %s" % (message["id"], lang)
                self.assertNotRegex(text, r"\d{7,}", where + ": a phone-like number is typed in")
                self.assertNotRegex(text, r"[\w.]+@[\w.]+\.\w+", where + ": an email is typed in")
                self.assertNotRegex(
                    text,
                    r"(?i)\d[\d,]*\+?\s*(happy\s+)?(families|customers|films made|parivar)",
                    where,
                )
                self.assertNotRegex(text, r"(?i)testimonial|5[- ]star|rated|guarantee", where)
        self.assertNotIn(self.cfg["brand_name"], self.raw)

    def test_no_team_note_inside_a_message(self):
        for message in self.messages:
            for lang in fill_pack.LANGS:
                self.assertNotIn("NOTE:", message["text"][lang])

    def test_header_says_who_must_read_it_first(self):
        head = self.raw.split("===", 1)[0]
        self.assertIn("Every Hinglish and Hindi text here was written by AI.", head)
        self.assertIn("A native Hindi speaker on the team must read", head)
        self.assertIn("A lawyer must read the consent messages", head)
        self.assertIn("the founders\n#   have not decided it", head)


class Filler(unittest.TestCase):
    def setUp(self):
        self.messages = fill_pack.load_pack()

    def test_fill_uses_config_and_leaves_placeholders_alone(self):
        text = "Main [FOUNDER NAME], [BRAND NAME] se. [DATE] ko."
        config = {"founder_name": "[FOUNDER NAME]", "brand_name": "Test Brand"}
        self.assertEqual(
            fill_pack.fill(text, config),
            "Main [FOUNDER NAME], Test Brand se. [DATE] ko.",
        )
        self.assertEqual(
            fill_pack.fill(text, {"founder_name": "Test Person", "brand_name": "Test Brand"}, {"DATE": "5 January"}),
            "Main Test Person, Test Brand se. 5 January ko.",
        )

    def test_parser_rejects_a_broken_pack(self):
        good = "=== 01 | T | when ===\n--- HINGLISH ---\na\n--- HINDI ---\nb\n--- ENGLISH ---\nc\n"
        self.assertEqual(len(fill_pack.parse_pack(good)), 1)
        with self.assertRaises(fill_pack.PackError):
            fill_pack.parse_pack(good.replace("--- HINDI ---\nb\n", ""))
        with self.assertRaises(fill_pack.PackError):
            fill_pack.parse_pack(good + good)
        with self.assertRaises(fill_pack.PackError):
            fill_pack.parse_pack(good.replace("\nc\n", "\nNOTE: team only\n"))
        with self.assertRaises(fill_pack.PackError):
            fill_pack.parse_pack("=== 01 | T ===\n")

    def test_check_finds_an_unknown_blank(self):
        bad = (
            "=== 01 | T | when ===\n--- HINGLISH ---\na [MADE UP]\n"
            "--- HINDI ---\nb\n--- ENGLISH ---\nc\n"
        )
        problems = fill_pack.check(fill_pack.parse_pack(bad))
        self.assertTrue(any("unknown blank [MADE UP]" in p for p in problems))
        self.assertTrue(any("do not use the same blanks" in p for p in problems))

    def test_cli_list_and_check(self):
        code, out, _ = run_cli("--list")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), len(self.messages))
        code, out, _ = run_cli("--check")
        self.assertEqual(code, 0)
        self.assertIn("0 problems", out)

    def test_cli_show_one_language_prints_the_message_alone(self):
        code, out, err = run_cli("--show", "07a", "--lang", "english", "--set", "AMOUNT=999")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("Film: "))
        self.assertIn("Price: Rs 999.", out)
        self.assertIn("We never ask for an OTP or PIN.", out)
        self.assertNotIn("NOTE", out)
        self.assertNotIn("===", out)
        self.assertIn("TEAM NOTE (do not send)", err)
        self.assertIn("NOT READY TO SEND", err)
        self.assertIn("[PAYMENT NAME]", err)

    def test_cli_does_not_print_the_spoken_preview_message_until_the_word_is_recorded(self):
        # The shipped film settings name no recording: the preview plays a chime.
        self.assertFalse(fill_pack.spoken_marker_recorded())
        for lang in fill_pack.LANGS:
            code, out, err = run_cli("--show", "05A", "--lang", lang, "--set", "DATE=6 January", "--set", "TIME=10")
            self.assertEqual((code, out), (fill_pack.EXIT_NO_SPOKEN_MARKER, ""), lang)
            self.assertIn("NOT PRINTED", err)
            self.assertIn("preview_marker.file", err)
            # 08A says the clean film has no spoken "preview": the same promise, seen from the other side
            code, out, _ = run_cli("--show", "08A", "--lang", lang)
            self.assertEqual((code, out), (fill_pack.EXIT_NO_SPOKEN_MARKER, ""), lang)
        # the whole pack, for reading, still shows it
        code, out, _ = run_cli("--show", "05A")
        self.assertEqual(code, 0)
        self.assertIn('says "preview"', out)
        # no other message is held back for this reason
        held = [m["id"] for m in fill_pack.load_pack(None)
                if any(fill_pack.SPOKEN_PREVIEW.search(m["text"][lang]) for lang in fill_pack.LANGS)]
        self.assertEqual(held, ["05A", "08A"])
        work = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        recording = os.path.join(work, "made_up_spoken_preview.wav")
        with open(recording, "wb") as handle:
            handle.write(b"made up")
        settings = os.path.join(work, "film_settings.json")
        for name, printed in ((recording, True), (os.path.join(work, "not_there.wav"), False), ("", False)):
            with open(settings, "w", encoding="utf-8") as handle:
                json.dump({"preview_marker": {"file": name}}, handle)
            code, out, _ = run_cli("--show", "05A", "--lang", "english", "--film-settings", settings,
                                   "--set", "DATE=6 January", "--set", "TIME=10")
            with self.subTest(file=os.path.basename(name)):
                self.assertEqual(code == 0 and 'says "preview"' in out, printed)
                self.assertEqual(out == "", not printed)

    def test_cli_does_not_print_a_message_with_a_blank_only_the_team_can_fill(self):
        code, out, err = run_cli("--show", "04A", "--lang", "english")
        self.assertEqual(code, fill_pack.EXIT_TEAM_BLANK)
        self.assertEqual(out, "")
        self.assertIn("NOT PRINTED", err)
        self.assertIn("[TEAM: say here, truthfully", err)
        # the whole pack, for reading, still shows it, blank and all
        code, out, _ = run_cli("--show", "04A")
        self.assertEqual(code, 0)
        self.assertIn("[TEAM: say here, truthfully", out)

    def test_cli_prints_the_consent_once_the_team_has_filled_its_blanks(self):
        text = read("whatsapp", "message_pack.txt")
        text = re.sub(r"\[TEAM: the lawyer's line[^\]]*\]\n", "", text)
        text = re.sub(r"\[TEAM: say here[^\]]*\]", "Made-up line about where photos are kept.", text)
        with tempfile.TemporaryDirectory() as folder:
            pack = os.path.join(folder, "pack.txt")
            config = os.path.join(folder, "config.js")
            with open(pack, "w", encoding="utf-8") as handle:
                handle.write(text)
            with open(config, "w", encoding="utf-8") as handle:
                handle.write(FILLED_CONFIG)
            code, out, err = run_cli("--show", "04A", "--lang", "english", "--pack", pack, "--config", config)
        self.assertEqual(code, 0)
        self.assertIn("Test Writing Service gets your answers and the names", out)
        self.assertIn("Test Voice Service gets the story text", out)
        self.assertEqual(fill_pack.blanks_in(out), [])
        self.assertNotIn("NOT READY TO SEND", err)

    def test_check_accepts_a_team_blank_but_wants_it_in_every_language(self):
        good = ("=== 01 | T | when ===\n--- HINGLISH ---\na [TEAM: fill this]\n"
                "--- HINDI ---\nb [TEAM: fill this]\n--- ENGLISH ---\nc [TEAM: fill this]\n")
        self.assertEqual(fill_pack.check(fill_pack.parse_pack(good)), [])
        bad = good.replace("b [TEAM: fill this]", "b")
        self.assertTrue(any("do not use the same blanks" in p for p in fill_pack.check(fill_pack.parse_pack(bad))))

    def test_cli_with_a_filled_config_leaves_no_config_blank(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.js")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(FILLED_CONFIG)
            code, out, err = run_cli("--show", "13", "--lang", "hinglish", "--config", path)
        self.assertEqual(code, 0)
        self.assertIn("Main Test Person, Test Brand se.", out)
        self.assertIn("+00 00000 00000", out)
        self.assertEqual(fill_pack.blanks_in(out), [])
        self.assertNotIn("NOT READY TO SEND", err)

    def test_cli_whole_pack_marks_notes_as_not_for_sending(self):
        code, out, _ = run_cli()
        self.assertEqual(code, 0)
        self.assertNotIn("\nNOTE:", out)
        self.assertIn("TEAM NOTE (do not send):", out)
        config = kitconfig.load_config()
        locked = [m for m in self.messages if fill_pack.is_locked(m, config)]
        self.assertGreaterEqual(len(locked), 1)
        self.assertEqual(out.count("--- HINDI ---"), len(self.messages) - len(locked))
        self.assertEqual(out.count("LOCKED: message"), len(locked))

    def test_cli_bad_input_gives_a_plain_error(self):
        code, _, err = run_cli("--show", "99")
        self.assertEqual(code, 2)
        self.assertIn("no message with id", err)
        code, _, err = run_cli("--show", "01", "--set", "FOUNDER NAME=Someone")
        self.assertEqual(code, 2)
        self.assertIn("not a per-buyer blank", err)


if __name__ == "__main__":
    unittest.main()
