#!/usr/bin/env python3
"""Film maker: one timeline, two renders. Standard library and the installed ffmpeg only.

AI is used in every film this tool makes: the script was drafted by AI and the
narrator is a computer voice. Every film carries a small "AI-assisted" line for
its whole length, and an end card that says so.

ONE TIMELINE
The tool reads one order's folder (photos, the checked script, the narration
from the voice step, a music track a person supplies) and works out one
timeline: which photo is on screen when, where the narration starts, where the
music fades, where the buyer's own voice message goes, and the end card.

TWO RENDERS OF THAT TIMELINE, MADE BY THE SAME CODE
    preview   The whole film, 640x360, low bitrate, mono sound. A see-through
              "PREVIEW" band keeps moving across the whole frame for the whole
              length, and a soft marker tone is mixed into the sound about every
              20 seconds. The buyer sees it before paying. It is not worth
              keeping, but faces can be checked and names can be heard.
    final     Full HD (1920x1080), clean: no band, no marker. Sent after payment.
              Refused for a lead the tracker does not show as paid (see below).
The only difference between the two is a block of numbers in
tools/film_settings.json. All sizes, bitrates, the band's opacity and the
marker's interval are set there and nowhere else.

PHOTOS STAY STILL
A photo is shown whole, with a slow pan or zoom. Nothing in a photo is made to
move. There is no moving-photo option.

WORDS ON THE FILM
The ffmpeg on the build laptop has no text filter (no drawtext). The band, the
"AI-assisted" line and the end card are therefore PNG pictures drawn by
tools/kitpng.py in block letters and laid over the film. The block letters are
Latin capitals only. For an end card in Hindi, a person supplies a ready PNG
(see "end_card_png" below); the "AI-assisted" line still sits on top of it.

USE
    python3 tools/film.py check
        Say whether this computer's ffmpeg has what the film maker needs.
    python3 tools/film.py plan orders/7
        Print the timeline and every warning. Makes no film.
    python3 tools/film.py preview orders/7
        Make renders/7/preview_360p.mp4: the whole film, marked.
    python3 tools/film.py final orders/7
        Make renders/7/film_1080p.mp4: clean. Only after the money is in.
        The tool looks the order up in the tracker (orders/tracker.sqlite, or
        --db PATH) and makes the clean film only if the lead is marked paid,
        or is a family the team knows (stranger: no). Add --sample for a film
        made from the team's own or made-up material that is nobody's order;
        --sample does not open the door for a stranger who has not paid.
    python3 tools/film.py timing
        Time a 60-second preview and final on this computer with made-up
        pictures and a beep for a voice, then delete everything it made.

THE ORDER'S FOLDER
    orders/7/script.json        from the script writer (must be marked ready)
    orders/7/audio/             from the voice step (the whole narration)
    orders/7/photos/            the buyer's photos; shown in file-name order
    orders/7/film.json          optional, written by hand:
        {
          "photos": ["03.jpg", "01.jpg"],         the order to show them in (default: by name)
          "music": "media/music/1.mp3",           the track; "" for no music
          "music_licence_checked_by": "NAME",     who read the licence: an instrumental track
                                                  licensed for paid client films, never a film song
          "voice_message": "voice_message.m4a",   the buyer's own recording, added unchanged at the end
          "voice_message_photo": "12.jpg",        the photo shown while it plays (default: the last one)
          "end_card_png": "end_card_hi.png"       a ready end card, for example in Hindi
        }

A film made with a stand-in voice has STAND_IN_ at the front of its file name.
It is for testing and must not be sent to a buyer.

EXIT CODES
    0  done
    2  the order's files or the command are wrong; nothing was made
    5  ffmpeg is missing or failed
"""

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import pathlib
import re
import resource
import shutil
import sqlite3
import sys
import tempfile
import time

import kitconfig
import kitmedia
import kitpng
import tracker
import voice

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(ROOT, "tools", "film_settings.json")

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_MEDIA = 5

KINDS = ("preview", "final")
PHOTO_ENDINGS = (".jpg", ".jpeg", ".png", ".webp")
STAND_IN_PREFIX = voice.STAND_IN_PREFIX
RENDER_LOG_NAME = "renders.json"
AI_NOTE = "AI-assisted film. The script was drafted by AI and the narrator is an AI voice."

# What the film maker asks of ffmpeg. "drawtext" is not in this list on purpose.
NEEDED_FILTERS = ("scale", "crop", "pad", "split", "gblur", "colorchannelmixer", "overlay", "zoompan",
                  "fade", "concat", "format", "setsar", "aformat", "adelay", "atrim", "asetpts", "afade",
                  "volume", "amix", "alimiter", "apad")
NEEDED_ENCODERS = ("libx264", "aac")

# The preview must stay small and marked, whatever the settings file says.
PREVIEW_MOST = {"width": 640, "height": 360, "video_bitrate_k": 400, "fps": 20}
BAND_OPACITY_RANGE = (0.2, 0.7)
BAND_HEIGHT_RANGE = (0.1, 0.3)
MARKER_INTERVAL_MOST = 30.0
# The sound marker sits in a pause between two narration lines. When the marker is
# longer than the pause it spills a little over the end of one line and the start of
# the next. A pause is not used if a name is estimated to lie within the spill plus
# this margin, on either side.
NAME_MARGIN_SECONDS = 0.25
SHORTEST_PAUSE_SECONDS = 0.05

DEFAULT_SETTINGS = {
    "threads": 2,
    "lead_in_seconds": 1.0,
    "tail_seconds": 1.5,
    "end_card_seconds": 4.0,
    "fade_seconds": 0.4,
    "zoom_most": 1.08,
    "min_seconds_per_photo": 2.5,
    "max_seconds_per_photo": 12.0,
    "blurred_surround": True,
    "background_colour": "101014",
    "music_level": 0.22,
    "music_fade_in_seconds": 1.0,
    "music_fade_out_seconds": 2.5,
    "ai_line": {"text": "AI-ASSISTED", "height_share": 0.04, "margin_share": 0.02,
                "box_opacity": 0.5, "text_opacity": 0.95},
    "end_card": {"lines": ["AI-ASSISTED FILM", "MADE BY {brand}"], "site_line": True},
    "preview_band": {"text": "PREVIEW", "bands": 2, "height_share": 0.16, "band_opacity": 0.35,
                     "text_opacity": 0.6, "seconds_to_cross_frame": 8.0, "seconds_to_cross_sideways": 30.0},
    "preview_marker": {"first_at_seconds": 5.0, "interval_seconds": 20.0, "tone_hertz": [880, 660],
                       "tone_level": 0.12, "file": "", "file_gain": 0.5},
    "renders": {
        "preview": {"file": "preview_360p.mp4", "width": 640, "height": 360, "fps": 15, "still_scale": 2.0,
                    "video_bitrate_k": 220, "crf": None, "max_bitrate_k": 280, "x264_preset": "veryfast",
                    "audio_bitrate_k": 32, "audio_channels": 1, "audio_rate": 24000,
                    "band": True, "marker": True},
        "final": {"file": "film_1080p.mp4", "width": 1920, "height": 1080, "fps": 25, "still_scale": 1.5,
                  "video_bitrate_k": None, "crf": 21, "max_bitrate_k": 4000, "x264_preset": "veryfast",
                  "audio_bitrate_k": 160, "audio_channels": 2, "audio_rate": 48000,
                  "band": False, "marker": False},
    },
}


