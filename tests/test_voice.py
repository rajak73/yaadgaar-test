"""Voice step: names clip, narration, name spellings, cache, cost log. Never the network.

Every family here is made up. The "voice" in most tests is a generated beep,
so the tests run where no voice can. One test tries the Mac's own "say"
command and says plainly that it was skipped when it cannot make sound.
"""

import base64
import contextlib
import csv
import io
import json
import os
import shutil
import socket
import tempfile
import unittest
import urllib.error
import urllib.request

from helpers import ROOT, add_voice_text, make_order_folder, need_ffmpeg, read

import kitconfig
import kitmedia
import tracker
import voice

_real = {}
FAKE_KEY = "test-key-not-real-0000"
FAKE_ADDRESS = "https://voice.invalid/speak"


def setUpModule():
    """Any real network use in this module fails the test at once."""
    def blocked(*args, **kwargs):
        raise AssertionError("a test tried to use the network")
    _real["urlopen"] = urllib.request.urlopen
    _real["create_connection"] = socket.create_connection
    urllib.request.urlopen = blocked
    socket.create_connection = blocked


def tearDownModule():
    urllib.request.urlopen = _real["urlopen"]
    socket.create_connection = _real["create_connection"]


def settings(**tone_options):
    data = voice.load_settings()
    data["provider"] = "tone"
    data["providers"]["tone"].update(tone_options)
    return data


def tone(**options):
    return voice.make_provider(settings(**options), "tone")


def run_cli(argv, environ=None, urlopen=None):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = voice.main(argv, environ={} if environ is None else environ, urlopen=urlopen)
    return code, out.getvalue(), err.getvalue()


class FakeService:
    """Stands in for an outside voice service. Records what it was sent."""

    def __init__(self, reply=None, error=None):
        self.requests = []
        self.reply = reply
        self.error = error

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if self.error:
            raise self.error
        body = self.reply
        if body is None:
            folder = tempfile.mkdtemp(prefix="kit_test_")
            try:
                path = os.path.join(folder, "reply.wav")
                kitmedia.write_wav(path, kitmedia.tone_frames(0.5))
                with open(path, "rb") as handle:
                    body = handle.read()
            finally:
                shutil.rmtree(folder, ignore_errors=True)
        return contextlib.closing(io.BytesIO(body))


def http_settings(**options):
    data = voice.load_settings()
    data["provider"] = "http"
    data["providers"]["http"].update({"voice": "stock-voice-1", "stock_voice_confirmed_by": "Test Person",
                                      "stock_voices_confirmed": ["stock-voice-1"],
                                      "voice_test_passed_by": "Test Person", "voice_test_passed_voice": "stock-voice-1"})
    data["providers"]["http"].update(options)
    return data


HTTP_ENV = {"VOICE_API_URL": FAKE_ADDRESS, "VOICE_API_KEY": FAKE_KEY}


class Lines(unittest.TestCase):
    def test_a_script_is_cut_at_sentence_ends(self):
        lines = voice.split_lines("Kanpur mein shaadi hui. Kya din the woh? Bahut khushi ka din tha!")
        self.assertEqual(lines, ["Kanpur mein shaadi hui.", "Kya din the woh?", "Bahut khushi ka din tha!"])

    def test_a_very_short_line_joins_the_next_one(self):
        lines = voice.split_lines("Saal 1987. Kanpur mein shaadi hui. Sab khush the us din.")
        self.assertEqual(lines[0], "Saal 1987. Kanpur mein shaadi hui.")
        self.assertEqual(len(lines), 2)

    def test_a_short_last_line_joins_the_line_before(self):
        self.assertEqual(voice.split_lines("Aap dono hamari taaqat hain. Mubarak ho!"),
                         ["Aap dono hamari taaqat hain. Mubarak ho!"])

    def test_titles_and_initials_do_not_end_a_line(self):
        lines = voice.split_lines("Dr. R. K. Sharma ne aashirwad diya. Smt. Kamla ne mithai baanti thi.")
        self.assertEqual(lines, ["Dr. R. K. Sharma ne aashirwad diya.", "Smt. Kamla ne mithai baanti thi."])

    def test_the_hindi_full_stop_ends_a_line(self):
        lines = voice.split_lines("यह कहानी 1987 की है। कानपुर में शादी हुई थी। सब बहुत खुश थे।")
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(line.endswith("।") for line in lines))

    def test_no_word_is_lost_or_added(self):
        for family in ("anniversary", "birthday", "retirement", "wedding"):
            script = json.loads(read("made_up", "reply_files", family + ".json"))["script"]
            with self.subTest(family):
                self.assertEqual(" ".join(voice.split_lines(script)), " ".join(script.split()))

    def test_an_empty_script_gives_no_lines(self):
        self.assertEqual(voice.split_lines("   "), [])


