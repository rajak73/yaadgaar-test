#!/usr/bin/env python3
"""Voice test run: a page to read the texts, a page to run a session, and the count of the sheets.

Standard library only, plus the ffmpeg already on the laptop. AI is used in
what is played: every clip is a computer voice, and an AI assistant drafted the
texts. This tool judges no voice. It counts what listeners said, by the rule in
docs/stage0/voice_test_protocol.txt. Nothing here sends anything anywhere.

USE, in this order
    python3 tools/voice_test_run.py reader
        Makes orders/voice_test_reader.html. Send it to a native Hindi speaker.
        They correct the two scripts, the names and the card, and sign.
    python3 tools/voice_test_run.py reader-back answer.json
        Puts their answer into docs/stage0/voice_test_scripts.json, after checks.
        On a Mac, copy their message and run: pbpaste | python3 tools/voice_test_run.py reader-back -
    python3 tools/voice_test_run.py session
        Makes session.html in the pack's folder: one page with all the clips in
        it, for the person who runs the three sessions. --practice makes a page
        to rehearse with before the texts are signed; its rows never count.
    python3 tools/voice_test_run.py result
        Reads L1_scores.csv, L2_scores.csv and L3_scores.csv in the pack's
        folder (or the files you name) and applies the rule. Add --open-key to
        see which voice is behind each code; only complete sheets open it.

    Add --round 2 for the second test, or --pack FOLDER for a pack elsewhere.

EXIT CODES
    0  done    2  a file or the command is wrong    4  the sheets are not complete
    5  the sound of a clip could not be read
"""

import argparse
import base64
import csv
import glob
import hashlib
import json
import os
import re
import sys

import kitmedia
import voice
import voice_test_pack as pack

ROOT = voice.ROOT
PAGES = os.path.join(ROOT, "tools", "voice_test_pages")
CARD = ("opening", "sound", "clear", "verdict", "happy", "accept", "not want", "why", "names", "end")
CHOICES = ("happy", "accept", "not want")
HAPPY, ACCEPT, NOT_WANT, HEDGED = SCORED = ("happy", "accept but not happy", "not want", "hedged")
LANGUAGES = ("hindi", "hinglish")
NEEDED = ("session_date", "how_played", "session_run_by", "first_words_word_for_word", "reason_word_for_word", "pick_of_the_set")
AGES = ("under 55", "55 or over")
SIGNED_NOTE = ("Drafted by an AI assistant, then read aloud and corrected by the person who signed below. The family is made up. "
               "'script' is what the words are, 'voice' is what the voice is given, 'card' is what the person who runs a session says.")
EXIT_NOT_COMPLETE = 4


class RunError(Exception):
    """A file or an option is wrong. The message says what to do."""


class NotComplete(Exception):
    """The sheets do not hold a whole test yet."""


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode("utf-8")).hexdigest()[:10]


def load(path=None):
    """(the scripts file as a dict, pieces, names, who read them), all checked."""
    path = path or pack.SCRIPTS
    pieces, names, read_by = pack.load_scripts(path)
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    card = data.get("card") if isinstance(data.get("card"), dict) else {}
    bad = [key for key in CARD if not all(str((card.get(key) or {}).get(language) or "").strip()
                                          for language in ("english", "hinglish"))]
    if bad:
        raise RunError('"card" in %s has no words for: %s' % (os.path.basename(path), ", ".join(bad)))
    return data, pieces, names, read_by


def version(data, pieces, names):
    """Changes whenever a word that is said, by the voice or by the runner, changes."""
    return _hash([[list(row) for _, _, rows in pieces for row in rows], names,
                  [[key, data["card"][key]["hinglish"]] for key in CARD]])


def page(name, data):
    """One page of tools/voice_test_pages with its data put in."""
    with open(os.path.join(PAGES, name), encoding="utf-8") as handle:
        html = handle.read()
    if html.count("/*DATA*/null") != 1:
        raise RunError("%s has lost the place where its data goes" % name)
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return html.replace("/*DATA*/null", text)


