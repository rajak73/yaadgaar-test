"""Next step: the start of an order, where an order stands, stage 0 as a whole. No network, no AI."""

import contextlib
import datetime as dt
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from helpers import add_voice_text, make_film_order, make_order_folder, need_ffmpeg, read

import film
import next_step
import script_writer
import tracker
import voice

class Base(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.orders, self.db = os.path.join(self.base, "work"), os.path.join(self.base, "t.sqlite")

    def new(self, typed, **kwargs):
        told, typed = [], iter(typed)

        def ask(question):
            told.append(question)
            try:
                return next(typed)
            except StopIteration:
                raise EOFError
        try:
            return next_step.new_order(folder=self.orders, db=self.db, ask=ask, tell=told.append, **kwargs), told
        finally:
            self.told = "\n".join(told)

    def main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = next_step.main(list(argv) + ["--orders-dir", self.orders, "--db", self.db])
        return code, out.getvalue(), err.getvalue()


class NewOrder(Base):
    def lead(self, **fields):
        book = tracker.Tracker(self.db)
        try:
            book.add_lead("ad-x", True, "anniversary", None, fields.get("language", "hinglish"), 120)
            if fields.get("deleted"):
                book.photos(1)
                book.photos_deleted(1)
        finally:
            book.close()

    def test_a_film_of_your_own_parents_from_the_first_question_to_the_order(self):
        target, _ = self.new(["1", "hinglish", "60", "yes"], own_parents=True)
        self.assertTrue(os.path.isdir(os.path.join(target, "photos")))
        book = tracker.Tracker(self.db)
        self.addCleanup(book.close)
        lead = book.lead(1)
        self.assertEqual((lead["source"], lead["stranger"], lead["film_seconds"]), ("team", 0, 60))
        code, out, _ = self.main("1")
        self.assertEqual((code, "NEXT: Order file" in out, "form.txt in a text editor" in out), (0, True, True))
        self.assertFalse(os.path.exists(os.path.join(target, "order.json")))
        path = os.path.join(target, "form.txt")
        text = read(path).replace("A: \n", "A: Ramesh Gupta, Kanpur 1987\n", 1).replace("name: \n", "name: Ramesh Gupta\n", 1)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text.replace("died: \n", "died: no\n", 1))
        out = self.main("1")[1]
        self.assertIn("[x] Order file", out)
        self.assertIn("written from the form just now", out)
        self.assertEqual(script_writer.load_order(os.path.join(target, "order.json"))["people"][0]["name"], "Ramesh Gupta")
        self.assertNotIn("just now", self.main("1")[1])

    def test_no_consent_nothing_written(self):
        with self.assertRaises(next_step.StepError):
            self.new(["1", "2", "60", "no"], own_parents=True)
        self.lead()
        with self.assertRaises(next_step.StepError) as caught:
            self.new(["dekhte hain"], lead=1)
        self.assertIn("HAAN", str(caught.exception))
        self.assertFalse(os.path.exists(self.orders))
        self.assertEqual(len(self.lanes_leads()), 1, "no lead is added without the yes")

    def lanes_leads(self):
        book = tracker.Tracker(self.db)
        self.addCleanup(book.close)
        return book.leads()

    def test_a_buyers_lead_gives_the_occasion_language_and_length(self):
        self.lead()
        target, _ = self.new(["haan"], lead=1)
        self.assertIn("seconds: 120\nconsent: HAAN", read(os.path.join(target, "form.txt")))
        self.assertNotIn("Which", self.told)
        with self.assertRaises(next_step.StepError) as caught:
            self.new(["haan"], lead=1)
        self.assertIn("already", str(caught.exception))
        with self.assertRaises(next_step.StepError):
            self.new([], lead=5)

    def test_another_tracker_file_is_noticed_before_a_lead_is_added(self):
        os.makedirs(os.path.join(self.orders, "1"))
        with open(os.path.join(self.orders, "1", "form.txt"), "w", encoding="utf-8") as handle:
            handle.write("somebody's answers")
        with self.assertRaises(next_step.StepError) as caught:
            self.new(["1", "hinglish", "60", "yes"], own_parents=True)
        self.assertIn("right tracker file", str(caught.exception))
        self.assertEqual((len(self.lanes_leads()), read(self.orders, "1", "form.txt")), (0, "somebody's answers"))

    def test_a_damaged_tracker_file_is_said_in_one_line(self):
        with open(self.db, "w", encoding="utf-8") as handle:
            handle.write("not a tracker" * 200)
        code, _, err = self.main()
        self.assertEqual((code, err.count("\n"), "Traceback" in err), (2, 1, False))

    def test_a_language_that_is_not_ready_points_to_message_11(self):
        self.lead(language="tamil")
        with self.assertRaises(next_step.StepError) as caught:
            self.new([], lead=1)
        self.assertIn("message 11", str(caught.exception))
        target, _ = self.new(["HAAN"], lead=1, language="hindi")
        self.assertIn("language: hindi", read(os.path.join(target, "form.txt")))

    def test_a_deleted_order_says_so_and_is_not_started_again(self):
        self.lead(deleted=True)
        with self.assertRaises(next_step.StepError):
            self.new(["HAAN"], lead=1)
        code, out, _ = self.main("1")
        self.assertEqual((code, "were deleted on" in out), (0, True))


