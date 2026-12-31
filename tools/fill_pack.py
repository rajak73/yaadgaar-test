#!/usr/bin/env python3
"""Show WhatsApp replies from whatsapp/message_pack.txt with the team's names filled in.

Standard library only. It reads files and prints text. It sends nothing.

Use:
    python3 tools/fill_pack.py --list
    python3 tools/fill_pack.py --show 07A --lang hinglish
    python3 tools/fill_pack.py --show 05B --lang hindi --set "DATE=5 January" --set "TIME=10"
    python3 tools/fill_pack.py                 (the whole pack, filled, with the team notes)
    python3 tools/fill_pack.py --check         (is the pack file in the right shape?)

A message marked "LOCK: card_route_live" is for buyers abroad. Until that value
is true in config.js the tool does not print it for sending: with --show and
--lang it prints nothing and exits with code 3.

A message may hold a blank that starts "[TEAM:". It says what only the team can
confirm (for example where a buyer's photos are kept). The team fills it once,
in the pack file. Until then --show with --lang prints nothing for that message
and exits with code 4, so a half-written message is never copied into a chat.

A message may tell the buyer that a soft voice says "preview" in the preview
film (today 05A, and 08A, which says the clean film has no spoken "preview").
That is true only once the team has recorded the word and
named the file in tools/film_settings.json (preview_marker.file); until then
the film maker plays a chime. Until then --show with --lang prints nothing for
that message and exits with code 5.

Blanks such as [FOUNDER NAME] come from config.js. Blanks such as [DATE] are for
one buyer: give them with --set, or type them in the chat. With --show and
--lang, the message alone goes to standard output, ready to copy; the team
notes and any warning about blanks left go to standard error.
"""

import argparse
import json
import os
import re
import sys

import kitconfig

PACK_PATH = os.path.join(kitconfig.ROOT, "whatsapp", "message_pack.txt")
LANGS = ("hinglish", "hindi", "english")
EXIT_LOCKED = 3
EXIT_TEAM_BLANK = 4
EXIT_NO_SPOKEN_MARKER = 5

FILM_SETTINGS_PATH = os.path.join(kitconfig.ROOT, "tools", "film_settings.json")
# Words that tell a buyer a voice says "preview" in the preview film. The page check uses the same list.
SPOKEN_PREVIEW = re.compile(
    r"says? \"preview\"|spoken \"preview\"|\"preview\" sunai|bole gaye \"preview\"|\"preview\" सुनाई|"
    r"बोले गए \"preview\"|spoken word|bole gaye shabd", re.I)

# Blank in the pack -> key in config.js.
CONFIG_BLANKS = {
    "BRAND NAME": "brand_name",
    "FOUNDER NAME": "founder_name",
    "CITY": "city",
    "BUSINESS NAME": "business_name",
    "WHATSAPP NUMBER": "whatsapp_display",
    "SITE URL": "site_url",
    "PAYMENT NAME": "payment_name",
    "WRITING SERVICE": "writing_service",
    "VOICE SERVICE": "voice_service",
    "CARD PROVIDER": "card_provider",
    "CARD STATEMENT NAME": "card_statement_name",
}
# Blanks a person fills for one buyer.
BUYER_BLANKS = (
    "BUYER NAME", "OCCASION", "DATE", "TIME", "AMOUNT", "60 SECOND OR 2 MINUTE",
    "UPI QR OR UPI ID", "CARD PAYMENT LINK", "PAYMENT ID", "LANGUAGE", "REFERRAL CODE",
)
# A blank that starts with this is filled once by the team, in the pack file.
TEAM_BLANK = "TEAM:"

# A message may carry "LOCK: key". It is not printed for sending until that
# config value is true. Today there is one lock: the card route for buyers abroad.
LOCK_KEYS = ("card_route_live",)

HEAD_RE = re.compile(r"^=== (.+) ===$")
LANG_RE = re.compile(r"^--- (HINGLISH|HINDI|ENGLISH) ---$")
BLANK_RE = re.compile(r"\[([^\[\]\n]+)\]")


class PackError(Exception):
    """The message pack file is not in the expected shape."""


