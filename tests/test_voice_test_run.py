"""Voice test run: the reader's page and answer, the session page, the count and the rule. No network.

The clips are made-up bytes or generated beeps, the listeners' answers are made up.
"""

import contextlib
import csv
import io
import json
import os
import re
import shutil
import tempfile
import unittest

from helpers import ROOT, need_ffmpeg, page_text, read

import kitmedia
import voice
import voice_test_pack as pack
import voice_test_run as run

TIMES = [[n * 4.0, n * 4.0 + 2.0] for n in range(8)]


def run_main(*argv, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = run.main(list(argv), **kwargs)
    return code, out.getvalue(), err.getvalue()


def page_data(path):
    return json.loads(re.search(r"var DATA = (\{.*\});\n", read(path)).group(1))


class Base(unittest.TestCase):
    """A copy of the scripts file, and a pack folder with made-up bytes for clips."""

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.scripts = os.path.join(self.base, "scripts.json")
        self.save_scripts(read_by_a_native_speaker="")

    def save_scripts(self, **fields):
        data = json.loads(read("docs", "stage0", "voice_test_scripts.json"))
        data.update(fields)
        with open(self.scripts, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)

    def make_pack(self, round_number=1, codes="KMT"):
        folder = os.path.join(self.base, "pack")
        os.makedirs(os.path.join(folder, "key"))
        pieces, names, read_by = pack.load_scripts(self.scripts)
        orders = pack.play_orders(list(codes), None)
        seconds = {}
        for code in codes:
            for stem in ("1_hindi", "2_hinglish", "3_names"):
                seconds["%s_%s" % (code, stem)] = 1.0
                with open(os.path.join(folder, "%s_%s.m4a" % (code, stem)), "wb") as handle:
                    handle.write(("made-up bytes %s %s" % (code, stem)).encode())
        with open(pack.SHEET, encoding="utf-8", newline="") as handle:
            self.header = next(csv.reader(handle))
        code_of_pack = pack.pack_code(folder)
        rows = pack.score_rows(self.header, orders, ["hindi", "hinglish"], len(names), round_number, code_of_pack)
        self.write_rows(os.path.join(folder, "score_sheet.csv"), rows)
        with open(os.path.join(folder, "play_sheet.txt"), "w", encoding="utf-8") as handle:
            handle.write(pack.play_sheet(orders, pieces, names, read_by, round_number, seconds, code_of_pack))
        with open(os.path.join(folder, "key", "KEY_do_not_open.json"), "w", encoding="utf-8") as handle:
            json.dump({"codes": {code: {"provider": "local", "voice": "secret_%s" % code, "what": "x"} for code in codes}}, handle)
        real, run.name_times = run.name_times, lambda path, count: TIMES
        self.addCleanup(setattr, run, "name_times", real)
        return folder, rows

    def write_rows(self, path, rows):
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=self.header)
            writer.writeheader()
            writer.writerows(rows)

    def filled(self, folder, empty, said):
        """The three listeners' sheets. said: {(listener, code, language): verdict}; the rest are happy."""
        for listener in pack.LISTENERS:
            rows = []
            for row in empty:
                if row["listener_code"] != listener:
                    continue
                verdict = said.get((listener, row["voice_code"], row["language"]), run.HAPPY)
                rows.append(dict(row, session_date="2027-01-06", age_band="55 or over" if listener == "L2" else "under 55",
                                 first_language_hindi="yes", runner_knew_the_codes="no", session_run_by="AB",
                                 how_played="in person on phone speaker", first_words_word_for_word="made up", pick_of_the_set="none",
                                 verdict=verdict, reject="yes" if verdict == run.NOT_WANT else "no", reason_word_for_word="made up",
                                 names_said_back_right=7 if row["language"] == "hindi" else "",
                                 names_said_back_wrong="लक्ष्मी अय्यर" if row["language"] == "hindi" else ""))
            self.write_rows(os.path.join(folder, listener + "_scores.csv"), rows)

    def edit_sheet(self, folder, listener, **fields):
        path = os.path.join(folder, listener + "_scores.csv")
        self.write_rows(path, [dict(row, **fields) for row in run.read_csv(path)])