class OneOrder(Base):
    def next_of(self, order_dir, environ=None):
        steps, notes = next_step.order_steps(order_dir, self.db, environ or {})
        self.states = {what: state for state, what, _ in steps}
        return next(((what, todo) for state, what, todo in steps if state == next_step.NEXT), (None, "")), notes

    def test_script_then_voice_text_then_names(self):
        base, order_dir = make_order_folder(self, "anniversary", lead="made-up")
        self.assertEqual(self.next_of(order_dir)[0][0], "Photos")
        os.makedirs(os.path.join(order_dir, "photos"))
        with open(os.path.join(order_dir, "photos", "1.jpg"), "wb") as handle:
            handle.write(b"x")
        (what, todo), notes = self.next_of(order_dir)
        self.assertEqual(what, "Voice text (the script in Devanagari)")
        self.assertIn("voice_text.py", todo)
        self.assertTrue(any("1 photos are in the folder" in note for note in notes))
        add_voice_text(order_dir, "anniversary")
        (what, todo), _ = self.next_of(order_dir)
        self.assertEqual(what, "Names clip")
        self.assertEqual(self.states["Narration"], next_step.LATER)
        record = voice.load_script(order_dir)
        record["script"] += " Bas itna hi."
        with open(os.path.join(order_dir, "script.json"), "w", encoding="utf-8") as handle:
            json.dump(record, handle)
        self.assertEqual(self.next_of(order_dir)[0][0], "Voice text (the script in Devanagari)")
        os.remove(os.path.join(order_dir, "script.json"))
        (what, todo), _ = self.next_of(order_dir)
        self.assertEqual((what, "read -s ANTHROPIC_API_KEY" in todo), ("Script", True))
        self.assertNotIn("read -s", self.next_of(order_dir, {"ANTHROPIC_API_KEY": "x"})[0][1])

    def test_a_names_clip_goes_stale_when_a_spelling_changes(self):
        need_ffmpeg(self)
        _, order_dir = make_order_folder(self, "anniversary")
        add_voice_text(order_dir, "anniversary")
        settings = voice.load_settings()
        settings["providers"]["tone"].update(reads="devanagari", voice="one")
        beep, record = voice.make_provider(settings, "tone"), voice.load_script(order_dir)
        self.assertFalse(next_step.names_clip_is_current(order_dir, record, beep, 3))
        voice.make_names(order_dir, beep, settings, config={})
        self.assertTrue(next_step.names_clip_is_current(order_dir, record, beep, 3))
        other = json.loads(json.dumps(settings))
        other["providers"]["tone"]["voice"] = "two"
        self.assertFalse(next_step.names_clip_is_current(order_dir, record, voice.make_provider(other, "tone"), 3), "another voice")
        other["providers"]["tone"].update(voice="one", seconds_per_character=0.2)
        self.assertFalse(next_step.names_clip_is_current(order_dir, record, voice.make_provider(other, "tone"), 3), "another speed")
        beep.stand_in = False
        self.assertFalse(next_step.names_clip_is_current(order_dir, record, beep, 3), "the voice has passed since")
        beep.stand_in = True
        with open(os.path.join(order_dir, "say_as.json"), "w", encoding="utf-8") as handle:
            json.dump({"Neha": "नेहा जी"}, handle)
        self.assertFalse(next_step.names_clip_is_current(order_dir, record, beep, 3))
        self.assertTrue(next_step.names_clip_is_current(order_dir, dict(record, names=[]), beep, 3), "no name to hear")

    def ready_to_render(self, stranger):
        """An order with a finished narration, as if a voice that listeners passed had made it. Returns its folder."""
        need_ffmpeg(self)
        _, order_dir = make_film_order(self, lead="1")
        with open(os.path.join(order_dir, "order.json"), "w", encoding="utf-8") as handle:
            handle.write(read("made_up", "order_files", "anniversary.json"))
        path = os.path.join(order_dir, "audio", "narration.json")
        manifest = dict(json.loads(read(path)), stand_in=False)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(manifest, handle)
        settings = voice.load_settings()
        settings["providers"]["tone"]["seconds_per_character"] = 0.04
        self.passed = voice.make_provider(settings, "tone")
        self.passed.stand_in = False
        patch = mock.patch.object(voice, "make_provider", return_value=self.passed)
        patch.start()
        self.addCleanup(patch.stop)
        self.look = film.load_settings()
        patch = mock.patch.object(film, "load_settings", side_effect=lambda path=None: json.loads(json.dumps(self.look)))
        patch.start()
        self.addCleanup(patch.stop)
        self.book = tracker.Tracker(self.db)
        self.addCleanup(self.book.close)
        self.clock = dt.datetime(2027, 1, 5, 9, 0)
        self.book.add_lead("ad-x" if stranger else "team", stranger, "anniversary", None, "hinglish", 60, at=self.clock)
        return order_dir

    def tick(self):
        self.clock += dt.timedelta(minutes=10)
        return self.clock

    def walk(self, order_dir, steps):
        for what, do in steps:
            self.assertEqual(self.next_of(order_dir)[0][0], what)
            do()

    def pretend(self, order_dir, kind):
        """What the film maker leaves behind, without rendering."""
        out = film.renders_dir_for(order_dir)
        os.makedirs(out, exist_ok=True)
        timeline, log = film.build_timeline(order_dir, self.look), film.read_render_log(out)
        name, here = film.output_name(timeline, self.look, kind), self.tick().replace(tzinfo=tracker.IST).astimezone()
        log.append({"kind": kind, "file": name, "timeline_id": timeline["id"], "content_id": timeline["content_id"], "made_at": here.strftime("%Y-%m-%dT%H:%M"),
                    "stand_in_voice": timeline["stand_in_voice"], "marker": str(self.look["preview_marker"].get("file") or "")})
        with open(os.path.join(out, film.RENDER_LOG_NAME), "w", encoding="utf-8") as handle:
            json.dump(log, handle)
        with open(os.path.join(out, name), "wb") as handle:
            handle.write(b"x")

    def another_film(self, order_dir, *photos):
        with open(os.path.join(order_dir, "film.json"), "w", encoding="utf-8") as handle:
            json.dump({"photos": list(photos)}, handle)

    def test_a_family_the_team_knows_from_the_preview_to_a_changed_film(self):
        order_dir = self.ready_to_render(stranger=False)
        make = lambda kind: lambda: self.pretend(order_dir, kind)                                          # noqa: E731
        self.walk(order_dir, [
            ("Photos logged", lambda: self.book.photos(1, at=self.tick())), ("Preview made", make("preview")),
            ("Preview sent", lambda: self.book.preview(1, at=self.tick())), ("Clean film made", make("final"))])
        self.assertIn("--free-sample", self.next_of(order_dir)[0][1])
        self.another_film(order_dir, "02.png", "01.png")
        self.walk(order_dir, [("Preview made", make("preview")), ("Preview sent", lambda: self.book.preview(1, at=self.tick())),
                              ("Clean film made", make("final")),
                              ("Clean film sent", lambda: self.book.delivered(1, at=self.tick(), free_sample=True))])
        (what, todo), _ = self.next_of(order_dir)
        self.assertEqual((what, len(todo.split("\n"))), ("Minutes and edits logged", 5), "every step without a minute, and the edits")
        for name in tracker.MINUTE_STEPS:
            self.book.add_minutes(1, 5, None, name)
        self.book.edited(1, False, False)
        self.assertEqual(self.next_of(order_dir)[0][0], None)
        self.assertNotIn("Paid", self.states, "a family the team knows does not pay")
        self.another_film(order_dir, "03.png")
        self.walk(order_dir, [("Clean film made", make("final"))])
        (what, todo), _ = self.next_of(order_dir)
        self.assertEqual((what, "--tag film-again" in todo), ("Clean film sent", True))
        self.book.note(1, next_step.SENT_AGAIN, at=self.tick())
        self.assertEqual(self.next_of(order_dir)[0][0], None)
        self.pretend(order_dir, "final")
        self.assertEqual(self.next_of(order_dir)[0][0], None, "the same film made once more is not another film")

    def test_a_buyer_hears_the_spoken_marker_and_pays_before_the_clean_film(self):
        order_dir = self.ready_to_render(stranger=True)
        self.book.photos(1, at=self.tick())
        self.pretend(order_dir, "preview")
        self.assertIn("voice.py marker", self.next_of(order_dir)[0][1])
        self.look["preview_marker"]["file"] = "media/preview_marker.wav"
        self.walk(order_dir, [("Preview made", lambda: self.pretend(order_dir, "preview")),
                              ("Preview sent", lambda: self.book.preview(1, at=self.tick())),
                              ("Paid", lambda: self.book.paid(1, "1499", "upi-qr", at=self.tick())),
                              ("Clean film made", lambda: self.pretend(order_dir, "final"))])
        self.assertNotIn("--free-sample", self.next_of(order_dir)[0][1])
        self.another_film(order_dir, "02.png")
        self.assertEqual(self.next_of(order_dir)[0][0], "Clean film made", "after the payment a changed film needs no new preview")

    def test_no_family_hears_a_stand_in_voice(self):
        order_dir = self.ready_to_render(stranger=False)
        self.book.photos(1, at=self.tick())
        self.passed.stand_in = True
        (what, _), notes = self.next_of(order_dir)
        self.assertEqual(what, "A voice that listeners have passed")
        self.assertTrue(any("STAND-IN VOICE" in note for note in notes))
        self.passed.stand_in = False
        self.passed.options["seconds_per_character"] = 0.05
        (what, todo), _ = self.next_of(order_dir)
        self.assertEqual((what, "another voice" in todo), ("Narration", True))
        self.passed.options["seconds_per_character"] = 0.04
        self.look["preview_marker"]["file"] = "media/STAND_IN_preview_word.wav"
        (what, todo), _ = self.next_of(order_dir)
        self.assertEqual((what, "said by a stand-in voice" in todo), ("The spoken word in the preview's sound marker", True))

    def finished(self, order_dir):
        """The order of a paying buyer, up to the delivered film."""
        self.look["preview_marker"]["file"] = "media/preview_marker.wav"
        self.book.photos(1, at=self.tick())
        self.pretend(order_dir, "preview")
        self.book.preview(1, at=self.tick())
        self.book.paid(1, "1499", "upi-qr", at=self.tick())
        self.pretend(order_dir, "final")
        self.book.delivered(1, at=self.tick())
        for name in tracker.MINUTE_STEPS:
            self.book.add_minutes(1, 5, None, name)
        self.book.edited(1, False, False)
        self.assertEqual(self.next_of(order_dir)[0][0], None)

    def test_a_delivered_film_is_not_opened_again_by_the_kits_own_changes(self):
        order_dir = self.ready_to_render(stranger=True)
        self.finished(order_dir)
        self.look["ai_line"]["text"] = "AI-assisted film"
        self.assertEqual(self.next_of(order_dir)[0][0], None, "a new line on every film from now on")
        self.passed.options["voice"] = "another"
        self.passed.stand_in = True
        (what, _), notes = self.next_of(order_dir)
        self.assertEqual((what, any("STAND-IN" in note for note in notes)), (None, False), "another voice was chosen for later films")

    def test_a_round_of_changes_is_not_a_film_that_went_out(self):
        order_dir = self.ready_to_render(stranger=True)
        self.finished(order_dir)
        self.another_film(order_dir, "02.png")
        self.pretend(order_dir, "final")
        self.book.change_round(1, at=self.tick(), minutes=15)
        self.assertEqual(self.next_of(order_dir)[0][0], "Clean film sent")

    def test_a_changed_order_opens_the_script_again(self):
        order_dir = self.ready_to_render(stranger=True)
        path, script = os.path.join(order_dir, "order.json"), os.path.join(order_dir, "script.json")
        order = json.loads(read(path))
        record = dict(json.loads(read(script)), order_mark=script_writer.order_mark(script_writer.clean_order(order)))
        with open(script, "w", encoding="utf-8") as handle:
            json.dump(record, handle)
        self.finished(order_dir)
        order["people"][0]["deceased"] = True
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(order, handle)
        (what, todo), _ = self.next_of(order_dir)
        self.assertEqual((what, "--reply" in todo), ("Script", True))

    def test_without_the_tracker_nobody_is_shown_a_way_around_the_payment(self):
        order_dir = self.ready_to_render(stranger=True)
        self.pretend(order_dir, "preview")
        self.db = os.path.join(self.base, "another.sqlite")
        steps, _ = next_step.order_steps(order_dir, self.db, {})
        self.assertEqual([what for state, what, _ in steps if state == next_step.NEXT], ["In the tracker"])
        self.assertFalse(any("--sample" in str(todo) for _, _, todo in steps))

    def test_an_order_nobody_started(self):
        code, _, err = self.main("99")
        self.assertEqual(code, 2)
        self.assertIn("no order folder", err)


