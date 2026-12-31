"""WhatsApp message pack: every reply the plan lists, in three languages, nothing made up."""

import contextlib
import io
import os
import re
import tempfile
import unittest

from helpers import read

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

    def test_every_message_the_plan_lists_is_there(self):
        wanted = {
            "01": "GREETING",
            "02A": "ANNIVERSARY", "02B": "MILESTONE BIRTHDAY",
            "02C": "RETIREMENT", "02D": "WEDDING FUNCTION",
            "03": "SAY EACH NAME",
            "04A": "CONSENT", "04B": "SAMPLE CONSENT",
            "05A": "WRITTEN TIME", "05B": "WRITTEN TIME",
            "06": "PREVIEW",
            "07A": "PAYMENT",
            "08A": "DELIVERY",
            "09A": "CHANGE ROUND",
            "10A": "REFUND", "10B": "REFUND",
            "11": "LANGUAGE NOT READY",
            "12A": "LATE RELATIVE", "12B": "FILM SONG", "12C": "CELEBRITY",
            "13": "PARENT TO FORWARD",
            "14": "REMINDER",
            "15": "REFERRAL",
        }
        for message_id, word in wanted.items():
            self.assertIn(message_id, self.by_id)
            self.assertIn(word, self.by_id[message_id]["title"])

    def test_every_message_has_all_three_languages(self):
        for message in self.messages:
            for lang in fill_pack.LANGS:
                self.assertTrue(message["text"][lang].strip(), "%s %s" % (message["id"], lang))

    def test_hindi_is_in_devanagari_and_the_other_two_are_not(self):
        for message in self.messages:
            self.assertRegex(message["text"]["hindi"], DEVANAGARI, message["id"])
            self.assertNotRegex(message["text"]["hinglish"], DEVANAGARI, message["id"])
            self.assertNotRegex(message["text"]["english"], DEVANAGARI, message["id"])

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

    def test_greeting_uses_the_buyers_name_and_states_price_and_ai(self):
        for lang in fill_pack.LANGS:
            text = self.text("01", lang)
            self.assertIn("[BUYER NAME]", text)
            self.assertIn("[FOUNDER NAME]", text)
            self.assertIn("999", text)
            self.assertIn("1,499", text)
            self.assertIn("AI", text)

    def test_consent_is_answered_with_haan_or_yes_and_covers_three_points(self):
        self.assertIn("HAAN", self.text("04A", "hinglish"))
        self.assertIn("HAAN", self.text("04A", "hindi"))
        english = self.text("04A", "english")
        self.assertIn("YES", english)
        self.assertIn("The photos are yours to share.", english)
        self.assertIn("Your family agrees", english)
        self.assertIn("For photos of children, a parent has given consent.", english)
        self.assertIn("We delete them within 30 days, or sooner if you ask.", english)
        self.assertIn("The photos are not sent to it.", english)

    def test_sample_consent_is_separate_and_optional(self):
        english = self.text("04B", "english")
        self.assertIn("separate question", english)
        self.assertIn("SAMPLE YES", english)
        self.assertNotIn("SAMPLE", self.text("04A", "english"))
        self.assertIn("SAMPLE HAAN", self.text("04B", "hinglish"))
        self.assertTrue(any("No reply means NO" in n for n in self.by_id["04B"]["notes"]))

    def test_written_time_promises_have_date_and_time_blanks(self):
        for message_id in ("05A", "05B"):
            for lang in fill_pack.LANGS:
                blanks = fill_pack.blanks_in(self.text(message_id, lang))
                self.assertIn("DATE", blanks)
                self.assertIn("TIME", blanks)

    def test_payment_message_has_the_otp_line_in_each_language(self):
        self.assertIn("Hum kabhi OTP ya PIN nahi maangte.", self.text("07A", "hinglish"))
        self.assertIn("हम कभी OTP या PIN नहीं माँगते।", self.text("07A", "hindi"))
        self.assertIn("We never ask for an OTP or PIN.", self.text("07A", "english"))
        for lang in fill_pack.LANGS:
            self.assertIn("[BUSINESS NAME]", self.text("07A", lang))
            self.assertIn("[AMOUNT]", self.text("07A", lang))

    def test_refund_messages_keep_the_offer_promise(self):
        self.assertIn("full refund, and you still get the film", self.text("05B", "english"))
        self.assertIn("you still get the film", self.text("10A", "english"))
        self.assertIn("We have started the refund today", self.text("10B", "english"))
        self.assertIn("tell us within 3 days of delivery", self.text("08A", "english"))

    def test_change_rounds_match_the_offer(self):
        self.assertIn(
            "one free round of changes on the 60-second film, two on the 2-minute film",
            self.text("08A", "english"),
        )

    def test_language_not_ready_asks_for_the_waitlist_and_promises_no_date(self):
        english = self.text("11", "english")
        self.assertIn("only in Hindi and Hinglish", english)
        self.assertIn("May we put your number on the [LANGUAGE] list?", english)
        self.assertNotRegex(english, r"(?i)\b(next week|next month|soon|by \[DATE\])")

    def test_refusals_say_no_plainly(self):
        self.assertIn(
            "we do not make a person who has died speak or move, and we do not copy anyone's voice",
            self.text("12A", "english"),
        )
        self.assertIn("still photo", self.text("12A", "english"))
        self.assertIn("We never put a film song in the film", self.text("12B", "english"))
        self.assertIn("We do not use any celebrity's face or voice", self.text("12C", "english"))

    def test_messages_that_introduce_the_film_say_it_is_ai_assisted(self):
        for message_id in ("01", "06", "08B", "13"):
            self.assertIn("AI", self.text(message_id, "hinglish"), message_id)
            self.assertIn("AI", self.text(message_id, "hindi"), message_id)
            self.assertIn("AI", self.text(message_id, "english"), message_id)
        self.assertIn("AI-assisted", self.text("13", "english"))

    def test_reminder_is_sent_once_and_offers_a_way_out(self):
        self.assertIn("just reply NO. We will not message you again.", self.text("14", "english"))
        self.assertTrue(any("Send once" in n for n in self.by_id["14"]["notes"]))

    def test_referral_line_uses_the_ref_code_and_promises_no_reward(self):
        for lang in fill_pack.LANGS:
            self.assertIn("[SITE URL]?ref=[REFERRAL CODE]", self.text("15", lang))
            self.assertNotRegex(self.text("15", lang), r"(?i)discount|cashback|free film|reward|Rs|₹|%")

    def test_only_the_plans_prices_appear(self):
        for message in self.messages:
            for lang in fill_pack.LANGS:
                text = message["text"][lang]
                for amount in re.findall(r"(?:Rs\s?|₹)([\d,]+)", text):
                    self.assertIn(amount, ("999", "1,499"), "%s %s" % (message["id"], lang))
                for amount in re.findall(r"\$(\d+)", text):
                    self.assertIn(amount, ("49", "69"), "%s %s" % (message["id"], lang))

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
        self.assertIn("A native Hindi speaker on the team must read", head)
        self.assertIn("A lawyer must read the consent messages", head)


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
        self.assertIn("[BUSINESS NAME]", err)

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
