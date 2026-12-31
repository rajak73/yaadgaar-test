"""Voice text: number words, word matching, names, the checks, and the local voice. Never the network.

Every family here is made up. The AI service is a fake function, and the local
voice is a small fake program: the real model is not needed and not started.
"""

import contextlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import unittest

from helpers import ROOT, add_voice_text, make_order_folder, need_ffmpeg, read
from test_script_writer import FAKE_KEY, FakeService, api_response, setUpModule, tearDownModule  # noqa: F401

import kitmedia
import script_writer
import voice
import voice_text as vt

FAMILIES = ("anniversary", "birthday", "retirement", "wedding")


def sample(family):
    """(script record, its lines, the made-up voice text)."""
    order = script_writer.load_order(os.path.join(ROOT, "made_up", "order_files", family + ".json"))
    reply = script_writer.load_reply_file(os.path.join(ROOT, "made_up", "reply_files", family + ".json"))
    record = script_writer.check_script(order, reply, 280)
    return record, voice.split_lines(record["script"]), json.loads(read("made_up", "voice_replies", family + ".json"))


def run_cli(argv, environ=None, urlopen=None):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = vt.main(argv, environ=environ or {}, urlopen=urlopen, sleep=lambda seconds: None)
    return code, out.getvalue(), err.getvalue()


class NumberWords(unittest.TestCase):
    def test_there_are_a_hundred_and_no_two_share_a_word(self):
        self.assertEqual(len(vt.WORDS), 100)
        forms = [vt.canon(form) for forms in vt.WORDS for form in set(map(vt.canon, forms))]
        self.assertEqual(len(forms), len(set(forms)))

    def test_years_are_said_the_way_families_say_them(self):
        for number, words in ((1987, "उन्नीस सौ सत्तासी"), (1900, "उन्नीस सौ"), (2000, "दो हज़ार"),
                              (2027, "दो हज़ार सत्ताईस"), (150000, "एक लाख पचास हज़ार"), (365, "तीन सौ पैंसठ"), (5, "पाँच")):
            with self.subTest(number):
                self.assertEqual(vt.cardinal(number)[0], words)
        self.assertEqual(vt.cardinal(12500000)[0], "एक करोड़ पच्चीस लाख")
        self.assertEqual(vt.cardinal(9876543210), [], "a phone number is not read out")
        for number, also in ((250, "ढाई सौ"), (150, "डेढ़ सौ"), (350, "साढ़े तीन सौ"), (125, "सवा सौ"), (1500, "डेढ़ हज़ार"),
                             (2500, "ढाई हज़ार"), (150000, "डेढ़ लाख"), (12500000, "सवा करोड़")):
            self.assertIn(also, vt.cardinal(number))
        self.assertNotIn("ढाई सौ", vt.cardinal(350))

    def test_numbers_are_found_with_their_endings(self):
        for text, told in (
                ("40th anniversary", ["चालीसवीं / चालीसवाँ / चालीसवें"]), ("60वाँ जन्मदिन", ["साठवीं / साठवाँ / साठवें"]),
                ("1st prize", ["पहली / पहला / पहले"]), ("1,50,000 rupaye", ["एक लाख पचास हज़ार"]), ("5 baje", ["पाँच"]),
                ("31 January 2027", ["इकतीस", "दो हज़ार सत्ताईस"]), ("12-2-1987", ["बारह", "दो", "उन्नीस सौ सत्तासी"]),
                ("12.2.1987", ["बारह", "दो", "उन्नीस सौ सत्तासी"]), ("'87 mein", ["सत्तासी"])):
            with self.subTest(text):
                self.assertEqual([row[4] for row in vt.numbers_in_line(text)], told)

    def test_halves_quarters_clock_times_and_money_are_said_as_people_say_them(self):
        for text, told in (
                ("1.5 lakh", ["डेढ़"]), ("2.5 kilo", ["ढाई"]), ("3.5 saal", ["साढ़े तीन"]), ("7.8 CGPA", ["सात दशमलव आठ"]),
                ("10:30 baje", ["साढ़े दस"]), ("5.30 baje", ["साढ़े पाँच"]), ("6:45", ["पौने सात"]), ("4:20", ["चार बीस"]),
                ("₹500", ["पाँच सौ रुपये"]), ("Rs. 1.5 lakh mein", ["डेढ़ लाख रुपये"]), ("Rs 2,000/- diye", ["दो हज़ार रुपये"]),
                ("95%", ["पचानवे", "प्रतिशत"]), ("Ramesh & Sunita", ["और"])):
            with self.subTest(text):
                self.assertEqual([row[4] for row in vt.numbers_in_line(text)], told)

    def test_the_right_words_pass_and_the_digit_by_digit_ones_do_not(self):
        for text, right, wrong in (
                ("Ghar 1.5 lakh mein liya.", "घर डेढ़ लाख में लिया।", "घर एक पाँच लाख में लिया।"),
                ("Shop 10:30 baje khulti thi.", "शॉप साढ़े दस बजे खुलती थी।", "शॉप साढ़े नौ बजे खुलती थी।"),
                ("Pehli salary ₹500 thi.", "पहली सैलरी पाँच सौ रुपये थी।", "पहली सैलरी पाँच सौ थी।"),
                ("Ramesh & Sunita", "रमेश और सुनीता", "रमेश सुनीता"),
                ("Yeh 9th anniversary hai.", "यह नौवीं एनिवर्सरी है।", "यह नवासीवीं एनिवर्सरी है।")):
            with self.subTest(text):
                self.assertEqual(vt.check_line(1, text, right)[0], [])
                self.assertNotEqual(vt.check_line(1, text, wrong)[0], [])


