"""Film maker: one timeline, a marked preview and a clean final film. Never the network.

Everything here is made up: small flat-colour pictures written by the tests, a
beep for a narrator, a tone for music and a tone standing in for the buyer's
own voice message. The renders are about 5 seconds long at 320x180 with two
ffmpeg threads, one ffmpeg at a time, and everything made is deleted.
"""

import contextlib
import glob
import hashlib
import io
import json
import os
import shutil
import tempfile
import unittest

from helpers import ROOT, grab_frame, make_film_order, need_ffmpeg, read, row_brightness, tone_level

import film
import kitconfig
import kitmedia
import kitpng
import tracker
import voice

TEST_SETTINGS = {
    "threads": 2,
    "lead_in_seconds": 0.3,
    "tail_seconds": 0.3,
    "end_card_seconds": 1.0,
    "fade_seconds": 0.2,
    "min_seconds_per_photo": 0.5,
    "ai_line": {"height_share": 0.08},
    "preview_band": {"seconds_to_cross_frame": 2.0},
    "preview_marker": {"first_at_seconds": 1.0, "interval_seconds": 2.0},
    "renders": {"preview": {"width": 320, "height": 180, "fps": 10},
                "final": {"width": 320, "height": 180, "fps": 10}},
}
SCRIPT = "Namaste Papa aur Mummy, yeh film aapke liye hai."
PHOTO_1 = (200, 150, 100)          # mean brightness 150
PHOTO_2 = (90, 160, 210)           # mean brightness 153.3
MADE = {}


class _ModuleCleanup:
    """Lets make_film_order() tidy up after the whole module instead of one test."""
    addCleanup = staticmethod(unittest.addModuleCleanup)