class Names(unittest.TestCase):
    RECORD = {"names": [
        {"name": "Ramesh Gupta", "say_as": "ra-MESH GUP-taa", "called": "Papa", "called_say_as": "",
         "in_script": ["Ramesh Gupta", "Papa"]},
        {"name": "Mahendra Singh Rathore", "say_as": "ma-HEN-dra singh raa-THOR", "called": "Rathore sahab",
         "called_say_as": "RAA-thor SAA-hab", "in_script": ["Mahendra Singh Rathore", "Rathore sahab"]},
        {"name": "Neha", "say_as": "NE-haa", "called": "", "called_say_as": "", "in_script": ["Neha"]},
        {"name": "Not In Script", "say_as": "", "called": "", "called_say_as": "", "in_script": []},
    ]}

    def test_the_spelling_styles(self):
        self.assertEqual(voice.style_say_as("ra-MESH GUP-taa", "plain"), "ramesh guptaa")
        self.assertEqual(voice.style_say_as("ra-MESH GUP-taa", "spaced"), "ra mesh gup taa")
        self.assertEqual(voice.style_say_as("ra-MESH GUP-taa", "as_written"), "ra-MESH GUP-taa")
        with self.assertRaises(voice.VoiceError):
            voice.style_say_as("x", "loud")

    def test_each_name_in_the_script_gets_its_spelling(self):
        rows, missing = voice.name_table(self.RECORD, {}, "plain")
        self.assertEqual(missing, [])
        given = {row["written"]: row["sent_to_voice"] for row in rows}
        self.assertEqual(given["Ramesh Gupta"], "ramesh guptaa")
        self.assertEqual(given["Rathore sahab"], "raathor saahab")
        self.assertEqual(given["Neha"], "nehaa")
        self.assertNotIn("Not In Script", given)

    def test_a_family_word_without_a_spelling_is_said_as_written_and_left_out_of_the_clip(self):
        rows, _ = voice.name_table(self.RECORD, {}, "plain")
        papa = [row for row in rows if row["written"] == "Papa"][0]
        self.assertEqual(papa["sent_to_voice"], "Papa")
        self.assertFalse(papa["in_names_clip"])

    def test_a_name_without_a_spelling_is_reported_not_guessed(self):
        record = {"names": [{"name": "Kiara", "say_as": "", "called": "", "called_say_as": "", "in_script": ["Kiara"]}]}
        rows, missing = voice.name_table(record, {}, "plain")
        self.assertEqual(missing, ["Kiara"])
        self.assertEqual(rows, [])

    def test_the_teams_own_spelling_wins(self):
        rows, missing = voice.name_table(self.RECORD, {voice.norm("Ramesh Gupta"): "रमेश गुप्ता"}, "plain")
        given = {row["written"]: row for row in rows}
        self.assertEqual(given["Ramesh Gupta"]["sent_to_voice"], "रमेश गुप्ता")
        self.assertEqual(given["Ramesh Gupta"]["source"], "say_as.json")

    def test_names_are_replaced_whole_and_longest_first(self):
        rows = [
            {"written": "Neha", "sent_to_voice": "nehaa", "source": "say_as"},
            {"written": "Neha Gupta", "sent_to_voice": "nehaa guptaa", "source": "say_as"},
            {"written": "Papa", "sent_to_voice": "Papa", "source": "as written"},
        ]
        line = "Neha Gupta aur neha aayi, Nehal nahi. Neha's Papa bhi."
        self.assertEqual(voice.spoken_text(line, rows),
                         "nehaa guptaa aur nehaa aayi, Nehal nahi. nehaa's Papa bhi.")

    def test_hindi_names_are_replaced_whole(self):
        rows = [{"written": "नेहा", "sent_to_voice": "ने-हा", "source": "say_as"}]
        self.assertEqual(voice.spoken_text("नेहा की बात, नेहाल की नहीं। नेहा।", rows),
                         "ने-हा की बात, नेहाल की नहीं। ने-हा।")

    def test_a_replacement_is_not_replaced_again(self):
        rows = [
            {"written": "Ram", "sent_to_voice": "raam", "source": "say_as"},
            {"written": "Sita", "sent_to_voice": "Ram ki Sita", "source": "say_as.json"},
        ]
        self.assertEqual(voice.spoken_text("Sita aur Ram.", rows), "Ram ki Sita aur raam.")


