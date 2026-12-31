#!/usr/bin/env python3
"""Voice step: a "names only" clip for the buyer to approve, then the narration.

Standard library only, plus the ffmpeg already on the laptop. AI is used here:
the narrator is a computer voice. It is not a human narrator and not a relative.

NO VOICE SERVICE HAS BEEN CHOSEN YET
The team has not picked the narrator. Until a person does, this tool ships with
two STAND-INS FOR TESTING. Neither is the voice customers will hear, and nothing
made with a stand-in may be sent to a buyer:
    mac_say   the Mac's built-in "say" command with a Hindi voice. Runs offline.
    tone      a plain beep as long as the text. For tests and for shells where
              "say" cannot make sound. It is not a voice at all.
A third provider, "http", is a TEMPLATE for the service the team picks. It reads
the service's address and key from environment variables and has never been run
against a real service. See HttpTemplate below.

WHAT GOES TO AN OUTSIDE VOICE SERVICE (http provider only)
The script text with the names in it, and the voice's id. Never photos, never a
phone number, never the order number. Nothing is sent unless the order file
records the buyer's HAAN or YES to the consent message (04A). The stand-ins run
on this laptop and send nothing anywhere.

USE
    python3 tools/voice.py providers
        List the providers and say whether each can run here.
    python3 tools/voice.py names orders/7
        Make the "names only" clip: the narrator says each name in the script,
        with a pause between them. It is for the team to listen to before the
        preview is made; it is not sent. The buyer hears the names in the preview.
    python3 tools/voice.py narration orders/7 --checked-by "NAME" --first 2
        Make only the first 2 lines, to hear the voice on this script cheaply.
        The film maker needs the whole narration, for the preview too.
    python3 tools/voice.py narration orders/7 --checked-by "NAME"
        Make the whole narration. --checked-by is the team member who read the
        script against the buyer's answers. It is asked for every time.
    python3 tools/voice.py cost orders/7
        What the voice has cost for this order so far.
    Add --to-tracker to names or narration to add the new cost to the tracker.

NAMES
The order file gives each name a say-it-like-this spelling (say_as), taken from
the buyer's voice note. The script writer copies it into script.json. This tool
gives the voice that spelling in place of the written name. If the buyer says a
name still sounds wrong, write exactly what the voice should be given in
orders/7/say_as.json, for example {"Ramesh Gupta": "ramesh gupta"}, and run the
command again. Only the changed pieces are made again.

FILES (all inside the order's folder, which git ignores)
    audio/cache/           one sound file per spoken piece; a piece is never paid for twice
    audio/names_only.m4a   the names clip        (STAND_IN_ in front when a stand-in made it)
    audio/names_only.json  what is in it
    audio/narration.wav    the narration made so far
    audio/narration.json   each line, its sound file and its length; the film maker reads this
    ../voice_cost_log.csv  one row per run: order number, characters, cost. No names, no text.

EXIT CODES
    0  done
    2  the order's files or the command are wrong; nothing was made
    5  the voice could not be used
"""

import argparse
import base64
import csv
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.request

import kitconfig
import kitmedia

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(ROOT, "tools", "voice_settings.json")

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_VOICE = 5

CONSENT_WORDS = ("HAAN", "YES")
SAY_AS_STYLES = ("plain", "spaced", "as_written")
COST_LOG_NAME = "voice_cost_log.csv"
COST_LOG_HEAD = ["at", "order", "what", "provider", "stand_in", "voice", "pieces_made",
                 "pieces_from_cache", "characters_sent", "rate_inr_per_1000_chars", "cost_inr"]
STAND_IN_PREFIX = "STAND_IN_"
STAND_IN_WARNING = (
    "STAND-IN VOICE, FOR TESTING ONLY. This is not the voice customers will hear.\n"
    "Do not send this recording, or a clip or film made with it, to a buyer."
)

# A full stop after one of these does not end a sentence.
ABBREVIATIONS = {"dr", "mr", "mrs", "ms", "smt", "sh", "shri", "km", "prof", "st", "col", "lt",
                 "capt", "er", "adv", "jr", "sr", "no"}

DEFAULT_SETTINGS = {
    "provider": "mac_say",
    "min_words_per_line": 3,
    "pause_between_lines_seconds": 0.35,
    "pause_between_names_seconds": 0.7,
    "providers": {
        "mac_say": {"stand_in": True, "voice": "Lekha", "words_per_minute": 0,
                    "say_as_style": "plain", "cost_per_1000_chars_inr": 0},
        "tone": {"stand_in": True, "seconds_per_character": 0.06,
                 "say_as_style": "plain", "cost_per_1000_chars_inr": 0},
        "http": {"stand_in": False, "url_env": "VOICE_API_URL", "key_env": "VOICE_API_KEY",
                 "key_header": "Authorization", "key_prefix": "Bearer ", "voice": "[VOICE ID]",
                 "stock_voice_confirmed_by": "", "body": {"text": "{text}", "voice": "{voice}"},
                 "reply_is": "audio", "reply_json_field": "", "say_as_style": "plain",
                 "cost_per_1000_chars_inr": None, "timeout_seconds": 60},
    },
}


