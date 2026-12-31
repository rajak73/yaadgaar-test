#!/usr/bin/env python3
"""Order form: the words of a chat, put into a plain text file, become order.json.

Standard library only. It uses no AI and sends nothing. tools/next_step.py makes
the form (new) and reads it again every time it looks at the order.

A form is orders/<lead>/form.txt. A person fills it in a text editor, because a
terminal cuts a long answer short. The form is the paper; order.json is what the
other tools read. Change the form, not order.json.
"""

import hashlib
import json
import os
import re

import fill_pack
import script_writer
import voice

NAME = "form.txt"
QUESTIONS = {"anniversary": "02A", "birthday": "02B", "retirement": "02C", "wedding": "02D"}
ORDER, ANSWERS, PEOPLE, NAME_ORDER, WISHES = PARTS = ("ORDER", "ANSWERS", "PEOPLE", "NAME ORDER", "WISHES")
FIELDS = ("name", "relation", "called", "address", "say_as", "called_say_as", "address_say_as", "died")
DEVANAGARI_FIELDS = ("name", "called", "address")
EMPTY_PEOPLE = 6


def questions_for(occasion, language):
    """The question set the family got, from the message pack, one question a line."""
    message = fill_pack.find_message(fill_pack.load_pack(), QUESTIONS[occasion])
    return [line.split(". ", 1)[1].strip() for line in message["text"][language].split("\n") if line[:1].isdigit()]


def blank(lead, occasion, language, seconds, consent):
    """An empty form for one order, with the questions the family was sent."""
    names = ("in Devanagari letters" if language == "hindi" else "in English letters, the way the script should write it")
    lines = ["#: ORDER FORM, lead %s. Fill it in, save it, then run: python3 tools/next_step.py %s" % (lead, lead),
             "#: Lines that start with #: are help. Use the words of the chat and add nothing from memory.",
             "#: Leave a line empty if nobody said it.", "",
             "== %s ==" % ORDER, "occasion: %s" % occasion, "language: %s" % language, "seconds: %s" % seconds,
             "consent: %s" % consent, "",
             "== %s ==" % ANSWERS, "#: Write each answer after its A: and, if it is long, on the lines below it.", ""]
    for question in questions_for(occasion, language):
        lines += ["Q: " + question, "A: ", ""]
    lines += ["== %s ==" % PEOPLE,
              "#: One block for each person the film names. Leave the blocks you do not need, or copy one for more people.",
              "#: name: %s" % names,
              "#: relation: who they are to the person ordering (Papa, Mummy, beti)",
              "#: called: what the family calls them, if it is another word",
              "#: address: how the narrator must name them (for example %s)" % ("शर्मा जी" if language == "hindi" else "Sharma ji"),
              "#: say_as: say-it-like-this, from the voice note (for example ra-MESH GUP-taa)",
              "#: Keep a person's lines together, with an empty line only between two people.",
              "#: died: yes or no. After yes, the film shows a still photo only and never makes them speak.", ""]
    for _ in range(EMPTY_PEOPLE):
        lines += [field + ": " for field in ("name", "relation", "called", "address", "say_as", "died")] + [""]
    lines += ["== %s ==" % NAME_ORDER, "#: Only if the family said in which order to name people: one name a line, as above.", "", "",
              "== %s ==" % WISHES, "#: Anything else they asked for, in their words. An empty line between two wishes.", "", ""]
    return "\n".join(lines)


def every_question():
    return [question for occasion in QUESTIONS for language in script_writer.LANGUAGES for question in questions_for(occasion, language)]