class FilmError(Exception):
    """The order's files, the settings or the command are wrong. Nothing was made."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def _merge(base, given):
    for key, value in given.items():
        if key.startswith("_"):
            continue
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value


def check_settings(settings):
    """Refuse settings that would make an unmarked preview, a marked final film or nonsense."""
    def number(value, low, high, what):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise FilmError("film settings: %s must be a number from %g to %g" % (what, low, high))

    for key, low, high in (("lead_in_seconds", 0, 10), ("tail_seconds", 0, 10), ("end_card_seconds", 1, 15),
                           ("fade_seconds", 0, 2), ("zoom_most", 1.0, 1.3), ("min_seconds_per_photo", 0.5, 30),
                           ("max_seconds_per_photo", 1, 120), ("music_level", 0, 1), ("threads", 1, 16),
                           ("music_fade_in_seconds", 0, 10), ("music_fade_out_seconds", 0, 10)):
        number(settings.get(key), low, high, key)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", str(settings.get("background_colour") or "")):
        raise FilmError("film settings: background_colour must be six hex digits, for example 101014")
    renders = settings.get("renders")
    if not isinstance(renders, dict) or set(renders) != set(KINDS):
        raise FilmError("film settings: renders must hold exactly 'preview' and 'final'")
    for kind in KINDS:
        render = renders[kind]
        for key, low, high in (("width", 64, 3840), ("height", 64, 2160), ("fps", 5, 60),
                               ("still_scale", 1, 3), ("audio_bitrate_k", 16, 320), ("audio_rate", 8000, 48000)):
            number(render.get(key), low, high, "%s %s" % (kind, key))
        if render["width"] % 2 or render["height"] % 2:
            raise FilmError("film settings: the %s width and height must be even numbers" % kind)
        if render.get("audio_channels") not in (1, 2):
            raise FilmError("film settings: %s audio_channels must be 1 or 2" % kind)
        if render.get("video_bitrate_k") is None and render.get("crf") is None:
            raise FilmError("film settings: the %s render needs video_bitrate_k or crf" % kind)
        if not re.fullmatch(r"[A-Za-z0-9_]+\.mp4", str(render.get("file") or "")):
            raise FilmError("film settings: the %s file name must be a plain name ending in .mp4" % kind)
    preview, final = renders["preview"], renders["final"]
    if preview.get("band") is not True or preview.get("marker") is not True:
        raise FilmError("film settings: the preview must keep its PREVIEW band and its sound marker. "
                        "A clean film goes out only after payment, as the final render.")
    if final.get("band") is not False or final.get("marker") is not False:
        raise FilmError("film settings: the final film must be clean: no band and no marker")
    if preview["width"] > PREVIEW_MOST["width"] or preview["height"] > PREVIEW_MOST["height"]:
        raise FilmError("film settings: the preview may be at most %dx%d"
                        % (PREVIEW_MOST["width"], PREVIEW_MOST["height"]))
    if preview.get("video_bitrate_k") is None or preview["video_bitrate_k"] > PREVIEW_MOST["video_bitrate_k"]:
        raise FilmError("film settings: the preview needs a low video_bitrate_k (at most %d)"
                        % PREVIEW_MOST["video_bitrate_k"])
    if preview["fps"] > PREVIEW_MOST["fps"]:
        raise FilmError("film settings: the preview may have at most %d frames a second" % PREVIEW_MOST["fps"])
    if preview["audio_channels"] != 1:
        raise FilmError("film settings: the preview's sound is mono (audio_channels 1)")
    band = settings["preview_band"]
    number(band.get("band_opacity"), BAND_OPACITY_RANGE[0], BAND_OPACITY_RANGE[1], "preview_band band_opacity")
    number(band.get("text_opacity"), 0.3, 1.0, "preview_band text_opacity")
    number(band.get("height_share"), BAND_HEIGHT_RANGE[0], BAND_HEIGHT_RANGE[1], "preview_band height_share")
    number(band.get("seconds_to_cross_frame"), 2, 20, "preview_band seconds_to_cross_frame")
    number(band.get("seconds_to_cross_sideways"), 5, 120, "preview_band seconds_to_cross_sideways")
    if band.get("bands") not in (1, 2, 3, 4):
        raise FilmError("film settings: preview_band bands must be 1, 2, 3 or 4")
    marker = settings["preview_marker"]
    number(marker.get("interval_seconds"), 1, MARKER_INTERVAL_MOST, "preview_marker interval_seconds")
    number(marker.get("first_at_seconds"), 0, MARKER_INTERVAL_MOST, "preview_marker first_at_seconds")
    number(marker.get("tone_level"), 0.03, 0.5, "preview_marker tone_level")
    number(marker.get("file_gain"), 0.1, 1.0, "preview_marker file_gain")
    tones = marker.get("tone_hertz")
    if not isinstance(tones, list) or not tones or not all(
            isinstance(t, (int, float)) and 100 <= t <= 4000 for t in tones):
        raise FilmError("film settings: preview_marker tone_hertz must be a list of pitches from 100 to 4000")
    for text in (band.get("text"), settings["ai_line"].get("text")):
        if not text or not kitpng.can_write(text):
            raise FilmError("film settings: %r cannot be written in the block letters "
                            "(A to Z, 0 to 9 and a few marks only)" % (text,))
    if "AI" not in str(settings["ai_line"]["text"]).upper():
        raise FilmError('film settings: the line on every film must say it is AI-assisted (ai_line text)')
    number(settings["ai_line"].get("height_share"), 0.025, 0.1, "ai_line height_share")
    number(settings["ai_line"].get("margin_share"), 0, 0.1, "ai_line margin_share")
    number(settings["ai_line"].get("box_opacity"), 0, 1, "ai_line box_opacity")
    number(settings["ai_line"].get("text_opacity"), 0.6, 1, "ai_line text_opacity")
    lines = settings["end_card"].get("lines")
    if not isinstance(lines, list) or not lines or "AI" not in " ".join(map(str, lines)).upper():
        raise FilmError("film settings: the end card must say the film is AI-assisted (end_card lines)")
    return settings


def load_settings(path=None):
    settings = json.loads(json.dumps(DEFAULT_SETTINGS))
    try:
        with open(path or SETTINGS_PATH, encoding="utf-8") as handle:
            given = json.load(handle)
    except OSError as err:
        raise FilmError("could not read the film settings: %s" % err)
    except ValueError as err:
        raise FilmError("the film settings file is not valid JSON: %s" % err)
    if not isinstance(given, dict):
        raise FilmError("the film settings file must hold one { ... } object")
    _merge(settings, given)
    return check_settings(settings)


# ---------------------------------------------------------------------------
# What this ffmpeg has
# ---------------------------------------------------------------------------
def ffmpeg_facts():
    """{"filters": set, "encoders": set, "version": first line} read from the installed ffmpeg."""
    ffmpeg = kitmedia.find_tool("ffmpeg")
    kitmedia.find_tool("ffprobe")

    def names(flag):
        out = kitmedia.run([ffmpeg, "-hide_banner", flag], "asking ffmpeg what it has", timeout=60)
        found = set()
        for line in out.stdout.decode("utf-8", "replace").splitlines():
            parts = line.split()
            if len(parts) >= 3 and not parts[0].startswith("-") and "=" not in parts[0]:
                found.add(parts[1])
        return found

    version = kitmedia.run([ffmpeg, "-hide_banner", "-version"], "asking ffmpeg its version", timeout=60)
    return {"filters": names("-filters"), "encoders": names("-encoders"),
            "version": version.stdout.decode("utf-8", "replace").splitlines()[0].strip()}


def missing_parts(facts):
    return ([name for name in NEEDED_FILTERS if name not in facts["filters"]],
            [name for name in NEEDED_ENCODERS if name not in facts["encoders"]])


def check_text():
    facts = ffmpeg_facts()
    filters, encoders = missing_parts(facts)
    lines = [facts["version"]]
    if "drawtext" in facts["filters"]:
        lines.append("This ffmpeg has the drawtext filter. The film maker does not use it: the words are "
                     "drawn as PNG pictures, so a film looks the same on every computer.")
    else:
        lines.append("This ffmpeg has no text filter (no drawtext). That is expected: the PREVIEW band, the "
                     "AI-assisted line and the end card are drawn as PNG pictures in block letters.")
    if filters or encoders:
        lines.append("MISSING, so films cannot be made here: %s." % ", ".join(filters + encoders))
        return False, "\n".join(lines)
    lines.append("Everything the film maker needs is here (%d filters, %s)."
                 % (len(NEEDED_FILTERS), " and ".join(NEEDED_ENCODERS)))
    return True, "\n".join(lines)


# ---------------------------------------------------------------------------
# The order's files
# ---------------------------------------------------------------------------
def natural_key(name):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def renders_dir_for(order_dir):
    """orders/7 -> renders/7, next to the orders folder."""
    order_dir = os.path.abspath(order_dir)
    return os.path.join(os.path.dirname(os.path.dirname(order_dir)), "renders", os.path.basename(order_dir))


def load_film_file(order_dir):
    path = os.path.join(order_dir, "film.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as err:
        raise FilmError("film.json could not be read: %s" % err)
    if not isinstance(data, dict):
        raise FilmError("film.json must hold one { ... } object")
    known = {"photos", "music", "music_licence_checked_by", "voice_message", "voice_message_photo",
             "end_card_png"}
    extra = sorted(key for key in data if key not in known and not key.startswith("_"))
    if extra:
        raise FilmError("film.json has a field this tool does not know: %s. It knows: %s. There is no "
                        "moving-photo option and no paid extra." % (", ".join(extra), ", ".join(sorted(known))))
    return data


def _find(order_dir, name, what):
    """A file named in film.json: inside the order's folder first, then from the kit's folder."""
    name = str(name)
    tries = [name] if os.path.isabs(name) else [os.path.join(order_dir, name), os.path.join(ROOT, name)]
    for path in tries:
        if os.path.isfile(path):
            return os.path.abspath(path)
    raise FilmError("%s: there is no file %s" % (what, name))


def _file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def list_photos(order_dir, film_file):
    folder = os.path.join(order_dir, "photos")
    if not os.path.isdir(folder):
        raise FilmError("%s has no photos folder. Put the buyer's photos in %s." % (order_dir, folder))
    present = sorted((name for name in os.listdir(folder)
                      if name.lower().endswith(PHOTO_ENDINGS) and not name.startswith(".")), key=natural_key)
    other = sorted(name for name in os.listdir(folder)
                   if not name.startswith(".") and not name.lower().endswith(PHOTO_ENDINGS))
    wanted = film_file.get("photos")
    if wanted is None:
        names = present
    else:
        if not isinstance(wanted, list) or not all(isinstance(name, str) for name in wanted):
            raise FilmError('film.json: "photos" must be a list of file names')
        gone = [name for name in wanted if name not in present]
        if gone:
            raise FilmError("film.json names photos that are not in the photos folder: %s" % ", ".join(gone))
        names = wanted
    if not names:
        raise FilmError("there are no photos in %s (it takes %s files)" % (folder, ", ".join(PHOTO_ENDINGS)))
    return [os.path.join(folder, name) for name in names], other


def end_card_lines(settings, config):
    """The words of the generated end card, with the working name taken from config.js."""
    brand = str(config.get("brand_name") or "").strip()
    lines = []
    for line in settings["end_card"]["lines"]:
        text = str(line).replace("{brand}", brand).strip()
        if "{brand}" in str(line) and not brand:
            continue
        if not kitpng.can_write(text):
            raise FilmError(
                "the end card line %r cannot be written in the block letters (no %s). Supply a ready PNG: "
                'put it in the order\'s folder and name it in film.json as "end_card_png".'
                % (text, " ".join(kitpng.missing_letters(text))))
        lines.append(text.upper())
    site = str(config.get("site_url") or "").strip()
    if settings["end_card"].get("site_line") and kitconfig.is_filled(site):
        site = re.sub(r"^[a-z]+://", "", site, flags=re.I).split("/")[0]
        if site and kitpng.can_write(site):
            lines.append(site.upper())
    return lines


def _moves(index, most):
    """A slow pan or zoom for one still photo: (zoom from, zoom to, x from, x to, y from, y to).
    x and y run from 0 (left or top) to 1 (right or bottom). The photo itself is never altered."""
    pattern = index % 4
    if pattern == 0:
        return (1.0, most, 0.5, 0.5, 0.5, 0.5)
    if pattern == 1:
        return (most, 1.0, 0.5, 0.5, 0.4, 0.5)
    if pattern == 2:
        return (most, most, 0.15, 0.85, 0.5, 0.5)
    return (most, most, 0.85, 0.15, 0.5, 0.5)


def build_timeline(order_dir, settings, config=None):
    """Read one order's folder and work out the timeline both renders use.

    Returns a dict: order_id, stand_in_voice, segments (kind, file, start, seconds, move),
    narration, music, voice_message, end_card, total_seconds, warnings and id (a hash of
    everything that would change the film).
    """
    config = kitconfig.load_config() if config is None else config
    order_dir = os.path.abspath(order_dir)
    try:
        record = voice.load_script(order_dir)
        manifest = voice.load_narration(order_dir)
    except voice.VoiceError as err:
        raise FilmError(str(err))
    if not manifest.get("complete"):
        raise FilmError("the narration is not whole yet (%s of %s lines). Run the voice step without --first."
                        % (manifest.get("lines_made"), manifest.get("lines_total")))
    narration_file = os.path.join(order_dir, "audio", str(manifest.get("audio_file") or ""))
    if not os.path.isfile(narration_file):
        raise FilmError("the narration sound file is missing. Run the voice step again.")
    try:
        narration_seconds = kitmedia.wav_seconds(narration_file)
    except kitmedia.MediaError as err:
        raise FilmError(str(err))
    if narration_seconds <= 0:
        raise FilmError("the narration holds no sound. Run the voice step again.")

    film_file = load_film_file(order_dir)
    warnings = []
    photos, other = list_photos(order_dir, film_file)
    if other:
        warnings.append("Not used, because they are not %s files: %s."
                        % (", ".join(PHOTO_ENDINGS), ", ".join(other)))

    music = None
    track = str(film_file.get("music") or "").strip()
    if track:
        checked = str(film_file.get("music_licence_checked_by") or "").strip()
        if not kitconfig.is_filled(checked) or len(checked) < 2:
            raise FilmError('film.json names a music track but not who read its licence. Write a team '
                            'member\'s name in "music_licence_checked_by". It confirms the track is an '
                            "instrumental licensed for paid client films, and not a film song.")
        music = {"file": _find(order_dir, track, "the music track"), "licence_checked_by": checked}
    else:
        warnings.append("No music track is named in film.json, so this film has narration only.")

    voice_message = None
    if str(film_file.get("voice_message") or "").strip():
        message_file = _find(order_dir, film_file["voice_message"], "the buyer's voice message")
        seconds = kitmedia.probe(message_file)["duration"]
        if seconds <= 0:
            raise FilmError("the buyer's voice message holds no sound")
        if seconds > 60:
            warnings.append("The buyer's voice message is %.0f seconds long. The offer speaks of 20 seconds."
                            % seconds)
        photo = photos[-1]
        if film_file.get("voice_message_photo"):
            photo = os.path.join(order_dir, "photos", str(film_file["voice_message_photo"]))
            if not os.path.isfile(photo):
                raise FilmError("film.json: voice_message_photo %s is not in the photos folder"
                                % film_file["voice_message_photo"])
        voice_message = {"file": message_file, "seconds": seconds, "photo": photo}

    card = {"png": None, "lines": []}
    if str(film_file.get("end_card_png") or "").strip():
        card["png"] = _find(order_dir, film_file["end_card_png"], "the end card picture")
        try:
            kitpng.read_size(card["png"])
        except kitpng.PictureError as err:
            raise FilmError("the end card picture must be a PNG file: %s" % err)
    else:
        card["lines"] = end_card_lines(settings, config)

    lead_in, tail = float(settings["lead_in_seconds"]), float(settings["tail_seconds"])
    body = lead_in + narration_seconds + tail
    each = body / len(photos)
    if each < settings["min_seconds_per_photo"]:
        warnings.append("%d photos share %.0f seconds: %.1f seconds each, which is too quick to look at. "
                        "Use fewer photos (name them in film.json)." % (len(photos), body, each))
    if each > settings["max_seconds_per_photo"]:
        warnings.append("%d photos share %.0f seconds: %.1f seconds each, which is slow. Ask for more photos."
                        % (len(photos), body, each))

    segments, at = [], 0.0
    for index, photo in enumerate(photos):
        segments.append({"kind": "photo", "file": photo, "start": round(at, 3), "seconds": round(each, 3),
                         "move": _moves(index, float(settings["zoom_most"]))})
        at += each
    at = body
    if voice_message:
        segments.append({"kind": "voice_message", "file": voice_message["photo"], "start": round(at, 3),
                         "seconds": round(voice_message["seconds"] + 0.6, 3),
                         "move": (1.0, float(settings["zoom_most"]), 0.5, 0.5, 0.5, 0.5)})
        voice_message["start"] = round(at + 0.3, 3)
        at += voice_message["seconds"] + 0.6
    card_start = at
    segments.append({"kind": "end_card", "file": card["png"], "start": round(at, 3),
                     "seconds": float(settings["end_card_seconds"]), "move": (1.0, 1.0, 0.5, 0.5, 0.5, 0.5)})
    total = at + float(settings["end_card_seconds"])
    if music:
        music["start"] = 0.0
        music["end"] = round(body if voice_message else total, 3)
        music["level"] = float(settings["music_level"])

    ordered = record.get("seconds")
    if isinstance(ordered, (int, float)) and total > ordered + 15:
        warnings.append("The buyer ordered %d seconds. This film runs %.0f seconds. Shorten the script, "
                        "or tell the buyer the true length." % (ordered, total))
    stand_in = bool(manifest.get("stand_in"))
    if stand_in:
        warnings.append("The narration was made with a STAND-IN voice. This film is for testing only "
                        "and must not be sent to a buyer.")

    # Where each narration line starts, for the preview's sound marker. The voice step
    # joined the lines with one pause between each two; its length is what is left over.
    spoken = [float(line.get("seconds") or 0.0) for line in manifest["lines"]]
    pause = max(0.0, (narration_seconds - sum(spoken)) / (len(spoken) - 1)) if len(spoken) > 1 else 0.0
    said, at = [], lead_in
    for line, seconds in zip(manifest["lines"], spoken):
        said.append({"n": line.get("n"), "start": round(at, 3), "seconds": round(seconds, 3),
                     "text": str(line.get("text") or "")})
        at += seconds + pause

    timeline = {
        "order_id": voice.order_number(record, order_dir),
        "ai_assisted": True,
        "stand_in_voice": stand_in,
        "segments": segments,
        "narration": {"file": narration_file, "start": lead_in, "seconds": round(narration_seconds, 3),
                      "lines": said, "pause": round(pause, 3), "names": names_in_order(record, manifest)},
        "music": music,
        "voice_message": voice_message,
        "end_card": card,
        "end_card_start": round(card_start, 3),
        "total_seconds": round(total, 3),
        "warnings": warnings,
    }
    timeline["content_id"], timeline["id"] = timeline_ids(timeline, settings)
    return timeline


def names_in_order(record, manifest):
    """Every written form of a name the order gives: the names, what people are called,
    and the forms the script uses. The preview's sound marker keeps clear of them."""
    found = []
    for person in record.get("names") or []:
        if not isinstance(person, dict):
            continue
        forms = [person.get("name"), person.get("called"), person.get("address")] + list(person.get("in_script") or [])
        found += [" ".join(str(form).split()) for form in forms if form]
    found += [" ".join(str(row.get("written") or "").split()) for row in manifest.get("names") or []]
    names = []
    for name in found:
        if name and name.casefold() not in [have.casefold() for have in names]:
            names.append(name)
    return names