def parse_pack(text):
    """Return the messages in file order.

    Each message is a dict: id, title, when, notes (list of str) and
    text (dict: language -> message text).
    """
    messages = []
    current = None
    lang = None
    for number, line in enumerate(text.splitlines(), 1):
        head = HEAD_RE.match(line)
        if head:
            parts = [part.strip() for part in head.group(1).split("|")]
            if len(parts) != 3 or not all(parts):
                raise PackError("line %d: a heading must be '=== ID | TITLE | when to use it ==='" % number)
            current = {"id": parts[0], "title": parts[1], "when": parts[2], "notes": [], "lock": "", "text": {}}
            messages.append(current)
            lang = None
            continue
        if current is None:
            if line.strip() and not line.startswith("#"):
                raise PackError("line %d: text before the first message heading" % number)
            continue
        marker = LANG_RE.match(line)
        if marker:
            lang = marker.group(1).lower()
            if lang in current["text"]:
                raise PackError("line %d: message %s has %s twice" % (number, current["id"], lang))
            current["text"][lang] = []
            continue
        if lang is None:
            if line.startswith("NOTE:"):
                current["notes"].append(line[len("NOTE:"):].strip())
            elif line.startswith("LOCK:"):
                key = line[len("LOCK:"):].strip()
                if key not in LOCK_KEYS:
                    raise PackError("line %d: message %s: unknown lock %r. Known: %s"
                                    % (number, current["id"], key, ", ".join(LOCK_KEYS)))
                current["lock"] = key
            elif line.strip():
                raise PackError(
                    "line %d: message %s: only NOTE and LOCK lines may come before the first language"
                    % (number, current["id"])
                )
            continue
        if line.startswith(("NOTE:", "LOCK:")):
            raise PackError("line %d: message %s: a NOTE or LOCK line inside the message text would be sent to a buyer"
                            % (number, current["id"]))
        current["text"][lang].append(line)

    seen = set()
    for message in messages:
        if message["id"] in seen:
            raise PackError("message id %s is used twice" % message["id"])
        seen.add(message["id"])
        for name in LANGS:
            if name not in message["text"]:
                raise PackError("message %s has no %s text" % (message["id"], name))
            body = "\n".join(message["text"][name]).strip("\n")
            if not body.strip():
                raise PackError("message %s: the %s text is empty" % (message["id"], name))
            message["text"][name] = body
    if not messages:
        raise PackError("no messages found")
    return messages


def load_pack(path=None):
    with open(path or PACK_PATH, encoding="utf-8") as handle:
        return parse_pack(handle.read())


def blanks_in(text):
    """Every [BLANK] in the text, in order, without repeats."""
    found = []
    for name in BLANK_RE.findall(text):
        if name not in found:
            found.append(name)
    return found


def fill(text, config, values=None):
    """Put config values and per-buyer values into the blanks.

    A config value that is still a [PLACEHOLDER] leaves the blank as it is, so
    an unfilled name is never replaced by something that looks real.
    """
    values = values or {}

    def swap(match):
        name = match.group(1)
        if name in values and str(values[name]).strip():
            return str(values[name]).strip()
        key = CONFIG_BLANKS.get(name)
        if key and kitconfig.is_filled(config.get(key)):
            return str(config[key]).strip()
        return match.group(0)

    return BLANK_RE.sub(swap, text)


def team_blanks(text):
    """The blanks in the text that only the team can fill, in order."""
    return [name for name in blanks_in(text) if name.startswith(TEAM_BLANK)]


def spoken_marker_recorded(settings_path=None):
    """True when the film settings name a recording of the word "preview" and the file is there."""
    path = settings_path or FILM_SETTINGS_PATH
    try:
        with open(path, encoding="utf-8") as handle:
            name = str((json.load(handle).get("preview_marker") or {}).get("file") or "").strip()
    except (OSError, ValueError):
        return False
    if not name:
        return False
    return os.path.isfile(name if os.path.isabs(name) else os.path.join(kitconfig.ROOT, name))


def is_locked(message, config):
    """True when the message carries a lock and config.js has not opened it.
    Only the value true opens a lock: a missing key or any other value keeps it shut."""
    return bool(message.get("lock")) and config.get(message["lock"]) is not True


def locked_line(message):
    return ("LOCKED: message %s is for buyers abroad. It is not shown for sending while %s is false "
            "in config.js." % (message["id"], message["lock"]))


def find_message(messages, wanted):
    for message in messages:
        if message["id"].upper() == wanted.strip().upper():
            return message
    raise PackError("no message with id %r. Use --list to see the ids." % wanted)


def parse_sets(pairs):
    """--set "DATE=5 January" -> {"DATE": "5 January"}; only known per-buyer blanks."""
    values = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise PackError('--set needs NAME=VALUE, for example --set "DATE=5 January"')
        name, value = pair.split("=", 1)
        name = name.strip().upper()
        if name not in BUYER_BLANKS:
            raise PackError("--set: %r is not a per-buyer blank. Known: %s" % (name, ", ".join(BUYER_BLANKS)))
        values[name] = value.strip()
    return values