def read(text):
    """(the order as the script writer wants it, [what is wrong, each with its line number])."""
    raw, wrong = {"answers": [], "people": [], "name_order": [], "requests": []}, []
    people, part, answering, known, empty = [], "", False, every_question(), True

    def bad(number, what):
        wrong.append("line %d: %s" % (number, what))

    for number, line in enumerate(text.splitlines(), 1):
        line, after_empty = " ".join(line.split()), empty
        empty = not line or line.startswith("#:")
        if empty:
            continue
        head = re.fullmatch(r"== ?(.+?) ?==", line)
        if head:
            part, empty = head.group(1).upper(), True
            if part not in PARTS:
                bad(number, 'there is no part "%s". The parts are: %s' % (head.group(1), ", ".join(PARTS)))
            continue
        key, colon, value = line.partition(":")
        key, value = key.strip().lower().replace(" ", "_"), value.strip()
        if part == ORDER:
            if not colon or key not in ("occasion", "language", "seconds", "consent"):
                bad(number, '"%s" does not belong under %s' % (line[:40], ORDER))
                continue
            raw["consent_reply" if key == "consent" else key] = int(value) if key == "seconds" and value.isdecimal() else value.lower()
        elif part == ANSWERS:
            if colon and key == "q":
                raw["answers"].append({"question": value, "answer": "", "line": number})
                answering = False
                if value not in known and any(value.startswith(question) for question in known):
                    bad(number, "the answer is on the question's line. Write it after A:")
            elif colon and key == "a" and raw["answers"] and not answering:
                raw["answers"][-1]["answer"], answering = value, True
            elif answering:
                raw["answers"][-1]["answer"] = (raw["answers"][-1]["answer"] + " " + line).strip()
            else:
                bad(number, "this text is not after an A:, so it would be lost")
        elif part == PEOPLE:
            if not colon or key not in FIELDS:
                bad(number, '"%s" has none of these in front: %s' % (line[:40], ", ".join(FIELDS)))
            elif key == "name":
                people.append({"line": number, "name": value})
            elif not people or (after_empty and value):
                bad(number, "a person's block starts with name: and has no empty line in it")
            elif after_empty:
                empty = True                                # an unused line of the empty form
            elif key in people[-1]:
                bad(number, "%s: is there twice for this person. Every person's block starts with name:" % key)
            else:
                people[-1][key] = value
        elif part == NAME_ORDER:
            raw["name_order"].append(re.sub(r"^\d+[.)] ?", "", line))
        elif part == WISHES:
            if after_empty or not raw["requests"]:
                raw["requests"].append(line)
            else:
                raw["requests"][-1] += " " + line
        else:
            bad(number, "this text is above the first part, so it would be lost")
    for item in raw["answers"]:
        number = item.pop("line")
        if item["question"] and not item["answer"] and item["question"] not in known and not any(
                item["question"].startswith(question) for question in known):
            bad(number, "this is not one of the questions, and nothing is after its A:. Was the answer written on the question's line?")
    for person in people:
        number, died = person.pop("line"), person.pop("died", "").lower()
        if not person["name"]:
            if died or any(person.values()):
                bad(number, "this person has no name")
            continue
        if died not in ("yes", "no"):
            bad(number, "%s: write yes or no after died:" % person["name"])
        if raw.get("language") == "hindi":
            for field in DEVANAGARI_FIELDS:
                if person.get(field) and not voice.is_devanagari(person[field]):
                    bad(number, '%s: "%s" must be in Devanagari letters for a Hindi film' % (field, person[field]))
        raw["people"].append(dict(person, deceased=died != "no"))
    if not wrong:
        try:
            script_writer.clean_order(raw)                  # the same checks the script writer makes
        except script_writer.OrderError as err:
            wrong = [line.strip()[2:] for line in str(err).split("\n")[1:]] or [str(err)]
    return raw, wrong


def _mark(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _own_mark(data):
    """A mark of order.json without the mark itself: it shows a change made by hand."""
    return _mark(json.dumps({key: value for key, value in data.items() if key != "_mark"}, sort_keys=True))


BY_HAND = "order.json was changed by hand, and the form does not say the same. The tools read order.json. Put the change into the form too."
WRITTEN = "order.json was written from the form just now."


def to_order(order_dir):
    """Bring order.json up to the form. Returns (what is wrong, a note for the person or "")."""
    path, target = os.path.join(order_dir, NAME), os.path.join(order_dir, "order.json")
    if not os.path.isfile(path):
        return [], ""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as err:
        return ["the form could not be read as UTF-8 text: %s" % err], ""
    old = None
    if os.path.exists(target):
        try:
            with open(target, encoding="utf-8") as handle:
                old = json.load(handle)
        except (OSError, ValueError):
            old = None
        if not isinstance(old, dict) or old.get("_mark") != _own_mark(old):
            if isinstance(old, dict) and old.get("_form") == _mark(text):
                return [], BY_HAND                          # changed after the form was read: it stands
            return ["order.json was changed by hand and does not match the form. Put that change into the form too, "
                    "then delete order.json: it is written again from the form"], ""
        if old.get("_form") == _mark(text):
            return [], ""
    raw, wrong = read(text)
    if wrong:
        return wrong, ""
    raw.update(order_id=os.path.basename(os.path.abspath(order_dir)), _form=_mark(text),
               _note="Written from %s by tools/next_step.py. Change the form, not this file." % NAME)
    raw["_mark"] = _own_mark(raw)
    with open(target + ".part", "w", encoding="utf-8") as handle:
        handle.write(json.dumps(raw, ensure_ascii=False, indent=1) + "\n")
    os.replace(target + ".part", target)
    return [], WRITTEN