class VoiceError(Exception):
    """The order's files, the settings or the command are wrong. Nothing was made."""


class ProviderError(Exception):
    """The voice itself could not be used."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def load_settings(path=None):
    settings = json.loads(json.dumps(DEFAULT_SETTINGS))
    try:
        with open(path or SETTINGS_PATH, encoding="utf-8") as handle:
            given = json.load(handle)
    except OSError as err:
        raise VoiceError("could not read the voice settings: %s" % err)
    except ValueError as err:
        raise VoiceError("the voice settings file is not valid JSON: %s" % err)
    if not isinstance(given, dict):
        raise VoiceError("the voice settings file must hold one { ... } object")
    for key, value in given.items():
        if key == "providers" and isinstance(value, dict):
            for name, options in value.items():
                if isinstance(options, dict):
                    settings["providers"].setdefault(name, {}).update(options)
        elif not key.startswith("_"):
            settings[key] = value
    for key in ("pause_between_lines_seconds", "pause_between_names_seconds"):
        if not isinstance(settings[key], (int, float)) or not 0 <= settings[key] <= 5:
            raise VoiceError("voice settings: %s must be a number of seconds from 0 to 5" % key)
    if not isinstance(settings["min_words_per_line"], int) or settings["min_words_per_line"] < 1:
        raise VoiceError("voice settings: min_words_per_line must be a whole number, 1 or more")
    return settings


def is_placeholder(value):
    return not kitconfig.is_filled(value)


# ---------------------------------------------------------------------------
# Text: lines and names
# ---------------------------------------------------------------------------
def norm(text):
    """Same text for matching: one Unicode form, lower case, single spaces."""
    return " ".join(unicodedata.normalize("NFC", str(text or "")).casefold().split())


def count_words(text):
    return len([word for word in str(text or "").split() if any(ch.isalnum() for ch in word)])


def split_lines(script, min_words=3):
    """Cut a script into lines the voice says one at a time.

    A line ends at . ! ? or the Hindi full stop. A full stop after a title
    (Dr., Smt.) or a single initial (R. K.) does not end a line. A line shorter
    than min_words joins the line after it, so "Saal 1987." is not left alone.
    """
    text = " ".join(str(script or "").split())
    pieces, start = [], 0
    for match in re.finditer(r"[.!?\u0964]+[\"')\]\u201d\u2019]*\s+", text):
        piece = text[start:match.end()].strip()
        if match.group(0).startswith(".") and not match.group(0).startswith(".."):
            words = piece[:-len(match.group(0).strip())].split()
            last = words[-1].strip("\"'([") if words else ""
            if last.casefold() in ABBREVIATIONS or (len(last) == 1 and last.isalpha()):
                continue
        pieces.append(piece)
        start = match.end()
    tail = text[start:].strip()
    if tail:
        pieces.append(tail)
    lines, carry = [], ""
    for piece in pieces:
        piece = (carry + " " + piece).strip()
        if count_words(piece) < min_words:
            carry = piece
            continue
        lines.append(piece)
        carry = ""
    if carry:
        if lines:
            lines[-1] = lines[-1] + " " + carry
        else:
            lines.append(carry)
    return lines


def style_say_as(say_as, style):
    """Turn the family's say-it-like-this spelling into what the voice is given.

    The spelling is written for people: "ra-MESH GUP-taa". Most computer voices
    read capitals and hyphens badly, so:
      plain       join the parts and use small letters:  "ramesh guptaa"
      spaced      a space between the parts:              "ra mesh gup taa"
      as_written  no change:                              "ra-MESH GUP-taa"
    """
    text = " ".join(str(say_as or "").split())
    if style == "as_written":
        return text
    if style == "spaced":
        return " ".join(text.replace("-", " ").split()).lower()
    if style == "plain":
        return text.replace("-", "").lower()
    raise VoiceError("voice settings: say_as_style must be one of %s" % ", ".join(SAY_AS_STYLES))


def load_overrides(order_dir):
    """orders/<lead>/say_as.json: {"written name": "exactly what the voice is given"}."""
    path = os.path.join(order_dir, "say_as.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as err:
        raise VoiceError("say_as.json could not be read: %s" % err)
    if not isinstance(data, dict) or not all(isinstance(v, str) and v.strip() for v in data.values()):
        raise VoiceError('say_as.json must look like {"Ramesh Gupta": "ramesh gupta"}')
    return {norm(key): " ".join(value.split()) for key, value in data.items() if not key.startswith("_")}


def name_table(record, overrides, style):
    """One row for every name form the script uses, and the names with no spelling.

    Returns (rows, missing). A row: written, say_as, sent_to_voice, source
    ("say_as.json", "say_as" or "as written") and in_names_clip. A family word
    such as Papa with no spelling is said as written and left out of the clip.
    """
    rows, missing, seen = [], [], set()
    for person in record.get("names") or []:
        used = {norm(form) for form in (person.get("in_script") or [])}
        forms = ((person.get("name"), person.get("say_as"), True),
                 (person.get("called"), person.get("called_say_as"), False),
                 (person.get("address"), person.get("address_say_as"), False))
        for written, say_as, is_name in forms:
            written, say_as = " ".join(str(written or "").split()), str(say_as or "").strip()
            key = norm(written)
            if not written or key not in used or key in seen:
                continue
            seen.add(key)
            if key in overrides:
                sent, source = overrides[key], "say_as.json"
            elif say_as:
                sent, source = style_say_as(say_as, style), "say_as"
            elif is_name:
                missing.append(written)
                continue
            else:
                sent, source = written, "as written"
            rows.append({"written": written, "say_as": say_as, "sent_to_voice": sent,
                         "source": source, "in_names_clip": source != "as written"})
    return rows, missing


def _is_word_char(ch):
    return unicodedata.category(ch)[0] in "LMN"


def spoken_text(line, rows):
    """The line as the voice is given it: each written name replaced by its spelling.

    Whole names only ("Neha" inside "Nehal" is left alone), longest name first.
    """
    line = unicodedata.normalize("NFC", line)
    low = line.lower()
    if len(low) != len(line):          # a rare letter changes length in lower case
        low = line
    found = []
    for row in sorted(rows, key=lambda item: -len(item["written"])):
        if row["source"] == "as written":
            continue
        written = unicodedata.normalize("NFC", row["written"])
        key = written.lower() if len(written.lower()) == len(written) else written
        at = low.find(key)
        while at >= 0:
            end = at + len(key)
            whole = (at == 0 or not _is_word_char(line[at - 1])) and (end == len(line) or not _is_word_char(line[end]))
            clash = any(at < other_end and other_at < end for other_at, other_end, _ in found)
            if whole and not clash:
                found.append((at, end, row["sent_to_voice"]))
            at = low.find(key, end)
    out, at = [], 0
    for start, end, sent in sorted(found):
        out.append(line[at:start])
        out.append(sent)
        at = end
    out.append(line[at:])
    return "".join(out)


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------
class Provider:
    """One way of turning text into sound.

    To add the service the team picks: copy HttpTemplate (or subclass it), set
    name, and make speak() write a kit-form WAV (see kitmedia) for the text.
    Then add it to PROVIDERS and to tools/voice_settings.json.
    """

    name = ""
    local = True            # True: runs on this laptop and sends nothing anywhere
    always_stand_in = False  # True: a testing voice, whatever the settings file says

    def __init__(self, options, environ=None, urlopen=None):
        self.options = options
        self.environ = os.environ if environ is None else environ
        self.urlopen = urlopen
        self.stand_in = self.always_stand_in or bool(options.get("stand_in", True))
        style = options.get("say_as_style", "plain")
        if style not in SAY_AS_STYLES:
            raise VoiceError("voice settings: say_as_style must be one of %s" % ", ".join(SAY_AS_STYLES))
        self.say_as_style = style

    @property
    def voice(self):
        return str(self.options.get("voice") or "")

    @property
    def rate(self):
        """Rupees per 1,000 characters, or None when nobody has filled it in."""
        value = self.options.get("cost_per_1000_chars_inr")
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    def describe(self):
        return self.name

    def cache_tag(self):
        """Everything that changes the sound. A change here makes new audio."""
        return [self.name, self.voice]

    def ready(self):
        """(True, "") or (False, why this provider cannot run here)."""
        return True, ""

    def speak(self, text, wav_path, work_dir):
        raise NotImplementedError


class MacSay(Provider):
    """STAND-IN FOR TESTING: the Mac's built-in "say" command. Offline and free.
    It is not the voice customers will hear. No setting can un-mark it."""

    name = "mac_say"
    always_stand_in = True

    def describe(self):
        return 'the Mac\'s own "say" command, voice %s' % (self.voice or "(default)")

    def cache_tag(self):
        return [self.name, self.voice, int(self.options.get("words_per_minute") or 0)]

    def ready(self):
        if not shutil.which("say"):
            return False, 'this computer has no "say" command (it is part of macOS)'
        if self.voice:
            try:
                listed = kitmedia.run(["say", "-v", "?"], "listing the Mac voices", timeout=60).stdout.decode("utf-8", "replace")
            except kitmedia.MediaError as err:
                return False, str(err)
            names = {line.split("  ")[0].strip() for line in listed.splitlines() if line.strip()}
            if self.voice not in names:
                return False, ('the voice "%s" is not installed. See the list with: say -v "?". '
                               "Hindi voices are marked hi_IN." % self.voice)
        return True, ""

    def speak(self, text, wav_path, work_dir):
        text_file = os.path.join(work_dir, "say_text.txt")
        raw = os.path.join(work_dir, "say_raw.wav")
        with open(text_file, "w", encoding="utf-8") as handle:
            handle.write(text.replace("[[", " ").replace("]]", " "))   # no embedded speech commands
        argv = ["say"]
        if self.voice:
            argv += ["-v", self.voice]
        if int(self.options.get("words_per_minute") or 0) > 0:
            argv += ["-r", str(int(self.options["words_per_minute"]))]
        argv += ["--file-format=WAVE", "--data-format=LEI16@%d" % kitmedia.WAV_RATE, "-o", raw, "-f", text_file]
        if os.path.exists(raw):
            os.remove(raw)
        try:
            kitmedia.run(argv, 'the Mac "say" command', timeout=300)
            seconds = kitmedia.wav_seconds(raw) if os.path.exists(raw) else 0.0
        except kitmedia.MediaError as err:
            raise ProviderError(str(err))
        if seconds <= 0:
            raise ProviderError(
                'the Mac "say" command wrote no sound. This happens inside a sandboxed shell, '
                "where it cannot reach the Mac's speech service. Run the command in a normal Terminal window.")
        os.replace(raw, wav_path)


class Tone(Provider):
    """STAND-IN FOR TESTS: a beep as long as the text would take. Not a voice."""

    name = "tone"
    always_stand_in = True

    def describe(self):
        return "a generated beep (not a voice)"

    def cache_tag(self):
        return [self.name, float(self.options.get("seconds_per_character") or 0.06)]

    def speak(self, text, wav_path, work_dir):
        per_char = float(self.options.get("seconds_per_character") or 0.06)
        seconds = min(12.0, max(0.4, per_char * len(text)))
        pitch = 220 + int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:4], 16) % 220
        kitmedia.write_wav(wav_path, kitmedia.tone_frames(seconds, hertz=float(pitch)))


class HttpTemplate(Provider):
    """TEMPLATE for the voice service the team picks. NEVER RUN AGAINST A REAL SERVICE.

    It sends one HTTPS POST per spoken piece and expects sound back. Expect to
    edit it once the service is chosen: every service names its fields its own
    way. What it does today, all driven by the "http" block in voice_settings.json:

      address   read from the environment variable named in "url_env"
                (VOICE_API_URL). Must start with https://.
      key       read from the environment variable named in "key_env"
                (VOICE_API_KEY) and sent in the header "key_header", after
                "key_prefix". Never write the key in a file.
      body      the "body" object, sent as JSON, with {text} and {voice}
                replaced inside its strings.
      reply     "reply_is": "audio"        the reply is the sound file itself
                "reply_is": "json_base64"  the reply is JSON; "reply_json_field"
                                           (for example "audio" or "data.audio")
                                           names the base64 sound inside it
      voice     "voice": the id of a STOCK voice from the service's own list.
                Never a voice made from a recording of a person: this kit does
                not copy voices. A team member writes their name in
                "stock_voice_confirmed_by" to confirm it; until then this
                provider refuses to run.
      cost      "cost_per_1000_chars_inr": from the service's price page. While
                it is null the cost log says "not known" instead of a number.

    Set it up in the shell, not in a file:
        read -s VOICE_API_KEY && export VOICE_API_KEY
        export VOICE_API_URL="[ADDRESS FROM THE SERVICE'S DOCUMENTS]"
    """

    name = "http"
    local = False

    def describe(self):
        return "the outside voice service set in the environment, voice %s" % (self.voice or "(not set)")

    def cache_tag(self):
        return [self.name, self.voice, json.dumps(self.options.get("body"), sort_keys=True)]

    def _address(self):
        return (self.environ.get(str(self.options.get("url_env") or "")) or "").strip()

    def _key(self):
        return (self.environ.get(str(self.options.get("key_env") or "")) or "").strip()

    def ready(self):
        if not self._address():
            return False, "%s is not set in the environment" % self.options.get("url_env")
        if not self._address().lower().startswith("https://"):
            return False, "%s must start with https://" % self.options.get("url_env")
        if not self._key():
            return False, "%s is not set in the environment" % self.options.get("key_env")
        if is_placeholder(self.voice):
            return False, 'voice settings: fill "voice" in the http block with a stock voice id from the service'
        if is_placeholder(self.options.get("stock_voice_confirmed_by")):
            return False, ('voice settings: a team member must write their name in "stock_voice_confirmed_by" '
                           "to confirm the voice is the service's own stock voice and not a copy of any person's voice")
        if self.options.get("reply_is") not in ("audio", "json_base64"):
            return False, 'voice settings: "reply_is" must be "audio" or "json_base64"'
        return True, ""

    def _fill(self, value, text):
        if isinstance(value, str):
            return value.replace("{text}", text).replace("{voice}", self.voice)
        if isinstance(value, dict):
            return {key: self._fill(item, text) for key, item in value.items()}
        if isinstance(value, list):
            return [self._fill(item, text) for item in value]
        return value

    def speak(self, text, wav_path, work_dir):
        body = json.dumps(self._fill(self.options.get("body") or {}, text), ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json",
                   str(self.options.get("key_header") or "Authorization"):
                       str(self.options.get("key_prefix") or "") + self._key()}
        request = urllib.request.Request(self._address(), data=body, headers=headers, method="POST")
        opener = self.urlopen or urllib.request.urlopen
        try:
            with opener(request, timeout=float(self.options.get("timeout_seconds") or 60)) as response:
                reply = response.read()
        except urllib.error.HTTPError as err:
            raise ProviderError("the voice service answered with error %s. Check the address, the key "
                                "and the body in the voice settings." % err.code)
        except (urllib.error.URLError, OSError) as err:
            raise ProviderError("the voice service could not be reached: %s" % getattr(err, "reason", err))
        if self.options.get("reply_is") == "json_base64":
            try:
                value = json.loads(reply.decode("utf-8"))
                for part in str(self.options.get("reply_json_field") or "").split("."):
                    value = value[part]
                reply = base64.b64decode(value, validate=True)
            except (ValueError, KeyError, TypeError):
                raise ProviderError('the voice service\'s reply has no base64 sound at "%s"'
                                    % self.options.get("reply_json_field"))
        if not reply:
            raise ProviderError("the voice service sent back nothing")
        raw = os.path.join(work_dir, "service_reply.bin")
        with open(raw, "wb") as handle:
            handle.write(reply)
        try:
            kitmedia.to_wav(raw, wav_path)
        except kitmedia.MediaError as err:
            raise ProviderError("the voice service's reply is not a sound file ffmpeg can read: %s" % err)
        finally:
            os.remove(raw)


PROVIDERS = {"mac_say": MacSay, "tone": Tone, "http": HttpTemplate}


def make_provider(settings, name=None, environ=None, urlopen=None):
    name = name or settings.get("provider") or ""
    if name not in PROVIDERS:
        raise VoiceError("there is no voice provider %r. Choose one of: %s." % (name, ", ".join(sorted(PROVIDERS))))
    return PROVIDERS[name](settings["providers"].get(name, {}), environ=environ, urlopen=urlopen)


# ---------------------------------------------------------------------------
# One order's files
# ---------------------------------------------------------------------------
def load_script(order_dir):
    """script.json of an order, only if the script writer marked it ready."""
    if not os.path.isdir(order_dir):
        raise VoiceError("there is no order folder %s" % order_dir)
    path = os.path.join(order_dir, "script.json")
    try:
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
    except OSError:
        raise VoiceError("%s has no script.json. Run the script writer with --save first." % order_dir)
    except ValueError as err:
        raise VoiceError("script.json is not valid JSON: %s" % err)
    if not isinstance(record, dict) or record.get("status") != "ready":
        raise VoiceError('script.json is not marked "ready" (it says %r). No audio is made from a script '
                         "that was refused or broke a rule." % (record.get("status") if isinstance(record, dict) else None))
    if not str(record.get("script") or "").strip():
        raise VoiceError("script.json holds no script")
    return record


def script_hash(record):
    return hashlib.sha256(str(record.get("script") or "").encode("utf-8")).hexdigest()


def check_consent(order_dir):
    """An outside service gets the text only after the buyer's HAAN or YES."""
    path = os.path.join(order_dir, "order.json")
    try:
        with open(path, encoding="utf-8") as handle:
            reply = str(json.load(handle).get("consent_reply") or "").strip().upper()
    except (OSError, ValueError, AttributeError):
        raise VoiceError("order.json could not be read, so the buyer's consent cannot be checked. "
                         "Nothing was sent to the voice service.")
    if reply not in CONSENT_WORDS:
        raise VoiceError("order.json does not record the buyer's HAAN or YES to the consent message (04A). "
                         "Nothing was sent to the voice service.")