class Providers(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def test_the_shipped_default_is_marked_as_a_stand_in(self):
        shipped = voice.load_settings()
        self.assertEqual(shipped["provider"], "local")
        for name in ("local", "mac_say", "tone"):
            self.assertIs(voice.make_provider(shipped, name).stand_in, True)
        self.assertIs(voice.make_provider(shipped, "http").stand_in, True, "no listener has passed an outside voice either")
        confirmed = http_settings(voice_test_passed_by="", voice_test_passed_voice="")
        self.assertIs(voice.make_provider(confirmed, "http").stand_in, True, "a stock voice is not yet a passed voice")
        self.assertIs(voice.make_provider(http_settings(), "http").stand_in, False)
        self.assertIs(voice.make_provider(http_settings(voice="another"), "http").stand_in, True)
        note = json.loads(read("tools", "voice_settings.json"))["_note"]
        self.assertIn("NO VOICE HAS BEEN PASSED BY LISTENERS YET", note)
        self.assertIn("for testing only", note)

    def test_no_setting_can_un_mark_a_testing_voice(self):
        edited = voice.load_settings()
        for name in ("mac_say", "tone"):
            edited["providers"][name]["stand_in"] = False
            provider = voice.make_provider(edited, name)
            self.assertIs(provider.stand_in, True, "%s is a testing voice whatever the settings say" % name)
            self.assertTrue(voice.target_name(provider, "narration.wav").startswith("STAND_IN_"))

    def test_the_beep_is_sound_of_a_sensible_length(self):
        path = os.path.join(self.folder, "t.wav")
        tone().speak("namaste ramesh guptaa", path, self.folder)
        self.assertAlmostEqual(kitmedia.wav_seconds(path), 0.06 * 21, delta=0.01)

    def test_the_mac_voice_makes_sound_or_says_it_was_skipped(self):
        provider = voice.make_provider(voice.load_settings(), "mac_say")
        ok, why = provider.ready()
        if not ok:
            self.skipTest("VOICE TEST SKIPPED: %s. The other tests use a generated tone in its place." % why)
        path = os.path.join(self.folder, "say.wav")
        try:
            provider.speak("नमस्ते, ramesh guptaa", path, self.folder)
        except voice.ProviderError as err:
            self.skipTest("VOICE TEST SKIPPED: %s The other tests use a generated tone in its place." % err)
        self.assertGreater(kitmedia.wav_seconds(path), 0.5)

    def test_an_unknown_provider_is_refused(self):
        with self.assertRaises(voice.VoiceError):
            voice.make_provider(voice.load_settings(), "robot")

    def test_the_template_needs_an_address_a_key_and_a_confirmed_stock_voice(self):
        cases = (
            ({}, {}, "VOICE_API_URL is not set"),
            ({"VOICE_API_URL": "http://voice.invalid/speak", "VOICE_API_KEY": FAKE_KEY}, {}, "https://"),
            ({"VOICE_API_URL": FAKE_ADDRESS}, {}, "VOICE_API_KEY is not set"),
            (HTTP_ENV, {"voice": "[VOICE ID]"}, "stock voice id"),
            (HTTP_ENV, {"stock_voice_confirmed_by": ""}, "not a copy of any person's voice"),
            (HTTP_ENV, {"stock_voice_confirmed_by": "not yet"}, "not a copy of any person's voice"),
            (HTTP_ENV, {"voice": "copy-of-a-relative"}, "not a copy of any person's voice"),
            (HTTP_ENV, {"reply_is": "smoke"}, "reply_is"),
        )
        for environ, options, wanted in cases:
            provider = voice.make_provider(http_settings(**options), "http", environ=environ)
            ok, why = provider.ready()
            with self.subTest(wanted):
                self.assertFalse(ok)
                self.assertIn(wanted, why)
        ok, why = voice.make_provider(http_settings(), "http", environ=HTTP_ENV).ready()
        self.assertTrue(ok, why)

    def test_the_shipped_template_cannot_run_until_a_person_fills_it(self):
        provider = voice.make_provider(voice.load_settings(), "http", environ=HTTP_ENV)
        ok, why = provider.ready()
        self.assertFalse(ok)
        self.assertIsNone(provider.rate)

    def test_the_template_sends_the_text_the_voice_and_the_key_and_nothing_else(self):
        need_ffmpeg(self)
        service = FakeService()
        provider = voice.make_provider(http_settings(), "http", environ=HTTP_ENV, urlopen=service)
        path = os.path.join(self.folder, "t.wav")
        provider.speak("ramesh guptaa ko badhai", path, self.folder)
        self.assertAlmostEqual(kitmedia.wav_seconds(path), 0.5, delta=0.05)
        request = service.requests[0]
        self.assertEqual(request.full_url, FAKE_ADDRESS)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer " + FAKE_KEY)
        self.assertEqual(json.loads(request.data.decode("utf-8")),
                         {"text": "ramesh guptaa ko badhai", "voice": "stock-voice-1"})

    def test_the_template_reads_base64_sound_from_a_json_reply(self):
        need_ffmpeg(self)
        wav = os.path.join(self.folder, "w.wav")
        kitmedia.write_wav(wav, kitmedia.tone_frames(0.4))
        with open(wav, "rb") as handle:
            reply = json.dumps({"data": {"audio": base64.b64encode(handle.read()).decode("ascii")}}).encode("utf-8")
        options = {"reply_is": "json_base64", "reply_json_field": "data.audio"}
        provider = voice.make_provider(http_settings(**options), "http", environ=HTTP_ENV, urlopen=FakeService(reply))
        path = os.path.join(self.folder, "t.wav")
        provider.speak("namaste", path, self.folder)
        self.assertAlmostEqual(kitmedia.wav_seconds(path), 0.4, delta=0.05)
        listed = json.dumps({"audios": [json.loads(reply)["data"]["audio"]]}).encode("utf-8")
        options_list = dict(options, reply_json_field="audios.0")
        provider = voice.make_provider(http_settings(**options_list), "http", environ=HTTP_ENV,
                                       urlopen=FakeService(listed))
        provider.speak("namaste", path, self.folder)
        self.assertAlmostEqual(kitmedia.wav_seconds(path), 0.4, delta=0.05)
        for empty in (b'{"audios": []}', b'{"audios": "x"}'):
            with self.assertRaises(voice.ProviderError):
                voice.make_provider(http_settings(**options_list), "http", environ=HTTP_ENV,
                                    urlopen=FakeService(empty)).speak("namaste", path, self.folder)
        bad = voice.make_provider(http_settings(**options), "http", environ=HTTP_ENV, urlopen=FakeService(b'{"x": 1}'))
        with self.assertRaises(voice.ProviderError):
            bad.speak("namaste", path, self.folder)

    def test_a_service_error_is_reported_without_the_key(self):
        error = urllib.error.HTTPError(FAKE_ADDRESS, 401, "no", {}, io.BytesIO(b""))
        provider = voice.make_provider(http_settings(), "http", environ=HTTP_ENV, urlopen=FakeService(error=error))
        with self.assertRaises(voice.ProviderError) as caught:
            provider.speak("namaste", os.path.join(self.folder, "t.wav"), self.folder)
        self.assertIn("401", str(caught.exception))
        self.assertNotIn(FAKE_KEY, str(caught.exception))

    def test_a_reply_that_is_not_sound_is_refused(self):
        need_ffmpeg(self)
        provider = voice.make_provider(http_settings(), "http", environ=HTTP_ENV,
                                       urlopen=FakeService(b"<html>sorry</html>"))
        with self.assertRaises(voice.ProviderError):
            provider.speak("namaste", os.path.join(self.folder, "t.wav"), self.folder)

    def test_no_key_is_written_in_the_tool_or_its_settings(self):
        shipped = json.loads(read("tools", "voice_settings.json"))["providers"]["http"]
        self.assertEqual(shipped["url_env"], "VOICE_API_URL")
        self.assertEqual(shipped["key_env"], "VOICE_API_KEY")
        self.assertIsNone(shipped["cost_per_1000_chars_inr"])
        source = read("tools", "voice.py")
        self.assertIn("self.environ.get(", source)
        self.assertNotRegex(source, r"Bearer [A-Za-z0-9]{8,}")


class NamesClip(unittest.TestCase):
    def setUp(self):
        need_ffmpeg(self)
        self.base, self.order_dir = make_order_folder(self, "retirement", lead="7")

    def test_it_says_each_name_with_a_pause_and_marks_the_stand_in(self):
        result = voice.make_names(self.order_dir, tone(), settings(), config={})
        self.assertEqual([row["written"] for row in result["said"]],
                         ["Mahendra Singh Rathore", "Rathore sahab", "Kamla Rathore", "Vikram", "Shalini",
                          "Bhanwar Singh Rathore"])
        self.assertEqual(os.path.basename(result["file"]), "STAND_IN_names_only.m4a")
        facts = kitmedia.probe(result["file"])
        self.assertEqual([s["type"] for s in facts["streams"]], ["audio"])
        self.assertEqual(facts["streams"][0]["codec"], "aac")
        expected = 0.3 + sum(row["seconds"] + 0.7 for row in result["said"])
        self.assertAlmostEqual(result["seconds"], expected, delta=0.05)
        self.assertAlmostEqual(facts["duration"], expected, delta=0.15)
        with open(os.path.join(self.order_dir, "audio", "names_only.json"), encoding="utf-8") as handle:
            info = json.load(handle)
        self.assertIs(info["stand_in"], True)
        self.assertIs(info["ai_voice"], True)
        self.assertIn("STAND-IN VOICE", info["note"])
        self.assertEqual(info["names"][0]["sent_to_voice"], "mahendra singh raathor")

    def test_a_second_run_costs_nothing_and_a_changed_name_is_the_only_new_piece(self):
        first = voice.make_names(self.order_dir, tone(), settings(), config={})
        self.assertEqual((first["session"].made, first["session"].from_cache), (6, 0))
        again = voice.make_names(self.order_dir, tone(), settings(), config={})
        self.assertEqual((again["session"].made, again["session"].from_cache), (0, 6))
        self.assertEqual(again["session"].characters, 0)
        with open(os.path.join(self.order_dir, "say_as.json"), "w", encoding="utf-8") as handle:
            json.dump({"Vikram": "vikrum"}, handle)
        changed = voice.make_names(self.order_dir, tone(), settings(), config={})
        self.assertEqual((changed["session"].made, changed["session"].from_cache), (1, 5))
        self.assertEqual(changed["session"].characters, len("vikrum"))
        given = {row["written"]: row["sent_to_voice"] for row in changed["said"]}
        self.assertEqual(given["Vikram"], "vikrum")

    def test_another_voice_does_not_reuse_the_cache(self):
        voice.make_names(self.order_dir, tone(), settings(), config={})
        other = voice.make_names(self.order_dir, tone(seconds_per_character=0.05),
                                 settings(seconds_per_character=0.05), config={})
        self.assertEqual(other["session"].from_cache, 0)

    def test_a_missing_spelling_stops_the_work(self):
        path = os.path.join(self.order_dir, "script.json")
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        for person in record["names"]:
            if person["name"] == "Kamla Rathore":
                person["say_as"] = ""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False)
        with self.assertRaises(voice.VoiceError) as caught:
            voice.make_names(self.order_dir, tone(), settings(), config={})
        self.assertIn("Kamla Rathore", str(caught.exception))
        self.assertIn("Do not guess", str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.order_dir, "audio")))

    def test_a_bad_say_as_file_is_refused(self):
        with open(os.path.join(self.order_dir, "say_as.json"), "w", encoding="utf-8") as handle:
            handle.write('["Vikram"]')
        with self.assertRaises(voice.VoiceError):
            voice.make_names(self.order_dir, tone(), settings(), config={})


