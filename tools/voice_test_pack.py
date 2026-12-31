#!/usr/bin/env python3
"""Voice test pack: the coded clips, the playing order and the score sheet for stage 0, item 2.

Standard library only, plus the ffmpeg already on the laptop. AI is used here:
every clip is a computer voice. Read docs/stage0/voice_test_protocol.txt first.

WHAT IT MAKES, in a folder that git ignores
    K_1_hindi.m4a, K_2_hinglish.m4a, K_3_names.m4a   the same three pieces in each voice,
    M_..., T_...                                      all at the same loudness
    play_sheet.txt      which listener hears which code first, for the person who runs it
    score_sheet.csv     one row for each listener, voice and language, order columns filled
    key/KEY_do_not_open.json   which code is which voice. The person who runs the sessions
                        does not open it before all the sheets are in.

USE
    python3 tools/voice_test_pack.py --check
        Read the two scripts and check them. Makes nothing.
    python3 tools/voice_test_pack.py --voices local:hf_alpha,local:hf_beta,local:hm_omega
        Two or three voices, each as provider:voice. One is allowed for round 2.
    Add --round 2 for the second test after a first rejection.

The scripts are in docs/stage0/voice_test_scripts.json. An AI assistant wrote
them. A native Hindi speaker on the team reads them, corrects them, and writes
their name in "read_by_a_native_speaker"; until then the play sheet says so.

EXIT CODES
    0  done    2  the scripts or the command are wrong    5  a voice could not be used
"""

import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
import random
import re
import shutil
import sys
import tempfile

import kitmedia
import voice
import voice_text

ROOT = voice.ROOT
SCRIPTS = os.path.join(ROOT, "docs", "stage0", "voice_test_scripts.json")
SHEET = os.path.join(ROOT, "docs", "stage0", "voice_score_sheet.csv")
CODES = "KMT"
LISTENERS = ("L1", "L2", "L3")
VERDICTS = ("happy / accept / not want", "not want / happy / accept", "accept / not want / happy")
WANTED_LOUDNESS = -18.0        # LUFS: speech that is clear on a phone speaker
PEAK_ROOM = -1.0               # dB kept free above the loudest moment


def load_scripts(path=None):
    """The pieces to say: [(code, language, [(script line, voice line)])], the names, and who read them."""
    try:
        with open(path or SCRIPTS, encoding="utf-8") as handle:
            data = json.load(handle)
        pieces, problems = [], []
        for piece in data["pieces"]:
            record = {"script": piece["script"], "language": piece["language"],
                      "names": [{"in_script": piece["names"]}]}
            lines = voice.split_lines(piece["script"])
            spoken = piece.get("names_voice") or piece["names"]
            reply = {"lines": [{"n": n, "voice": line} for n, line in enumerate(piece["voice"], 1)],
                     "names": [{"written": a, "voice": b} for a, b in zip(piece["names"], spoken)]}
            result = voice_text.check_voice_text(record, lines, voice_text.check_reply_shape(reply))
            problems += ["%s: %s" % (piece["code"], problem) for problem in result["problems"]]
            pieces.append((piece["code"], piece["language"], [(row["text"], row["voice"]) for row in result["lines"]]))
        names = list(data["names_clip"])
        problems += ["names clip: %s: %s" % (name, voice.cannot_read(name)) for name in names if voice.cannot_read(name)]
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise voice.VoiceError("the voice test scripts could not be read: %s" % err)
    if problems:
        raise voice.VoiceError("the voice test scripts have problems:\n  - " + "\n  - ".join(problems))
    return pieces, names, str(data.get("read_by_a_native_speaker") or "").strip()


def play_orders(codes, toss):
    """Who hears what first. Three voices: each is first once. Two: a coin toss for the third listener."""
    if len(codes) == 3:
        return [codes, codes[1:] + codes[:1], codes[2:] + codes[:2]]
    if len(codes) == 2:
        return [codes, codes[::-1], toss.choice([codes, codes[::-1]])]
    return [codes] * 3


def loudness(path):
    """(how loud the clip is in LUFS, its highest peak in dB)."""
    done = kitmedia.run([kitmedia.find_tool("ffmpeg"), "-hide_banner", "-nostdin", "-i", path, "-af",
                         "loudnorm=print_format=json", "-f", "null", "-"], "measuring how loud a clip is", timeout=120)
    found = re.findall(r"\{[^{}]*\}", done.stderr.decode("utf-8", "replace"))
    try:
        values = json.loads(found[-1])
        level, peak = float(values["input_i"]), float(values["input_tp"])
    except (IndexError, ValueError, KeyError):
        raise kitmedia.MediaError("ffmpeg did not say how loud %s is" % os.path.basename(path))
    if level < -70:
        raise kitmedia.MediaError("%s is silent" % os.path.basename(path))
    return level, peak