class ReaderPage(Base):
    def answer(self, changes=(), name="RK", **more):
        data, pieces, names, _ = run.load(self.scripts)
        return json.dumps(dict({"kit": "voice-test-reader", "base": run.version(data, pieces, names), "name": name,
                                "changes": [list(change) for change in changes], "notes": ""}, **more), ensure_ascii=False)

    def test_the_page_shows_every_text_a_listener_hears(self):
        out = run.make_reader(os.path.join(self.base, "reader.html"), self.scripts)
        shown = {box["text"] for group in page_data(out)["groups"] for item in group["items"] for box in item["boxes"]}
        data, pieces, names, _ = run.load(self.scripts)
        self.assertLessEqual({spoken for _, _, rows in pieces for _, spoken in rows} | {text for _, _, rows in pieces for text, _ in rows}
                             | set(names) | {data["card"][key]["hinglish"] for key in run.CARD}, shown)
        self.assertIn("initials are enough", page_text(read(out)))

    def test_corrections_and_the_signature_go_into_the_file(self):
        text = self.answer([("both|0|2", "एक छोटी सी बारात निकली थी, और रास्ते में बरसात आ गई।"),
                            ("card|happy", "use mehmaanon ke saamne khushi se dikhate"), ("name|7", "ज्योति देशपांडे")], notes="theek hai")
        told, notes, clips = run.take_answer("Yeh lo:\n" + text + "\nthanks", self.scripts)
        data, pieces, names, read_by = run.load(self.scripts)
        self.assertEqual((len(told), notes, clips, read_by, names[7]), (3, "theek hai", True, "RK", "ज्योति देशपांडे"))
        self.assertIn("बरसात आ गई", data["pieces"][0]["script"])
        self.assertIn("बरसात आ गई", data["pieces"][0]["voice"][2])
        self.assertEqual(data["card"]["happy"]["hinglish"], "use mehmaanon ke saamne khushi se dikhate")
        self.assertNotIn("DRAFT", data["_note"])

    def test_a_card_correction_alone_needs_no_new_clips(self):
        self.assertFalse(run.take_answer(self.answer([("card|why", "Aisa kyun?")]), self.scripts)[2])

    def test_a_line_changed_on_one_side_only_changes_nothing(self):
        before = read(self.scripts)
        with self.assertRaises(run.RunError) as caught:
            run.take_answer(self.answer([("text|0|1", "साल 1984, शहर बनारस।")]), self.scripts)
        self.assertIn("1984", str(caught.exception))
        self.assertEqual(read(self.scripts), before)
        self.assertEqual(os.listdir(self.base), ["scripts.json"])

    def test_answers_that_cannot_be_used(self):
        before = read(self.scripts)
        for text, why in ((self.answer(name="no"), "not signed"), (self.answer(base="old"), "another version"), ("hello", "not a whole answer"),
                          (self.answer()[:-30], "not a whole answer"), (self.answer([("both|9|9", "x")]), "does not have"),
                          (self.answer([("card|why", " ")]), "does not have"), (self.answer(kit="other"), "not from the reader page")):
            with self.assertRaises(run.RunError, msg=text) as caught:
                run.take_answer(text, self.scripts)
            self.assertIn(why, str(caught.exception))
        self.assertEqual(read(self.scripts), before)

    def test_a_lost_full_stop_comes_back(self):
        run.take_answer(self.answer([("both|0|2", "एक छोटी सी बारात निकली थी, और रास्ते में बरसात आ गई")]), self.scripts)
        self.assertIn("बरसात आ गई।", json.loads(read(self.scripts))["pieces"][0]["script"])
        for new, old, wanted in (("Theek hai", "Accha.", "Theek hai."), ("Theek hai!", "Accha.", "Theek hai!"), ("Sharma", "Gupta", "Sharma"),
                                 ("Kyun", 'Accha?"', 'Kyun?"'), ("Kailash ji ki,", "Kailash ji ki baat.", "Kailash ji ki,"),
                                 ("बारात निकली |", "बारात।", "बारात निकली।"), ("एक बात | दो बात||", "बात।", "एक बात। दो बात।")):
            self.assertEqual(run.keep_ending(new, old), wanted)

    def test_a_sentence_split_or_joined_by_the_reader_still_fits_the_voice(self):
        both = [["Ek chhoti baaraat nikli thi. Raaste mein baarish aa gayi thi.", "एक छोटी बारात निकली थी। रास्ते में बारिश आ गई थी।"]]
        self.assertEqual([row[1] for row in run.fit_lines(both, 3)], ["एक छोटी बारात निकली थी।", "रास्ते में बारिश आ गई थी।"])
        with self.assertRaises(run.RunError):
            run.fit_lines([[both[0][0], "एक छोटी बारात निकली थी, और रास्ते में बारिश आ गई थी।"]], 3)

    def test_the_reader_is_shown_what_was_saved(self):
        told, _, _ = run.take_answer(self.answer([("both|0|2", "एक छोटी सी बारात निकली थी, और रास्ते में बरसात आ गई|")]), self.scripts)
        self.assertEqual(told[0][2], "एक छोटी सी बारात निकली थी, और रास्ते में बरसात आ गई।")
        self.assertIn(told[0][2], json.loads(read(self.scripts))["pieces"][0]["script"])

    def test_a_long_answer_is_not_pasted_into_a_terminal(self):
        class Terminal(io.StringIO):
            def isatty(self):
                return True
        code, _, err = run_main("reader-back", "-", "--scripts", self.scripts, stdin=Terminal(self.answer()))
        self.assertEqual((code, "pbpaste" in err), (2, True))

    def test_the_answer_can_be_pasted(self):
        code, out, _ = run_main("reader-back", "-", "--scripts", self.scripts, stdin=io.StringIO(self.answer()))
        self.assertEqual((code, "Signed. 0 corrected." in out), (0, True))