class Words(unittest.TestCase):
    def test_the_same_word_in_two_kinds_of_letters_matches(self):
        for pair in ("mein में", "hai है", "woh वह", "yeh यह", "liye लिए", "rehte रहते", "office ऑफ़िस", "ladka लड़का",
                     "pahar पहाड़", "chhoti छोटी", "anniversary एनिवर्सरी", "gaye गए", "toh तो", "SBI एसबीआई", "dance डांस",
                     "chai चाय", "Lucknow लखनऊ", "movie मूवी", "February फ़रवरी", "May मई", "October अक्टूबर", "zindagi ज़िंदगी", "school स्कूल",
                     "line लाइन", "phone फ़ोन", "college कॉलेज", "Aligarh अलीगढ़", "Gurgaon गुड़गाँव", "sheher शहर", "tauji ताऊजी",
                     "sunne सुनने", "dekhkar देखकर", "achchha अच्छा", "gaon गाँव", "candle कैंडल"):
            with self.subTest(pair):
                self.assertGreaterEqual(vt.alike(*pair.split(" ")), vt.SAME_WORD)

    def test_words_that_change_the_meaning_do_not_match(self):
        for pair in ("beta बेटी", "beti बेटा", "ka की", "ke का", "tha थी", "hua हुई", "is उस", "mera मेरी", "nahi यही",
                     "chacha चाची", "dada दादी", "teen तीस", "aaj कल", "Rohit मोहित", "Ramesh सुरेश",
                     "Jaipur जोधपुर", "Kanpur कोल्हापुर", "kabhi कब", "raat रोटी", "mera मर", "Bihar बहार", "Kiran करण",
                     "hai हैं", "hain है", "gaye गई", "kal कला", "shaadi साड़ी", "khana गाना", "mile मिल", "bole बोल"):
            with self.subTest(pair):
                self.assertLess(vt.alike(*pair.split(" ")), vt.SAME_WORD)

    def test_two_words_written_as_one_are_not_a_missing_word(self):
        for text, spoken in (("us mein tha", "उसमें था"), ("hogaya", "हो गया"), ("LIC mein", "एल आई सी में"),
                             ("LIC mein", "एलआईसी में")):
            self.assertEqual(vt.check_line(1, text, spoken)[0], [], text)
        for text, spoken, lost in (("bulate the", "बुलाते", '"the"'), ("dekhne aaya", "देखने", '"aaya"'),
                                   ("baat shuru", "बात था शुरू", '"था"')):
            self.assertIn(lost, " ".join(vt.check_line(1, text, spoken)[0]))

    def test_the_list_of_known_words_is_clean(self):
        """Each word once, in small letters, with spellings a Hindi voice can read, and none of them a second meaning."""
        rows = [row.split() for row in read("tools", "voice_words.txt").splitlines() if row and not row.startswith("#")]
        words = [row[0] for row in rows]
        self.assertEqual(len(words), len(set(words)))
        for row in rows:
            self.assertGreaterEqual(len(row), 2, row)
            self.assertRegex(row[0], r"^[a-z-]+$")
            self.assertNotIn(row[0], vt.ONLY, "a small word is decided by ONLY")
            self.assertTrue(all(voice.cannot_read(form) == "" for form in row[1:]), row)

    def test_a_name_is_compared_more_strictly(self):
        for written, spoken in (("Ramesh Gupta", "रमेश गुप्ता"), ("Dr. Verma", "डॉक्टर वर्मा"), ("Laxmi", "लक्ष्मी"),
                                ("Smt. Kamla Devi ji", "श्रीमती कमला देवी जी"), ("Rathore", "राठौड़")):
            self.assertTrue(vt.name_alike(written, spoken), written)
        for written, spoken in (("Ramesh Gupta", "सुरेश गुप्ता"), ("Seema", "सीमा का"), ("Ramesh Gupta", "रमेश"),
                                ("Neha", "स्नेहा"), ("Anil", "सुनील")):
            self.assertFalse(vt.name_alike(written, spoken), written)


