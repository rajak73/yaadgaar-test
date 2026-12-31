"""The stage 0 documents under docs/stage0/: drafts are marked as drafts, AI-written
Hinglish carries its note, the sheets match their column lists, and what the documents
say about prices, delete periods and tracker commands is what the kit does. No network.
"""

import contextlib
import csv
import io
import json
import os
import re
import unittest

from helpers import ROOT, read

import kitconfig
import tracker
import voice

FOLDER = os.path.join("docs", "stage0")
FILES = (
    "consent_stage0_plain.txt",
    "consent_form_long_draft.txt",
    "runbook_10_days.txt",
    "voice_test_protocol.txt",
    "voice_test_scripts.json",
    "voice_score_sheet.csv",
    "time_log_columns.txt",
    "time_log.csv",
    "non_buyer_call_script.txt",
    "payment_application_text.txt",
)
NATIVE_SPEAKER = "native Hindi speaker on the team must read"
LONG_FORM_TOP = "DRAFT FOR LAWYER REVIEW: do not use before a lawyer has read it"


def doc(name):
    return read(FOLDER, name)


def part(text, start, end=None):
    rest = text.split(start, 1)[1]
    return rest.split(end, 1)[0] if end else rest


def header(name):
    with open(os.path.join(ROOT, FOLDER, name), encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    return rows


def listed_columns(text, start, end):
    return re.findall(r"^  ([a-z_0-9]+): ", part(text, start, end), re.M)


def tracker_commands():
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            tracker.main(["--help"])
        except SystemExit:
            pass
    return set(re.findall(r"^    ([a-z][a-z0-9-]+)\s", out.getvalue(), re.M))


class TheFolder(unittest.TestCase):
    def test_it_holds_these_documents_and_no_other(self):
        self.assertEqual(sorted(os.listdir(os.path.join(ROOT, FOLDER))), sorted(FILES))

    def test_the_readme_names_every_one(self):
        text = read("README.md")
        for name in FILES:
            with self.subTest(name):
                self.assertIn("`docs/stage0/%s`" % name, text)

    def test_the_runbook_names_every_other_document(self):
        runbook = doc("runbook_10_days.txt")
        for name in FILES:
            if name != "runbook_10_days.txt":
                with self.subTest(name):
                    self.assertIn(name, runbook)

    def test_no_document_holds_a_laptop_path_or_a_real_looking_contact(self):
        for name in FILES:
            text = doc(name)
            with self.subTest(name):
                self.assertNotRegex(text, r"/Users/|/home/|[A-Z]:\\\\")
                self.assertNotRegex(text, r"\b\d{10}\b", "no phone number belongs in a template")
                self.assertNotRegex(text, r"[\w.]+@[\w.]+\.[a-z]{2,}", "no email address belongs in a template")

    def test_no_document_spells_the_brand_name(self):
        brand = kitconfig.load_config()["brand_name"]
        for name in FILES:
            with self.subTest(name):
                self.assertNotIn(brand.lower(), doc(name).lower())

    def test_every_document_with_hinglish_carries_the_native_speaker_note(self):
        for name in ("consent_stage0_plain.txt", "non_buyer_call_script.txt", "voice_test_protocol.txt"):
            with self.subTest(name):
                top = "\n".join(doc(name).split("\n")[:6])
                self.assertIn(NATIVE_SPEAKER, top)
                self.assertIn("AI", top)

    def test_every_prose_document_says_who_wrote_it(self):
        for name in FILES:
            if name.endswith(".txt"):
                with self.subTest(name):
                    self.assertRegex("\n".join(doc(name).split("\n")[:8]), r"(AI agents|Written by AI)")

    def test_every_tracker_command_a_document_names_is_real(self):
        known = tracker_commands()
        found = 0
        for name in FILES:
            for line in doc(name).split("\n"):
                if "python3 tools/tracker.py" not in line:
                    continue
                words = line.split("python3 tools/tracker.py", 1)[1].split()
                if words and words[0] == "--db":
                    words = words[2:]
                found += 1
                with self.subTest(name=name, line=line.strip()):
                    self.assertIn(words[0], known)
        self.assertGreaterEqual(found, 10)

    def test_every_tool_a_document_names_exists(self):
        for name in FILES:
            for tool in re.findall(r"python3 (tools/[a-z_]+\.py)", doc(name)):
                with self.subTest(name=name, tool=tool):
                    self.assertTrue(os.path.isfile(os.path.join(ROOT, tool)))


class PlainConsent(unittest.TestCase):
    def setUp(self):
        self.text = doc("consent_stage0_plain.txt")
        self.english = part(self.text, "--- ENGLISH ---", "--- HINGLISH ---").strip()
        self.hinglish = part(self.text, "--- HINGLISH ---", "FOR THE LAWYER").strip()

    def test_it_is_marked_a_draft_for_stage_0_only(self):
        first = self.text.split("\n")[0]
        self.assertTrue(first.startswith("DRAFT: for stage 0 only"), first)
        self.assertIn("A lawyer must review it before it is used for anything else.", first)
        self.assertIn("This is not legal advice.", self.text)

    def test_each_language_is_one_paragraph(self):
        for name, block in (("english", self.english), ("hinglish", self.hinglish)):
            with self.subTest(name):
                self.assertNotIn("\n", block)
                self.assertGreater(len(block.split()), 150)

    def test_it_covers_one_thing_only(self):
        self.assertIn("This yes is for one thing only: to make the film and to show it to our family.", self.english)
        self.assertIn("It will not go on a web page, in an advertisement or on social media", self.english)
        self.assertIn("we will ask you again, separately, and you can say no", self.english)
        self.assertIn("Yeh haan sirf ek baat ke liye hai: film banana aur use hamare parivaar ko dikhana.", self.hinglish)
        self.assertIn("kisi web page, vigyapan (ad) ya social media par nahi jaayegi", self.hinglish)
        for block in (self.english, self.hinglish):
            self.assertNotRegex(block, r"\[ \]", "no ticks: the page, ad and social ticks wait for the lawyer")

    def test_it_says_plainly_where_ai_is_used(self):
        self.assertIn("An AI program writes the words of the film and an AI voice reads them.", self.english)
        self.assertIn("it is not your voice and not a copy of anyone's voice", self.english)
        self.assertIn("ek AI program likhta hai aur ek AI awaaz unhe padhti hai", self.hinglish)
        for block in (self.english, self.hinglish):
            self.assertIn('"AI-assisted"', block)
            self.assertIn("[WRITING SERVICE]", block)
            self.assertIn("[VOICE SERVICE]", block)

    def test_photos_stay_still_and_nobody_is_made_to_speak(self):
        self.assertIn("no face is made to move or speak", self.english)
        self.assertIn("kisi chehre ko hilaya ya bulwaya nahi jaata", self.hinglish)

    def test_what_happens_to_photos_is_a_blank_for_the_team_not_a_claim(self):
        blank = "[TEAM: say here, truthfully, where the photos are kept during this test"
        for name, block in (("english", self.english), ("hinglish", self.hinglish)):
            with self.subTest(name):
                self.assertEqual(block.count(blank), 1)
                self.assertNotRegex(block.lower(), r"never (sent|leave|shared)|kabhi (nahi|bhi nahi)")
        self.assertIn("The tools we use send those services no photo.", self.english)
        self.assertIn("If the\nteam does anything else with a parent's photos", self.text)

    def test_it_can_be_taken_back_and_costs_nothing(self):
        self.assertIn("You can take this yes back at any time by telling me.", self.english)
        self.assertIn("You pay nothing, nobody is paid", self.english)
        self.assertIn("Aap yeh haan kabhi bhi wapas le sakte hain", self.hinglish)
        self.assertIn("Aapko koi paisa nahi dena hai", self.hinglish)

    def test_the_two_languages_hold_the_same_blanks(self):
        def blanks(block):
            return sorted(re.findall(r"\[[^\]]+\]", block))
        self.assertEqual(blanks(self.english), blanks(self.hinglish))

    def test_a_yes_on_someones_behalf_is_not_consent(self):
        self.assertIn("A yes that you give on their behalf is\n   not consent.", self.text)
        self.assertIn("No answer means no.", self.text)


class LongConsentForm(unittest.TestCase):
    def setUp(self):
        self.text = doc("consent_form_long_draft.txt")

    def test_its_first_line_says_it_must_not_be_used_yet(self):
        self.assertEqual(self.text.split("\n")[0], LONG_FORM_TOP)
        self.assertIn("This is not legal advice.", self.text.split("\n")[1])

    def test_the_six_ticks_are_separate(self):
        form = part(self.text, "===== THE FORM =====", "===== END OF THE FORM =====")
        self.assertEqual(re.findall(r"^\[ \] ([A-F])\. ", form, re.M), list("ABCDEF"))
        self.assertIn("Each tick is separate. You may tick none.", form)
        self.assertIn("A. Make the film and show it to our family only.", form)
        self.assertIn("paid advertisements", form)

    def test_it_says_ai_and_keeps_the_teams_blank_about_photos(self):
        form = part(self.text, "===== THE FORM =====", "===== END OF THE FORM =====")
        self.assertIn("An AI program writes the words.", form)
        self.assertIn("An AI voice reads them.", form)
        self.assertIn("[TEAM TO CONFIRM THIS IS TRUE OF EVERYTHING THE TEAM DOES WITH THE PHOTOS, BEFORE USE.]", form)
        self.assertIn("slow zoom and pan only", form)
        self.assertIn("We do not make faces move or speak.", form)
        self.assertIn("[BRAND NAME]", form)

    def test_the_lawyers_blanks_are_still_open(self):
        for blank in ("[LAWYER TO SAY: each adult signs, or the photo is left out]", "[LAWYER TO SAY who may agree]",
                      "[DATE / 12 MONTHS FROM SIGNING - LAWYER TO SET]", "[LAWYER / TEAM TO SET.]"):
            with self.subTest(blank):
                self.assertIn(blank, self.text)

    def test_the_team_is_told_day_2_uses_the_plain_consent(self):
        notes = part(self.text, "NOTES FOR THE TEAM", "===== THE FORM =====")
        self.assertIn("docs/stage0/consent_stage0_plain.txt", notes)
        self.assertIn("until a lawyer has read it", notes)


class Runbook(unittest.TestCase):
    def setUp(self):
        self.text = doc("runbook_10_days.txt")

    def day(self, number):
        end = "\nDAY %d\n" % (number + 1) if number < 10 else "\n\nMAKING A SAMPLE FILM"
        return part(self.text, "\nDAY %d\n" % number, end)

    def test_it_has_ten_days_each_with_people_software_and_a_gate(self):
        for number in range(1, 11):
            with self.subTest(day=number):
                day = self.day(number)
                for heading in ("People\n", "Software\n", "Gate\n"):
                    self.assertIn(heading, day)

    def test_day_2_uses_the_plain_stage_0_consent_and_asks_one_thing(self):
        day = self.day(2)
        self.assertIn("consent_stage0_plain.txt", day)
        self.assertIn("One ask only: make the film and show it to the\n  family only.", day)
        self.assertIn("Nothing\n  public is asked today.", day)
        self.assertNotIn("consent_form_long_draft.txt", day)
        self.assertNotIn("two separate", day)

    def test_anything_public_waits_for_the_lawyer(self):
        self.assertIn("Only after the lawyer's changes are made may a parent be asked for anything\n  public", self.day(8))
        steps = part(self.text, "MAKING A SAMPLE FILM OF YOUR OWN PARENTS", "THE STAGE 0 SCORE SHEET")
        self.assertIn("Ask one thing only: may we make this film and show it to the family.", steps)
        self.assertNotIn("page and in ads", steps)

    def test_the_six_items_are_the_founders(self):
        items = part(self.text, "THE SIX ITEMS OF STAGE 0", "WHAT WAS CORRECTED")
        self.assertEqual(re.findall(r"^(\d)\. ", items, re.M), list("123456"))
        flat = " ".join(items.split())
        for words in ("Three team members each make a film of their own parents, with written consent, and play it to them.",
                      "Two of three reject it: change the voice once. Rejected again: stop.",
                      "KYC done, Rs 1 paid and refunded by day 7.",
                      "calls every person who saw a preview and did not buy.",
                      "Time per film is measured and is under 2 hours.",
                      "One hour each with a chartered accountant and a lawyer."):
            with self.subTest(words):
                self.assertIn(words, flat)

    def test_no_calendar_date_is_fixed_and_no_dropped_feature_is_back(self):
        self.assertNotRegex(part(self.text, "\nDAY 1\n"), r"\b\d{1,2} Jan(uary)? 2027")
        self.assertNotIn("one to six", part(self.text, "\nDAY 1\n"))
        self.assertNotIn("go to neither", part(self.text, "\nDAY 1\n"))
        self.assertNotRegex(part(self.text, "\nDAY 1\n"), r"spoken ['\"]preview['\"] comes")

    def test_the_voice_test_and_the_sample_films_cover_hindi_and_hinglish(self):
        self.assertIn("two test scripts", self.day(2))
        self.assertIn("Hindi and Hinglish", self.day(2))
        self.assertIn("each voice and each language", self.day(4))

    def test_the_stage_starts_only_after_the_gate_meeting(self):
        day = self.day(10)
        self.assertIn("python3 tools/tracker.py stage-start india DATE", day)
        self.assertLess(day.index("If all six are true"), day.index("stage-start india"))
        self.assertNotIn("stage-start", self.text.replace(day, ""))

    def test_the_times_are_called_estimates(self):
        self.assertIn("The times are the desk's\nestimates. Nobody has measured them.", self.text)
        self.assertEqual(self.text.count("Desk's estimate"), 10)

    def test_the_open_points_are_left_to_the_founders(self):
        open_points = part(self.text, "STILL OPEN: THE FOUNDERS' DECISION DOES NOT SAY", "THE DAY 1 PAGE")
        self.assertEqual(re.findall(r"^ ([a-e])\. ", open_points, re.M), list("abcde"))


class VoiceTest(unittest.TestCase):
    def setUp(self):
        self.text = doc("voice_test_protocol.txt")

    def test_it_covers_the_languages_the_tracker_calls_ready(self):
        self.assertEqual(tracker.READY_LANGUAGES, ("hindi", "hinglish"))
        self.assertIn("a Hindi script of about 60 seconds", self.text)
        self.assertIn("a Hinglish script of about 30 seconds", self.text)
        self.assertIn("one for Hindi, one for\nHinglish", self.text)
        self.assertNotIn("does not score", part(self.text, "BEFORE ANY SESSION"))

    def test_a_reject_is_only_the_listeners_own_answer(self):
        self.assertIn('The listener\'s own answer to the verdict question is "not want this voice".\nNothing else counts.',
                      self.text)
        self.assertIn("Two of\nthree reject it: change the voice once. Rejected again: stop.", self.text)

    def test_a_language_is_sold_only_with_a_voice_that_did_not_fail_in_it(self):
        self.assertIn("a language is sold only with a voice that\n  did not fail in it", self.text)

    def test_english_stays_behind_its_lock(self):
        english = part(self.text, "ENGLISH (not part of item 2")
        self.assertIn("english_voice_checked_by", english)
        self.assertIn("english_voice_checked_by", kitconfig.load_config())
        self.assertIn("Indian names", english)

    def test_the_test_scripts_wait_for_a_native_speaker(self):
        self.assertIn("[TEAM: a native Hindi speaker reads them aloud, corrects them and signs", self.text)
        scripts = json.loads(doc("voice_test_scripts.json"))
        self.assertIn("AI assistant", scripts["_note"].replace("AI ASSISTANT", "AI assistant"))
        # Unsigned, the file says it is a draft. Signed through the reader page, it says so instead.
        self.assertEqual("DRAFT WRITTEN BY AN AI ASSISTANT" in scripts["_note"],
                         not voice.is_signed(scripts["read_by_a_native_speaker"]))
        # The card a listener hears: the protocol's English is the card's English, and it says nothing untrue.
        said = " ".join(self.text.split())
        for key in ("opening", "sound", "clear", "names", "end"):
            self.assertIn(scripts["card"][key]["english"], said)
        for key in ("happy", "accept", "not want"):
            self.assertIn(scripts["card"][key]["english"], said)
        self.assertNotIn('"These are computer voices from different companies', said)
        self.assertIn("no real family's words are sent to a voice service\nfor this test", self.text)

    def test_the_sheet_has_exactly_the_columns_the_protocol_lists(self):
        rows = header("voice_score_sheet.csv")
        self.assertEqual(len(rows), 1, "the sheet ships empty: a header row and nothing else")
        columns = listed_columns(self.text, "THE SCORE SHEET", "ENGLISH (not part")
        self.assertEqual(rows[0], columns)
        self.assertEqual(len(columns), len(set(columns)))
        for wanted in ("listener_code", "language", "verdict", "reject", "age_band"):
            self.assertIn(wanted, columns)
        self.assertFalse([name for name in columns if "name" in name and not name.startswith("names_")],
                         "the sheet holds no listener names")


class TimeLog(unittest.TestCase):
    def setUp(self):
        self.text = doc("time_log_columns.txt")
        self.columns = listed_columns(self.text, "THE COLUMNS", "WORKED OUT EACH DAY")

    def test_the_sheet_has_exactly_the_columns_listed(self):
        rows = header("time_log.csv")
        self.assertEqual(len(rows), 1, "the sheet ships empty: a header row and nothing else")
        self.assertEqual(rows[0], self.columns)
        self.assertEqual(len(self.columns), len(set(self.columns)))

    def test_the_three_kinds_of_edit_are_kept_apart(self):
        for column in ("script_changed_by_hand", "names_respelled", "timeline_changed_by_hand", "edited_by_person",
                       "total_human_min", "under_120_min"):
            with self.subTest(column):
                self.assertIn(column, self.columns)
        self.assertEqual(tracker.MINUTES_PER_FILM_LIMIT, 120)

    def test_the_change_types_and_minute_steps_are_the_trackers(self):
        self.assertIn("buyer_change_types: %s;" % " / ".join(tracker.CHANGE_TYPES), self.text)
        steps = re.findall(r"python3 tools/tracker\.py minutes LEAD N --step ([a-z-]+)", self.text)
        self.assertEqual(tuple(steps), tracker.MINUTE_STEPS)

    def test_machine_minutes_are_not_human_minutes_and_memory_is_not_a_stopwatch(self):
        self.assertIn("Never fill a time from memory.", self.text)
        self.assertIn("machine time; not in the human total", self.text)


class CallScript(unittest.TestCase):
    def setUp(self):
        self.text = doc("non_buyer_call_script.txt")

    def test_the_delete_date_is_the_one_the_kit_keeps(self):
        days = kitconfig.load_config()["unpaid_delete_days"]
        self.assertEqual(days, tracker.UNPAID_DELETE_AFTER_DAYS)
        self.assertIn("deleted within %d days of the day they\n  arrive" % days, self.text)
        self.assertIn("The call is made before that date. Nothing is kept longer to make a call.", self.text)

    def test_a_no_is_a_no_and_nothing_is_sold(self):
        self.assertIn('If they say no, do not call: mark "declined".', self.text)
        self.assertIn("Two tries at\n  most.", self.text)
        self.assertIn("Do not offer a discount, a free extra or a later date.", self.text)
        self.assertIn("Do not record the call.", self.text)
        self.assertIn("Koi discount ya offer nahi hai.", self.text)

    def test_the_results_are_the_trackers(self):
        results = re.findall(r"nonbuyer-call LEAD --result ([a-z-]+)", self.text)
        self.assertEqual(tuple(results), tracker.CALL_RESULTS)

    def test_the_message_pack_points_here(self):
        pack = read("whatsapp", "message_pack.txt")
        self.assertIn("docs/stage0/non_buyer_call_script.txt", pack)
        self.assertIn("(message 17 in the message pack)", self.text)
        self.assertIn("May I call you for three minutes about the preview? I am not selling anything.",
                      " ".join(self.text.replace('"', " ").split()))
        self.assertIn("May I call you for three minutes about the preview? I am not selling anything.", pack)

    def test_the_blanks_are_placeholders(self):
        for blank in ("[FRONT PERSON'S NAME]", "[BRAND NAME]", "[DATE]", "[DAY]"):
            self.assertIn(blank, self.text)


class PaymentText(unittest.TestCase):
    def setUp(self):
        self.text = doc("payment_application_text.txt")
        self.sent = part(self.text, "----- THE TEXT STARTS -----", "----- THE TEXT ENDS -----")

    def test_it_says_it_is_sent_unchanged(self):
        self.assertIn("THIS TEXT IS SENT UNCHANGED", self.text)
        self.assertIn("If a provider says no, the text is not re-worded, shortened or softened", self.text)
        self.assertIn("The same text goes to every provider, word for word", self.text)

    def test_it_tells_a_provider_the_four_things_the_founders_listed(self):
        for words in ("photos of real family members", "an AI voice, not a human narrator",
                      "A person on our team checks every script", "WhatsApp chat"):
            with self.subTest(words):
                self.assertIn(words, self.sent)
        self.assertIn("the people shown may not know beforehand", self.sent)
        self.assertIn("We do not clone or imitate any voice.", self.sent)
        self.assertIn("no moving faces", self.sent)

    def test_its_prices_and_lengths_are_the_kits(self):
        prices = tracker.OFFER_PRICES_INR
        self.assertEqual(sorted(prices), [60, 120])
        self.assertIn("Rs %d and Rs %s in India by UPI" % (prices[60], format(prices[120], ",")), self.sent)
        self.assertIn("USD 49 and USD 69 abroad by card", self.sent)
        abroad = read("abroad.html")
        self.assertIn("60-second film: $49.", abroad)
        self.assertIn("2-minute film: $69.", abroad)
        self.assertIn("(60 seconds or 2 minutes)", self.sent)

    def test_it_claims_no_history_and_no_numbers(self):
        self.assertIn("We are a new seller with no sales history.", self.sent)
        self.assertNotRegex(self.sent.lower(), r"\b(customers|reviews|rated|trusted)\b|\d+\s*%")

    def test_the_text_holds_no_blank_and_no_team_note(self):
        self.assertNotIn("[", self.sent)
        self.assertNotIn("TEAM", self.sent)

    def test_a_person_checks_it_before_sending(self):
        self.assertIn("Checked by: [NAME]   Date: [DATE]", self.text)
        self.assertIn("If it does,\n    the founders' decision says the business is a service", self.text)
        self.assertIn("No login, key or account number is ever written in this folder.", self.text)


if __name__ == "__main__":
    unittest.main()
