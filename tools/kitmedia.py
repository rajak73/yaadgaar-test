"""Shared sound and video helpers for the voice step and the film maker.

Standard library only. The heavy work is done by the ffmpeg already installed
on the laptop. Every call here waits for ffmpeg to finish before it returns,
so only one ffmpeg runs at a time (the build laptop has 8 GB of memory).

All working sound in this kit is one plain form: WAV, mono, 16-bit, 48,000
samples a second. Python's own wave module can read, join and measure that
form without any other tool.

Use:
    import kitmedia
    kitmedia.find_tool("ffmpeg")
    kitmedia.probe("film.mp4")["duration"]
    kitmedia.join_wavs([("file", "a.wav"), ("silence", 0.5), ("file", "b.wav")], "out.wav")
"""

import array
import json
import math
import os
import shutil
import subprocess
import sys
import wave

WAV_RATE = 48000          # samples a second
WAV_WIDTH = 2             # bytes a sample (16-bit)
DEFAULT_THREADS = 2       # a weak laptop: do not let ffmpeg take every core
DEFAULT_TIMEOUT = 1800    # seconds; a 2-minute film in Full HD must fit well inside this


class MediaError(Exception):
    """ffmpeg is missing, failed, or a sound file is not in the form the kit uses."""


def find_tool(name):
    """Full path of ffmpeg or ffprobe, or a MediaError that says what to do."""
    path = shutil.which(name)
    if not path:
        raise MediaError(
            "%s was not found. It is installed with ffmpeg. This kit installs nothing by itself: "
            "ask the person who looks after the laptop." % name)
    return path


def have_tool(name):
    return shutil.which(name) is not None