class Checks(unittest.TestCase):
    def result(self, family, change=None, **kwargs):
        record, lines, reply = sample(family)
        if change:
            change(reply)
        return vt.check_voice_text(record, lines, reply, **kwargs)

    def broken(self, family, line, old, new, wanted):
        def change(reply):
            self.assertIn(old, reply["lines"][line - 1]["voice"])
            reply["lines"][line - 1]["voice"] = reply["lines"][line - 1]["voice"].replace(old, new, 1)
        result = self.result(family, change)
        self.assertEqual(result["status"], "not_ready", (old, new))
        self.assertIn(wanted, "\n".join(result["problems"]))

    def test_the_made_up_voice_texts_pass(self):
        for family in FAMILIES:
            result = self.result(family)
            self.assertEqual((result["status"], result["problems"], result["warnings"]), ("ready", [], []), family)

    def test_no_word_can_be_dropped_or_added(self):
        """Every single word of every made-up text, dropped once, and one word added at every place."""
        for family in FAMILIES:
            record, lines, reply = sample(family)
            for line, row in zip(lines, reply["lines"]):
                words = row["voice"].split()
                for at, word in enumerate(words):
                    for changed in (words[:at] + words[at + 1:], words[:at] + ["कभी"] + words[at:]):
                        if changed and not vt.check_line(1, line, " ".join(changed), reply["names"])[0]:
                            self.fail("not noticed in %r: %r" % (line, " ".join(changed)))

    def test_a_wrong_year_or_ordinal_is_caught(self):
        self.broken("anniversary", 1, "सत्तासी", "सतहत्तर", 'the number "1987" must be said as "उन्नीस सौ सत्तासी"')
        self.broken("anniversary", 6, "चालीसवीं", "चौबीसवीं", '"40th" must be said as "चालीसवीं')
        self.broken("birthday", 8, "साठवाँ", "सातवाँ", '"60वाँ" must be said as')

    def test_everything_must_be_in_its_own_place(self):
        """Two years, ages or names that changed places: each is there, and the story is wrong."""
        names = [{"written": one, "voice": other} for one, other in (
            ("Neha", "नेहा"), ("Rakesh", "राकेश"), ("Rajesh", "राजेश"))]
        for text, wrong in (
                ("1987 mein shaadi hui aur 1990 mein Neha aayi.",
                 "उन्नीस सौ नब्बे में शादी हुई और उन्नीस सौ सत्तासी में नेहा आई।"),
                ("Papa 65 ke hain aur Mummy 60 ki.", "पापा साठ के हैं और मम्मी पैंसठ की।"),
                ("Rakesh ne Rajesh ko bulaya.", "राजेश ने राकेश को बुलाया।"),
                ("पापा LIC में काम करते थे, कम बोलते थे।", "पापा एलआईसी में कम करते थे, काम बोलते थे।")):
            with self.subTest(text):
                self.assertNotEqual(vt.check_line(1, text, wrong, names)[0], [])

    def test_two_names_may_not_share_or_swap_a_spelling(self):
        for kiran, karan, wanted in (("किरन", "किरन", "are both given as"), ("करन", "किरन", "look swapped"),
                                     ("किरन", "करन", "")):
            problems = []
            vt.check_names(["Kiran", "Karan"], {"kiran": kiran, "karan": karan}, set(), problems)
            self.assertIn(wanted, " ".join(problems))
            self.assertEqual(bool(problems), bool(wanted), problems)

    def test_a_name_spelled_without_its_dots_is_put_right_in_the_line(self):
        names = [{"written": "Zoya", "voice": "ज़ोया"}]
        self.assertEqual(vt.check_line(1, "Zoya, tum khush raho.", "जोया, तुम ख़ुश रहो।", names),
                         ([], [], "ज़ोया, तुम ख़ुश रहो।"))

    def test_digits_and_latin_letters_are_caught(self):
        self.broken("anniversary", 1, "उन्नीस सौ सत्तासी", "1987", "still has digits")
        self.broken("anniversary", 4, "स्कूटर", "scooter", "not Devanagari")

    def test_a_changed_or_missing_name_is_caught(self):
        self.broken("anniversary", 1, "रमेश", "सुरेश", 'the name "Ramesh Gupta" must be written "रमेश गुप्ता"')

        def wrong(reply):
            reply["names"][0]["voice"] = "सुरेश गुप्ता"
        self.assertIn("does not sound like it", "\n".join(self.result("anniversary", wrong)["problems"]))
        self.assertIn('the name "Ramesh Gupta" is missing',
                      "\n".join(self.result("anniversary", lambda reply: reply["names"].pop(0))["problems"]))

    def test_a_hindi_script_must_keep_every_word_exactly(self):
        self.broken("birthday", 9, "ही नहीं,", "ही", "नहीं")
        self.broken("birthday", 2, "बीता", "बिता", "बीता")

    def test_lines_must_all_be_there_in_order(self):
        self.assertIn("in order", "\n".join(self.result("wedding", lambda reply: reply["lines"].pop())["problems"]))
        self.assertIn("in order", "\n".join(self.result("wedding", lambda reply: reply["lines"].reverse())["problems"]))

    def test_a_person_can_allow_a_word_and_it_is_written_down(self):
        def rare(reply):
            reply["lines"][7]["voice"] = "ऐसे ही संग रहिए।"
        self.assertEqual(self.result("anniversary", rare)["status"], "not_ready")
        allowed = self.result("anniversary", rare, allow=["8:saath", "8:संग"])
        self.assertEqual(allowed["status"], "ready")
        self.assertEqual(allowed["allowed_by_a_person"], ["8:saath", "8:संग"])
        self.assertIn('line 8: "saath", "संग"', allowed["warnings"][0])

    def test_an_allowed_word_is_allowed_in_its_own_line_only(self):
        def rare(reply):
            reply["lines"][7]["voice"] = "ऐसे ही संग रहिए।"
        self.assertEqual(self.result("anniversary", rare, allow=["7:saath", "7:संग"])["status"], "not_ready")
        for wrong in ("saath", "12:saath"):
            with self.assertRaises(voice.VoiceError):
                self.result("anniversary", rare, allow=[wrong])


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.base, self.order_dir = make_order_folder(self, "anniversary")
        self.reply = json.loads(read("made_up", "voice_replies", "anniversary.json"))
        self.reply.pop("_note")

    def saved(self):
        with open(os.path.join(self.order_dir, vt.FILE_NAME), encoding="utf-8") as handle:
            return json.load(handle)

    def test_check_shows_what_would_be_sent_and_no_order_number_or_spelling(self):
        code, out, _ = run_cli([self.order_dir, "--check"])
        self.assertEqual(code, 0)
        self.assertIn("Nothing was sent", out)
        self.assertIn('"1987": "उन्नीस सौ सत्तासी"', out)
        for private in ("order_id", "ra-MESH", "say_as", "consent"):
            self.assertNotIn(private, out)

    def test_no_key_sends_nothing(self):
        service = FakeService()
        code, _, err = run_cli([self.order_dir, "--save"], urlopen=service)
        self.assertEqual((code, service.requests), (2, []))
        self.assertIn("nothing was sent", err)

    def test_nothing_is_sent_before_the_buyers_haan_or_yes(self):
        with open(os.path.join(self.order_dir, "order.json"), "w", encoding="utf-8") as handle:
            json.dump({"consent_reply": "maybe"}, handle)
        service = FakeService()
        code, _, err = run_cli([self.order_dir], environ={script_writer.KEY_ENV: FAKE_KEY}, urlopen=service)
        self.assertEqual((code, service.requests), (2, []))
        self.assertIn("HAAN or YES", err)

    def test_a_draft_that_breaks_a_rule_goes_back_once_with_the_reason(self):
        bad = json.loads(json.dumps(self.reply))
        bad["lines"][0]["voice"] = bad["lines"][0]["voice"].replace("सत्तासी", "सतहत्तर")
        service = FakeService(api_response(bad), api_response(self.reply))
        code, out, err = run_cli([self.order_dir, "--save"], environ={script_writer.KEY_ENV: FAKE_KEY}, urlopen=service)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(service.requests), 2)
        self.assertIn('must be said as \\"उन्नीस सौ सत्तासी\\"'.replace("\\", ""),
                      service.requests[1]["body"]["messages"][0]["content"])
        self.assertEqual(self.saved()["status"], "ready")
        self.assertIn("READY FOR A PERSON TO READ", out)

    def test_a_new_draft_keeps_what_a_person_corrected(self):
        """The script changes in one line. The other lines and a corrected name stay as the person left them."""
        mine = json.loads(json.dumps(self.reply).replace(json.dumps("कियारा")[1:-1], json.dumps("कीआरा")[1:-1]))
        mine["lines"][3]["voice"] = mine["lines"][3]["voice"].replace("संडे", "सण्डे")
        path = os.path.join(self.base, "mine.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(mine, handle)
        self.assertEqual(run_cli([self.order_dir, "--reply", path, "--save"])[0], 0)
        script = os.path.join(self.order_dir, "script.json")
        with open(script, encoding="utf-8") as handle:
            record = json.load(handle)
        record["script"] = record["script"].replace("Papa kapde ki", "Papa Kiara ki")
        with open(script, "w", encoding="utf-8") as handle:
            json.dump(record, handle)
        fresh = json.loads(json.dumps(self.reply))
        fresh["lines"][2]["voice"] = fresh["lines"][2]["voice"].replace("कपड़े", "कियारा")
        for flags, name, day in ((["--save"], "कीआरा", "सण्डे"), (["--save", "--fresh"], "कियारा", "संडे")):
            code, out, err = run_cli([self.order_dir] + flags, environ={script_writer.KEY_ENV: FAKE_KEY},
                                     urlopen=FakeService(api_response(fresh)))
            self.assertEqual(code, 0, out + err)
            lines = [row["voice"] for row in self.saved()["lines"]]
            self.assertIn("पापा %s की" % name, lines[2])
            self.assertIn(day, lines[3])
            self.assertIn(name, lines[6])
            self.assertEqual("Kept from the earlier voice text: 8 of 9 lines" in out, name == "कीआरा")

    def test_a_draft_that_is_not_ready_never_replaces_a_ready_one(self):
        def put(reply):
            path = os.path.join(self.base, "r.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(reply, handle)
            return run_cli([self.order_dir, "--reply", path, "--save"])[0]
        self.assertEqual(put(self.reply), 0)
        ready = self.saved()
        bad = json.loads(json.dumps(self.reply))
        bad["lines"][0]["voice"] = "साल।"
        self.assertEqual(put(bad), 4)
        self.assertEqual(self.saved(), ready)
        draft = os.path.join(self.order_dir, vt.DRAFT_NAME)
        self.assertTrue(os.path.exists(draft))
        self.assertEqual(put(self.reply), 0)
        self.assertFalse(os.path.exists(draft))

    def test_the_command_to_allow_a_word_is_given_and_works_but_never_for_a_number(self):
        def put(old, new):
            path = os.path.join(self.base, "r.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(self.reply, ensure_ascii=False).replace(old, new))
            return run_cli([self.order_dir, "--reply", path, "--save"])
        code, out, _ = put("स्कूटर", "फटफटिया")
        self.assertEqual(code, 4)
        command = [line.strip() for line in out.splitlines() if line.strip().startswith("python3 tools/voice_text.py")]
        self.assertEqual(len(command), 1, out)
        self.assertEqual(run_cli(shlex.split(command[0])[2:])[0], 0)
        self.assertEqual(self.saved()["allowed_by_a_person"], ["4:scooter", "4:फटफटिया"])
        for wrong in ("सतहत्तर", "सत्तर"):
            code, out, _ = put("सत्तासी", wrong)
            self.assertEqual(code, 4)
            self.assertNotIn("--allow", out)

    def test_a_reply_in_the_wrong_shape_is_refused(self):
        service = FakeService(api_response({"lines": []}), api_response({"lines": []}))
        code, _, err = run_cli([self.order_dir], environ={script_writer.KEY_ENV: FAKE_KEY}, urlopen=service)
        self.assertEqual(code, 5, err)

    def test_allow_needs_a_reply_a_person_has_seen(self):
        self.assertEqual(run_cli([self.order_dir, "--allow", "8:saath"])[0], 2)


class TheVoiceIsGivenTheVoiceText(unittest.TestCase):
    def setUp(self):
        need_ffmpeg(self)
        self.base, self.order_dir = make_order_folder(self, "anniversary")
        self.settings = voice.load_settings()
        self.settings["providers"]["tone"]["reads"] = "devanagari"

    def make(self, **kwargs):
        return voice.make_narration(self.order_dir, voice.make_provider(self.settings, "tone"), self.settings,
                                    "Test Person", config={}, **kwargs)

    def test_without_a_voice_text_nothing_is_made(self):
        with self.assertRaises(voice.VoiceError) as caught:
            self.make()
        self.assertIn("voice_text.py", str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.order_dir, "audio")))

    def test_every_line_sent_is_devanagari_and_the_film_keeps_the_script_text(self):
        add_voice_text(self.order_dir, "anniversary")
        result = self.make()
        self.assertEqual(result["lines"][0]["text"], "Saal 1987. Kanpur mein Ramesh Gupta aur Sunita Gupta ki shaadi hui.")
        self.assertEqual(result["lines"][0]["sent_to_voice"],
                         "साल उन्नीस सौ सत्तासी। कानपुर में रमेश गुप्ता और सुनीता गुप्ता की शादी हुई।")
        self.assertTrue(all(voice.cannot_read(line["sent_to_voice"]) == "" for line in result["lines"]))
        voice.load_narration(self.order_dir)

    def test_a_script_changed_after_the_voice_text_stops_the_work(self):
        add_voice_text(self.order_dir, "anniversary")
        path = os.path.join(self.order_dir, "script.json")
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        record["script"] = record["script"].replace("Kanpur", "Nagpur")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False)
        with self.assertRaises(voice.VoiceError) as caught:
            self.make()
        self.assertIn("script changed", str(caught.exception))

    def test_a_voice_text_changed_after_the_narration_stops_the_film(self):
        path = add_voice_text(self.order_dir, "anniversary")
        self.make()
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        data["lines"][3]["voice"] = data["lines"][3]["voice"].replace("मोती झील", "मोतीझील")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
        with self.assertRaises(voice.VoiceError) as caught:
            voice.load_narration(self.order_dir)
        self.assertIn("voice text changed", str(caught.exception))

    def test_a_persons_own_spelling_of_a_name_wins_and_must_be_devanagari(self):
        add_voice_text(self.order_dir, "anniversary")
        path = os.path.join(self.order_dir, "say_as.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"Kiara": "कीआरा"}, handle, ensure_ascii=False)
        self.assertIn("कीआरा की तरफ़", self.make()["lines"][6]["sent_to_voice"])
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"Kiara": "kiyaara"}, handle)
        with self.assertRaises(voice.VoiceError) as caught:
            self.make()
        self.assertIn("read them as English", str(caught.exception))

    def test_a_spelling_already_in_devanagari_is_used_without_its_hyphens(self):
        _, order_dir = make_order_folder(self, "birthday", lead="8")
        add_voice_text(order_dir, "birthday")
        result = voice.make_names(order_dir, voice.make_provider(self.settings, "tone"), self.settings, config={})
        self.assertEqual({row["written"]: row["sent_to_voice"] for row in result["said"]},
                         {"शारदा मिश्रा": "शारदा मिश्रा", "अम्मा": "अम्मा", "अनिल": "अनिल", "पूजा": "पूजा"})


    def say_as(self, **spellings):
        with open(os.path.join(self.order_dir, "say_as.json"), "w", encoding="utf-8") as handle:
            json.dump(spellings, handle, ensure_ascii=False)

    def test_a_name_corrected_after_the_narration_stops_the_film(self):
        add_voice_text(self.order_dir, "anniversary")
        self.make()
        voice.load_narration(self.order_dir)
        self.say_as(Kiara="कीआरा")
        with self.assertRaises(voice.VoiceError) as caught:
            voice.load_narration(self.order_dir)
        self.assertIn("say_as.json changed", str(caught.exception))
        self.make()
        voice.load_narration(self.order_dir)

    def test_a_voice_text_changed_by_hand_is_checked_again(self):
        path = add_voice_text(self.order_dir, "anniversary")
        good = read(path)
        for old, new in (("सत्तासी", "सत्तर"), ("सुनीता", "सविता"), ("मोती झील", "")):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(good.replace(old, new))
            with self.assertRaises(voice.VoiceError, msg=new) as caught:
                self.make()
            self.assertIn("breaks a rule", str(caught.exception))

    def test_a_change_to_one_name_never_reaches_a_longer_name(self):
        rows = [{"in_voice_text": "नेहा गुप्ता", "sent_to_voice": "नेहा गुप्ता"}, {"in_voice_text": "नेहा", "sent_to_voice": "नेहाा"},
                {"in_voice_text": "ज़ोया", "sent_to_voice": "ज़ोयाह"}]
        self.assertEqual(voice.spoken_from_voice_text("नेहा गुप्ता, जोया और नेहा।", rows), "नेहा गुप्ता, ज़ोयाह और नेहाा।")

    def test_two_runs_at_once_do_not_trip_over_each_other(self):
        add_voice_text(self.order_dir, "anniversary")
        argv = [sys.executable, os.path.join(ROOT, "tools", "voice.py"), "narration", self.order_dir,
                "--checked-by", "Test Person", "--provider", "tone"]
        for _ in range(3):
            shutil.rmtree(os.path.join(self.order_dir, "audio"), ignore_errors=True)
            both = [subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for _ in range(2)]
            said = [one.communicate(timeout=60)[0].decode("utf-8") for one in both]
            self.assertEqual([one.returncode for one in both], [0, 0], said)
            voice.load_narration(self.order_dir)