class StageZero(Base):
    def lanes(self, config=None, **settings):
        whole = voice.load_settings()
        whole["providers"]["local"].update(settings)
        lanes, notes = next_step.stage_lanes(self.orders, self.db, config or {}, whole)
        return {who: [state for state, _, _ in steps] for who, steps in lanes}, notes

    def test_every_person_has_their_own_next_step(self):
        lanes, notes = self.lanes()
        self.assertEqual({who: steps.count(next_step.NEXT) for who, steps in lanes.items()}, dict.fromkeys(lanes, 1))
        self.assertIn("lawyer", notes[-1])
        code, out, _ = self.main()
        self.assertEqual((code, out.count("NEXT, ")), (0, 4))

    def test_it_counts_only_what_is_really_filled(self):
        self.assertEqual(self.lanes({"founder_name": "[FOUNDER NAME]", "whatsapp_digits": "", "payment_name": "[X]"})[0]["The front person"], ["NEXT"])
        front = {"founder_name": "A B", "whatsapp_digits": "910000000000", "payment_name": "A B"}
        self.assertEqual(self.lanes(front)[0]["The front person"], ["NEXT"], "the number people read is still empty")
        done = self.lanes(dict(front, whatsapp_display="+91 00000 00000"))[0]
        self.assertEqual((done["The front person"], done["The payment owner"]), (["done"], ["done"]))
        self.assertEqual(self.lanes(voice_test_passed_by="A B")[0]["The voice test"][3], next_step.LATER, "no voice and speed are named")
        chosen = voice.load_settings()["providers"]["local"]
        self.assertEqual(self.lanes(voice_test_passed_by="A B", voice_test_passed_voice=chosen["voice"],
                                    voice_test_passed_speed=chosen["speed"])[0]["The voice test"][3], next_step.DONE)

    def test_a_pack_with_old_words_or_a_broken_sheet_does_not_stop_the_view(self):
        folder = os.path.join(self.orders, "voice_test_round_1")
        os.makedirs(folder)
        for name, text in (("score_sheet.csv", "a;b\n"), ("play_sheet.txt", "other words"), ("L1_scores.csv", "x\n")):
            with open(os.path.join(folder, name), "w", encoding="utf-16" if name == "L1_scores.csv" else "utf-8") as handle:
                handle.write(text)
        code, out, _ = self.main()
        self.assertEqual((code, "[ ] Clips made" in out), (0, True))
        with mock.patch.object(voice, "is_signed", return_value=True):
            self.assertIn("say other words than the texts do now", self.main()[1])

    def test_only_the_teams_own_films_with_a_passed_voice_count(self):
        book = tracker.Tracker(self.db)
        self.addCleanup(book.close)
        for lead, source in ((1, "friend"), (2, "team"), (3, "team"), (4, "team")):
            book.add_lead(source, False, "anniversary", None, "hinglish", 60)
            if lead < 4:
                book.delivered(lead, free_sample=True)
        book.photos(4)
        out_dir = film.renders_dir_for(os.path.join(self.orders, "2"))
        os.makedirs(out_dir)
        with open(os.path.join(out_dir, film.RENDER_LOG_NAME), "w", encoding="utf-8") as handle:
            json.dump([{"kind": "final", "stand_in_voice": True, "made_at": "2020-01-01T10:00"}], handle)
        code, out, _ = self.main()
        self.assertIn("1 of 3 delivered", out)
        self.assertIn("lead 2 was sent with a stand-in voice", out)
        self.assertIn("next_step.py 4      (already begun)", out)
        book.photos_deleted(4)
        self.assertNotIn("already begun", self.main()[1])
        with open(os.path.join(out_dir, film.RENDER_LOG_NAME), "w", encoding="utf-8") as handle:
            json.dump([{"kind": "final", "stand_in_voice": True, "made_at": "2020-01-01T10:00"},
                       {"kind": "final", "stand_in_voice": False, "made_at": "2099-01-01T10:00"}], handle)
        self.assertIn("lead 2 was sent with a stand-in voice", self.main()[1], "the better film was made and not sent")
        self.assertIn("The film of lead 3 is not on this computer", self.main()[1])

    def test_three_delivered_sample_films_and_their_minutes(self):
        book = tracker.Tracker(self.db)
        self.addCleanup(book.close)
        for lead, minutes in ((1, 90), (2, 130), (3, 0)):
            self.assertEqual(self.lanes()[0]["The three film makers"], ["NEXT"])
            book.add_lead("team", False, "anniversary", None, "hinglish", 60)
            if minutes:
                book.add_minutes(lead, minutes, None, "intake")
            book.delivered(lead, free_sample=True)
        lanes, notes = self.lanes()
        self.assertEqual(lanes["The three film makers"], ["done"])
        self.assertIn("lead 1: 90 minutes", notes[0])
        self.assertIn("not under 2 hours", notes[1])
        self.assertIn("no minutes are logged", notes[2])


if __name__ == "__main__":
    unittest.main()