def even_out(paths):
    """Bring every clip to the same loudness, without letting any of them clip. Returns that loudness."""
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        measured = dict(zip(paths, pool.map(loudness, paths)))
    target = min([WANTED_LOUDNESS] + [level + PEAK_ROOM - peak for level, peak in measured.values()])
    for path, (level, _) in measured.items():
        gain = 10 ** ((target - level) / 20.0)
        kitmedia.write_wav(path, kitmedia.scale_frames(kitmedia.wav_frames(path), gain))
    return target


def make_clips(provider, pieces, names, settings, work, code):
    """The three clips of one voice as WAV files. Returns {file stem: path}."""
    said, out = {}, {}

    def say(text):
        if text not in said:
            said[text] = os.path.join(work, "%s_piece_%03d.wav" % (code, len(said)))
            provider.speak(text, said[text], work)
        return said[text]

    for piece, _, lines in pieces:
        parts = []
        for _, spoken in lines:
            parts += [("file", say(spoken)), ("silence", float(settings["pause_between_lines_seconds"]))]
        out[piece] = os.path.join(work, "%s_%s.wav" % (code, piece))
        kitmedia.join_wavs(parts[:-1], out[piece])
    parts = []
    for name in names:
        parts += [("file", say(name)), ("silence", 2.5)]       # room to stop after each name
    out["3_names"] = os.path.join(work, "%s_3_names.wav" % code)
    kitmedia.join_wavs(parts[:-1], out["3_names"])
    return out


def pack_code(folder):
    """Six letters that belong to the clips in this folder. Another pack, even of the same texts, has another code."""
    digest = hashlib.sha256()
    for name in sorted(name for name in os.listdir(folder) if name.endswith(".m4a")):
        with open(os.path.join(folder, name), "rb") as handle:
            digest.update(name.encode() + hashlib.sha256(handle.read()).digest())
    return digest.hexdigest()[:6]


def score_rows(head, codes_by_listener, languages, names_count, round_number, code_of_pack):
    rows = []
    for index, (listener, order) in enumerate(zip(LISTENERS, codes_by_listener)):
        for position, code in enumerate(order, 1):
            for language in languages:
                row = dict.fromkeys(head, "")
                row.update(round=round_number, pack_code=code_of_pack, listener_code=listener, play_order="-".join(order),
                           verdict_choices_read_in_order=VERDICTS[index], voice_code=code, language=language,
                           position_heard=position, names_played=names_count if language == "hindi" else "")
                rows.append(row)
    return rows