def check(messages):
    """Return a list of problems in the pack (empty when it is sound)."""
    problems = []
    known = set(CONFIG_BLANKS) | set(BUYER_BLANKS)
    for message in messages:
        per_lang = {name: set(blanks_in(message["text"][name])) for name in LANGS}
        for name in LANGS:
            for blank in sorted(per_lang[name] - known):
                if blank.startswith(TEAM_BLANK):
                    continue
                problems.append("%s %s: unknown blank [%s]" % (message["id"], name, blank))
        if not (per_lang["hinglish"] == per_lang["hindi"] == per_lang["english"]):
            problems.append("%s: the three languages do not use the same blanks" % message["id"])
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Show WhatsApp replies with names from config.js filled in. Sends nothing."
    )
    parser.add_argument("--list", action="store_true", help="list the message ids and titles")
    parser.add_argument("--show", metavar="ID", help="show one message, for example 07A")
    parser.add_argument("--lang", choices=LANGS, help="one language only (with --show: the message alone)")
    parser.add_argument("--set", action="append", metavar="NAME=VALUE",
                        help='fill a per-buyer blank, for example --set "DATE=5 January"')
    parser.add_argument("--check", action="store_true", help="check the shape of the pack file")
    parser.add_argument("--pack", default=None, help="another pack file (for tests)")
    parser.add_argument("--config", default=None, help="another config.js (for tests)")
    parser.add_argument("--film-settings", default=None, help="another film settings file (for tests)")
    args = parser.parse_args(argv)

    try:
        messages = load_pack(args.pack)
        config = kitconfig.load_config(args.config)
        values = parse_sets(args.set)

        if args.check:
            problems = check(messages)
            for line in problems:
                print("PROBLEM: " + line)
            print("%d messages, %d problems" % (len(messages), len(problems)))
            return 1 if problems else 0

        if args.list:
            for message in messages:
                mark = "  [LOCKED]" if is_locked(message, config) else ""
                print("%-9s %-34s %s%s" % (message["id"], message["title"], message["when"], mark))
            return 0

        chosen = [find_message(messages, args.show)] if args.show else messages
        langs = (args.lang,) if args.lang else LANGS
        alone = bool(args.show and args.lang)
        left = []
        for message in chosen:
            if is_locked(message, config):
                if alone:
                    print("fill_pack: " + locked_line(message), file=sys.stderr)
                    return EXIT_LOCKED
                print("=== %s | %s | %s ===" % (message["id"], message["title"], message["when"]))
                print(locked_line(message))
                print()
                continue
            if alone:
                open_team = team_blanks(message["text"][args.lang])
                if open_team:
                    print("fill_pack: NOT PRINTED. Message %s holds %d blank(s) only the team can fill. Fill them "
                          "in whatsapp/message_pack.txt, in all three languages:" % (message["id"], len(open_team)),
                          file=sys.stderr)
                    for blank in open_team:
                        print("  [%s]" % blank, file=sys.stderr)
                    return EXIT_TEAM_BLANK
                if SPOKEN_PREVIEW.search(message["text"][args.lang]) \
                        and not spoken_marker_recorded(args.film_settings):
                    print('fill_pack: NOT PRINTED. Message %s tells the buyer that a soft voice says "preview" in '
                          "the preview. The film maker plays a chime until the team records the word. Record it, "
                          "name the file in tools/film_settings.json (preview_marker.file), make the preview with "
                          "it, and run this again." % message["id"], file=sys.stderr)
                    return EXIT_NO_SPOKEN_MARKER
                for note in message["notes"]:
                    print("TEAM NOTE (do not send): " + note, file=sys.stderr)
            else:
                print("=== %s | %s | %s ===" % (message["id"], message["title"], message["when"]))
                for note in message["notes"]:
                    print("TEAM NOTE (do not send): " + note)
            for name in langs:
                body = fill(message["text"][name], config, values)
                for blank in blanks_in(body):
                    if blank not in left:
                        left.append(blank)
                if not alone:
                    print("--- %s ---" % name.upper())
                print(body)
            if not alone:
                print()
        if alone and left:
            print(
                "NOT READY TO SEND. Blanks still open: %s. Fill config.js, use --set, or type them in the chat."
                % ", ".join("[%s]" % blank for blank in left),
                file=sys.stderr,
            )
        return 0
    except (PackError, kitconfig.ConfigError, OSError) as err:
        print("fill_pack: %s" % err, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