class SessionPage(Base):
    def test_it_waits_for_the_signature_and_practice_does_not(self):
        folder, _ = self.make_pack()
        with self.assertRaises(run.RunError) as caught:
            run.make_session(folder, scripts=self.scripts)
        self.assertIn("signed", str(caught.exception))
        self.assertTrue(page_data(run.make_session(folder, practice=True, scripts=self.scripts))["practice"])
        self.save_scripts(read_by_a_native_speaker="RK")            # signed as it was: the pack still fits
        out = run.make_session(folder, scripts=self.scripts)
        self.assertEqual((os.path.basename(out), page_data(out)["practice"]), ("session.html", False))

    def test_it_holds_the_packs_order_clips_and_card_and_gives_no_voice_away(self):
        folder, _ = self.make_pack()
        data = page_data(run.make_session(folder, practice=True, scripts=self.scripts))
        self.assertEqual([one["order"] for one in data["listeners"]], [list("KMT"), list("MTK"), list("TKM")])
        self.assertEqual([" / ".join(one["verdicts"]) for one in data["listeners"]], list(pack.VERDICTS))
        self.assertEqual((len(data["clips"]), data["header"], data["round"]), (9, self.header, 1))
        self.assertNotIn("secret", read(os.path.join(folder, "session_PRACTICE.html")))

    def test_clips_that_say_other_words_are_refused(self):
        folder, _ = self.make_pack()
        data = json.loads(read(self.scripts))
        self.save_scripts(names_clip=data["names_clip"][:-1] + ["मीना जोशी"])
        with self.assertRaises(run.RunError) as caught:
            run.make_session(folder, practice=True, scripts=self.scripts)
        self.assertIn("other words", str(caught.exception))

    def test_neither_page_can_send_or_load_anything(self):
        for name in ("session.html", "reader.html"):
            html = read("tools", "voice_test_pages", name)
            self.assertIn("default-src 'none'", html)
            self.assertNotRegex(html, r"https?://|fetch\(|XMLHttpRequest|sendBeacon|WebSocket|innerHTML|connect-src")
            self.assertEqual(html.count("/*DATA*/null"), 1)

    def test_text_cannot_break_out_of_the_page(self):
        html = run.page("reader.html", {"base": "</script><b>", "groups": []})
        self.assertEqual(html.count("</script>"), 1)

    def test_each_name_is_found_by_the_pauses(self):
        need_ffmpeg(self)
        path, parts = os.path.join(self.base, "names.wav"), []
        for length in (0.8, 1.2, 0.6):
            parts += [kitmedia.tone_frames(length, level=0.4), kitmedia.silence_frames(2.5)]
        kitmedia.write_wav(path, b"".join(parts[:-1]))
        times = run.name_times(path, 3)
        for (start, stop), (begin, end) in zip(times, ((0, 0.8), (3.3, 4.5), (7.0, 7.6))):
            self.assertTrue(begin - 0.3 <= start <= begin and end <= stop, times)
        self.assertLess(times[0][1], 3.3)
        self.assertIsNone(run.name_times(path, 4), "a wrong count must not guess")