class Narration(unittest.TestCase):
    def setUp(self):
        self.base, self.order_dir = make_order_folder(self, "anniversary", lead="7")

    def make(self, **kwargs):
        kwargs.setdefault("checked_by", "Test Person")
        return voice.make_narration(self.order_dir, tone(), settings(), config={}, **kwargs)

    def test_a_person_must_have_read_the_script(self):
        for name in ("", " ", "x", "[TEAM MEMBER NAME]", " [NAME] "):
            with self.assertRaises(voice.VoiceError) as caught:
                self.make(checked_by=name)
            self.assertIn("--checked-by", str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.order_dir, "audio", "narration.json")))

    def test_the_first_two_lines_are_enough_for_a_preview(self):
        result = self.make(first=2)
        manifest = result["manifest"]
        self.assertEqual(manifest["lines_made"], 2)
        self.assertGreater(manifest["lines_total"], 2)
        self.assertIs(manifest["complete"], False)
        self.assertEqual(manifest["script_checked_by"], "Test Person")
        self.assertEqual(manifest["lines"][0]["text"], "Saal 1987. Kanpur mein Ramesh Gupta aur Sunita Gupta ki shaadi hui.")
        self.assertEqual(manifest["lines"][0]["sent_to_voice"],
                         "Saal 1987. Kanpur mein ramesh guptaa aur suneetaa guptaa ki shaadi hui.")

    def test_the_whole_narration_has_every_line_and_the_right_length(self):
        result = self.make()
        manifest = result["manifest"]
        self.assertIs(manifest["complete"], True)
        self.assertIs(manifest["stand_in"], True)
        self.assertIs(manifest["ai_voice"], True)
        self.assertEqual(manifest["audio_file"], "STAND_IN_narration.wav")
        with open(os.path.join(self.order_dir, "script.json"), encoding="utf-8") as handle:
            script = json.load(handle)["script"]
        self.assertEqual(" ".join(line["text"] for line in manifest["lines"]), script)
        expected = sum(line["seconds"] for line in manifest["lines"]) + 0.35 * (len(manifest["lines"]) - 1)
        self.assertAlmostEqual(kitmedia.wav_seconds(result["file"]), expected, delta=0.01)
        for line in manifest["lines"]:
            path = os.path.join(self.order_dir, "audio", line["file"])
            self.assertAlmostEqual(kitmedia.wav_seconds(path), line["seconds"], delta=0.001)

    def test_lines_made_for_the_preview_are_not_made_again(self):
        self.make(first=2)
        result = self.make()
        self.assertEqual(result["session"].from_cache, 2)
        self.assertEqual(result["session"].made, result["lines_total"] - 2)

    def test_a_script_that_is_not_ready_gets_no_audio(self):
        path = os.path.join(self.order_dir, "script.json")
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        for status in ("not_ready", "refused"):
            record["status"] = status
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False)
            with self.assertRaises(voice.VoiceError) as caught:
                self.make()
            self.assertIn('not marked "ready"', str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.order_dir, "audio")))

    def test_an_order_without_a_script_is_refused(self):
        os.remove(os.path.join(self.order_dir, "script.json"))
        with self.assertRaises(voice.VoiceError):
            self.make()
        with self.assertRaises(voice.VoiceError):
            voice.make_narration(os.path.join(self.base, "nowhere"), tone(), settings(), "Test Person", config={})

    def test_the_film_maker_is_told_when_the_script_changed_after_the_audio(self):
        self.make()
        manifest = voice.load_narration(self.order_dir)
        self.assertTrue(all(os.path.exists(line["path"]) for line in manifest["lines"]))
        path = os.path.join(self.order_dir, "script.json")
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        record["script"] += " Ek nayi line jodi gayi hai."
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False)
        with self.assertRaises(voice.VoiceError) as caught:
            voice.load_narration(self.order_dir)
        self.assertIn("script changed", str(caught.exception))

    def test_no_narration_yet_is_said_plainly(self):
        with self.assertRaises(voice.VoiceError) as caught:
            voice.load_narration(self.order_dir)
        self.assertIn("no narration yet", str(caught.exception))