def make_pack(specs, settings, out_dir, round_number=1, scripts=None, toss=None, environ=None, urlopen=None):
    """Make the whole pack. specs: ["provider:voice", ...]. Returns (folder, play orders, seconds per clip)."""
    toss = toss or random.SystemRandom()
    pieces, names, read_by = load_scripts(scripts)
    if not 1 <= len(specs) <= 3 or len(set(specs)) != len(specs):
        raise voice.VoiceError("give two or three different voices (one is allowed for round 2)")
    if len(specs) == 1 and round_number == 1:
        raise voice.VoiceError("round 1 needs two or three voices")
    if os.path.exists(out_dir) and os.listdir(out_dir):
        raise voice.VoiceError("%s already holds a pack. Give another folder with --out: the codes of a pack that "
                               "listeners have heard must not change." % out_dir)
    specs = list(specs)
    toss.shuffle(specs)
    codes = list(CODES[:len(specs)])
    work, key, clips = tempfile.mkdtemp(prefix="kit_voice_test_"), {}, {}
    try:
        for code, spec in zip(codes, specs):
            name, _, wanted = spec.partition(":")
            if not wanted:
                raise voice.VoiceError('"%s" must be provider:voice, for example local:hf_alpha' % spec)
            chosen = dict(settings, providers={**settings["providers"],
                                               name: {**settings["providers"].get(name, {}), "voice": wanted}})
            provider = voice.make_provider(chosen, name, environ=environ, urlopen=urlopen)
            if provider.always_stand_in and name == "mac_say":
                raise voice.VoiceError("mac_say is for testing the tools only and may not be a candidate")
            ok, why = provider.ready()
            if not ok:
                raise voice.ProviderError("the %s voice cannot run here: %s" % (name, why))
            print("Making the clips of one voice (%d of %d)..." % (len(key) + 1, len(specs)), flush=True)
            try:
                for stem, path in make_clips(provider, pieces, names, chosen, work, code).items():
                    clips["%s_%s" % (code, stem)] = path
            finally:
                provider.close()
            key[code] = {"provider": name, "voice": wanted, "what": provider.describe()}
        target = even_out(list(clips.values()))
        draft = os.path.join(work, "pack")
        os.makedirs(os.path.join(draft, "key"))
        seconds = {}
        for stem, path in sorted(clips.items()):
            seconds[stem] = round(kitmedia.wav_seconds(path), 1)
            kitmedia.to_m4a(path, os.path.join(draft, stem + ".m4a"))
        orders = play_orders(codes, toss)
        with open(os.path.join(draft, "key", "KEY_do_not_open.json"), "w", encoding="utf-8") as handle:
            json.dump({"round": round_number, "codes": key, "loudness_lufs": round(target, 1)}, handle,
                      ensure_ascii=False, indent=1)
        with open(SHEET, encoding="utf-8", newline="") as handle:
            head = next(csv.reader(handle))
        with open(os.path.join(draft, "score_sheet.csv"), "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=head)
            writer.writeheader()
            writer.writerows(score_rows(head, orders, [language for _, language, _ in pieces], len(names), round_number,
                                        pack_code(draft)))
        with open(os.path.join(draft, "play_sheet.txt"), "w", encoding="utf-8") as handle:
            handle.write(play_sheet(orders, pieces, names, read_by, round_number, seconds, pack_code(draft)))
        os.makedirs(out_dir, exist_ok=True)
        shutil.copytree(draft, out_dir, dirs_exist_ok=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out_dir, orders, seconds


def play_sheet(orders, pieces, names, read_by, round_number, seconds, code_of_pack):
    lines = ["PLAY SHEET, ROUND %d. Follow docs/stage0/voice_test_protocol.txt word for word." % round_number,
             "Pack code: %s (it goes on every row of the score sheet)." % code_of_pack,
             "All clips are computer voices, and the family in them is made up. Do not open the key folder.", ""]
    if not voice.is_signed(read_by):
        lines += ["NOT READY TO PLAY: no native Hindi speaker has signed for the two scripts yet",
                  "(read_by_a_native_speaker in docs/stage0/voice_test_scripts.json).", ""]
    for listener, order, verdict in zip(LISTENERS, orders, VERDICTS):
        lines.append("%s hears %s. Read the three choices in this order: %s." % (listener, ", then ".join(order), verdict))
        for code in order:
            lines.append("    " + ", ".join("%s (%.0f s)" % (stem + ".m4a", seconds[stem])
                                            for stem in sorted(seconds) if stem.startswith(code + "_")))
    return "\n".join(lines) + "\n\n" + said_text(pieces, names)


def said_text(pieces, names):
    """What the clips say. It ends the play sheet, so a later run can tell if the scripts changed since."""
    lines = ["What the clips say, to check \"was every word clear?\":", ""]
    for code, _, rows in pieces:
        lines += [code] + ["  " + spoken for _, spoken in rows] + [""]
    lines += ["3_names"] + ["  %d. %s" % (n, name) for n, name in enumerate(names, 1)]
    return "\n".join(lines) + "\n"


def main(argv=None, environ=None, urlopen=None):
    parser = argparse.ArgumentParser(description="Make the coded clips, play sheet and score sheet for the voice "
                                                 "test. AI is used: every clip is a computer voice.")
    parser.add_argument("--voices", default="", help="two or three, as provider:voice, with commas between")
    parser.add_argument("--round", type=int, choices=(1, 2), default=1)
    parser.add_argument("--out", default=None, help="folder for the pack (default: orders/voice_test_round_N)")
    parser.add_argument("--check", action="store_true", help="only read and check the two scripts")
    parser.add_argument("--settings", default=None, help="another voice settings file (for tests)")
    args = parser.parse_args(argv)
    try:
        if args.check:
            pieces, names, read_by = load_scripts()
            for code, _, rows in pieces:
                print("%s: %d lines, %d words" % (code, len(rows), sum(voice.count_words(text) for text, _ in rows)))
            print("names clip: %d names" % len(names))
            print("Read by a native speaker: %s" % (read_by or "NOT YET"))
            return voice.EXIT_OK
        specs = [spec.strip() for spec in args.voices.split(",") if spec.strip()]
        out_dir = args.out or os.path.join(ROOT, "orders", "voice_test_round_%d" % args.round)
        folder, orders, seconds = make_pack(specs, voice.load_settings(args.settings), out_dir, args.round,
                                            environ=environ, urlopen=urlopen)
        print("The pack is in %s: %d clips, play_sheet.txt and score_sheet.csv." % (folder, len(seconds)))
        print("Which code is which voice is in key/. Do not open it before all the sheets are in.")
        return voice.EXIT_OK
    except voice.VoiceError as err:
        print("voice_test_pack: %s" % err, file=sys.stderr)
        return voice.EXIT_USAGE
    except (voice.ProviderError, kitmedia.MediaError) as err:
        print("voice_test_pack: %s" % err, file=sys.stderr)
        return voice.EXIT_VOICE


if __name__ == "__main__":
    sys.exit(main())