def timeline_ids(timeline, settings):
    """(what the order puts in the film, everything that changes the film): two short hashes of files' contents,
    times and words. The end card and the kit's settings are only in the second."""
    parts = []
    for segment in timeline["segments"]:
        parts.append([segment["kind"], _file_hash(segment["file"]) if segment["file"] else "",
                      segment["start"], segment["seconds"], list(segment["move"])])
    parts.append(["narration", _file_hash(timeline["narration"]["file"]), timeline["narration"]["start"]])
    if timeline["music"]:
        parts.append(["music", _file_hash(timeline["music"]["file"]), timeline["music"]["end"],
                      timeline["music"]["level"]])
    if timeline["voice_message"]:
        parts.append(["voice_message", _file_hash(timeline["voice_message"]["file"]),
                      timeline["voice_message"]["start"]])
    look = ["end_card", timeline["end_card"]["lines"], settings["ai_line"]["text"],
            settings["fade_seconds"], settings["blurred_surround"]]
    return tuple(hashlib.sha256(json.dumps(part, sort_keys=True).encode("utf-8")).hexdigest()[:16]
                 for part in (parts, parts + [look]))


def timeline_text(timeline, settings=None):
    lines = ["Order %s: one timeline, %.1f seconds. Timeline id %s."
             % (timeline["order_id"], timeline["total_seconds"], timeline["id"])]
    for segment in timeline["segments"]:
        what = {"photo": "photo", "voice_message": "photo under the buyer's own voice message",
                "end_card": "end card"}[segment["kind"]]
        name = os.path.basename(segment["file"]) if segment["file"] else "made by this tool"
        lines.append("  %6.1f to %6.1f  %s: %s" % (segment["start"], segment["start"] + segment["seconds"],
                                                  what, name))
    narration = timeline["narration"]
    lines.append("  narration (AI voice): %.1f to %.1f"
                 % (narration["start"], narration["start"] + narration["seconds"]))
    if timeline["music"]:
        lines.append("  music: %s, 0.0 to %.1f, licence read by %s" % (
            os.path.basename(timeline["music"]["file"]), timeline["music"]["end"],
            timeline["music"]["licence_checked_by"]))
    else:
        lines.append("  music: none")
    if timeline["voice_message"]:
        message = timeline["voice_message"]
        lines.append("  the buyer's own voice message, unchanged: %.1f to %.1f"
                     % (message["start"], message["start"] + message["seconds"]))
    if timeline["end_card"]["png"]:
        lines.append("  end card: the supplied picture %s" % os.path.basename(timeline["end_card"]["png"]))
    else:
        lines.append("  end card says: %s" % " / ".join(timeline["end_card"]["lines"]))
    lines.append('  on screen for the whole film: the small "AI-assisted" line')
    warnings = list(timeline["warnings"])
    if settings is not None:
        length = marker_seconds(settings)
        places = marker_places(settings, timeline, length)
        lines.append("  the preview's sound marker (%.1f seconds long), %d times:" % (length, len(places)))
        for place in places:
            lines.append("    %6.1f  %s" % (place["at"], place["where"]))
        warnings += marker_warnings(settings, timeline, places, length)
    for warning in warnings:
        lines.append("WARNING: %s" % warning)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Pictures laid over the film