def run(argv, what, timeout=DEFAULT_TIMEOUT):
    """Run one program and wait for it. On failure raise MediaError with its last lines."""
    try:
        done = subprocess.run(argv, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise MediaError("%s: the program %s was not found" % (what, argv[0]))
    except subprocess.TimeoutExpired:
        raise MediaError("%s: stopped after %d seconds without finishing" % (what, timeout))
    if done.returncode != 0:
        tail = done.stderr.decode("utf-8", "replace").strip().splitlines()[-6:]
        raise MediaError("%s failed (exit code %d):\n  %s" % (what, done.returncode, "\n  ".join(tail)))
    return done


def ffmpeg_base(threads=None):
    """The start of every ffmpeg command line this kit uses."""
    return [find_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-threads", str(threads or DEFAULT_THREADS)]


def _rate(text):
    """'30000/1001' or '25/1' as a number of frames a second."""
    try:
        top, _, bottom = str(text).partition("/")
        return float(top) / float(bottom or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe(path):
    """Facts about a sound or video file, read with ffprobe.

    Returns {"duration": seconds, "size_bytes": n, "format": name, "fast_start": bool or None,
             "streams": [{"type", "codec", "width", "height", "fps", "pix_fmt",
                          "sample_rate", "channels", "duration"}]}
    """
    done = run([find_tool("ffprobe"), "-v", "error", "-print_format", "json",
                "-show_format", "-show_streams", path], "reading %s" % os.path.basename(path), timeout=120)
    try:
        data = json.loads(done.stdout.decode("utf-8", "replace"))
    except ValueError:
        raise MediaError("could not read the facts of %s" % path)
    streams = []
    for item in data.get("streams", []):
        streams.append({
            "type": item.get("codec_type", ""),
            "codec": item.get("codec_name", ""),
            "width": int(item.get("width") or 0),
            "height": int(item.get("height") or 0),
            "fps": round(_rate(item.get("avg_frame_rate") or item.get("r_frame_rate") or "0"), 3),
            "pix_fmt": item.get("pix_fmt", ""),
            "sample_rate": int(item.get("sample_rate") or 0),
            "channels": int(item.get("channels") or 0),
            "duration": float(item.get("duration") or 0.0),
        })
    info = data.get("format", {})
    return {
        "duration": float(info.get("duration") or 0.0),
        "size_bytes": int(info.get("size") or os.path.getsize(path)),
        "format": info.get("format_name", ""),
        "streams": streams,
    }


def stream_of(facts, kind):
    """The first stream of one kind ('video' or 'audio') from probe(), or None."""
    for stream in facts["streams"]:
        if stream["type"] == kind:
            return stream
    return None


def moov_before_mdat(path):
    """True when an MP4's index sits at the front, so a phone can start playing at once."""
    with open(path, "rb") as handle:
        head = handle.read(1024 * 1024)
    moov, mdat = head.find(b"moov"), head.find(b"mdat")
    return moov >= 0 and (mdat < 0 or moov < mdat)


# ---------------------------------------------------------------------------
# WAV work in plain Python
# ---------------------------------------------------------------------------
def wav_frames(path):
    """Samples of a kit-form WAV as bytes. A file in another form is refused."""
    try:
        with wave.open(path, "rb") as handle:
            form = (handle.getnchannels(), handle.getsampwidth(), handle.getframerate())
            if form != (1, WAV_WIDTH, WAV_RATE):
                raise MediaError("%s is not mono 16-bit %d Hz sound (it is %r)" % (path, WAV_RATE, form))
            return handle.readframes(handle.getnframes())
    except (wave.Error, EOFError, OSError) as err:
        raise MediaError("could not read the sound file %s: %s" % (path, err))


def wav_seconds(path):
    """Length of a kit-form WAV in seconds."""
    return len(wav_frames(path)) / float(WAV_WIDTH * WAV_RATE)


def write_wav(path, frames):
    """Write samples (bytes) as a kit-form WAV. Returns its length in seconds."""
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(WAV_WIDTH)
        handle.setframerate(WAV_RATE)
        handle.writeframes(frames)
    return len(frames) / float(WAV_WIDTH * WAV_RATE)


def silence_frames(seconds):
    return b"\x00" * (WAV_WIDTH * int(round(max(0.0, seconds) * WAV_RATE)))


def tone_frames(seconds, hertz=330.0, level=0.2):
    """A plain sine tone with a short fade at both ends. Used where a real voice
    cannot run (tests, a sandboxed shell). It is a beep, not a voice."""
    count = int(round(max(0.0, seconds) * WAV_RATE))
    fade = max(1, min(count // 2, int(0.02 * WAV_RATE)))
    step = 2.0 * math.pi * hertz / WAV_RATE
    peak = 32767.0 * level
    samples = array.array("h", bytes(2 * count))
    for index in range(count):
        edge = min(1.0, index / float(fade), (count - 1 - index) / float(fade))
        samples[index] = int(peak * edge * math.sin(step * index))
    if sys.byteorder == "big":
        samples.byteswap()
    return samples.tobytes()


def scale_frames(frames, gain):
    """The same samples, louder or softer by `gain` (1.0 = no change), without clipping wrap."""
    samples = array.array("h")
    samples.frombytes(frames[:len(frames) - len(frames) % 2])
    if sys.byteorder == "big":
        samples.byteswap()
    for index, value in enumerate(samples):
        samples[index] = max(-32768, min(32767, int(value * gain)))
    if sys.byteorder == "big":
        samples.byteswap()
    return samples.tobytes()


def join_wavs(parts, out_path):
    """Join sound files and silences, in order, into one kit-form WAV.

    parts: a list of ("file", path) and ("silence", seconds).
    Returns (total seconds, [start second of each "file" part]).
    """
    chunks, starts, at = [], [], 0
    for kind, value in parts:
        if kind == "file":
            frames = wav_frames(value)
            starts.append(at / float(WAV_WIDTH * WAV_RATE))
        elif kind == "silence":
            frames = silence_frames(value)
        else:
            raise MediaError("join_wavs: unknown part %r" % (kind,))
        chunks.append(frames)
        at += len(frames)
    total = write_wav(out_path, b"".join(chunks))
    return total, starts


# ---------------------------------------------------------------------------
# Changing a sound file's form with ffmpeg
# ---------------------------------------------------------------------------
def to_wav(source, target, threads=None):
    """Any sound file -> kit-form WAV. The sound itself is not altered."""
    run(ffmpeg_base(threads) + ["-i", source, "-vn", "-ac", "1", "-ar", str(WAV_RATE),
                                "-c:a", "pcm_s16le", "-f", "wav", target],
        "changing %s to WAV" % os.path.basename(source), timeout=300)
    if wav_seconds(target) <= 0:
        raise MediaError("%s holds no sound" % os.path.basename(source))
    return target


def to_m4a(source, target, bitrate="96k", threads=None):
    """A sound file -> an .m4a that plays in WhatsApp and on any phone."""
    run(ffmpeg_base(threads) + ["-i", source, "-vn", "-c:a", "aac", "-b:a", bitrate,
                                "-movflags", "+faststart", target],
        "making %s" % os.path.basename(target), timeout=300)
    return target
