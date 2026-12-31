"""Voice test pack: the two scripts, codes, play orders, loudness, score sheet. Never the network.

The voices here are generated beeps of different loudness, not voices.
"""

import contextlib
import csv
import io
import json
import os
import random
import shutil
import tempfile
import unittest

from helpers import ROOT, need_ffmpeg, read

import kitmedia
import voice
import voice_test_pack as pack


class Loud(voice.Tone):
    """A beep whose loudness is its "voice", so two made-up voices differ the way real ones do."""

    def speak(self, text, wav_path, work_dir):
        kitmedia.write_wav(wav_path, kitmedia.tone_frames(0.5, hertz=440.0, level=float(self.voice)))


class Scripts(unittest.TestCase):
    def test_the_shipped_scripts_match_their_voice_text(self):
        pieces, names, _ = pack.load_scripts()
        self.assertEqual([(code, language) for code, language, _ in pieces],
                         [("1_hindi", "hindi"), ("2_hinglish", "hinglish")])
        self.assertEqual((len(names), len(set(names))), (8, 8))
        words = [sum(voice.count_words(text) for text, _ in rows) for _, _, rows in pieces]
        self.assertTrue(110 <= words[0] <= 150 and 55 <= words[1] <= 80, words)

    def test_a_correction_in_one_place_only_is_noticed(self):
        data = json.loads(read("docs", "stage0", "voice_test_scripts.json"))
        data["pieces"][0]["script"] = data["pieces"][0]["script"].replace("1983", "1984")
        folder = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = os.path.join(folder, "s.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
        with self.assertRaises(voice.VoiceError) as caught:
            pack.load_scripts(path)
        self.assertIn('"1984" must be said as', str(caught.exception))


class Orders(unittest.TestCase):
    def test_each_of_three_voices_is_first_once(self):
        self.assertEqual(["-".join(order) for order in pack.play_orders(list("KMT"), None)], ["K-M-T", "M-T-K", "T-K-M"])

    def test_two_voices_toss_a_coin_for_the_third_listener(self):
        thirds = set()
        for seed in range(20):
            orders = ["-".join(order) for order in pack.play_orders(list("KM"), random.Random(seed))]
            self.assertEqual(orders[:2], ["K-M", "M-K"])
            thirds.add(orders[2])
        self.assertEqual(thirds, {"K-M", "M-K"})


class ThePack(unittest.TestCase):
    """One pack is made for the whole class; every test only reads it, or makes its own elsewhere."""

    specs = ["tone:0.05", "tone:0.3", "tone:0.6"]

    @classmethod
    def setUpClass(cls):
        need_ffmpeg(cls("test_nine_clips_one_loudness_a_sheet_and_a_closed_key"))
        cls.base = tempfile.mkdtemp(prefix="kit_test_")
        cls.addClassCleanup(shutil.rmtree, cls.base, ignore_errors=True)
        real = voice.PROVIDERS["tone"]
        voice.PROVIDERS["tone"] = Loud
        cls.addClassCleanup(voice.PROVIDERS.__setitem__, "tone", real)
        cls.out = os.path.join(cls.base, "round")
        cls.made = cls.make(cls.specs, cls.out, toss=random.Random(3))

    @staticmethod
    def make(specs, out, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return pack.make_pack(specs, voice.load_settings(), out, **kwargs)

    def test_nine_clips_one_loudness_a_sheet_and_a_closed_key(self):
        _, orders, seconds = self.made
        self.assertEqual(["-".join(order) for order in orders], ["K-M-T", "M-T-K", "T-K-M"])
        self.assertEqual(sorted(seconds), sorted("%s_%s" % (code, stem) for code in "KMT"
                                                 for stem in ("1_hindi", "2_hinglish", "3_names")))
        levels = [pack.loudness(os.path.join(self.out, stem + ".m4a"))[0] for stem in seconds]
        self.assertLess(max(levels) - min(levels), 1.0, levels)
        with open(os.path.join(self.out, "key", "KEY_do_not_open.json"), encoding="utf-8") as handle:
            key = json.load(handle)
        self.assertEqual(sorted("tone:" + row["voice"] for row in key["codes"].values()), sorted(self.specs))
        for name in ("play_sheet.txt", "score_sheet.csv"):
            with open(os.path.join(self.out, name), encoding="utf-8") as handle:
                text = handle.read()
            for told in ("tone", "0.05", "0.3", "0.6"):
                self.assertNotIn(told, text.replace("(0.", ""), "%s gives a voice away" % name)
        with open(os.path.join(self.out, "score_sheet.csv"), encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        with open(os.path.join(ROOT, "docs", "stage0", "voice_score_sheet.csv"), encoding="utf-8", newline="") as handle:
            self.assertEqual(list(rows[0]), next(csv.reader(handle)))
        self.assertEqual(len(rows), 3 * 3 * 2)
        self.assertEqual({row["listener_code"]: row["voice_code"] for row in rows if row["position_heard"] == "1"},
                         {"L1": "K", "L2": "M", "L3": "T"})
        self.assertEqual({row["pack_code"] for row in rows}, {pack.pack_code(self.out)})
        self.assertRegex(rows[0]["pack_code"], "^[0-9a-f]{6}$")
        self.assertTrue(all(row["verdict"] == row["reject"] == row["voice_service_and_voice_id"] == "" for row in rows))

    def test_the_play_sheet_says_when_no_native_speaker_has_signed(self):
        with open(os.path.join(self.out, "play_sheet.txt"), encoding="utf-8") as handle:
            self.assertEqual("NOT READY TO PLAY" in handle.read(), not voice.is_signed(pack.load_scripts()[2]))

    def test_a_pack_is_never_written_over(self):
        key = os.path.join(self.out, "key", "KEY_do_not_open.json")
        before = read(key)
        with self.assertRaises(voice.VoiceError) as caught:
            self.make(self.specs, self.out)
        self.assertIn("must not change", str(caught.exception))
        self.assertEqual(read(key), before)

    def test_wrong_candidates_are_refused(self):
        other = os.path.join(self.base, "other")
        for specs in (["tone:0.1"], ["tone:0.1", "tone:0.1"], ["tone:0.1", "tone:0.2", "tone:0.3", "tone:0.4"],
                      ["tone", "tone:0.2"], ["mac_say:Lekha", "tone:0.2"], ["robot:x", "tone:0.2"]):
            with self.assertRaises(voice.VoiceError, msg=str(specs)):
                self.make(specs, other)
            self.assertFalse(os.path.exists(other))

    def test_round_two_may_have_one_voice(self):
        _, orders, seconds = self.make(["tone:0.1"], os.path.join(self.base, "round_2"), round_number=2)
        self.assertEqual((orders, len(seconds)), ([["K"]] * 3, 3))


if __name__ == "__main__":
    unittest.main()