def test_settings(folder):
    path = os.path.join(folder, "film_settings_for_tests.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(TEST_SETTINGS, handle)
    return path, film.load_settings(path)


def row_range(frame, row):
    """(darkest, lightest) brightness in one row of a frame, each a mean over 4 pixels."""
    width, _, data = frame
    values = []
    for col in range(0, width - 3, 4):
        piece = data[3 * (row * width + col):3 * (row * width + col + 4)]
        values.append(sum(piece) / 12.0)
    return min(values), max(values)


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = film.main(argv)
    return code, out.getvalue(), err.getvalue()


def made_up_tracker(folder, leads=7, stranger=True, paid=()):
    """A throwaway tracker with made-up leads; the ones in `paid` are taken to payment."""
    path = os.path.join(folder, "made_up_tracker.sqlite")
    book = tracker.Tracker(path)
    for number in range(1, leads + 1):
        book.add_lead("ad-meta1", stranger, "anniversary", language="hindi", seconds=60)
        if number in paid:
            book.photos(number)
            book.preview(number)
            book.paid(number, 999, "upi-qr")
    book.close()
    return path


def setUpModule():
    """Make one made-up order and render it both ways, once, for every test below."""
    if not (kitmedia.have_tool("ffmpeg") and kitmedia.have_tool("ffprobe")):
        return
    base, order_dir = make_film_order(_ModuleCleanup, lead="7", script=SCRIPT)
    path, settings = test_settings(base)
    MADE["tracker"] = made_up_tracker(base, leads=7, paid=(7,))
    before = set(glob.glob(os.path.join(tempfile.gettempdir(), "kit_film_*")))
    MADE.update(base=base, order_dir=order_dir, settings_path=path, settings=settings,
                out_dir=film.renders_dir_for(order_dir))
    MADE["preview_cli"] = run_cli(["preview", order_dir, "--settings", path, "--threads", "2"])
    MADE["final_cli"] = run_cli(["final", order_dir, "--settings", path, "--threads", "2",
                                 "--db", MADE["tracker"]])
    MADE["left_behind"] = set(glob.glob(os.path.join(tempfile.gettempdir(), "kit_film_*"))) - before
    MADE["timeline"] = film.build_timeline(order_dir, settings)
    for kind in film.KINDS:
        MADE[kind] = os.path.join(MADE["out_dir"], "STAND_IN_" + settings["renders"][kind]["file"])
        if os.path.exists(MADE[kind]):
            MADE[kind + "_facts"] = kitmedia.probe(MADE[kind])
            wav = os.path.join(base, kind + "_sound.wav")
            kitmedia.to_wav(MADE[kind], wav, threads=2)
            MADE[kind + "_sound"] = kitmedia.wav_frames(wav)
            os.remove(wav)


# ---------------------------------------------------------------------------
# No ffmpeg needed
# ---------------------------------------------------------------------------
class Settings(unittest.TestCase):
    def test_the_shipped_sizes_are_the_ones_agreed(self):
        shipped = film.load_settings()
        preview, final = shipped["renders"]["preview"], shipped["renders"]["final"]
        self.assertEqual((preview["width"], preview["height"]), (640, 360))
        self.assertEqual(preview["audio_channels"], 1)
        self.assertLessEqual(preview["video_bitrate_k"], 300)
        self.assertEqual((final["width"], final["height"]), (1920, 1080))
        self.assertIs(preview["band"], True)
        self.assertIs(preview["marker"], True)
        self.assertIs(final["band"], False)
        self.assertIs(final["marker"], False)
        self.assertEqual(shipped["preview_marker"]["interval_seconds"], 20)
        self.assertEqual(shipped["preview_band"]["text"], "PREVIEW")
        self.assertIn("AI-ASSISTED", shipped["ai_line"]["text"])

    def test_the_settings_file_and_the_built_in_defaults_agree(self):
        on_disk = json.loads(read("tools", "film_settings.json"))
        on_disk.pop("_note")
        self.assertEqual(on_disk, film.DEFAULT_SETTINGS)

    def test_sizes_bitrates_opacity_and_interval_live_in_the_settings_only(self):
        source = read("tools", "film.py")
        code = source.split("DEFAULT_SETTINGS = {", 1)[0] + source.split("class FilmError", 1)[1]
        for number in ("1920", "1080", "640x360"):
            self.assertNotIn(number, code.split('"""', 2)[2], number)

    def change(self, **changes):
        settings = film.load_settings()
        for path, value in changes.items():
            node = settings
            keys = path.split("__")
            for key in keys[:-1]:
                node = node[key]
            node[keys[-1]] = value
        return settings

    def test_the_preview_cannot_lose_its_band_or_its_marker(self):
        for key in ("band", "marker"):
            with self.assertRaises(film.FilmError) as caught:
                film.check_settings(self.change(**{"renders__preview__" + key: False}))
            self.assertIn("must keep its PREVIEW band", str(caught.exception))

    def test_the_final_film_cannot_carry_a_band_or_a_marker(self):
        for key in ("band", "marker"):
            with self.assertRaises(film.FilmError):
                film.check_settings(self.change(**{"renders__final__" + key: True}))

    def test_the_preview_cannot_be_made_big_or_sharp(self):
        for changes in ({"renders__preview__width": 1280, "renders__preview__height": 720},
                        {"renders__preview__video_bitrate_k": 2000},
                        {"renders__preview__video_bitrate_k": None},
                        {"renders__preview__audio_channels": 2},
                        {"renders__preview__fps": 30}):
            with self.subTest(changes):
                with self.assertRaises(film.FilmError):
                    film.check_settings(self.change(**changes))

    def test_the_band_cannot_be_made_invisible_or_solid_and_the_marker_cannot_be_rare(self):
        for changes in ({"preview_band__band_opacity": 0.02}, {"preview_band__band_opacity": 0.95},
                        {"preview_band__height_share": 0.01}, {"preview_band__seconds_to_cross_frame": 300},
                        {"preview_marker__interval_seconds": 120}, {"preview_marker__tone_level": 0.0},
                        {"preview_band__text": "नमूना"}):
            with self.subTest(changes):
                with self.assertRaises(film.FilmError):
                    film.check_settings(self.change(**changes))

    def test_the_ai_line_cannot_be_removed_or_shrunk_away(self):
        for changes in ({"ai_line__text": "FILM"}, {"ai_line__height_share": 0.005},
                        {"ai_line__text_opacity": 0.1}, {"end_card__lines": ["MADE BY {brand}"]}):
            with self.subTest(changes):
                with self.assertRaises(film.FilmError):
                    film.check_settings(self.change(**changes))

    def test_the_ai_line_is_readable_at_both_shipped_sizes(self):
        shipped = film.load_settings()
        for kind, least in (("preview", 14), ("final", 42)):
            height = shipped["renders"][kind]["height"]
            picture = film.ai_line_picture(shipped, height)
            self.assertGreaterEqual(picture.height - 4 * (picture.height // 11), least - 2, kind)
            self.assertLess(picture.width, shipped["renders"][kind]["width"] * 0.3, kind)


class BandMaths(unittest.TestCase):
    """The PREVIEW band keeps moving, and no row of the frame is free of it for long."""

    def setUp(self):
        self.settings = film.load_settings()
        self.width, self.height = 640, 360
        self.shape = film.band_geometry(self.settings, self.width, self.height)

    def test_every_row_is_crossed_again_and_again_for_the_whole_film(self):
        step = 0.05
        longest = film.longest_time_free(self.settings, self.width, self.height)
        self.assertLess(longest, 5.0)
        for row in (0, 1, 90, 179, 180, 270, 358, 359):
            free, worst, covered = 0.0, 0.0, 0
            for tick in range(int(120 / step)):
                rows = film.band_rows(self.shape, self.height, tick * step)
                if any(top <= row < bottom for top, bottom in rows):
                    covered += 1
                    free = 0.0
                else:
                    free += step
                    worst = max(worst, free)
            with self.subTest(row=row):
                self.assertLessEqual(worst, longest + 2 * step)
                self.assertGreater(covered * step, 120 * 0.2)

    def test_the_band_moves_between_any_two_nearby_moments(self):
        for seconds in (0.0, 3.3, 17.0, 59.0, 118.5):
            self.assertNotEqual(film.band_offset(self.shape, seconds), film.band_offset(self.shape, seconds + 0.5))

    def test_most_of_the_frame_is_clear_at_any_moment_so_faces_can_be_checked(self):
        for seconds in (0.0, 1.7, 4.2, 33.3):
            covered = sum(bottom - top for top, bottom in film.band_rows(self.shape, self.height, seconds))
            self.assertLess(covered, 0.45 * self.height)
            self.assertGreater(covered, 0.15 * self.height)
        self.assertLessEqual(self.settings["preview_band"]["band_opacity"], 0.7)

    def test_the_band_picture_is_see_through_and_says_preview(self):
        picture = film.band_picture(self.settings, self.width, self.height)
        self.assertGreaterEqual(picture.width, self.width + self.shape["step"])
        self.assertGreaterEqual(picture.height, self.height + self.shape["spacing"])
        alphas = {}
        for row in picture.rows:
            for at in range(3, len(row), 4):
                alphas[row[at]] = alphas.get(row[at], 0) + 1
        band_alpha, text_alpha = film._alpha(0.35), film._alpha(0.6)
        self.assertEqual(set(alphas), {0, band_alpha, text_alpha})
        self.assertGreater(alphas[text_alpha], 500)
        self.assertGreater(alphas[0], alphas[band_alpha])

    def test_marker_times_are_about_every_20_seconds_and_never_none(self):
        self.assertEqual(film.marker_times(self.settings, 60.0), [5.0, 25.0, 45.0])
        self.assertEqual(film.marker_times(self.settings, 120.0), [5.0, 25.0, 45.0, 65.0, 85.0, 105.0])
        self.assertEqual(len(film.marker_times(self.settings, 4.0)), 1)


class Timeline(unittest.TestCase):
    def setUp(self):
        self.base, self.order_dir = make_film_order(self, lead="4", voice_message_hertz=None)
        _, self.settings = test_settings(self.base)

    def film_file(self, **changes):
        path = os.path.join(self.order_dir, "film.json")
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        data.update(changes)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)

    def test_one_timeline_covers_the_whole_film_without_a_gap(self):
        timeline = film.build_timeline(self.order_dir, self.settings)
        at = 0.0
        for segment in timeline["segments"]:
            self.assertAlmostEqual(segment["start"], at, places=2)
            at += segment["seconds"]
        self.assertAlmostEqual(at, timeline["total_seconds"], places=2)
        self.assertEqual([s["kind"] for s in timeline["segments"]], ["photo", "photo", "photo", "end_card"])
        self.assertEqual([os.path.basename(s["file"]) for s in timeline["segments"][:3]],
                         ["01.png", "02.png", "03.png"])
        self.assertIs(timeline["ai_assisted"], True)
        narration = timeline["narration"]
        self.assertAlmostEqual(narration["seconds"], 0.04 * len(SCRIPT), delta=0.02)
        self.assertAlmostEqual(timeline["total_seconds"], 0.3 + narration["seconds"] + 0.3 + 1.0, delta=0.02)

    def test_both_renders_take_their_frames_from_the_same_timeline(self):
        timeline = film.build_timeline(self.order_dir, self.settings)
        for fps in (10, 15, 25):
            counts = film.frame_counts(timeline, fps)
            self.assertEqual(len(counts), len(timeline["segments"]))
            self.assertAlmostEqual(sum(counts) / fps, timeline["total_seconds"], delta=1.0 / fps)
        shipped = film.load_settings()
        graphs = {}
        for kind in film.KINDS:
            spec = shipped["renders"][kind]
            inputs = {"ai_line": 4, "band": 5, "narration": 6, "music": 7, "marker": 8}
            graphs[kind] = film.build_graph(timeline, spec, shipped, film.frame_counts(timeline, spec["fps"]), inputs)
        self.assertIn("[banded]", graphs["preview"])
        self.assertIn("[mark]", graphs["preview"])
        self.assertNotIn("[banded]", graphs["final"])
        self.assertNotIn("[mark]", graphs["final"])
        for kind in film.KINDS:
            self.assertEqual(graphs[kind].count("zoompan="), 4)
            self.assertIn("[lined]", graphs[kind])
            self.assertNotIn("drawtext", graphs[kind])

    def test_photos_only_pan_and_zoom_slowly(self):
        timeline = film.build_timeline(self.order_dir, self.settings)
        for segment in timeline["segments"]:
            zoom_from, zoom_to, x_from, x_to, y_from, y_to = segment["move"]
            for zoom in (zoom_from, zoom_to):
                self.assertGreaterEqual(zoom, 1.0)
                self.assertLessEqual(zoom, 1.3)
            for place in (x_from, x_to, y_from, y_to):
                self.assertGreaterEqual(place, 0.0)
                self.assertLessEqual(place, 1.0)
        source = read("tools", "film.py")
        self.assertNotIn("moving_clip", source)
        self.assertNotIn("minterpolate", source)

    def test_the_timeline_id_changes_when_a_photo_changes(self):
        first = film.build_timeline(self.order_dir, self.settings)["id"]
        self.assertEqual(first, film.build_timeline(self.order_dir, self.settings)["id"])
        kitpng.Canvas(320, 180, (10, 20, 30, 255)).save(os.path.join(self.order_dir, "photos", "02.png"))
        self.assertNotEqual(first, film.build_timeline(self.order_dir, self.settings)["id"])

    def test_the_photo_order_can_be_set_by_hand(self):
        self.film_file(photos=["03.png", "01.png"])
        timeline = film.build_timeline(self.order_dir, self.settings)
        self.assertEqual([os.path.basename(s["file"]) for s in timeline["segments"] if s["kind"] == "photo"],
                         ["03.png", "01.png"])
        self.film_file(photos=["03.png", "nowhere.png"])
        with self.assertRaises(film.FilmError):
            film.build_timeline(self.order_dir, self.settings)

    def test_photos_are_shown_in_number_order_not_letter_order(self):
        names = ["10.jpg", "2.jpg", "1.jpg", "IMG-WA0011.jpg", "IMG-WA0002.jpg"]
        self.assertEqual(sorted(names, key=film.natural_key),
                         ["1.jpg", "2.jpg", "10.jpg", "IMG-WA0002.jpg", "IMG-WA0011.jpg"])

    def test_a_music_track_needs_the_name_of_the_person_who_read_its_licence(self):
        for name in ("", "[TEAM MEMBER NAME]"):
            self.film_file(music_licence_checked_by=name)
            with self.assertRaises(film.FilmError) as caught:
                film.build_timeline(self.order_dir, self.settings)
            self.assertIn("not a film song", str(caught.exception))
        self.film_file(music="", music_licence_checked_by="")
        timeline = film.build_timeline(self.order_dir, self.settings)
        self.assertIsNone(timeline["music"])
        self.assertTrue(any("narration only" in warning for warning in timeline["warnings"]))

    def test_there_is_no_moving_photo_field_and_no_paid_extra(self):
        self.film_file(moving_clip="clip.mp4")
        with self.assertRaises(film.FilmError) as caught:
            film.build_timeline(self.order_dir, self.settings)
        self.assertIn("no moving-photo option", str(caught.exception))

    def test_a_narration_made_for_only_the_first_lines_is_refused(self):
        with open(os.path.join(self.order_dir, "script.json"), encoding="utf-8") as handle:
            record = json.load(handle)
        record["script"] = "Namaste Papa aur Mummy. Yeh film aapke liye hai. Aap dono khush rahiye."
        with open(os.path.join(self.order_dir, "script.json"), "w", encoding="utf-8") as handle:
            json.dump(record, handle)
        with self.assertRaises(film.FilmError) as caught:
            film.build_timeline(self.order_dir, self.settings)
        self.assertIn("script changed", str(caught.exception))
        settings = voice.load_settings()
        voice.make_narration(self.order_dir, voice.make_provider(settings, "tone"), settings, "Test Person",
                             first=1, config={})
        with self.assertRaises(film.FilmError) as caught:
            film.build_timeline(self.order_dir, self.settings)
        self.assertIn("not whole yet", str(caught.exception))

    def test_an_order_without_photos_or_without_narration_is_refused(self):
        shutil.rmtree(os.path.join(self.order_dir, "photos"))
        with self.assertRaises(film.FilmError) as caught:
            film.build_timeline(self.order_dir, self.settings)
        self.assertIn("photos", str(caught.exception))
        shutil.rmtree(os.path.join(self.order_dir, "audio"))
        with self.assertRaises(film.FilmError) as caught:
            film.build_timeline(self.order_dir, self.settings)
        self.assertIn("no narration yet", str(caught.exception))

    def test_too_many_photos_for_the_length_is_a_warning_not_a_guess(self):
        settings = json.loads(json.dumps(self.settings))
        settings["min_seconds_per_photo"] = 2.5
        timeline = film.build_timeline(self.order_dir, settings)
        self.assertTrue(any("too quick" in warning for warning in timeline["warnings"]))

    def test_a_stand_in_voice_marks_the_film_as_not_for_a_buyer(self):
        timeline = film.build_timeline(self.order_dir, self.settings)
        self.assertIs(timeline["stand_in_voice"], True)
        self.assertTrue(any("STAND-IN" in warning for warning in timeline["warnings"]))
        self.assertTrue(film.output_name(timeline, self.settings, "final").startswith("STAND_IN_"))
        self.assertTrue(film.output_name(timeline, self.settings, "preview").startswith("STAND_IN_"))

    def test_a_stand_in_marker_word_marks_the_preview_and_only_the_preview(self):
        settings = json.loads(json.dumps(self.settings))
        settings["preview_marker"]["file"] = "media/STAND_IN_preview_word.wav"
        passed = {"stand_in_voice": False}
        self.assertTrue(film.output_name(passed, settings, "preview").startswith("STAND_IN_"))
        self.assertFalse(film.output_name(passed, settings, "final").startswith("STAND_IN_"))
        settings["preview_marker"]["file"] = "media/preview_word.wav"
        self.assertFalse(film.output_name(passed, settings, "preview").startswith("STAND_IN_"))

    def test_the_end_card_says_ai_assisted_and_takes_the_name_from_config(self):
        brand = kitconfig.load_config()["brand_name"]
        timeline = film.build_timeline(self.order_dir, self.settings)
        lines = timeline["end_card"]["lines"]
        self.assertEqual(lines[0], "AI-ASSISTED FILM")
        self.assertEqual(lines[1], "MADE BY " + brand.upper())
        self.assertEqual(len(lines), 2, "an unfilled site address must not be printed")
        self.assertNotIn(brand, read("tools", "film.py"))
        self.assertNotIn(brand, read("tools", "film_settings.json"))
        filled = film.end_card_lines(self.settings, {"brand_name": "Made Up", "site_url": "https://example.invalid/x"})
        self.assertEqual(filled, ["AI-ASSISTED FILM", "MADE BY MADE UP", "EXAMPLE.INVALID"])

    def test_a_hindi_name_needs_a_ready_end_card_picture(self):
        with self.assertRaises(film.FilmError) as caught:
            film.build_timeline(self.order_dir, self.settings, config={"brand_name": "यादगार"})
        self.assertIn("end_card_png", str(caught.exception))
        kitpng.Canvas(64, 36, (30, 30, 60, 255)).save(os.path.join(self.order_dir, "end_card_hi.png"))
        self.film_file(end_card_png="end_card_hi.png")
        timeline = film.build_timeline(self.order_dir, self.settings, config={"brand_name": "यादगार"})
        self.assertEqual(timeline["segments"][-1]["kind"], "end_card")
        self.assertTrue(timeline["segments"][-1]["file"].endswith("end_card_hi.png"))
        with open(os.path.join(self.order_dir, "end_card_hi.png"), "w", encoding="utf-8") as handle:
            handle.write("not a picture")
        with self.assertRaises(film.FilmError):
            film.build_timeline(self.order_dir, self.settings)

    def test_a_final_film_that_differs_from_the_last_preview_is_pointed_out(self):
        timeline = film.build_timeline(self.order_dir, self.settings)
        self.assertEqual(film.notes_for("preview", [], timeline), [])
        self.assertIn("No preview", film.notes_for("final", [], timeline)[0])
        same = [{"kind": "preview", "timeline_id": timeline["id"]}]
        self.assertEqual(film.notes_for("final", same, timeline), [])
        other = [{"kind": "preview", "timeline_id": "0000"}]
        self.assertIn("not the same as the last preview", film.notes_for("final", other, timeline)[0])

    def test_plan_prints_the_timeline_and_makes_nothing(self):
        path, _ = test_settings(self.base)
        code, out, err = run_cli(["plan", self.order_dir, "--settings", path])
        self.assertEqual(code, 0, err)
        self.assertIn("one timeline", out)
        self.assertIn("narration (AI voice)", out)
        self.assertIn('"AI-assisted" line', out)
        self.assertIn("WARNING: The narration was made with a STAND-IN voice", out)
        self.assertFalse(os.path.exists(film.renders_dir_for(self.order_dir)))

    def test_wrong_use_exits_with_2(self):
        code, out, err = run_cli(["preview", os.path.join(self.base, "nowhere")])
        self.assertEqual(code, 2)
        self.assertIn("film:", err)
        self.assertEqual(run_cli([])[0], 2)
        self.assertEqual(run_cli(["timing", "--seconds", "5"])[0], 2)


# ---------------------------------------------------------------------------
# The two renders (made once in setUpModule)
# ---------------------------------------------------------------------------
class RenderedFilms(unittest.TestCase):
    def setUp(self):
        need_ffmpeg(self)
        self.settings = MADE["settings"]
        self.timeline = MADE["timeline"]
        self.shape = film.band_geometry(self.settings, 320, 180)
        line = film.ai_line_picture(self.settings, 180)
        margin = int(round(180 * self.settings["ai_line"]["margin_share"]))
        self.line_box = (320 - margin - line.width, 180 - margin - line.height, 320 - margin, 180 - margin)
        self.line_picture = line

    def test_both_commands_ran_and_said_what_they_made(self):
        for key, word in (("preview_cli", "Preview made:"), ("final_cli", "Final film made:")):
            code, out, err = MADE[key]
            self.assertEqual(code, 0, err)
            self.assertIn(word, out)
            self.assertIn("STAND-IN VOICE, FOR TESTING ONLY", out)
            self.assertIn('"AI-assisted" line is on screen for the whole film', out)
        self.assertIn("moving PREVIEW band", MADE["preview_cli"][1])
        self.assertIn("only after the money is in the account", MADE["final_cli"][1])
        self.assertNotIn("NOTE:", MADE["final_cli"][1])

    def test_ffprobe_sees_two_films_of_the_same_length_from_one_timeline(self):
        total = self.timeline["total_seconds"]
        self.assertAlmostEqual(total, 0.3 + 0.04 * len(SCRIPT) + 0.3 + (0.8 + 0.6) + 1.0, delta=0.05)
        for kind, channels in (("preview", 1), ("final", 2)):
            facts = MADE[kind + "_facts"]
            picture, sound = kitmedia.stream_of(facts, "video"), kitmedia.stream_of(facts, "audio")
            with self.subTest(kind):
                self.assertAlmostEqual(facts["duration"], total, delta=0.15)
                self.assertEqual((picture["codec"], picture["width"], picture["height"]), ("h264", 320, 180))
                self.assertEqual(picture["pix_fmt"], "yuv420p")
                self.assertAlmostEqual(picture["fps"], 10.0, delta=0.01)
                self.assertEqual((sound["codec"], sound["channels"]), ("aac", channels))
                self.assertTrue(kitmedia.moov_before_mdat(MADE[kind]), "the film must start playing at once")
        self.assertEqual(kitmedia.stream_of(MADE["preview_facts"], "audio")["sample_rate"], 24000)
        self.assertEqual(kitmedia.stream_of(MADE["final_facts"], "audio")["sample_rate"], 48000)
        with open(os.path.join(MADE["out_dir"], "renders.json"), encoding="utf-8") as handle:
            log = json.load(handle)
        self.assertEqual([row["kind"] for row in log], ["preview", "final"])
        self.assertEqual(log[0]["timeline_id"], log[1]["timeline_id"])
        self.assertEqual(log[0]["timeline_id"], self.timeline["id"])
        self.assertTrue(all(row["ai_assisted"] is True and row["stand_in_voice"] is True for row in log))

    def free_rows(self, seconds):
        """Rows of the frame well clear of every band and of the AI line."""
        bands = film.band_rows(self.shape, 180, seconds)
        return [row for row in range(4, self.line_box[1] - 4)
                if all(row < top - 4 or row >= bottom + 4 for top, bottom in bands)]

    def band_rows(self, seconds):
        rows = []
        for top, bottom in film.band_rows(self.shape, 180, seconds):
            rows += [row for row in range(int(top) + 4, int(bottom) - 4) if row < self.line_box[1] - 4]
        return rows

    def test_the_final_film_is_clean_and_the_preview_carries_a_moving_band(self):
        seen = []
        for seconds, colour in ((0.4, PHOTO_1), (1.2, PHOTO_2)):
            plain = sum(colour) / 3.0
            final = grab_frame(MADE["final"], seconds)
            preview = grab_frame(MADE["preview"], seconds)
            band, free = self.band_rows(seconds), self.free_rows(seconds)
            self.assertGreater(len(band), 15)
            self.assertGreater(len(free), 40)
            seen.append(tuple(band))
            with self.subTest(seconds=seconds, film="final"):
                for row in range(4, self.line_box[1] - 4):
                    self.assertAlmostEqual(row_brightness(final, row), plain, delta=8,
                                           msg="row %d of the final film is not the plain photo" % row)
            with self.subTest(seconds=seconds, film="preview"):
                for row in free:
                    self.assertAlmostEqual(row_brightness(preview, row), plain, delta=10,
                                           msg="row %d should be clear of the band" % row)
                for row in band:
                    # Under the band the photo shows through, darker. Where the word PREVIEW
                    # crosses the row there are light letters as well.
                    darkest, lightest = row_range(preview, row)
                    self.assertAlmostEqual(darkest, plain * (1 - 0.35), delta=14,
                                           msg="row %d should be under a see-through band" % row)
                lettered = [row for row in band if row_range(preview, row)[1] > plain + 30]
                self.assertGreater(len(lettered), 8, "the band should carry the word PREVIEW")
        self.assertNotEqual(seen[0], seen[1], "the band did not move")

    def test_the_band_is_on_the_end_card_and_the_voice_message_part_too(self):
        card_at = self.timeline["end_card_start"] + 0.5
        for seconds in (3.2, card_at):
            final, preview = grab_frame(MADE["final"], seconds), grab_frame(MADE["preview"], seconds)
            band = self.band_rows(seconds)
            darker = [row for row in band if row_brightness(preview, row, 0, 240) < row_brightness(final, row, 0, 240) - 3
                      or row_brightness(preview, row, 0, 240) > row_brightness(final, row, 0, 240) + 3]
            with self.subTest(seconds=seconds):
                self.assertGreater(len(darker), len(band) * 0.6)

    def bright_share(self, frame):
        left, top, right, bottom = self.line_box
        width, _, data = frame
        bright = 0
        for row in range(top, bottom):
            for col in range(left, right):
                at = 3 * (row * width + col)
                if (data[at] + data[at + 1] + data[at + 2]) / 3.0 > 140:
                    bright += 1
        return bright / float((right - left) * (bottom - top))

    def test_the_ai_assisted_line_is_on_screen_from_start_to_end_in_both(self):
        text_alpha = film._alpha(self.settings["ai_line"]["text_opacity"])
        drawn = sum(1 for row in self.line_picture.rows for at in range(3, len(row), 4) if row[at] == text_alpha)
        expected = drawn / float(self.line_picture.width * self.line_picture.height)
        self.assertGreater(expected, 0.15)
        end = self.timeline["total_seconds"]
        for kind in film.KINDS:
            for seconds in (0.0, 0.4, 1.2, 2.0, 3.2, self.timeline["end_card_start"] + 0.5, end - 0.25):
                with self.subTest(kind=kind, seconds=seconds):
                    share = self.bright_share(grab_frame(MADE[kind], seconds))
                    self.assertGreater(share, expected * 0.5)
                    self.assertLess(share, 0.75)

    def letter_brightness(self, frame):
        """Mean brightness of the frame's pixels that sit under the AI line's letters."""
        left, top = self.line_box[0], self.line_box[1]
        text_alpha = film._alpha(self.settings["ai_line"]["text_opacity"])
        width, _, data = frame
        values = []
        for row_number, row in enumerate(self.line_picture.rows):
            for col in range(self.line_picture.width):
                if row[4 * col + 3] == text_alpha:
                    at = 3 * ((top + row_number) * width + left + col)
                    values.append(sum(data[at:at + 3]) / 3.0)
        return sum(values) / len(values)

    def test_the_preview_band_passes_under_the_ai_assisted_line_not_over_it(self):
        top, bottom = self.line_box[1], self.line_box[3]
        checked = 0
        for seconds in (0.7, 1.7, 2.7):
            crossing = any(start <= top and end >= bottom - 6
                           for start, end in film.band_rows(self.shape, 180, seconds))
            if not crossing:
                continue
            checked += 1
            preview = self.letter_brightness(grab_frame(MADE["preview"], seconds))
            final = self.letter_brightness(grab_frame(MADE["final"], seconds))
            with self.subTest(seconds=seconds):
                self.assertGreater(preview, 220, "the band dims the AI-assisted line in the preview")
                self.assertAlmostEqual(preview, final, delta=20)
        self.assertGreater(checked, 0, "no moment was found at which a band crosses the AI line")

    def test_the_end_card_is_dark_with_light_words_in_the_middle(self):
        frame = grab_frame(MADE["final"], self.timeline["end_card_start"] + 0.5)
        self.assertLess(row_brightness(frame, 10), 40)
        self.assertLess(row_brightness(frame, 150, 0, 200), 40)
        width, _, data = frame
        bright = sum(1 for row in range(50, 130) for col in range(40, 280)
                     if data[3 * (row * width + col)] > 150)
        self.assertGreater(bright, 300)

    def test_a_tall_photo_is_shown_whole_with_a_dark_surround(self):
        # Photo 3 is 120x180: it must fill the height, sit in the middle and not be stretched.
        frame = grab_frame(MADE["final"], 2.1)
        middle = row_brightness(frame, 80, 130, 190)
        side = row_brightness(frame, 80, 5, 60)
        self.assertAlmostEqual(middle, sum((150, 200, 120)) / 3.0, delta=12)
        self.assertLess(side, middle * 0.6)
        self.assertGreater(side, 20, "the surround is a dark blur of the photo, not black")

    def test_the_preview_has_the_soft_marker_and_the_final_has_none(self):
        preview, final = MADE["preview_sound"], MADE["final_sound"]
        self.assertEqual(film.marker_times(self.settings, self.timeline["total_seconds"]), [1.0, 3.0])
        # The made-up narration is one line from 0.3 to about 2.2 seconds. The point at 1.0
        # falls inside it, so that marker waits for the line to end; the one at 3.0 is past it.
        narration = self.timeline["narration"]
        after = round(narration["start"] + narration["seconds"], 3)
        places = film.marker_places(self.settings, self.timeline, 0.6)
        self.assertEqual([place["at"] for place in places], [after, 3.0])
        self.assertEqual(places[0]["where"], "in the silence after the narration ends")
        for start in (after, 3.0):
            with self.subTest(start=start):
                self.assertGreater(tone_level(preview, 880, start + 0.03, 0.24), 0.05)
                self.assertGreater(tone_level(preview, 660, start + 0.33, 0.24), 0.05)
                self.assertLess(tone_level(final, 880, start + 0.03, 0.24), 0.012)
                self.assertLess(tone_level(final, 660, start + 0.33, 0.24), 0.012)
        self.assertLess(tone_level(preview, 880, after + 0.03, 0.24), 0.2, "the marker is soft, not loud")
        self.assertLess(tone_level(preview, 880, 1.0, 0.9), 0.012, "no marker over the narration line")
        self.assertLess(tone_level(preview, 660, 1.0, 0.9), 0.012, "no marker over the narration line")

    def test_a_preview_made_with_the_chime_says_that_the_word_is_not_spoken(self):
        said = 'The marker sound in this preview is a chime, not the spoken word "preview".'
        self.assertIn(said, MADE["preview_cli"][1])
        self.assertIn("tools/film_settings.json (preview_marker.file)", MADE["preview_cli"][1])
        self.assertNotIn(said, MADE["final_cli"][1])
        recorded = json.loads(json.dumps(self.settings))
        recorded["preview_marker"]["file"] = "media/made_up_spoken_preview.wav"
        self.assertIsNone(film.marker_sound_note(recorded))

    def test_the_narration_is_well_above_the_music(self):
        pitch = 220 + int(hashlib.sha256(SCRIPT.encode("utf-8")).hexdigest()[:4], 16) % 220
        for kind in film.KINDS:
            sound = MADE[kind + "_sound"]
            voice_level = tone_level(sound, pitch, 1.0, 0.6)
            music_level = tone_level(sound, 150, 1.0, 0.6)
            with self.subTest(kind):
                self.assertAlmostEqual(voice_level, 0.2, delta=0.04)
                self.assertAlmostEqual(music_level, 0.2 * 0.22, delta=0.015)

    def test_the_buyers_own_voice_message_is_at_the_end_and_unchanged(self):
        message = self.timeline["voice_message"]
        self.assertAlmostEqual(message["start"], 0.3 + 0.04 * len(SCRIPT) + 0.3 + 0.3, delta=0.03)
        self.assertGreater(message["start"], self.timeline["narration"]["start"] + self.timeline["narration"]["seconds"])
        final = MADE["final_sound"]
        inside = tone_level(final, 1200, message["start"] + 0.1, 0.6)
        self.assertAlmostEqual(inside, 0.2, delta=0.02, msg="the recording's own level must not be altered")
        self.assertLess(tone_level(final, 150, message["start"] + 0.1, 0.6), 0.01, "no music under the recording")
        self.assertLess(tone_level(final, 1200, 0.5, 1.5), 0.01, "the recording must not sound earlier")
        self.assertLess(tone_level(final, 1200, self.timeline["end_card_start"] + 0.2, 0.6), 0.01)
        self.assertGreater(tone_level(MADE["preview_sound"], 1200, message["start"] + 0.1, 0.6), 0.15)

    def test_nothing_is_left_in_the_temporary_folder_and_nothing_in_the_repo(self):
        self.assertEqual(MADE["left_behind"], set())
        self.assertTrue(os.path.realpath(MADE["out_dir"]).startswith(os.path.realpath(tempfile.gettempdir())))
        self.assertFalse(os.path.realpath(MADE["out_dir"]).startswith(os.path.realpath(ROOT) + os.sep))
        self.assertEqual(sorted(os.listdir(MADE["out_dir"])),
                         ["STAND_IN_film_1080p.mp4", "STAND_IN_preview_360p.mp4", "renders.json"])

    def test_check_says_what_this_ffmpeg_has(self):
        code, out, err = run_cli(["check"])
        self.assertEqual(code, 0, err)
        self.assertIn("Everything the film maker needs is here", out)
        self.assertIn("PNG pictures", out)


class FinalOnlyForAPaidLead(unittest.TestCase):
    """The clean film is refused for a lead the tracker does not show as paid, unless the
    lead is a family the team knows, or the film is a sample that is nobody's order."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def refused(self, *args, **kwargs):
        with self.assertRaises(film.FilmError) as caught:
            film.final_allowed(*args, **kwargs)
        return str(caught.exception)

    def test_a_stranger_who_has_not_paid_gets_no_clean_film(self):
        book = made_up_tracker(self.folder, leads=3, paid=(2,))
        message = self.refused("3", book)
        self.assertIn("the tracker does not show lead 3 as paid", message)
        self.assertIn("only after the money is in the account", message)
        self.assertIn("python3 tools/tracker.py paid 3", message)
        self.assertIn("send the preview", message)
        self.assertEqual(film.final_allowed("2", book), "paid")

    def test_a_preview_alone_is_not_a_payment(self):
        book = made_up_tracker(self.folder, leads=1)
        ledger = tracker.Tracker(book)
        ledger.photos(1)
        ledger.preview(1)
        ledger.close()
        self.assertIn("does not show lead 1 as paid", self.refused("1", book))

    def test_a_family_the_team_knows_is_allowed_without_a_payment(self):
        book = made_up_tracker(self.folder, leads=2, stranger=False)
        self.assertEqual(film.final_allowed("2", book), "known")

    def test_a_sample_is_allowed_only_when_it_is_nobodys_order(self):
        book = made_up_tracker(self.folder, leads=2)
        self.assertEqual(film.final_allowed("sample-anniversary", book, sample=True), "sample")
        self.assertEqual(film.final_allowed("9", book, sample=True), "sample")
        message = self.refused("2", book, sample=True)
        self.assertIn("does not show lead 2 as paid", message)
        self.assertIn("--sample does not change this", message)

    def test_no_tracker_and_no_such_lead_are_refused_in_plain_words(self):
        missing = os.path.join(self.folder, "no_tracker_here.sqlite")
        for order, book in (("7", missing), ("9", made_up_tracker(self.folder, leads=2)), ("timing", missing)):
            with self.subTest(order=order):
                message = self.refused(order, book)
                self.assertIn("the tracker has no lead %s" % order, message)
                self.assertIn("--db PATH", message)
                self.assertIn("--sample", message)
        self.assertFalse(os.path.exists(missing), "looking a lead up must not create a tracker file")

    def test_looking_a_lead_up_changes_nothing_in_the_tracker(self):
        book = made_up_tracker(self.folder, leads=2, paid=(1,))
        before = read_bytes(book)
        film.final_allowed("1", book)
        self.refused("2", book)
        self.assertEqual(read_bytes(book), before)

    def test_the_command_refuses_before_it_renders_anything(self):
        base, order_dir = make_film_order(self, lead="3", voice_message_hertz=None)
        path, _ = test_settings(base)
        book = made_up_tracker(base, leads=3, paid=(1,))
        out_dir = os.path.join(base, "films")
        code, out, err = run_cli(["final", order_dir, "--settings", path, "--db", book, "--out-dir", out_dir])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("film: the clean film is not made: the tracker does not show lead 3 as paid"))
        self.assertFalse(os.path.exists(out_dir), "nothing may be made for a lead that has not paid")
        code, out, err = run_cli(["final", order_dir, "--settings", path, "--db", book, "--out-dir", out_dir,
                                  "--sample"])
        self.assertEqual(code, 2)
        self.assertIn("--sample does not change this", err)
        self.assertFalse(os.path.exists(out_dir))

    def test_make_takes_the_same_door_as_the_command(self):
        base, order_dir = make_film_order(self, lead="3", voice_message_hertz=None)
        _, settings = test_settings(base)
        book = made_up_tracker(base, leads=3)
        with self.assertRaises(film.FilmError):
            film.make(order_dir, "final", settings, out_dir=os.path.join(base, "films"), tracker_db=book)
        self.assertFalse(os.path.exists(os.path.join(base, "films")))

    def test_the_default_tracker_is_the_one_the_tracker_tool_uses(self):
        self.assertEqual(os.path.realpath(tracker.DEFAULT_DB),
                         os.path.realpath(os.path.join(ROOT, "orders", "tracker.sqlite")))
        source = read("tools/film.py")
        self.assertIn('os.environ.get("KIT_TRACKER_DB") or tracker.DEFAULT_DB', source)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def made_up_narration(texts, names, start=1.0, pause=0.35, per_character=0.07, tail=1.5, card=4.0):
    """A timeline's narration part, by hand: every line said at an even speed, as the stand-in voice does."""
    lines, at = [], start
    for number, text in enumerate(texts, 1):
        seconds = round(len(text) * per_character, 3)
        lines.append({"n": number, "start": round(at, 3), "seconds": seconds, "text": text})
        at += seconds + pause
    end = at - pause
    return {"total_seconds": round(end + tail + card, 3),
            "narration": {"start": start, "seconds": round(end - start, 3), "lines": lines,
                          "pause": pause, "names": list(names)}}


FAMILY_LINES = [
    "Namaste Ramesh ji aur Sunita ji.",
    "Yeh film aapke pachaas saal ki kahani hai.",
    "Saal 1975 mein Jaipur mein shaadi hui thi.",
    "Phir ghar mein aaye Amit aur Neha.",
    "Ghar hamesha hansi se bhara raha.",
    "Aaj poora parivaar aapko pranam karta hai, Ramesh ji.",
    "Sunita ji, aapka pyaar sabse bada tohfa hai.",
    "Hamesha aise hi khush rahiye.",
]
FAMILY_NAMES = ["Ramesh", "Sunita", "Amit", "Neha"]


class MarkerInThePauses(unittest.TestCase):
    """The preview's sound marker goes to the nearest pause between narration lines to each
    20-second point, and never over a name."""

    def setUp(self):
        self.settings = film.load_settings(None)
        self.timeline = made_up_narration(FAMILY_LINES * 3, FAMILY_NAMES)
        self.lines = self.timeline["narration"]["lines"]

    def word_spans(self, word):
        """Where a word is said, worked out here from the text alone (even speed)."""
        spans = []
        for line in self.lines:
            at = line["text"].find(word)
            while at != -1:
                each = line["seconds"] / len(line["text"])
                spans.append((line["start"] + at * each, line["start"] + (at + len(word)) * each))
                at = line["text"].find(word, at + 1)
        return spans

    def test_each_marker_is_centred_in_a_pause_between_two_lines(self):
        places = film.marker_places(self.settings, self.timeline, 0.6)
        self.assertGreaterEqual(len(places), 3)
        pauses = {line["n"]: (line["start"] + line["seconds"], following["start"])
                  for line, following in zip(self.lines, self.lines[1:])}
        for place in places:
            with self.subTest(at=place["at"]):
                self.assertTrue(place["where"].startswith("in the pause after narration line "), place["where"])
                start, end = pauses[int(place["where"].rsplit(" ", 1)[1])]
                self.assertAlmostEqual(place["at"] + 0.3, (start + end) / 2.0, places=2)

    def test_no_marker_is_over_a_name(self):
        for length in (0.4, 0.6, 0.9):
            places = film.marker_places(self.settings, self.timeline, length)
            self.assertTrue(places)
            for place in places:
                for name in FAMILY_NAMES:
                    for start, end in self.word_spans(name):
                        with self.subTest(length=length, at=place["at"], name=name):
                            clear = place["at"] + length <= start - 0.2 or place["at"] >= end + 0.2
                            self.assertTrue(clear, "the marker at %.2f is on or beside %s (%.2f to %.2f)"
                                            % (place["at"], name, start, end))

    def test_a_pause_beside_a_name_is_passed_over_for_the_next_nearest(self):
        texts = ["Yeh kahani pachaas saal purani hai.", "Is ghar ki neev rakhi thi Ramesh ji ne.",
                 "Sunita ji ne ise pyaar se sajaya.", "Hamesha aise hi khush rahiye."]
        # The pause after line 2 is the nearest to the 5-second point. Line 3 opens with a name,
        # which would lie under the marker's edge, so with the names known that pause is not used.
        plain = made_up_narration(texts, [])
        self.assertEqual(film.marker_places(self.settings, plain, 0.6)[0]["where"],
                         "in the pause after narration line 2")
        named = made_up_narration(texts, ["Ramesh", "Sunita"])
        first = film.marker_places(self.settings, named, 0.6)[0]
        self.assertEqual(first["wanted"], 5.0)
        self.assertEqual(first["where"], "in the pause after narration line 1")
        # A name that ends a line closes the pause after it in the same way.
        texts[1] = "Is ghar ki neev rakhi thi unhone hi."
        texts[0] = "Yeh kahani hai hamare pyaare Ramesh."
        named = made_up_narration(texts, ["Ramesh", "Sunita"])
        used = [place["where"] for place in film.marker_places(self.settings, named, 0.6)]
        self.assertNotIn("in the pause after narration line 1", used)
        self.assertNotIn("in the pause after narration line 2", used)

    def test_the_markers_stay_about_20_seconds_apart(self):
        places = film.marker_places(self.settings, self.timeline, 0.6)
        for place in places:
            self.assertLess(abs(place["at"] - place["wanted"]), 5.0)
        self.assertEqual(film.marker_warnings(self.settings, self.timeline, places, 0.6), [])
        self.assertEqual(len(places), len(film.marker_times(self.settings, self.timeline["total_seconds"])))

    def test_a_marker_never_starts_inside_a_line(self):
        for length in (0.2, 0.6, 1.0):
            for place in film.marker_places(self.settings, self.timeline, length):
                middle = place["at"] + length / 2.0
                inside = [line["n"] for line in self.lines
                          if line["start"] < middle < line["start"] + line["seconds"]]
                self.assertEqual(inside, [], "the middle of a marker lies inside line %s" % inside)

    def test_names_in_every_pause_send_the_marker_outside_the_narration(self):
        texts = ["Ramesh ji ko pranam karte hain Sunita", "Sunita ji ko pranam karte hain Ramesh"] * 9
        timeline = made_up_narration(texts, ["Ramesh", "Sunita"])
        narration = timeline["narration"]
        places = film.marker_places(self.settings, timeline, 0.6)
        self.assertGreaterEqual(len(places), 1, "a preview is never left without its sound marker")
        for place in places:
            outside = (place["at"] + 0.6 <= narration["start"] + 0.001
                       or place["at"] >= narration["start"] + narration["seconds"] - 0.001)
            self.assertTrue(outside, place)
        warnings = film.marker_warnings(self.settings, timeline, places, 0.6)
        self.assertTrue(any("no sound marker between" in warning for warning in warnings), warnings)

    def test_a_marker_shorter_than_the_pause_sits_wholly_in_silence(self):
        timeline = made_up_narration(FAMILY_LINES * 3, FAMILY_NAMES, pause=0.8)
        for place in film.marker_places(self.settings, timeline, 0.6):
            for line in timeline["narration"]["lines"]:
                self.assertTrue(place["at"] + 0.6 <= line["start"] + 0.001
                                or place["at"] >= line["start"] + line["seconds"] - 0.001)

    def test_a_long_marker_sound_is_reported(self):
        places = film.marker_places(self.settings, self.timeline, 1.2)
        warnings = film.marker_warnings(self.settings, self.timeline, places, 1.2)
        self.assertTrue(any("Use a shorter marker sound" in warning for warning in warnings), warnings)

    def test_the_marker_sound_track_holds_the_tone_at_those_places_and_nowhere_else(self):
        work = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        timeline = made_up_narration(FAMILY_LINES, FAMILY_NAMES)
        path = film.marker_track(self.settings, timeline, os.path.join(work, "marker.wav"), work, 1)
        sound = kitmedia.wav_frames(path)
        places = film.marker_places(self.settings, timeline, 0.6)
        self.assertTrue(places)
        for place in places:
            self.assertGreater(tone_level(sound, 880, place["at"] + 0.03, 0.24), 0.05)
            self.assertGreater(tone_level(sound, 660, place["at"] + 0.33, 0.24), 0.05)
        for name in FAMILY_NAMES:
            for line in timeline["narration"]["lines"]:
                at = line["text"].find(name)
                if at == -1:
                    continue
                each = line["seconds"] / len(line["text"])
                start = line["start"] + at * each
                for pitch in (880, 660):
                    self.assertLess(tone_level(sound, pitch, start, len(name) * each), 0.012,
                                    "the marker tone sounds while %s is said" % name)

    def test_a_recorded_marker_is_placed_by_its_own_length(self):
        need_ffmpeg(self)
        work = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        recording = os.path.join(work, "made_up_spoken_preview.wav")
        kitmedia.write_wav(recording, kitmedia.tone_frames(0.5, hertz=500.0, level=0.3))
        self.settings["preview_marker"]["file"] = recording
        self.assertAlmostEqual(film.marker_seconds(self.settings), 0.5, places=2)
        timeline = made_up_narration(FAMILY_LINES, FAMILY_NAMES)
        sound = kitmedia.wav_frames(film.marker_track(self.settings, timeline, os.path.join(work, "marker.wav"), work, 1))
        places = film.marker_places(self.settings, timeline, 0.5)
        self.assertTrue(places)
        for place in places:
            self.assertGreater(tone_level(sound, 500, place["at"] + 0.05, 0.4), 0.1)
            self.assertNotEqual(place["where"], "in the pause after narration line 1", "Sunita ji ends that line")
        self.settings["preview_marker"]["file"] = os.path.join(work, "not_there.wav")
        with self.assertRaises(film.FilmError):
            film.marker_seconds(self.settings)

    def test_the_timeline_carries_the_lines_and_names_the_marker_needs(self):
        base, order_dir = make_film_order(self, lead="6", voice_message_hertz=None,
                                          script="Namaste Papa aur Mummy. Yeh film aapke liye hai. Hamesha khush rahiye.")
        with open(os.path.join(order_dir, "script.json"), encoding="utf-8") as handle:
            record = json.load(handle)
        _, settings = test_settings(base)
        timeline = film.build_timeline(order_dir, settings)
        narration = timeline["narration"]
        self.assertEqual([line["n"] for line in narration["lines"]], [1, 2, 3])
        self.assertAlmostEqual(narration["pause"], voice.load_settings()["pause_between_lines_seconds"], places=2)
        last = narration["lines"][-1]
        self.assertAlmostEqual(last["start"] + last["seconds"], narration["start"] + narration["seconds"], places=2)
        self.assertEqual(narration["names"], [])
        people = [{"name": "Ramesh Kumar", "called": "Papa", "in_script": ["Papa"]},
                  {"name": "Sunita Devi", "called": "Mummy", "in_script": ["Mummy"]}]
        self.assertEqual(film.names_in_order(dict(record, names=people), {"names": [{"written": "papa"}]}),
                         ["Ramesh Kumar", "Papa", "Sunita Devi", "Mummy"])
        text = film.timeline_text(timeline, settings)
        self.assertIn("the preview's sound marker", text)
        self.assertIn("in the pause after narration line", text)


class OtherShapesOfOrder(unittest.TestCase):
    """The same code with less in the order: no music, no voice message, a supplied end card."""

    def setUp(self):
        need_ffmpeg(self)
        self.base, self.order_dir = make_film_order(
            self, lead="5", music_hertz=None, voice_message_hertz=None,
            photos=[("100% papa %03d.png", 200, 150, (180, 180, 60))], script="Namaste Papa aur Mummy.")
        _, self.settings = test_settings(self.base)
        for kind in film.KINDS:
            self.settings["renders"][kind].update(width=160, height=90)

    def test_narration_only_with_a_supplied_end_card_renders_both_ways(self):
        card = kitpng.Canvas(160, 90, (20, 60, 160, 255))
        card.save(os.path.join(self.order_dir, "end_card_hi.png"))
        with open(os.path.join(self.order_dir, "film.json"), "w", encoding="utf-8") as handle:
            json.dump({"end_card_png": "end_card_hi.png"}, handle)
        timeline = film.build_timeline(self.order_dir, self.settings)
        self.assertIsNone(timeline["music"])
        self.assertIsNone(timeline["voice_message"])
        made = {}
        for kind in film.KINDS:
            made[kind] = film.render(timeline, kind, self.settings, os.path.join(self.base, kind + ".mp4"), threads=2)
            self.assertAlmostEqual(made[kind]["seconds"], timeline["total_seconds"], delta=0.15)
            self.assertEqual((made[kind]["width"], made[kind]["height"]), (160, 90))
        self.assertEqual(made["preview"]["audio_channels"], 1)
        self.assertEqual(made["final"]["audio_channels"], 2)
        # The supplied card is shown as it is (blue), and the AI line still sits on it.
        frame = grab_frame(made["final"]["file"], timeline["end_card_start"] + 0.5)
        width, _, data = frame
        at = 3 * (30 * width + 40)
        red, green, blue = data[at], data[at + 1], data[at + 2]
        self.assertGreater(blue, red + 60)
        self.assertGreater(blue, green + 40)
        line = film.ai_line_picture(self.settings, 90)
        corner = [row_range(frame, row)[1] for row in range(90 - 2 - line.height, 90 - 2)]
        self.assertGreater(max(corner), 150, "the AI-assisted line must sit on a supplied end card too")

    def test_a_photo_that_is_not_a_picture_is_named_in_plain_words(self):
        with open(os.path.join(self.order_dir, "photos", "broken.jpg"), "w", encoding="utf-8") as handle:
            handle.write("this is not a picture")
        timeline = film.build_timeline(self.order_dir, self.settings)
        with self.assertRaises(film.FilmError) as caught:
            film.render(timeline, "preview", self.settings, os.path.join(self.base, "p.mp4"), threads=2)
        self.assertIn("broken.jpg could not be read", str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.base, "p.mp4")))


if __name__ == "__main__":
    unittest.main()