def write(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(path + ".part", path)


# ---------------------------------------------------------------------------
# The native speaker's page, and their answer
# ---------------------------------------------------------------------------
def reader_groups(data, pieces, names):
    """What the reader page shows. A box's "at" says where a change goes."""
    groups = []
    for p, (_, language, rows) in enumerate(pieces):
        items = []
        for n, (text, spoken) in enumerate(rows):
            if text == spoken:
                boxes = [{"at": "both|%d|%d" % (p, n), "label": "Line %d" % (n + 1), "text": text}]
            else:
                boxes = [{"at": "text|%d|%d" % (p, n), "label": "Line %d, as the family reads it" % (n + 1), "text": text},
                         {"at": "voice|%d|%d" % (p, n), "label": "The same line, as the voice is given it", "text": spoken}]
            items.append({"boxes": boxes})
        groups.append({"title": "%s script" % language.capitalize(), "items": items,
                       "about": "Where a line is shown twice, the two must say the same words. The voice reads only "
                                "Devanagari, with every number in words. If you change one, change the other."})
    groups.append({"title": "Eight names", "about": "Said one by one. Is each one spelled the usual way?",
                   "items": [{"boxes": [{"at": "name|%d" % n, "label": "Name %d" % (n + 1), "text": name}]}
                             for n, name in enumerate(names)]})
    groups.append({"title": "What the person who runs the test says",
                   "about": "Read aloud to each listener, always in the same words. The three choices finish the "
                            "sentence before them. Do not make one choice sound nicer than another.",
                   "items": [{"meaning": "Meaning: " + data["card"][key]["english"],
                              "boxes": [{"at": "card|" + key, "label": "In Hinglish", "text": data["card"][key]["hinglish"]}]}
                             for key in CARD]})
    return groups


def make_reader(out, scripts=None):
    data, pieces, names, _ = load(scripts)
    write(out, page("reader.html", {"base": version(data, pieces, names), "groups": reader_groups(data, pieces, names)}))
    return out


DANDA = re.compile(r"\s*\|+")
ENDING = re.compile(r"[.!?\u0964:]+[\"')\]\u201d\u2019]*$")


def keep_ending(new, old):
    """A corrected line that lost its full stop gets the old one back: the stop is what ends a line for the voice.
    A line that ends in a comma was joined to the next one, so it gets none. "|" is how many people type the danda."""
    if voice.is_devanagari(new):
        new = DANDA.sub("\u0964", new)
    if re.search(r"[,;]$", new):
        return new
    end = ENDING.search(old)
    return new if ENDING.search(new) or not end else new + end.group(0)


def fit_lines(rows, min_words):
    """The [script text, voice text] rows cut the way the voice step cuts the script, or RunError.
    A reader may split a long sentence in two, or join two; both sides must do the same."""
    parts = []
    for text, spoken in rows:
        texts, voices = voice.split_lines(text, 1), voice.split_lines(spoken, 1)
        parts += list(zip(texts, voices)) if len(texts) == len(voices) else [(text, spoken)]
    out, left = [], parts
    for line in voice.split_lines(" ".join(text for text, _ in parts), min_words):
        for size in range(1, len(left) + 1):
            if " ".join(text for text, _ in left[:size]) == line:
                out.append([line, " ".join(spoken for _, spoken in left[:size])])
                left = left[size:]
                break
        else:
            raise RunError("nothing was changed: \"%s\" is not cut into the same sentences in the script and in the voice's text. "
                           "Ask the reader about this line." % line)
    return out


def take_answer(text, scripts=None):
    """Put a reader's answer into the scripts file. Returns (what changed, their notes, True if a clip must be made again)."""
    path = scripts or pack.SCRIPTS
    data, pieces, names, _ = load(path)
    found = re.search(r"\{.*\}", str(text), re.S)
    try:
        answer = json.loads(found.group(0) if found else "")
        name, changes, notes = answer["name"], answer["changes"], str(answer.get("notes") or "").strip()
        changes = [(str(at), " ".join(str(new).split())) for at, new in changes]
        if answer["kit"] != "voice-test-reader":
            raise ValueError("it is not from the reader page")
    except (ValueError, KeyError, TypeError) as err:
        raise RunError("this is not a whole answer from the reader page (%s). Ask for the text again." % err)
    if answer.get("base") != version(data, pieces, names):
        raise RunError("this answer is for another version of the texts, so its corrections may not fit. "
                       "Make the reader page again and send that one.")
    if not voice.is_signed(name):
        raise RunError("the answer is not signed with a name or initials")
    known = {box["at"]: box["text"] for group in reader_groups(data, pieces, names)
             for item in group["items"] for box in item["boxes"]}
    rows = [[list(row) for row in lines] for _, _, lines in pieces]
    told, clips = [], False
    for at, new in changes:
        if at not in known or not new:
            raise RunError("the answer changes something this kit does not have: %s" % at)
        kind, *place = at.split("|")
        if kind == "card":
            data["card"][place[0]]["hinglish"] = new
        elif kind == "name":
            data["names_clip"][int(place[0])] = new
        else:
            row = rows[int(place[0])][int(place[1])]
            new = keep_ending(new, row[1 if kind == "voice" else 0])
            if kind != "voice":
                row[0] = new
            if kind != "text":
                row[1] = new
        clips = clips or kind in ("both", "voice", "name")
        told.append((at, known[at], new))
    for piece, lines in zip(data["pieces"], rows):
        lines = fit_lines(lines, voice.load_settings()["min_words_per_line"])
        piece["script"], piece["voice"] = " ".join(row[0] for row in lines), [row[1] for row in lines]
    data["read_by_a_native_speaker"], data["_note"] = " ".join(name.split()), SIGNED_NOTE
    draft = path + ".check"
    try:
        with open(draft, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
        try:
            load(draft)
        except voice.VoiceError as err:
            raise RunError("nothing was changed, because with these corrections %s\nAsk the reader about these lines." % err)
        os.replace(draft, path)
    finally:
        if os.path.exists(draft):
            os.remove(draft)
    return told, notes, clips


# ---------------------------------------------------------------------------
# The session page
# ---------------------------------------------------------------------------
def read_csv(path):
    """The rows of a score sheet. Some spreadsheets write ; or a tab between the cells: that is read too."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            first = handle.readline()
            handle.seek(0)
            rows = csv.DictReader(handle, delimiter=max(",;\t", key=first.count))
            if not {"listener_code", "voice_code", "language", "round", "play_order"} <= set(rows.fieldnames or ()):
                raise RunError("%s is not a score sheet: its first line does not name the columns" % path)
            return list(rows)
    except UnicodeDecodeError:
        raise RunError("%s is not saved as UTF-8, so its Hindi cannot be read. In Excel choose \"CSV UTF-8\" and save it again." % path)
    except (OSError, csv.Error) as err:
        raise RunError("%s could not be read: %s" % (path, err))


def pack_orders(folder):
    """[(listener, [codes in the order heard], [choices in the order read])] from the pack's own sheet, which must be whole."""
    listeners, there = {}, []
    for row in map(tidy, read_csv(os.path.join(folder, "score_sheet.csv"))):
        listeners[row["listener_code"]] = (row["play_order"].split("-"),
                                           [part.strip() for part in row.get("verdict_choices_read_in_order", "").split("/")])
        there.append((row["listener_code"], row["voice_code"], row["language"]))
    codes = {code for order, _ in listeners.values() for code in order}
    if (tuple(listeners) != pack.LISTENERS or any(sorted(choices) != sorted(CHOICES) for _, choices in listeners.values())
            or sorted(there) != sorted((listener, code, language) for listener in pack.LISTENERS for code in codes for language in LANGUAGES)):
        raise RunError("score_sheet.csv in %s is not the whole sheet the pack tool made: a row is missing or changed" % folder)
    return [(listener, order, choices) for listener, (order, choices) in listeners.items()]


def same_words(folder, pieces, names):
    """True if the clips of this pack say what the scripts file says now."""
    try:
        with open(os.path.join(folder, "play_sheet.txt"), encoding="utf-8") as handle:
            return handle.read().endswith(pack.said_text(pieces, names))
    except OSError as err:
        raise RunError("there is no voice test pack in %s (%s). Make one with tools/voice_test_pack.py." % (folder, err))


def name_times(path, count):
    """[start, stop] of each name in a names clip, from the pauses between them, or None if they cannot be told apart."""
    done = kitmedia.run([kitmedia.find_tool("ffmpeg"), "-hide_banner", "-nostdin", "-i", path, "-af",
                         "silencedetect=noise=-45dB:d=1.5", "-f", "null", "-"], "finding the pauses", timeout=120)
    text = done.stderr.decode("utf-8", "replace")
    pauses = list(zip([float(value) for value in re.findall(r"silence_start: (-?[\d.]+)", text)],
                      [float(value) for value in re.findall(r"silence_end: ([\d.]+)", text)]))
    whole = kitmedia.probe(path)["duration"]
    pauses = [(start, end) for start, end in pauses if start > 0.1 and end < whole - 0.1]
    if len(pauses) != count - 1:
        return None
    starts = [0.0] + [max(0.0, end - 0.15) for _, end in pauses]
    stops = [start + 0.4 for start, _ in pauses] + [whole + 1]
    return [[round(start, 2), round(stop, 2)] for start, stop in zip(starts, stops)]


def make_session(folder, practice=False, scripts=None):
    data, pieces, names, read_by = load(scripts)
    if not same_words(folder, pieces, names):
        raise RunError("the clips in %s say other words than voice_test_scripts.json does now. Make the pack again "
                       "(tools/voice_test_pack.py). If nobody has heard the old one, delete its folder first." % folder)
    if not voice.is_signed(read_by) and not practice:
        raise RunError("no native Hindi speaker has signed the texts yet. Send them the reader page "
                       "(python3 tools/voice_test_run.py reader). To rehearse until then, add --practice.")
    orders = pack_orders(folder)
    codes = sorted({code for _, order, _ in orders for code in order})
    clips = {}
    for code in codes:
        for stem in [piece for piece, _, _ in pieces] + ["3_names"]:
            try:
                with open(os.path.join(folder, "%s_%s.m4a" % (code, stem)), "rb") as handle:
                    clips["%s_%s" % (code, stem)] = base64.b64encode(handle.read()).decode("ascii")
            except OSError as err:
                raise RunError("a clip of the pack is missing: %s" % err)
    with open(pack.SHEET, encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle))
    said = {"base": _hash([version(data, pieces, names), orders]), "pack": pack.pack_code(folder),
            "round": pack_round(folder), "practice": bool(practice),
            "listeners": [{"listener": listener, "order": order, "verdicts": choices} for listener, order, choices in orders],
            "pieces": [{"code": code, "language": language, "lines": [spoken for _, spoken in rows]}
                       for code, language, rows in pieces],
            "names": names, "card": {key: data["card"][key] for key in CARD}, "header": header, "clips": clips,
            "name_times": {code: name_times(os.path.join(folder, code + "_3_names.m4a"), len(names)) for code in codes}}
    out = os.path.join(folder, "session_PRACTICE.html" if practice else "session.html")
    write(out, page("session.html", said))
    return out


def pack_round(folder):
    return int(read_csv(os.path.join(folder, "score_sheet.csv"))[0]["round"])


# ---------------------------------------------------------------------------
# The count
# ---------------------------------------------------------------------------
def read_sheets(folder, files=()):
    """Every filled row of the three listeners, checked. Raises NotComplete with all that is missing."""
    if not files:
        files = [path for path in sorted(glob.glob(os.path.join(folder, "L[123]_scores*.csv"))) if "PRACTICE" not in path]
        for listener in pack.LISTENERS:
            mine = [os.path.basename(path) for path in files if os.path.basename(path).startswith(listener)]
            if len(mine) > 1:
                raise NotComplete("there are %d sheets of %s: %s. Keep only the newest one in the folder."
                                  % (len(mine), listener, ", ".join(mine)))
    if not files:
        raise NotComplete("there is no L1_scores.csv, L2_scores.csv or L3_scores.csv in %s yet" % folder)
    pack_orders(folder)                                     # refuses a sheet with rows missing
    empty = map(tidy, read_csv(os.path.join(folder, "score_sheet.csv")))
    wanted = {(row["listener_code"], row["voice_code"], row["language"]): row for row in empty}
    rows, problems = {}, []
    for path in files:
        for row in map(tidy, read_csv(path)):
            if not any(row.values()):
                continue
            key = tuple(str(row.get(name) or "").strip() for name in ("listener_code", "voice_code", "language"))
            who = "%s, voice %s, %s" % key
            if key not in wanted:
                problems.append("%s: this pack has no such row (%s)" % (who, os.path.basename(path)))
                continue
            if key in rows:
                problems.append("%s: it is there twice" % who)
                continue
            rows[key] = row
            if row.get("runner_notes", "").upper().startswith("PRACTICE"):
                problems.append("%s: a practice row does not count" % who)
            for name in ("round", "pack_code", "play_order", "verdict_choices_read_in_order"):
                if row.get(name) != wanted[key][name]:
                    problems.append("%s: %s is \"%s\", but this pack says \"%s\"" % (who, name, row.get(name), wanted[key][name]))
            if row.get("verdict") not in SCORED:
                problems.append("%s: the verdict must be one of: %s" % (who, " / ".join(SCORED)))
            elif row.get("reject") != ("yes" if row["verdict"] == NOT_WANT else "no"):
                problems.append("%s: reject must be yes only for the verdict \"%s\", else no" % (who, NOT_WANT))
            if row.get("first_language_hindi") != "yes":
                problems.append("%s: first_language_hindi must be yes; it says \"%s\"" % (who, row.get("first_language_hindi")))
            if row.get("runner_knew_the_codes") != "no":
                problems.append("%s: runner_knew_the_codes must be no; it says \"%s\"" % (who, row.get("runner_knew_the_codes")))
            empty_now = [name for name in NEEDED if not row.get(name)]
            if key[2] == "hindi" and not all(str(row.get(name)).isdigit() for name in ("names_played", "names_said_back_right")):
                empty_now.append("names_played and names_said_back_right (numbers)")
            if empty_now:
                problems.append("%s: nothing is written under %s" % (who, ", ".join(empty_now)))
            if row.get("age_band") not in AGES:
                problems.append("%s: age_band must be one of: %s" % (who, " / ".join(AGES)))
    missing = ["%s, voice %s, %s: no row yet" % key for key in wanted if key not in rows]
    if not problems and not missing and not any(row["age_band"] == AGES[1] for row in rows.values()):
        problems.append("one of the three listeners must be 55 or over")
    for listener in pack.LISTENERS:
        if len({row["age_band"] for key, row in rows.items() if key[0] == listener}) > 1:
            problems.append("%s: the age is not the same in every row" % listener)
    if problems or missing:
        raise NotComplete("the sheets do not make a whole test yet:\n  - " + "\n  - ".join(list(dict.fromkeys(problems)) + missing))
    return [rows[key] for key in wanted]


def tidy(row):
    """One row with what a spreadsheet or a person's hand changes put right: spaces, capitals, "8.0", an empty reject."""
    row = {name: " ".join(str(value or "").split()) for name, value in row.items() if name}
    for name in ("verdict", "reject", "first_language_hindi", "runner_knew_the_codes", "age_band", "language"):
        row[name] = row.get(name, "").casefold()
    for name in ("listener_code", "voice_code", "play_order"):
        row[name] = row.get(name, "").upper()
    row["verdict"] = {"accept": ACCEPT, "not want this voice": NOT_WANT}.get(row["verdict"], row["verdict"])
    if row["verdict"] in SCORED and not row["reject"]:
        row["reject"] = "yes" if row["verdict"] == NOT_WANT else "no"
    for name in ("round", "names_played", "names_said_back_right"):
        row[name] = re.sub(r"^(\d+)[.,]0+$", r"\1", row.get(name, ""))
    return row


def count(rows):
    """{(code, language): {"reject": n, "happy": n, "accept": n, "hedged": n, "fails": bool}}"""
    table = {}
    for row in rows:
        cell = table.setdefault((row["voice_code"], row["language"]), {"reject": 0, "happy": 0, "accept": 0, "hedged": 0})
        cell[{HAPPY: "happy", ACCEPT: "accept", NOT_WANT: "reject", HEDGED: "hedged"}[row["verdict"]]] += 1
    for cell in table.values():
        cell["fails"] = cell["reject"] >= 2
    return table


def judge(table, round_number):
    """The protocol's rule on the count. Returns ("pass", [best codes]) or ("change", []) or ("stop", [])."""
    codes = [code for code, language in table if language == "hindi" and not table[code, language]["fails"]]
    if not codes:
        return ("change" if round_number == 1 else "stop"), []
    rank = {code: (table[code, "hindi"]["reject"], -table[code, "hindi"]["happy"]) for code in codes}
    return "pass", [code for code in codes if rank[code] == min(rank.values())]


def result_text(rows, round_number):
    table = count(rows)
    codes = list(dict.fromkeys(code for code, _ in table))
    languages = list(dict.fromkeys(language for _, language in table))
    lines = ["VOICE TEST, ROUND %d: three whole sheets." % round_number, "",
             "%-7s%-10s%8s%8s%8s%10s   %s" % ("voice", "language", "happy", "accept", "hedged", "not want", "two or three rejects?")]
    for code in codes:
        for language in languages:
            cell = table[code, language]
            lines.append("%-7s%-10s%8d%8d%8d%10d   %s" % (code, language, cell["happy"], cell["accept"], cell["hedged"], cell["reject"],
                                                          "FAILS in " + language if cell["fails"] else "no"))
    for code in codes:
        said = [row for row in rows if row["voice_code"] == code and row["names_said_back_right"].isdigit()]
        if said:
            wrong = "; ".join(filter(None, (row["names_said_back_wrong"] for row in said)))
            lines.append("Names said back right, voice %s: %d of %d%s" % (
                code, sum(int(row["names_said_back_right"]) for row in said), sum(int(row["names_played"] or 0) for row in said),
                " (wrong: %s)" % wrong if wrong else ""))
    outcome, best = judge(table, round_number)
    lines.append("")
    if outcome == "stop":
        lines.append("RESULT: STOP. Every candidate was rejected in Hindi for the second time. The founders' rule ends the test here.")
        return lines, outcome, best
    if outcome == "change":
        lines.append("RESULT: FIRST REJECTION. Every candidate fails in Hindi. Change the voice once and run round 2, "
                     "with at least one listener over 55.")
        return lines, outcome, best
    if len(best) == 1:
        lines.append("RESULT: THE TEST PASSES. By the rule (fewest rejects, then most \"happy\", in Hindi) the voice is %s." % best[0])
    else:
        lines.append("RESULT: THE TEST PASSES. %s are level on rejects and on \"happy\". The rule then takes the one that "
                     "costs less; a person decides." % " and ".join(best))
    for code in best:
        if table.get((code, "hinglish"), {}).get("fails"):
            others = [other for other in codes if not any(table[other, language]["fails"] for language in languages)]
            lines.append("BUT %s fails in Hinglish, and a language is sold only with a voice that did not fail in it. Either take %s, "
                         "or take Hinglish off the page, the messages and the ads. Do what the day 1 page says."
                         % (code, "a voice that failed in neither (%s)" % ", ".join(others) if others
                            else "another voice (none here passed in both)"))
        if table[code, "hindi"]["accept"] >= 2:
            lines.append("WARNING for the day 10 notes: two or more listeners would accept %s but not be happy with it." % code)
    lines.append("Three people cannot show that buyers will like the voice. This was a hurdle, not proof.")
    return lines, outcome, best


def open_key(folder, rows):
    """Which voice each code is. Called only after read_sheets() found nothing missing. Writes all_sheets.csv."""
    try:
        with open(os.path.join(folder, "key", "KEY_do_not_open.json"), encoding="utf-8") as handle:
            codes = json.load(handle)["codes"]
    except (OSError, ValueError, KeyError) as err:
        raise RunError("the key could not be read: %s" % err)
    out = os.path.join(folder, "all_sheets.csv")
    with open(out + ".part", "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            chosen = codes[row["voice_code"]]
            writer.writerow(dict(row, voice_service_and_voice_id="%s:%s" % (chosen["provider"], chosen["voice"])))
    os.replace(out + ".part", out)
    lines = ["", "THE KEY"] + ["  %s is %s:%s (%s)" % (code, row["provider"], row["voice"], row["what"])
                               for code, row in sorted(codes.items())]
    return lines + ["All rows, with the voice filled in: %s" % out,
                    "To use the voice, a person fills tools/voice_settings.json (README, \"When the local voice has passed\")."]


def main(argv=None, stdin=None):
    parser = argparse.ArgumentParser(description="Run the voice test: the reader page, the session page and the count. "
                                                 "AI is used in what is played: every clip is a computer voice.")
    parser.add_argument("what", choices=("reader", "reader-back", "session", "result"))
    parser.add_argument("files", nargs="*", help="reader-back: the answer file, or -. result: the filled sheets")
    parser.add_argument("--round", type=int, choices=(1, 2), default=1)
    parser.add_argument("--pack", default=None, help="the pack's folder (default: orders/voice_test_round_N)")
    parser.add_argument("--practice", action="store_true", help="session: a page to rehearse with; its rows never count")
    parser.add_argument("--open-key", action="store_true", help="result: say which voice each code is, once all sheets are whole")
    parser.add_argument("--scripts", default=None, help="another scripts file (for tests)")
    parser.add_argument("--out", default=None, help="reader: another file name for the page")
    args = parser.parse_args(argv)
    folder = args.pack or os.path.join(ROOT, "orders", "voice_test_round_%d" % args.round)
    try:
        if args.what in ("reader", "session") and args.files:
            raise RunError("%s takes no file name" % args.what)
        if args.what == "reader":
            out = make_reader(args.out or os.path.join(ROOT, "orders", "voice_test_reader.html"), args.scripts)
            print("Made %s. Send it to a native Hindi speaker; they open it in Chrome." % out)
            print("Their answer goes back in with: python3 tools/voice_test_run.py reader-back FILE")
        elif args.what == "reader-back":
            if len(args.files) != 1:
                raise RunError("name the file with the reader's answer, or - to paste it")
            if args.files[0] == "-":
                source = stdin or sys.stdin
                if source.isatty():
                    raise RunError("a terminal cuts a long text short, so do not paste it here. Save the answer in a file and name "
                                   "the file, or on a Mac copy it and run: pbpaste | python3 tools/voice_test_run.py reader-back -")
                text = source.read()
            else:
                try:
                    with open(args.files[0], encoding="utf-8-sig") as handle:
                        text = handle.read()
                except (OSError, UnicodeDecodeError) as err:
                    raise RunError("the answer could not be read: %s" % err)
            told, notes, clips = take_answer(text, args.scripts)
            print("Signed. %d corrected." % len(told))
            for at, old, new in told:
                print("  %s\n    was: %s\n    now: %s" % (at.replace("|", " "), old, new))
            if notes:
                print("The reader also wrote: %s" % notes)
            if clips:
                print("The voice's words changed: make the pack again (python3 tools/voice_test_pack.py --voices ...). "
                      "If nobody has heard the old pack, delete its folder first.")
        elif args.what == "session":
            out = make_session(folder, args.practice, args.scripts)
            print("Made %s (%.1f MB). Open it in Chrome, on a phone or on this laptop." % (out, os.path.getsize(out) / 1e6))
            if args.practice:
                print("PRACTICE: the rows of this page never count. The person who will run the real sessions should not "
                      "rehearse with these clips: they must not have heard the voices.")
        else:
            rows = read_sheets(folder, args.files)
            lines, _, _ = result_text(rows, pack_round(folder))
            print("\n".join(lines + (open_key(folder, rows) if args.open_key else [])))
        return voice.EXIT_OK
    except NotComplete as err:
        print("voice_test_run: %s" % err, file=sys.stderr)
        return EXIT_NOT_COMPLETE
    except (RunError, voice.VoiceError) as err:
        print("voice_test_run: %s" % err, file=sys.stderr)
        return voice.EXIT_USAGE
    except kitmedia.MediaError as err:
        print("voice_test_run: %s" % err, file=sys.stderr)
        return voice.EXIT_VOICE


if __name__ == "__main__":
    sys.exit(main())