class OutsideService(unittest.TestCase):
    """The template provider against a fake service. Nothing leaves the laptop."""

    def setUp(self):
        need_ffmpeg(self)
        self.base, self.order_dir = make_order_folder(self, "anniversary", lead="7")
        add_voice_text(self.order_dir, "anniversary")

    def test_text_goes_out_only_after_the_buyers_haan_or_yes(self):
        path = os.path.join(self.order_dir, "order.json")
        with open(path, encoding="utf-8") as handle:
            order = json.load(handle)
        order["consent_reply"] = "maybe"
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(order, handle)
        service = FakeService()
        provider = voice.make_provider(http_settings(), "http", environ=HTTP_ENV, urlopen=service)
        with self.assertRaises(voice.VoiceError) as caught:
            voice.make_narration(self.order_dir, provider, http_settings(), "Test Person", config={})
        self.assertIn("HAAN or YES", str(caught.exception))
        self.assertEqual(service.requests, [])

    def test_only_the_lines_and_the_voice_id_are_sent_and_the_film_is_not_a_stand_in(self):
        service = FakeService()
        provider = voice.make_provider(http_settings(cost_per_1000_chars_inr=20), "http",
                                       environ=HTTP_ENV, urlopen=service)
        result = voice.make_narration(self.order_dir, provider, http_settings(), "Test Person", first=2,
                                      config={"voice_service": "Made-up Voice Co"})
        self.assertEqual(len(service.requests), 2)
        for request, line in zip(service.requests, result["lines"]):
            body = json.loads(request.data.decode("utf-8"))
            self.assertEqual(body, {"text": line["sent_to_voice"], "voice": "stock-voice-1"})
            self.assertEqual(voice.cannot_read(body["text"]), "")
        manifest = result["manifest"]
        self.assertIs(manifest["stand_in"], False)
        self.assertEqual(manifest["service"], "Made-up Voice Co")
        self.assertEqual(manifest["audio_file"], "narration.wav")
        characters = sum(len(line["sent_to_voice"]) for line in result["lines"])
        self.assertEqual(result["cost"], round(characters * 20 / 1000.0, 2))

    def test_a_rate_nobody_filled_gives_no_invented_cost(self):
        provider = voice.make_provider(http_settings(), "http", environ=HTTP_ENV, urlopen=FakeService())
        result = voice.make_narration(self.order_dir, provider, http_settings(), "Test Person", first=1, config={})
        self.assertIsNone(result["cost"])
        lines = "\n".join(voice.cost_lines(result["session"], result["cost"], "7", False))
        self.assertIn("NOT KNOWN", lines)
        with open(voice.cost_log_path(self.order_dir), encoding="utf-8", newline="") as handle:
            row = list(csv.DictReader(handle))[-1]
        self.assertEqual(row["cost_inr"], "")
        self.assertEqual(row["rate_inr_per_1000_chars"], "")

    def test_a_voice_that_cannot_run_makes_nothing(self):
        provider = voice.make_provider(http_settings(), "http", environ={}, urlopen=FakeService())
        with self.assertRaises(voice.ProviderError):
            voice.make_names(self.order_dir, provider, http_settings(), config={})