FAKE_PROGRAM = '''
import json, sys, wave
print(json.dumps({"ready": True, "voices": ["hf_test"]}), flush=True)
for line in sys.stdin:
    ask = json.loads(line)
    if "गिर" in ask["text"]:
        print("made-up crash", file=sys.stderr); sys.exit(3)
    if "ना कहो" in ask["text"]:
        print(json.dumps({"ok": False, "why": "made-up reason"}), flush=True); continue
    with wave.open(ask["out"], "wb") as sound:
        sound.setnchannels(1); sound.setsampwidth(2); sound.setframerate(24000)
        sound.writeframes(b"\\x00\\x10" * 12000)
    print(json.dumps({"ok": True, "seconds": 0.5}), flush=True)
'''


class LocalVoice(unittest.TestCase):
    def setUp(self):
        need_ffmpeg(self)
        self.base, self.order_dir = make_order_folder(self, "anniversary")
        self.folder = os.path.join(self.base, "voice")
        os.makedirs(os.path.join(self.folder, "models"))
        os.makedirs(os.path.join(self.folder, "venv", "bin"))
        for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
            open(os.path.join(self.folder, "models", name), "w").close()
        python = os.path.join(self.folder, "venv", "bin", "python")
        with open(python, "w") as handle:
            handle.write('#!/bin/sh\nexec "%s" "$@"\n' % sys.executable)
        os.chmod(python, 0o755)
        program = os.path.join(self.base, "fake_speak.py")
        with open(program, "w", encoding="utf-8") as handle:
            handle.write(FAKE_PROGRAM)
        self.settings = voice.load_settings()
        self.settings["providers"]["local"].update(voice="hf_test", timeout_seconds=30)
        self.program = program

    def provider(self, **options):
        self.settings["providers"]["local"].update(options)
        made = voice.make_provider(self.settings, "local", environ={"KIT_VOICE_DIR": self.folder})
        made.program = self.program
        self.addCleanup(made.close)
        return made

    def test_it_is_a_stand_in_until_a_person_signs_the_voice_test(self):
        self.assertIs(self.provider().stand_in, True)
        self.assertIs(self.provider(voice_test_passed_by="[NAME]").stand_in, True)
        self.assertIs(self.provider(stand_in=False, voice_test_passed_by="").stand_in, True)
        passed = {"voice_test_passed_by": "Test Person", "voice_test_passed_voice": "hf_test", "voice_test_passed_speed": 0.95}
        self.assertIs(self.provider(**passed).stand_in, False)
        for change in ({"voice": "hf_other"}, {"speed": 1.9}, {"voice_test_passed_voice": ""}, {"voice_test_passed_by": False},
                       {"voice_test_passed_by": "no"}, {"voice_test_passed_by": "not yet"}, {"voice_test_passed_by": "Pending"},
                       {"voice_test_passed_by": True}, {"voice_test_passed_by": "-"}):
            self.assertIs(self.provider(**dict(passed, **change)).stand_in, True, change)

    def test_one_program_says_every_line_and_stops_at_the_end(self):
        add_voice_text(self.order_dir, "anniversary")
        provider = self.provider()
        result = voice.make_narration(self.order_dir, provider, self.settings, "Test Person", config={})
        process = provider.process
        self.assertIsNone(process.poll())
        self.assertEqual(result["manifest"]["complete"], True)
        self.assertAlmostEqual(result["lines"][0]["seconds"], 0.5, delta=0.01)
        self.assertEqual(result["cost"], 0)
        provider.close()
        self.assertIsNotNone(process.poll())

    def test_it_refuses_latin_letters_and_digits_before_starting(self):
        provider = self.provider()
        for text in ("Papa ji", "साल 1987", "पापा ji", "साल १९८७"):
            with self.assertRaises(voice.ProviderError):
                provider.speak(text, os.path.join(self.base, "x.wav"), self.base)
        self.assertIsNone(provider.process)

    def test_a_crash_a_refusal_and_an_unknown_voice_are_said_plainly(self):
        target = os.path.join(self.base, "x.wav")
        with self.assertRaises(voice.ProviderError) as caught:
            self.provider().speak("गिर", target, self.base)
        self.assertIn("made-up crash", str(caught.exception))
        with self.assertRaises(voice.ProviderError) as caught:
            self.provider().speak("ना कहो", target, self.base)
        self.assertIn("made-up reason", str(caught.exception))
        with self.assertRaises(voice.ProviderError) as caught:
            self.provider(voice="hf_nobody").speak("नमस्ते", target, self.base)
        self.assertIn("hf_test", str(caught.exception))

    def test_not_set_up_is_said_with_the_way_to_set_it_up(self):
        made = voice.make_provider(self.settings, "local", environ={"KIT_VOICE_DIR": os.path.join(self.base, "none")})
        ok, why = made.ready()
        self.assertFalse(ok)
        self.assertIn("setup.sh", why)

    def test_the_marker_word_is_kept_apart_until_the_voice_is_passed(self):
        path, seconds = voice.make_marker(self.provider(), os.path.join(self.base, "media"))
        self.assertEqual(os.path.basename(path), "STAND_IN_preview_word.wav")
        self.assertAlmostEqual(seconds, 0.5, delta=0.01)
        passed = self.provider(voice_test_passed_by="Test Person", voice_test_passed_voice="hf_test", voice_test_passed_speed=0.95)
        path, _ = voice.make_marker(passed, os.path.join(self.base, "media"))
        self.assertEqual(os.path.basename(path), "preview_word.wav")
        self.assertGreater(kitmedia.wav_seconds(path), 0)


if __name__ == "__main__":
    unittest.main()