def order_number(record, order_dir):
    return str(record.get("order_id") or os.path.basename(os.path.abspath(order_dir)))


class Session:
    """Makes spoken pieces for one order, through the cache, and counts the cost."""

    def __init__(self, order_dir, provider):
        self.order_dir = os.path.abspath(order_dir)
        self.audio_dir = os.path.join(self.order_dir, "audio")
        self.cache_dir = os.path.join(self.audio_dir, "cache")
        self.provider = provider
        self.made = 0
        self.from_cache = 0
        self.characters = 0
        os.makedirs(self.cache_dir, exist_ok=True)

    def key(self, text):
        tag = json.dumps([self.provider.cache_tag(), text], ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(tag.encode("utf-8")).hexdigest()[:32]

    def piece(self, text):
        """(path of the piece's WAV, its seconds). Made once, then read from the cache."""
        text = " ".join(str(text).split())
        if not text:
            raise VoiceError("there is nothing to say in one of the pieces")
        path = os.path.join(self.cache_dir, self.key(text) + ".wav")
        if os.path.exists(path):
            try:
                seconds = kitmedia.wav_seconds(path)
            except kitmedia.MediaError:
                seconds = 0.0
            if seconds > 0:
                self.from_cache += 1
                return path, seconds
        work = tempfile.mkdtemp(prefix="kit_voice_")
        try:
            draft = os.path.join(work, "piece.wav")
            self.provider.speak(text, draft, work)
            try:
                seconds = kitmedia.wav_seconds(draft)
            except kitmedia.MediaError as err:
                raise ProviderError(str(err))
            if seconds <= 0:
                raise ProviderError("the voice made no sound for one of the pieces")
            shutil.copyfile(draft, path + ".part")
            os.replace(path + ".part", path)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        self.made += 1
        self.characters += len(text)
        return path, seconds

    def cost(self):
        """Rupees for the pieces made in this run, or None when the rate is not filled."""
        rate = self.provider.rate
        return None if rate is None else round(self.characters * rate / 1000.0, 2)


def cost_log_path(order_dir):
    return os.path.join(os.path.dirname(os.path.abspath(order_dir)), COST_LOG_NAME)


def log_cost(order_dir, order, what, session, now):
    """One row per run. Order number and counts only: no names and no text."""
    path = cost_log_path(order_dir)
    new = not os.path.exists(path)
    cost, rate = session.cost(), session.provider.rate
    with open(path, "a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if new:
            writer.writerow(COST_LOG_HEAD)
        writer.writerow([now.strftime("%Y-%m-%dT%H:%M:%S"), order, what, session.provider.name,
                         "yes" if session.provider.stand_in else "no", session.provider.voice,
                         session.made, session.from_cache, session.characters,
                         "" if rate is None else "%g" % rate, "" if cost is None else "%.2f" % cost])
    return cost


def read_cost_log(order_dir, order):
    path = cost_log_path(order_dir)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as handle:
        return [row for row in csv.DictReader(handle) if row.get("order") == str(order)]


def cost_lines(session, cost, order, to_tracker):
    lines = ["Made now: %d piece(s), %d character(s). From the cache: %d piece(s), no charge."
             % (session.made, session.characters, session.from_cache)]
    if cost is None:
        if session.made:
            lines.append("Voice cost for this run: NOT KNOWN. Fill cost_per_1000_chars_inr in the voice "
                         "settings from the service's price page, then add the cost to the tracker by hand.")
        else:
            lines.append("Voice cost for this run: nothing new was made.")
    else:
        lines.append("Voice cost for this run: Rs %.2f." % cost)
        if cost > 0 and not to_tracker:
            lines.append("Add it to the tracker: python3 tools/tracker.py cost %s %.2f" % (order, cost))
    return lines


def add_to_tracker(order, cost, db_path):
    """Add this run's new cost to the lead's tool cost. Returns a line for the person."""
    if cost is None or cost <= 0:
        return "Tracker: nothing to add (this run cost nothing, or the rate is not filled)."
    import tracker
    if not str(order).isdigit():
        return "Tracker: NOT added. The order number %r is not a lead number." % order
    book = None
    try:
        book = tracker.Tracker(db_path)
        return "Tracker: " + book.add_cost(int(order), cost)
    except tracker.TrackerError as err:
        return "Tracker: NOT added (%s). Add it by hand." % err
    finally:
        if book is not None:
            book.close()


def target_name(provider, name):
    return (STAND_IN_PREFIX if provider.stand_in else "") + name


def _write_json(path, data):
    with open(path + ".part", "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    os.replace(path + ".part", path)


def _common_record(record, order_dir, provider, now, config):
    return {
        "order_id": order_number(record, order_dir),
        "made_at": now.strftime("%Y-%m-%dT%H:%M"),
        "ai_voice": True,
        "provider": provider.name,
        "stand_in": provider.stand_in,
        "voice": provider.voice,
        "service": "" if provider.local else str(config.get("voice_service") or ""),
        "note": STAND_IN_WARNING if provider.stand_in else
                "The narrator is an AI voice. It is not a human narrator and not a relative.",
        "script_sha256": script_hash(record),
    }


def _prepare(order_dir, provider):
    record = load_script(order_dir)
    ok, why = provider.ready()
    if not ok:
        raise ProviderError("the %s voice cannot run here: %s" % (provider.name, why))
    if not provider.local:
        check_consent(order_dir)
    rows, missing = name_table(record, load_overrides(order_dir), provider.say_as_style)
    if missing:
        raise VoiceError(
            "no say-it-like-this spelling for: %s. Ask the buyer for a voice note (message 03), add say_as "
            "to the order file and run the script writer again, or write what the voice should be given "
            "in say_as.json. Do not guess." % ", ".join(missing))
    return record, rows


def make_names(order_dir, provider, settings, now=None, config=None):
    """Make the "names only" clip. Returns a dict with the file, the rows and the cost."""
    now = now or dt.datetime.now()
    config = kitconfig.load_config() if config is None else config
    record, rows = _prepare(order_dir, provider)
    said = [row for row in rows if row["in_names_clip"]]
    if not said:
        raise VoiceError("the script names nobody with a say-it-like-this spelling, so there is no names clip to make")
    session = Session(order_dir, provider)
    parts, pause = [("silence", 0.3)], float(settings["pause_between_names_seconds"])
    for row in said:
        path, seconds = session.piece(row["sent_to_voice"])
        row["seconds"] = round(seconds, 2)
        parts += [("file", path), ("silence", pause)]
    order = order_number(record, order_dir)
    work = tempfile.mkdtemp(prefix="kit_voice_")
    try:
        joined = os.path.join(work, "names.wav")
        total, _ = kitmedia.join_wavs(parts, joined)
        for old in ("names_only.m4a", STAND_IN_PREFIX + "names_only.m4a"):
            if os.path.exists(os.path.join(session.audio_dir, old)):
                os.remove(os.path.join(session.audio_dir, old))
        target = os.path.join(session.audio_dir, target_name(provider, "names_only.m4a"))
        kitmedia.to_m4a(joined, os.path.join(work, "names.m4a"))
        shutil.copyfile(os.path.join(work, "names.m4a"), target + ".part")
        os.replace(target + ".part", target)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    info = _common_record(record, order_dir, provider, now, config)
    info.update(audio_file=os.path.basename(target), seconds=round(total, 2),
                names=[{key: row[key] for key in ("written", "say_as", "sent_to_voice", "source", "seconds")}
                       for row in said])
    _write_json(os.path.join(session.audio_dir, "names_only.json"), info)
    cost = log_cost(order_dir, order, "names", session, now)
    return {"file": target, "seconds": total, "rows": rows, "said": said, "session": session,
            "cost": cost, "order": order, "record": record}


def make_narration(order_dir, provider, settings, checked_by, first=None, now=None, config=None):
    """Make the narration, line by line. first=N makes only the first N lines."""
    now = now or dt.datetime.now()
    config = kitconfig.load_config() if config is None else config
    checked_by = " ".join(str(checked_by or "").split())
    if len(checked_by) < 2 or is_placeholder(checked_by):
        raise VoiceError("say who read the script against the buyer's answers: --checked-by \"NAME\", "
                         "with a person's own name in place of the square brackets. "
                         "No audio is made from a script that no person has read.")
    if first is not None and first < 1:
        raise VoiceError("--first must be 1 or more")
    record, rows = _prepare(order_dir, provider)
    lines = split_lines(record["script"], settings["min_words_per_line"])
    wanted = lines if first is None else lines[:first]
    session = Session(order_dir, provider)
    pause = float(settings["pause_between_lines_seconds"])
    made, parts = [], []
    for number, line in enumerate(wanted, 1):
        sent = spoken_text(line, rows)
        path, seconds = session.piece(sent)
        made.append({"n": number, "text": line, "sent_to_voice": sent,
                     "file": os.path.relpath(path, session.audio_dir), "seconds": round(seconds, 3)})
        parts += [("file", path), ("silence", pause)]
    order = order_number(record, order_dir)
    for old in ("narration.wav", STAND_IN_PREFIX + "narration.wav"):
        if os.path.exists(os.path.join(session.audio_dir, old)):
            os.remove(os.path.join(session.audio_dir, old))
    target = os.path.join(session.audio_dir, target_name(provider, "narration.wav"))
    total, _ = kitmedia.join_wavs(parts[:-1], target + ".part")
    os.replace(target + ".part", target)
    info = _common_record(record, order_dir, provider, now, config)
    info.update(script_checked_by=checked_by, lines_total=len(lines), lines_made=len(made),
                complete=len(made) == len(lines), lines=made, audio_file=os.path.basename(target),
                seconds=round(total, 2),
                names=[{key: row[key] for key in ("written", "sent_to_voice", "source")} for row in rows])
    _write_json(os.path.join(session.audio_dir, "narration.json"), info)
    cost = log_cost(order_dir, order, "narration", session, now)
    return {"file": target, "seconds": total, "lines": made, "lines_total": len(lines), "rows": rows,
            "session": session, "cost": cost, "order": order, "record": record, "manifest": info}


def load_narration(order_dir):
    """audio/narration.json of an order, for the film maker. Raises VoiceError if it is not usable."""
    audio_dir = os.path.join(order_dir, "audio")
    try:
        with open(os.path.join(audio_dir, "narration.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
    except OSError:
        raise VoiceError("%s has no narration yet. Run: python3 tools/voice.py narration %s --checked-by \"NAME\""
                         % (order_dir, order_dir))
    except ValueError as err:
        raise VoiceError("audio/narration.json is not valid JSON: %s" % err)
    if manifest.get("script_sha256") != script_hash(load_script(order_dir)):
        raise VoiceError("the script changed after the narration was made. Run the voice step again "
                         "(only the changed lines are made again).")
    for line in manifest.get("lines") or []:
        path = os.path.join(audio_dir, line["file"])
        if not os.path.exists(path):
            raise VoiceError("a narration sound file is missing (%s). Run the voice step again." % line["file"])
        line["path"] = path
    if not manifest.get("lines"):
        raise VoiceError("the narration has no lines. Run the voice step again.")
    return manifest


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def _names_report(result, order_dir):
    lines = ["Names, in the order they are said:"]
    for number, row in enumerate(result["said"], 1):
        lines.append("  %d. %-28s the voice was given: %s" % (number, row["written"], row["sent_to_voice"]))
    as_written = [row["written"] for row in result["rows"] if not row["in_names_clip"]]
    if as_written:
        lines.append("Said as written, and not in the clip (no spelling was given): %s." % ", ".join(as_written))
    lines.append("Saved: %s (%.1f seconds)" % (result["file"], result["seconds"]))
    lines.append("To change how a name is said, write what the voice should be given in %s, for example"
                 % os.path.join(order_dir, "say_as.json"))
    lines.append('  {"%s": "%s"}' % (result["said"][0]["written"], result["said"][0]["sent_to_voice"]))
    lines.append("and run this command again. Only the changed names are made again.")
    return lines


def _spelling_gaps(record):
    return [gap for gap in (record.get("gaps") or []) if "say-it-like-this" in str(gap)]


def main(argv=None, environ=None, urlopen=None):
    environ = os.environ if environ is None else environ
    parser = argparse.ArgumentParser(
        description="Voice step: the names-only clip and the narration. AI is used: the narrator is a "
                    "computer voice. The providers shipped today are stand-ins for testing.")
    commands = parser.add_subparsers(dest="command")

    def order_command(name, help_text):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("order_dir", help="the order's folder, for example orders/7")
        sub.add_argument("--provider", default=None, help="mac_say, tone or http (default: from the settings)")
        sub.add_argument("--settings", default=None, help="another settings file (for tests)")
        return sub

    names = order_command("names", "make the names-only clip for the buyer to approve")
    narration = order_command("narration", "make the narration, line by line")
    narration.add_argument("--checked-by", default="", metavar="NAME",
                           help="the team member who read the script against the buyer's answers (required)")
    narration.add_argument("--first", type=int, default=None, metavar="N",
                           help="make only the first N lines, to hear the voice first (the film needs them all)")
    for sub in (names, narration):
        sub.add_argument("--to-tracker", action="store_true", help="add this run's new cost to the tracker")
        sub.add_argument("--db", default=None, help="tracker data file (default: the tracker's own)")
    order_command("cost", "show what the voice has cost for this order")
    listing = commands.add_parser("providers", help="list the providers and whether each can run here")
    listing.add_argument("--settings", default=None, help="another settings file (for tests)")
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return EXIT_USAGE

    try:
        settings = load_settings(args.settings)
        if args.command == "providers":
            print("No voice service has been chosen yet. mac_say and tone are stand-ins for testing.")
            for name in sorted(PROVIDERS):
                provider = make_provider(settings, name, environ=environ, urlopen=urlopen)
                ok, why = provider.ready()
                print("%s %-8s %-9s %s. %s" % (
                    "*" if name == settings.get("provider") else " ", name,
                    "STAND-IN" if provider.stand_in else "", provider.describe(),
                    "Can run here." if ok else "Cannot run here: %s." % why))
            print("* = the provider the settings choose.")
            return EXIT_OK

        if args.command == "cost":
            record = load_script(args.order_dir)
            order = order_number(record, args.order_dir)
            rows = read_cost_log(args.order_dir, order)
            if not rows:
                print("Order %s: no voice work is logged yet." % order)
                return EXIT_OK
            total, unknown = 0.0, 0
            print("Order %s: voice work so far" % order)
            for row in rows:
                cost = row.get("cost_inr") or ""
                if cost:
                    total += float(cost)
                elif int(row.get("pieces_made") or 0):
                    unknown += 1
                print("  %s  %-9s %-8s made %s, cache %s, %s characters, %s" % (
                    row.get("at"), row.get("what"), row.get("provider"), row.get("pieces_made"),
                    row.get("pieces_from_cache"), row.get("characters_sent"),
                    ("Rs " + cost) if cost else "cost not known"))
            print("Total: Rs %.2f%s" % (total, (" plus %d run(s) with no rate filled in" % unknown) if unknown else ""))
            return EXIT_OK

        provider = make_provider(settings, args.provider, environ=environ, urlopen=urlopen)
        if provider.stand_in:
            print(STAND_IN_WARNING)
        print("Voice: %s." % provider.describe())
        if args.command == "names":
            result = make_names(args.order_dir, provider, settings)
            for gap in _spelling_gaps(result["record"]):
                print("OPEN POINT from the script writer: %s" % gap)
            print("\n".join(_names_report(result, args.order_dir)))
        else:
            result = make_narration(args.order_dir, provider, settings, args.checked_by, first=args.first)
            print("Lines made: %d of %d. Saved: %s (%.1f seconds)" % (
                len(result["lines"]), result["lines_total"], result["file"], result["seconds"]))
            if len(result["lines"]) < result["lines_total"]:
                print("This is only a first listen. The film maker needs the whole narration, for the "
                      "preview too: run this again without --first.")
            elif result["record"].get("seconds"):
                print("The buyer ordered a %s-second film. The narration alone runs %.1f seconds."
                      % (result["record"]["seconds"], result["seconds"]))
        print("\n".join(cost_lines(result["session"], result["cost"], result["order"], args.to_tracker)))
        if args.to_tracker:
            print(add_to_tracker(result["order"], result["cost"], args.db))
        if provider.stand_in:
            print(STAND_IN_WARNING)
        return EXIT_OK
    except VoiceError as err:
        print("voice: %s" % err, file=sys.stderr)
        return EXIT_USAGE
    except (ProviderError, kitmedia.MediaError) as err:
        print("voice: %s" % err, file=sys.stderr)
        return EXIT_VOICE


if __name__ == "__main__":
    sys.exit(main())