class TheCount(Base):
    def test_a_pass_names_the_voice_with_fewest_rejects_then_most_happy(self):
        folder, empty = self.make_pack()
        self.filled(folder, empty, {("L1", "K", "hindi"): run.NOT_WANT, ("L1", "T", "hindi"): run.ACCEPT,
                                    ("L2", "K", "hinglish"): run.NOT_WANT})
        code, out, _ = run_main("result", "--pack", folder)
        self.assertEqual(code, 0)
        self.assertIn("THE TEST PASSES", out)
        self.assertIn("the voice is M.", out)
        self.assertIn("voice K: 21 of 24", out)
        self.assertNotIn("secret", out)
        self.assertFalse(os.path.exists(os.path.join(folder, "all_sheets.csv")))

    def test_the_key_opens_only_on_whole_sheets(self):
        folder, empty = self.make_pack()
        self.filled(folder, empty, {})
        os.remove(os.path.join(folder, "L3_scores.csv"))
        code, out, err = run_main("result", "--pack", folder, "--open-key")
        self.assertEqual((code, "secret" in out + err), (4, False))
        self.assertIn("L3, voice K, hindi: no row yet", err)
        self.filled(folder, empty, {})
        code, out, _ = run_main("result", "--pack", folder, "--open-key")
        self.assertEqual((code, "K is local:secret_K" in out), (0, True))
        rows = run.read_csv(os.path.join(folder, "all_sheets.csv"))
        self.assertEqual((len(rows), rows[0]["voice_service_and_voice_id"]), (18, "local:secret_K"))

    def test_two_of_three_rejects_fail_a_voice_and_all_failing_is_the_first_rejection(self):
        folder, empty = self.make_pack()
        self.filled(folder, empty, {(who, code, "hindi"): run.NOT_WANT for who in ("L1", "L2") for code in "KMT"})
        self.assertIn("FIRST REJECTION", run_main("result", "--pack", folder)[1])

    def test_a_second_rejection_stops(self):
        folder, empty = self.make_pack(round_number=2, codes="K")
        self.filled(folder, empty, {(who, "K", "hindi"): run.NOT_WANT for who in ("L1", "L3")})
        out = run_main("result", "--pack", folder)[1]
        self.assertIn("ROUND 2", out)
        self.assertIn("RESULT: STOP", out)

    def test_a_best_voice_that_fails_in_hinglish_is_said_plainly(self):
        folder, empty = self.make_pack()
        said = {(who, "K", "hinglish"): run.NOT_WANT for who in ("L1", "L2")}
        said.update({("L1", "M", "hindi"): run.ACCEPT, ("L1", "T", "hindi"): run.NOT_WANT})
        self.filled(folder, empty, said)
        out = run_main("result", "--pack", folder)[1]
        self.assertIn("the voice is K.", out)
        self.assertIn("BUT K fails in Hinglish", out)
        self.assertIn("failed in neither (M, T)", out)

    def test_level_voices_are_left_to_a_person_and_lukewarm_is_a_warning(self):
        folder, empty = self.make_pack()
        said = {(who, code, "hindi"): run.ACCEPT for who in ("L1", "L2") for code in "KM"}
        said.update({(who, "T", "hindi"): run.NOT_WANT for who in ("L1", "L2")})
        self.filled(folder, empty, said)
        out = run_main("result", "--pack", folder)[1]
        self.assertIn("K and M are level", out)
        self.assertEqual(out.count("WARNING for the day 10 notes"), 2)

    def test_sheets_that_break_the_protocol_do_not_count(self):
        folder, empty = self.make_pack()
        for fields, why in (({"verdict": "fine"}, "the verdict must be one of"), ({"reject": "yes"}, "reject must be yes only"),
                            ({"first_language_hindi": "no"}, "first_language_hindi must be yes"),
                            ({"runner_knew_the_codes": "yes"}, "runner_knew_the_codes must be no"), ({"pack_code": "abcdef"}, "pack_code is"),
                            ({"first_words_word_for_word": " "}, "nothing is written under first_words_word_for_word"),
                            ({"names_said_back_right": ""}, "(numbers)"),
                            ({"age_band": "under 55"}, "one of the three listeners must be 55 or over"), ({"age_band": "60"}, "age_band must be"),
                            ({"play_order": "K-M-T"}, "this pack says \"M-T-K\""), ({"round": "2"}, "round is"),
                            ({"runner_notes": "PRACTICE. x"}, "practice row"), ({"listener_code": "L1"}, "it is there twice")):
            self.filled(folder, empty, {})
            self.edit_sheet(folder, "L2", **fields)
            code, out, err = run_main("result", "--pack", folder)
            self.assertEqual((code, out), (4, ""), fields)
            self.assertIn(why, err)

    def test_a_hedged_answer_is_neither_a_reject_nor_happy(self):
        folder, empty = self.make_pack()
        said = {(who, "K", "hindi"): run.HEDGED for who in ("L1", "L2")}
        said.update({("L1", code, "hindi"): run.NOT_WANT for code in "MT"})
        self.filled(folder, empty, said)
        out = run_main("result", "--pack", folder)[1]
        self.assertIn("the voice is K.", out, "no reject at all beats one reject")
        self.assertRegex(out, r"K +hindi +1 +0 +2 +0 +no")

    def test_what_a_spreadsheet_or_a_hand_changes_is_put_right(self):
        folder, empty = self.make_pack()
        self.filled(folder, empty, {("L2", "K", "hindi"): run.NOT_WANT})
        path = os.path.join(folder, "L2_scores.csv")
        rows = [dict(row, verdict=" " + row["verdict"].upper(), reject="", round="1.0", first_language_hindi="Yes",
                     names_said_back_right=row["names_said_back_right"] and "7.0") for row in run.read_csv(path)]
        self.write_rows(path, rows + [dict.fromkeys(self.header, "")])
        code, out, err = run_main("result", "--pack", folder)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"K +hindi +2 +0 +0 +1 +no")

    def test_two_sheets_of_one_listener_are_not_guessed_about(self):
        folder, empty = self.make_pack()
        self.filled(folder, empty, {})
        shutil.copy(os.path.join(folder, "L2_scores.csv"), os.path.join(folder, "L2_scores (1).csv"))
        code, _, err = run_main("result", "--pack", folder)
        self.assertEqual((code, "2 sheets of L2" in err), (4, True))

    def test_a_sheet_saved_in_another_alphabet_code_says_how_to_save_it(self):
        folder, empty = self.make_pack()
        self.filled(folder, empty, {})
        path = os.path.join(folder, "L1_scores.csv")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        with open(path, "w", encoding="utf-16") as handle:
            handle.write(text)
        code, _, err = run_main("result", "--pack", folder)
        self.assertEqual((code, "CSV UTF-8" in err), (2, True))

    def test_a_pack_sheet_with_rows_taken_out_is_not_a_whole_test(self):
        folder, empty = self.make_pack()
        self.filled(folder, empty, {})
        two = [row for name in ("L1", "L2") for row in run.read_csv(os.path.join(folder, name + "_scores.csv"))]
        path = os.path.join(folder, "score_sheet.csv")
        for rows in (two, [row for row in empty if row["voice_code"] != "T"], [row for row in empty if row["language"] == "hindi"]):
            self.write_rows(path, rows)
            code, out, err = run_main("result", path, "--pack", folder, "--open-key")
            self.assertEqual((code, out, "a row is missing" in err), (2, "", True))

    def test_the_paper_way_all_rows_in_the_packs_own_sheet_with_semicolons(self):
        folder, empty = self.make_pack()
        self.filled(folder, empty, {})
        rows = [row for name in pack.LISTENERS for row in run.read_csv(os.path.join(folder, name + "_scores.csv"))]
        path = os.path.join(folder, "score_sheet.csv")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=self.header, delimiter=";")
            writer.writeheader()
            writer.writerows(dict(row, listener_code=row["listener_code"].lower(), play_order=row["play_order"].lower()) for row in rows)
        code, out, err = run_main("result", path, "--pack", folder)
        self.assertEqual((code, "THE TEST PASSES" in out), (0, True), err)

    def test_a_practice_sheet_next_to_the_real_one_is_left_alone(self):
        folder, empty = self.make_pack()
        self.filled(folder, empty, {})
        shutil.copy(os.path.join(folder, "L1_scores.csv"), os.path.join(folder, "L1_scores_PRACTICE.csv"))
        self.assertEqual(run_main("result", "--pack", folder)[0], 0)

    def test_nothing_filled_yet(self):
        folder, _ = self.make_pack()
        self.assertEqual(run_main("result", "--pack", folder)[0], 4)
        self.assertEqual(run_main("result", "--pack", os.path.join(self.base, "none"))[0], 4)


if __name__ == "__main__":
    unittest.main()