# ---------------------------------------------------------------------------
def _alpha(share):
    return max(0, min(255, int(round(255 * float(share)))))


def _even(value):
    return int(math.ceil(value / 2.0) * 2)


def ai_line_picture(settings, height):
    """The small "AI-assisted" line, as a picture for a frame of the given height."""
    line = settings["ai_line"]
    dot = max(1, int(height * float(line["height_share"]) / kitpng.GLYPH_HEIGHT))
    pad = 2 * dot
    width, tall = kitpng.text_size(line["text"], dot)
    picture = kitpng.Canvas(width + 2 * pad, tall + 2 * pad, (0, 0, 0, _alpha(line["box_opacity"])))
    picture.text(pad, pad, line["text"], dot, (255, 255, 255, _alpha(line["text_opacity"])))
    return picture


def band_geometry(settings, width, height):
    """Where the PREVIEW bands are and how fast they move, for a frame of this size.

    The picture holds one more band than fits in the frame. It slides down by one band
    spacing and jumps back, which looks like bands moving down the frame without end.
    """
    band = settings["preview_band"]
    count = int(band["bands"])
    spacing = int(math.ceil(height / float(count)))
    tall = max(8, int(round(height * float(band["height_share"]))))
    dot = max(1, int(tall * 0.6 / kitpng.GLYPH_HEIGHT))
    word = kitpng.text_size(band["text"], dot)[0]
    step = word + max(8 * dot, word // 2)
    return {
        "count": count, "spacing": spacing, "tall": tall, "dot": dot, "word": word, "step": step,
        "speed_down": height / float(band["seconds_to_cross_frame"]),
        "speed_sideways": width / float(band["seconds_to_cross_sideways"]),
        "picture_width": (int(math.ceil(width / float(step))) + 1) * step,
        "picture_height": spacing * (count + 1),
    }


def band_picture(settings, width, height):
    band, shape = settings["preview_band"], band_geometry(settings, width, height)
    picture = kitpng.Canvas(shape["picture_width"], shape["picture_height"], (0, 0, 0, 0))
    for row in range(shape["count"] + 1):
        top = row * shape["spacing"]
        picture.rect(0, top, shape["picture_width"], shape["tall"], (0, 0, 0, _alpha(band["band_opacity"])))
        shift = (shape["step"] // 2) if row % 2 else 0
        text_top = top + (shape["tall"] - kitpng.GLYPH_HEIGHT * shape["dot"]) // 2
        at = shift - shape["step"]
        while at < shape["picture_width"]:
            if at >= 0 and at + shape["word"] <= shape["picture_width"]:
                picture.text(at, text_top, band["text"], shape["dot"],
                             (255, 255, 255, _alpha(band["text_opacity"])))
            at += shape["step"]
    return picture


def band_offset(shape, seconds):
    """(x, y) of the band picture's top left corner on the frame at a time. Same sums as ffmpeg's."""
    return (-math.fmod(seconds * shape["speed_sideways"], shape["step"]),
            -shape["spacing"] + math.fmod(seconds * shape["speed_down"], shape["spacing"]))


def band_rows(shape, height, seconds):
    """The frame rows (top, bottom) a band covers at a time."""
    _, top = band_offset(shape, seconds)
    rows = []
    for row in range(shape["count"] + 1):
        start, end = top + row * shape["spacing"], top + row * shape["spacing"] + shape["tall"]
        if end > 0 and start < height:
            rows.append((max(0.0, start), min(float(height), end)))
    return rows


def longest_time_free(settings, width, height):
    """The longest time, in seconds, that any one row of the frame goes without a band over it."""
    shape = band_geometry(settings, width, height)
    return (shape["spacing"] - shape["tall"]) / shape["speed_down"]


def end_card_picture(settings, lines, width, height):
    """The generated end card: a dark card with the AI line first and biggest."""
    red, green, blue = (int(settings["background_colour"][i:i + 2], 16) for i in (0, 2, 4))
    picture = kitpng.Canvas(width, height, (red, green, blue, 255))
    if not lines:
        return picture
    dots = []
    for index, line in enumerate(lines):
        dot = kitpng.dot_for_width(line, width * (0.62 if index == 0 else 0.5), largest=max(1, height // 60))
        dots.append(dot if index == 0 else min(dot, max(1, dots[0] * 2 // 3)))
    gap = dots[0] * kitpng.GLYPH_HEIGHT
    total = sum(dot * kitpng.GLYPH_HEIGHT for dot in dots) + gap * (len(lines) - 1)
    top = (height - total) // 2
    for index, (line, dot) in enumerate(zip(lines, dots)):
        shade = (255, 255, 255, 255) if index == 0 else (215, 215, 215, 255)
        picture.text_centred(top, line, dot, shade)
        top += dot * kitpng.GLYPH_HEIGHT + gap
    return picture


def marker_times(settings, total):
    """The points in the film, about every 20 seconds, that the sound marker is wanted near."""
    marker = settings["preview_marker"]
    times, at = [], float(marker["first_at_seconds"])
    while at < total - 1.0:
        times.append(round(at, 3))
        at += float(marker["interval_seconds"])
    return times or [round(max(0.0, total / 2.0 - 0.3), 3)]


def marker_seconds(settings):
    """How long the marker sound is: the two-note tone, or the recording the settings name."""
    marker = settings["preview_marker"]
    if str(marker.get("file") or "").strip():
        source = marker["file"] if os.path.isabs(marker["file"]) else os.path.join(ROOT, marker["file"])
        if not os.path.isfile(source):
            raise FilmError("film settings: the preview marker sound %s is not there" % marker["file"])
        return float(kitmedia.probe(source)["duration"])
    return 0.3 * len(marker["tone_hertz"])


def name_spans(line, names):
    """(start, end) in film seconds of every name in one narration line. The film maker has
    no timing for single words, so it takes the line as said at an even speed. That is an
    estimate; NAME_MARGIN_SECONDS is kept clear around it."""
    text = line["text"]
    spans = []
    if not text:
        return spans
    for name in names:
        for match in re.finditer(r"(?<!\w)%s(?!\w)" % re.escape(name), text, re.IGNORECASE):
            spans.append((line["start"] + line["seconds"] * match.start() / len(text),
                          line["start"] + line["seconds"] * match.end() / len(text)))
    return spans


def marker_places(settings, timeline, length):
    """Where the preview's sound marker starts. A list of {"at", "wanted", "where"}.

    For each wanted point (about every 20 seconds) that falls inside the narration, the
    marker goes to the nearest pause between two narration lines, centred in it, or to
    the silence just before or just after the narration. It never starts inside a line.
    A marker longer than the pause spills over the last sound of one line and the first
    sound of the next; a pause where a name could lie under that spill is not used.
    A point outside the narration keeps its own time.
    """
    narration = timeline["narration"]
    total = float(timeline["total_seconds"])
    start, end = float(narration["start"]), float(narration["start"]) + float(narration["seconds"])
    lines, names = narration.get("lines") or [], narration.get("names") or []
    slots = []
    if start >= length:
        slots.append({"at": start - length, "where": "in the silence before the narration begins"})
    for before, after in zip(lines, lines[1:]):
        gap_start, gap_end = before["start"] + before["seconds"], after["start"]
        if gap_end - gap_start < SHORTEST_PAUSE_SECONDS:
            continue
        spill = max(0.0, (length - (gap_end - gap_start)) / 2.0)
        if spill > 0:
            reach = spill + NAME_MARGIN_SECONDS
            if (any(name_end > gap_start - reach for _, name_end in name_spans(before, names))
                    or any(name_start < gap_end + reach for name_start, _ in name_spans(after, names))):
                continue
        slots.append({"at": (gap_start + gap_end - length) / 2.0,
                      "where": "in the pause after narration line %s" % before["n"]})
    slots.append({"at": end, "where": "in the silence after the narration ends"})

    places = []
    for point in marker_times(settings, total):
        if point + length <= start or point >= end:
            places.append({"at": point, "wanted": point, "where": "outside the narration"})
            continue
        free = [slot for slot in slots if not slot.get("taken")]
        if not free:
            continue
        slot = min(free, key=lambda one: (abs(one["at"] - point), one["at"]))
        slot["taken"] = True
        places.append({"at": slot["at"], "wanted": point, "where": slot["where"]})
    places.sort(key=lambda place: place["at"])
    apart = []
    for place in places:
        if not apart or place["at"] >= apart[-1]["at"] + length:
            apart.append(dict(place, at=round(max(0.0, place["at"]), 3)))
    return apart


def marker_warnings(settings, timeline, places, length):
    """Plain words for the person when the marker could not be kept to about every 20 seconds."""
    warnings = []
    interval = float(settings["preview_marker"]["interval_seconds"])
    times = [0.0] + [place["at"] for place in places] + [float(timeline["total_seconds"])]
    for earlier, later in zip(times, times[1:]):
        if later - earlier > 1.75 * interval:
            warnings.append("The preview has no sound marker between %.0f and %.0f seconds: no pause between "
                            "narration lines there is clear of a name. The moving PREVIEW band is still on "
                            "every frame." % (earlier, later))
    pause = float(timeline["narration"].get("pause") or 0.0)
    if len(timeline["narration"].get("lines") or []) > 1 and length > pause + 0.5:
        warnings.append("The marker sound is %.1f seconds long and the pause between narration lines is %.2f "
                        "seconds, so the marker covers the edges of two lines. Use a shorter marker sound."
                        % (length, pause))
    return warnings


def marker_sound_note(settings):
    """Says so when the marker in a preview is the chime and not the recorded word."""
    if str(settings["preview_marker"].get("file") or "").strip():
        return None
    return ('The marker sound in this preview is a chime, not the spoken word "preview". The page, the '
            'delivery page and message 05A tell the buyer that a soft voice says "preview". Before a preview '
            "goes to a buyer: record the word, name the file in tools/film_settings.json "
            "(preview_marker.file) and make the preview again.")


def marker_track(settings, timeline, out_path, work_dir, threads):
    """A sound file as long as the film: silence, with the soft marker at each marker place."""
    marker = settings["preview_marker"]
    total = float(timeline["total_seconds"])
    if str(marker.get("file") or "").strip():
        source = marker["file"] if os.path.isabs(marker["file"]) else os.path.join(ROOT, marker["file"])
        if not os.path.isfile(source):
            raise FilmError("film settings: the preview marker sound %s is not there" % marker["file"])
        wav = os.path.join(work_dir, "marker_source.wav")
        kitmedia.to_wav(source, wav, threads)
        blip = kitmedia.scale_frames(kitmedia.wav_frames(wav), float(marker["file_gain"]))
    else:
        blip = b"".join(kitmedia.tone_frames(0.3, hertz=float(pitch), level=float(marker["tone_level"]))
                        for pitch in marker["tone_hertz"])
    size = kitmedia.WAV_WIDTH * int(round(total * kitmedia.WAV_RATE))
    track = bytearray(size)
    length = len(blip) / float(kitmedia.WAV_WIDTH * kitmedia.WAV_RATE)
    for place in marker_places(settings, timeline, length):
        start = kitmedia.WAV_WIDTH * int(round(place["at"] * kitmedia.WAV_RATE))
        piece = blip[:max(0, size - start)]
        track[start:start + len(piece)] = piece
    kitmedia.write_wav(out_path, bytes(track))
    return out_path


# ---------------------------------------------------------------------------
# Rendering: the one code path
# ---------------------------------------------------------------------------
def _safe_link(source, work_dir, index):
    """A plain-named link to a photo. ffmpeg reads a "%" in a picture's file name as a
    pattern, and families name files as they like, so ffmpeg is never given the real name."""
    ending = os.path.splitext(source)[1].lower()
    link = os.path.join(work_dir, "source_%03d%s" % (index, ending if ending in PHOTO_ENDINGS else ".png"))
    try:
        os.symlink(os.path.abspath(source), link)
    except OSError:
        shutil.copyfile(source, link)
    return link


def prepare_still(source, target, width, height, settings, blurred, threads, shown_as=None):
    """Fit one photo, whole, inside a frame-shaped picture. The photo is not cropped or altered;
    the space around it is a dark blur of the same photo, or the plain background colour."""
    colour = "0x" + settings["background_colour"]
    if blurred:
        small_w, small_h = _even(width / 12.0), _even(height / 12.0)
        graph = ("[0:v]format=rgb24,split[a][b];"
                 "[a]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,gblur=sigma=3,"
                 "scale=%d:%d,colorchannelmixer=rr=0.4:gg=0.4:bb=0.4[bg];"
                 "[b]scale=%d:%d:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
                 "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[out]"
                 % (small_w, small_h, small_w, small_h, width, height, width, height))
    else:
        graph = ("[0:v]scale=%d:%d:force_original_aspect_ratio=decrease:flags=lanczos,"
                 "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=%s,setsar=1[out]" % (width, height, width, height, colour))
    try:
        kitmedia.run(kitmedia.ffmpeg_base(threads) + ["-i", source, "-filter_complex", graph, "-map", "[out]",
                                                      "-frames:v", "1", "-update", "1", "-q:v", "2", target],
                     "reading the picture %s" % os.path.basename(source), timeout=300)
    except kitmedia.MediaError as err:
        raise FilmError("the picture %s could not be read. Ask for it as a JPG or PNG. (%s)"
                        % (shown_as or os.path.basename(source), str(err).splitlines()[-1].strip()))
    return target


def _num(value):
    return ("%.5f" % value).rstrip("0").rstrip(".")


def frame_counts(timeline, fps):
    """Frames for each segment, so that the film's length is right to the frame."""
    counts, done, at = [], 0, 0.0
    for segment in timeline["segments"]:
        at = segment["start"] + segment["seconds"]
        upto = int(round(at * fps))
        counts.append(max(1, upto - done))
        done += counts[-1]
    return counts


def build_graph(timeline, render, settings, counts, inputs):
    """The ffmpeg filter graph for one render. `inputs` maps a name to its input number."""
    width, height, fps = int(render["width"]), int(render["height"]), int(render["fps"])
    fade = float(settings["fade_seconds"])
    parts, labels = [], []
    last = len(timeline["segments"]) - 1
    for index, (segment, frames) in enumerate(zip(timeline["segments"], counts)):
        z0, z1, x0, x1, y0, y1 = segment["move"]
        seconds = frames / float(fps)
        steps = max(1, frames - 1)
        chain = ("[%d:v]zoompan=z='%s+(%s)*on/%d':x='(iw-iw/zoom)*(%s+(%s)*on/%d)':"
                 "y='(ih-ih/zoom)*(%s+(%s)*on/%d)':d=%d:s=%dx%d:fps=%d,scale=out_range=tv,setsar=1,format=yuv420p"
                 % (index, _num(z0), _num(z1 - z0), steps, _num(x0), _num(x1 - x0), steps,
                    _num(y0), _num(y1 - y0), steps, frames, width, height, fps))
        length = min(fade, seconds / 4.0)
        if length > 0:
            chain += ",fade=t=in:st=0:d=%s" % _num(length)
            chain += ",fade=t=out:st=%s:d=%s" % (_num(seconds - (length * 2 if index == last else length)),
                                                 _num(length * 2 if index == last else length))
        parts.append(chain + "[s%d]" % index)
        labels.append("[s%d]" % index)
    parts.append("%sconcat=n=%d:v=1:a=0[stills]" % ("".join(labels), len(labels)))
    video = "[stills]"
    if render["band"]:
        shape = band_geometry(settings, width, height)
        parts.append("[stills][%d:v]overlay=x='-mod(t*%s,%d)':y='-%d+mod(t*%s,%d)':format=auto[banded]"
                     % (inputs["band"], _num(shape["speed_sideways"]), shape["step"],
                        shape["spacing"], _num(shape["speed_down"]), shape["spacing"]))
        video = "[banded]"
    # The AI line goes on last, above the band, so the band never covers it.
    margin = int(round(height * float(settings["ai_line"]["margin_share"])))
    parts.append("%s[%d:v]overlay=x=W-w-%d:y=H-h-%d:format=auto[lined]"
                 % (video, inputs["ai_line"], margin, margin))
    parts.append("[lined]format=yuv420p[v]")

    def form(name):
        """Bring one sound input to 48,000 Hz stereo without changing its level. ffmpeg's own
        mono-to-stereo step makes a mono sound 3 dB quieter, so a mono input is copied to both sides."""
        if inputs.get(name + "_channels") == 1:
            return "aformat=sample_fmts=fltp:sample_rates=48000,pan=stereo|c0=c0|c1=c0"
        return "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"

    narration = timeline["narration"]
    parts.append("[%d:a]%s,adelay=%d:all=1[nar]" % (inputs["narration"], form("narration"),
                                                    int(round(narration["start"] * 1000))))
    bed = "[nar]"
    if timeline["music"]:
        music = timeline["music"]
        fade_in = min(float(settings["music_fade_in_seconds"]), music["end"] / 3.0)
        fade_out = min(float(settings["music_fade_out_seconds"]), music["end"] / 3.0)
        parts.append("[%d:a]%s,atrim=0:%s,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=%s,afade=t=out:st=%s:d=%s,"
                     "volume=%s[mus]" % (inputs["music"], form("music"), _num(music["end"]), _num(fade_in),
                                         _num(music["end"] - fade_out), _num(fade_out), _num(music["level"])))
        parts.append("[nar][mus]amix=inputs=2:normalize=0:duration=longest:dropout_transition=0,"
                     "alimiter=limit=0.95:level=0[bed]")
        bed = "[bed]"
    # The buyer's own voice message joins after the limiter, at its own level: nothing here changes it.
    mixed = [bed]
    if timeline["voice_message"]:
        parts.append("[%d:a]%s,adelay=%d:all=1[own]" % (
            inputs["voice_message"], form("voice_message"), int(round(timeline["voice_message"]["start"] * 1000))))
        mixed.append("[own]")
    if render["marker"]:
        parts.append("[%d:a]%s[mark]" % (inputs["marker"], form("marker")))
        mixed.append("[mark]")
    # A mono film takes the plain mean of the two sides, set here so that ffmpeg's own
    # stereo-to-mono step (which would make the sound louder) is never used.
    down = ",pan=mono|c0=0.5*c0+0.5*c1" if int(render["audio_channels"]) == 1 else ""
    if len(mixed) > 1:
        parts.append("%samix=inputs=%d:normalize=0:duration=longest:dropout_transition=0%s,apad[a]"
                     % ("".join(mixed), len(mixed), down))
    else:
        parts.append("%s%sapad[a]" % (bed, (down.lstrip(",") + ",") if down else ""))
    return ";".join(parts)


def render(timeline, kind, settings, out_path, threads=None):
    """Render the timeline as a preview or as the final film. The same code makes both;
    only the numbers in settings["renders"][kind] differ. Returns facts about the file."""
    if kind not in KINDS:
        raise FilmError("a render is 'preview' or 'final', not %r" % (kind,))
    check_settings(settings)
    facts = ffmpeg_facts()
    filters, encoders = missing_parts(facts)
    if filters or encoders:
        raise kitmedia.MediaError("this computer's ffmpeg lacks: %s. Films cannot be made here."
                                  % ", ".join(filters + encoders))
    spec = settings["renders"][kind]
    threads = int(threads or settings["threads"])
    width, height, fps = int(spec["width"]), int(spec["height"]), int(spec["fps"])
    still_w, still_h = _even(width * float(spec["still_scale"])), _even(height * float(spec["still_scale"]))
    total = float(timeline["total_seconds"])
    started = time.time()
    work = tempfile.mkdtemp(prefix="kit_film_")
    try:
        stills = []
        for index, segment in enumerate(timeline["segments"]):
            still = os.path.join(work, "still_%03d.jpg" % index)
            if segment["kind"] == "end_card" and not segment["file"]:
                card = os.path.join(work, "end_card.png")
                end_card_picture(settings, timeline["end_card"]["lines"], still_w, still_h).save(card)
                prepare_still(card, still, still_w, still_h, settings, False, threads)
            else:
                blurred = bool(settings["blurred_surround"]) and segment["kind"] != "end_card"
                prepare_still(_safe_link(segment["file"], work, index), still, still_w, still_h,
                              settings, blurred, threads, shown_as=os.path.basename(segment["file"]))
            stills.append(still)

        argv = kitmedia.ffmpeg_base(threads)
        inputs = {}

        def add(name, path, before=(), sound=False):
            inputs[name] = len([word for word in argv if word == "-i"])
            if sound:
                inputs[name + "_channels"] = (kitmedia.stream_of(kitmedia.probe(path), "audio") or {}).get("channels")
            argv.extend(list(before) + ["-i", path])

        for index, still in enumerate(stills):
            add("still_%d" % index, still)
        add("ai_line", ai_line_picture(settings, height).save(os.path.join(work, "ai_line.png")))
        if spec["band"]:
            add("band", band_picture(settings, width, height).save(os.path.join(work, "band.png")))
        add("narration", timeline["narration"]["file"], sound=True)
        if timeline["music"]:
            add("music", timeline["music"]["file"], before=("-stream_loop", "-1"), sound=True)
        if timeline["voice_message"]:
            add("voice_message", timeline["voice_message"]["file"], sound=True)
        if spec["marker"]:
            add("marker", marker_track(settings, timeline, os.path.join(work, "marker.wav"), work, threads),
                sound=True)

        counts = frame_counts(timeline, fps)
        graph = build_graph(timeline, spec, settings, counts, inputs)
        argv += ["-filter_complex", graph, "-filter_complex_threads", str(threads),
                 "-map", "[v]", "-map", "[a]",
                 "-c:v", "libx264", "-preset", str(spec["x264_preset"]), "-pix_fmt", "yuv420p",
                 "-r", str(fps), "-g", str(fps * 2), "-threads", str(threads)]
        if spec.get("video_bitrate_k") is not None:
            most = int(spec.get("max_bitrate_k") or spec["video_bitrate_k"])
            argv += ["-b:v", "%dk" % spec["video_bitrate_k"], "-maxrate", "%dk" % most, "-bufsize", "%dk" % (2 * most)]
        else:
            argv += ["-crf", str(spec["crf"])]
            if spec.get("max_bitrate_k"):
                argv += ["-maxrate", "%dk" % spec["max_bitrate_k"], "-bufsize", "%dk" % (2 * spec["max_bitrate_k"])]
        argv += ["-c:a", "aac", "-b:a", "%dk" % spec["audio_bitrate_k"], "-ac", str(spec["audio_channels"]),
                 "-ar", str(spec["audio_rate"]), "-t", _num(sum(counts) / float(fps)),
                 "-metadata", "comment=%s%s" % ("PREVIEW, not the film. " if spec["band"] else "", AI_NOTE),
                 "-movflags", "+faststart", "-f", "mp4"]
        draft = os.path.join(work, "film.mp4")
        kitmedia.run(argv + [draft], "making the %s" % kind)
        made = kitmedia.probe(draft)
        picture, sound = kitmedia.stream_of(made, "video"), kitmedia.stream_of(made, "audio")
        if not picture or not sound or abs(made["duration"] - total) > 0.5:
            raise kitmedia.MediaError("the %s came out wrong (%.1f seconds, wanted %.1f). Nothing was kept."
                                      % (kind, made["duration"], total))
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        shutil.copyfile(draft, out_path + ".part")
        os.replace(out_path + ".part", out_path)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"kind": kind, "file": out_path, "seconds": round(made["duration"], 2),
            "size_bytes": os.path.getsize(out_path), "width": picture["width"], "height": picture["height"],
            "fps": picture["fps"], "audio_channels": sound["channels"],
            "render_seconds": round(time.time() - started, 1), "timeline_id": timeline["id"],
            "content_id": timeline["content_id"]}


# ---------------------------------------------------------------------------
# One order: make a preview or the final film, and keep a small log
# ---------------------------------------------------------------------------
def stand_in_marker(settings):
    """True when the preview's marker sound was made with a voice no listener has passed."""
    return os.path.basename(str(settings["preview_marker"].get("file") or "")).startswith(STAND_IN_PREFIX)


def output_name(timeline, settings, kind):
    stand_in = timeline["stand_in_voice"] or (kind == "preview" and stand_in_marker(settings))
    return (STAND_IN_PREFIX if stand_in else "") + settings["renders"][kind]["file"]


def read_render_log(out_dir):
    try:
        with open(os.path.join(out_dir, RENDER_LOG_NAME), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def notes_for(kind, log, timeline):
    """Things the person should know before sending a final film, from the order's render log."""
    notes = []
    if kind == "final":
        previews = [row for row in log if row.get("kind") == "preview"]
        if not previews:
            notes.append("No preview of this order was made on this computer. The buyer sees the whole "
                         "film as a preview before paying.")
        elif previews[-1].get("timeline_id") != timeline["id"]:
            notes.append("This film is not the same as the last preview made: a photo, the script, the "
                         "voice or the music changed since. After a change request that is expected. "
                         "Otherwise check before sending.")
    return notes


def tracker_lead(order_id, db_path=None):
    """The tracker's row for an order number, read without changing the tracker.
    None when the tracker has no data file, the order is not a lead number, or there is no such lead."""
    path = db_path or os.environ.get("KIT_TRACKER_DB") or tracker.DEFAULT_DB
    if not str(order_id).isdigit() or not os.path.isfile(path):
        return None
    try:
        book = sqlite3.connect(pathlib.Path(os.path.abspath(path)).as_uri() + "?mode=ro", uri=True)
        try:
            book.row_factory = sqlite3.Row
            row = book.execute("SELECT * FROM leads WHERE id = ?", (int(order_id),)).fetchone()
        finally:
            book.close()
    except sqlite3.Error as err:
        raise FilmError("the tracker's data file could not be read (%s). The clean film is not made "
                        "until the tracker can say whether this order is paid." % err)
    return dict(row) if row is not None else None


def final_allowed(order_id, db_path=None, sample=False):
    """Why the clean film may be made for this order: "paid", "known" (a family the team
    knows) or "sample". Raises FilmError, in plain words, when it may not."""
    lead = tracker_lead(order_id, db_path)
    if lead is not None:
        if lead.get("paid_at"):
            return "paid"
        if not lead.get("stranger"):
            return "known"
        raise FilmError(
            "the clean film is not made: the tracker does not show lead %s as paid. "
            "A stranger gets the clean film only after the money is in the account. "
            "Until then send the preview (python3 tools/film.py preview). When the payment is in, "
            "mark it (python3 tools/tracker.py paid %s --amount AMOUNT --method METHOD) and run this again.%s"
            % (order_id, order_id,
               " --sample does not change this: a sample is never a stranger's unpaid order." if sample else ""))
    if sample:
        return "sample"
    raise FilmError(
        "the clean film is not made: the tracker has no lead %s, so nothing shows this order as paid. "
        "If the order is in another tracker file, name it with --db PATH. If this film is a sample made "
        "from the team's own or made-up material and is nobody's order, add --sample." % order_id)


def make(order_dir, kind, settings, out_dir=None, threads=None, now=None, config=None,
         tracker_db=None, sample=False):
    """Make one render for an order. Returns (facts, timeline, notes for the person).

    A final film is made only when final_allowed() says so; nothing is rendered otherwise."""
    now = now or dt.datetime.now()
    timeline = build_timeline(order_dir, settings, config)
    allowed = final_allowed(timeline["order_id"], tracker_db, sample) if kind == "final" else None
    out_dir = os.path.abspath(out_dir or renders_dir_for(order_dir))
    log = read_render_log(out_dir)
    notes = notes_for(kind, log, timeline)
    if kind == "preview":
        length = marker_seconds(settings)
        notes += marker_warnings(settings, timeline, marker_places(settings, timeline, length), length)
        chime = marker_sound_note(settings)
        if chime:
            notes.append(chime)
        if stand_in_marker(settings):
            notes.append("The marker sound was made with a STAND-IN voice. This preview is for testing only and "
                         "must not be sent to a buyer.")
    if allowed == "known":
        notes.append("The tracker shows this lead as a family the team knows, not as paid. "
                     "That is why the clean film was made without a payment.")
    if allowed == "sample":
        notes.append("Made with --sample: the tracker has no lead with this number. "
                     "A sample is not a buyer's order and is not sent to a buyer as their film.")
    facts = render(timeline, kind, settings, os.path.join(out_dir, output_name(timeline, settings, kind)), threads)
    facts.update(made_at=now.strftime("%Y-%m-%dT%H:%M"), order_id=timeline["order_id"], ai_assisted=True,
                 stand_in_voice=timeline["stand_in_voice"] or (kind == "preview" and stand_in_marker(settings)),
                 file=os.path.basename(facts["file"]))
    if kind == "preview":
        facts["marker"] = str(settings["preview_marker"].get("file") or "")
    if allowed:
        facts["final_allowed_because"] = allowed
    log.append(facts)
    path = os.path.join(out_dir, RENDER_LOG_NAME)
    with open(path + ".part", "w", encoding="utf-8") as handle:
        json.dump(log, handle, indent=1)
        handle.write("\n")
    os.replace(path + ".part", path)
    facts["path"] = os.path.join(out_dir, facts["file"])
    return facts, timeline, notes


def result_text(facts, timeline, notes):
    kind = facts["kind"]
    lines = ["%s made: %s" % ("Preview" if kind == "preview" else "Final film", facts["path"]),
             "  %.1f seconds, %dx%d, %.1f MB, sound in %s. Made in %.0f seconds."
             % (facts["seconds"], facts["width"], facts["height"], facts["size_bytes"] / 1048576.0,
                "mono" if facts["audio_channels"] == 1 else "stereo", facts["render_seconds"])]
    if kind == "preview":
        lines.append("  It is the whole film with the moving PREVIEW band and the sound marker, which sits "
                     "in pauses between narration lines. Watch it once to the end before it goes to the "
                     "buyer: faces, names, facts, and that no marker lands on a name.")
    else:
        lines.append("  It is clean: no band, no marker. Send it only after the money is in the account "
                     "(tracker: paid). Watch it to the end first.")
        if facts["size_bytes"] > 64 * 1024 * 1024:
            lines.append("  It is over 64 MB: send it on WhatsApp as a document, not as a video.")
    lines.append('  The "AI-assisted" line is on screen for the whole film and on the end card.')
    for note in notes:
        lines.append("NOTE: %s" % note)
    for warning in timeline["warnings"]:
        lines.append("WARNING: %s" % warning)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Timing on this computer, with made-up pictures
# ---------------------------------------------------------------------------
def make_test_order(base, seconds, settings, photos=12, photo_size=(3000, 2250), threads=2):
    """A made-up order under `base` whose film runs about `seconds`: generated pictures,
    a beep for a voice, a tone for music. Returns the order's folder."""
    order_dir = os.path.join(base, "work", "timing")
    os.makedirs(os.path.join(order_dir, "photos"))
    wanted = seconds - settings["lead_in_seconds"] - settings["tail_seconds"] - settings["end_card_seconds"]
    line = "Yeh sirf samay naapne ki jaanch hai."
    voice_settings = voice.load_settings()
    pause = float(voice_settings["pause_between_lines_seconds"])
    count = max(1, int(round(wanted / (0.06 * len(line) + pause))))
    # Stretch each beep a little so the film comes out at the length asked for.
    voice_settings["providers"]["tone"]["seconds_per_character"] = ((wanted + pause) / count - pause) / len(line)
    record = {"order_id": "timing", "status": "ready", "ai_assisted": True, "seconds": seconds,
              "script": " ".join([line] * count), "names": [], "gaps": []}
    with open(os.path.join(order_dir, "script.json"), "w", encoding="utf-8") as handle:
        json.dump(record, handle)
    provider = voice.make_provider(voice_settings, "tone")
    voice.make_narration(order_dir, provider, voice_settings, "timing run", config={})
    for index in range(photos):
        wide, tall = photo_size if index % 3 else (photo_size[1], photo_size[0])
        kitmedia.run(kitmedia.ffmpeg_base(threads) + [
            "-f", "lavfi", "-i", "gradients=s=%dx%d:seed=%d:n=6" % (wide, tall, index + 1),
            "-vf", "noise=alls=14:allf=u", "-frames:v", "1", "-update", "1", "-q:v", "3",
            os.path.join(order_dir, "photos", "made_up_%02d.jpg" % (index + 1))],
            "making a made-up picture", timeout=300)
    kitmedia.write_wav(os.path.join(order_dir, "made_up_music.wav"), kitmedia.tone_frames(20.0, hertz=196.0))
    with open(os.path.join(order_dir, "film.json"), "w", encoding="utf-8") as handle:
        json.dump({"music": "made_up_music.wav", "music_licence_checked_by": "timing run (a generated tone)"}, handle)
    return order_dir


def timing_text(seconds, settings, threads=None):
    """Render a made-up film both ways, time each, delete everything. Returns the report."""
    base = tempfile.mkdtemp(prefix="kit_timing_")
    lines = ["Timing on this computer: a made-up %d-second film, 12 generated pictures of 3000x2250, "
             "a beep for a voice. %d ffmpeg thread(s)." % (seconds, int(threads or settings["threads"]))]
    try:
        order_dir = make_test_order(base, seconds, settings)
        timeline = build_timeline(order_dir, settings, config={"brand_name": "MADE-UP TEST"})
        for kind in KINDS:
            before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
            facts = render(timeline, kind, settings, os.path.join(base, kind + ".mp4"), threads)
            peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
            per_mb = 1048576.0 if sys.platform == "darwin" else 1024.0
            lines.append("  %-8s %.1f-second film at %dx%d: made in %.1f seconds, file %.1f MB%s"
                         % (kind, facts["seconds"], facts["width"], facts["height"], facts["render_seconds"],
                            facts["size_bytes"] / 1048576.0,
                            (", most memory used by one ffmpeg so far %.0f MB" % (peak / per_mb))
                            if peak >= before else ""))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    lines.append("Everything this run made has been deleted. Real photos are busier than generated "
                 "ones, so a real film can take longer.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Film maker: one timeline, two renders (a marked preview and a clean Full HD film). "
                    "Every film is AI-assisted and says so on screen. Photos stay still.")
    commands = parser.add_subparsers(dest="command")

    def order_command(name, help_text):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("order_dir", help="the order's folder, for example orders/7")
        sub.add_argument("--settings", default=None, help="another settings file (for tests)")
        return sub

    order_command("plan", "print the timeline and every warning; makes no film")
    for name, help_text in (("preview", "make the whole film, small and marked, for the buyer to see before paying"),
                            ("final", "make the clean Full HD film; refused for a lead the tracker does not "
                                      "show as paid")):
        sub = order_command(name, help_text)
        sub.add_argument("--out-dir", default=None, help="where to put the film (default: renders/<order>)")
        sub.add_argument("--threads", type=int, default=None, help="ffmpeg threads (default: from the settings)")
        if name == "final":
            sub.add_argument("--db", default=None,
                             help="the tracker's data file (default: orders/tracker.sqlite, or KIT_TRACKER_DB)")
            sub.add_argument("--sample", action="store_true",
                             help="a film from the team's own or made-up material that is nobody's order; "
                                  "refused if the tracker shows the number as a stranger who has not paid")
    check = commands.add_parser("check", help="say whether this computer's ffmpeg can make films")
    check.add_argument("--settings", default=None, help="another settings file (for tests)")
    timing = commands.add_parser("timing", help="time a made-up preview and final here, then delete them")
    timing.add_argument("--seconds", type=int, default=60, help="length of the made-up film (default 60)")
    timing.add_argument("--threads", type=int, default=None, help="ffmpeg threads (default: from the settings)")
    timing.add_argument("--settings", default=None, help="another settings file (for tests)")
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return EXIT_USAGE

    try:
        settings = load_settings(args.settings)
        if args.command == "check":
            ok, text = check_text()
            print(text)
            return EXIT_OK if ok else EXIT_MEDIA
        if args.command == "timing":
            if not 10 <= args.seconds <= 180:
                raise FilmError("--seconds must be from 10 to 180")
            print(timing_text(args.seconds, settings, args.threads))
            return EXIT_OK
        if args.command == "plan":
            print(timeline_text(build_timeline(args.order_dir, settings), settings))
            return EXIT_OK
        facts, timeline, notes = make(args.order_dir, args.command, settings, args.out_dir, args.threads,
                                      tracker_db=getattr(args, "db", None), sample=getattr(args, "sample", False))
        if facts["stand_in_voice"]:
            print(voice.STAND_IN_WARNING)
        print(result_text(facts, timeline, notes))
        return EXIT_OK
    except FilmError as err:
        print("film: %s" % err, file=sys.stderr)
        return EXIT_USAGE
    except (kitmedia.MediaError, kitpng.PictureError) as err:
        print("film: %s" % err, file=sys.stderr)
        return EXIT_MEDIA


if __name__ == "__main__":
    sys.exit(main())