class CostLog(unittest.TestCase):
    def setUp(self):
        need_ffmpeg(self)
        self.base, self.order_dir = make_order_folder(self, "anniversary", lead="1")

    def test_each_run_is_logged_with_counts_and_no_names_or_text(self):
        priced = settings(cost_per_1000_chars_inr=50)
        provider = voice.make_provider(priced, "tone")
        names = voice.make_names(self.order_dir, provider, priced, config={})
        narration = voice.make_narration(self.order_dir, voice.make_provider(priced, "tone"), priced,
                                         "Test Person", config={})
        path = voice.cost_log_path(self.order_dir)
        self.assertEqual(os.path.dirname(path), os.path.dirname(self.order_dir))
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        rows = voice.read_cost_log(self.order_dir, "1")
        self.assertEqual([row["what"] for row in rows], ["names", "narration"])
        self.assertEqual(int(rows[0]["characters_sent"]), names["session"].characters)
        self.assertEqual(float(rows[0]["cost_inr"]), round(names["session"].characters * 50 / 1000.0, 2))
        self.assertEqual(float(rows[1]["cost_inr"]), narration["cost"])
        self.assertEqual(rows[0]["stand_in"], "yes")
        for private in ("Ramesh", "Gupta", "Sunita", "Kanpur", "ramesh", "Moti Jheel", "Test Person"):
            self.assertNotIn(private, text)

    def test_the_new_cost_can_go_to_the_tracker_once(self):
        database = os.path.join(self.base, "t.sqlite")
        book = tracker.Tracker(database)
        book.add_lead("organic", 1, "anniversary")
        book.close()
        priced = os.path.join(self.base, "voice_settings.json")
        data = json.loads(read("tools", "voice_settings.json"))
        data["provider"] = "tone"
        data["providers"]["tone"]["cost_per_1000_chars_inr"] = 50
        with open(priced, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        argv = ["narration", self.order_dir, "--checked-by", "Test Person", "--settings", priced,
                "--to-tracker", "--db", database]
        code, out, err = run_cli(argv)
        self.assertEqual(code, 0, err)
        self.assertIn("Tracker: Lead 1:", out)
        book = tracker.Tracker(database)
        first = book.lead(1)["tool_cost_inr"]
        book.close()
        self.assertGreater(first, 0)
        code, out, err = run_cli(argv)          # everything is in the cache now
        self.assertEqual(code, 0, err)
        self.assertIn("Tracker: nothing to add", out)
        book = tracker.Tracker(database)
        self.assertEqual(book.lead(1)["tool_cost_inr"], first)
        book.close()

    def test_an_order_that_is_not_a_lead_number_is_not_added(self):
        self.assertIn("NOT added", voice.add_to_tracker("sample-x", 4.0, os.path.join(self.base, "t.sqlite")))
        self.assertIn("NOT added", voice.add_to_tracker("99", 4.0, os.path.join(self.base, "t.sqlite")))


class CommandLine(unittest.TestCase):
    def setUp(self):
        need_ffmpeg(self)
        self.base, self.order_dir = make_order_folder(self, "birthday", lead="3")

    def test_providers_lists_the_stand_ins_and_what_cannot_run(self):
        code, out, err = run_cli(["providers"])
        self.assertEqual(code, 0, err)
        self.assertIn("A voice marked STAND-IN may not be sent to a buyer", out)
        self.assertRegex(out, r"\* local\s+STAND-IN")
        self.assertRegex(out, r"mac_say\s+STAND-IN")
        self.assertRegex(out, r"tone\s+STAND-IN")
        self.assertIn("VOICE_API_URL is not set", out)

    def test_names_then_narration_then_cost(self):
        code, out, err = run_cli(["names", self.order_dir, "--provider", "tone"])
        self.assertEqual(code, 0, err)
        self.assertGreaterEqual(out.count("STAND-IN VOICE, FOR TESTING ONLY"), 2)
        self.assertIn("Do not send this recording", out)
        self.assertIn("Names, in the order they are said:", out)
        self.assertIn("say_as.json", out)
        code, out, err = run_cli(["narration", self.order_dir, "--provider", "tone", "--first", "2",
                                  "--checked-by", "Test Person"])
        self.assertEqual(code, 0, err)
        self.assertIn("Lines made: 2 of", out)
        code, out, err = run_cli(["cost", self.order_dir])
        self.assertEqual(code, 0, err)
        self.assertIn("Order 3: voice work so far", out)
        self.assertIn("Total: Rs 0.00", out)

    def test_wrong_use_exits_with_2_and_makes_nothing(self):
        code, out, err = run_cli(["narration", self.order_dir, "--provider", "tone"])
        self.assertEqual(code, 2)
        self.assertIn("--checked-by", err)
        code, out, err = run_cli(["names", os.path.join(self.base, "nowhere"), "--provider", "tone"])
        self.assertEqual(code, 2)
        code, out, err = run_cli(["names", self.order_dir, "--provider", "robot"])
        self.assertEqual(code, 2)
        code, out, err = run_cli([])
        self.assertEqual(code, 2)

    def test_a_voice_that_cannot_run_exits_with_5(self):
        code, out, err = run_cli(["names", self.order_dir, "--provider", "http"])
        self.assertEqual(code, 5)
        self.assertIn("VOICE_API_URL is not set", err)
        self.assertFalse(os.path.exists(os.path.join(self.order_dir, "audio")))

    def test_cost_before_any_voice_work(self):
        code, out, err = run_cli(["cost", self.order_dir])
        self.assertEqual(code, 0, err)
        self.assertIn("no voice work is logged yet", out)


class NothingPrivateIsLeftBehind(unittest.TestCase):
    def test_the_tests_write_only_under_the_temporary_folder(self):
        base, order_dir = make_order_folder(self, "wedding", lead="9")
        self.assertTrue(os.path.realpath(base).startswith(os.path.realpath(tempfile.gettempdir())))
        self.assertFalse(os.path.realpath(base).startswith(os.path.realpath(ROOT) + os.sep))
        self.assertNotIn(kitconfig.load_config()["brand_name"], read("tools", "voice.py"))


if __name__ == "__main__":
    unittest.main()
