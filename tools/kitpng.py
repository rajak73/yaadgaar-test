"""A tiny picture maker: PNG files written with zlib, and a block-letter font.

Standard library only. The ffmpeg on the build laptop has no text filter
(no drawtext), so the film maker cannot ask ffmpeg to write words on a film.
The few Latin words a film needs ("PREVIEW", "AI-ASSISTED", the end card) are
drawn here as PNG pictures, and ffmpeg lays those pictures over the film.

The font is 5 dots wide and 7 dots high, capitals only. Small letters are
drawn as capitals. It has A to Z, 0 to 9 and a few marks. It has NO Hindi
letters: a Hindi end card must be supplied as a ready PNG by a person.

Use:
    import kitpng
    picture = kitpng.Canvas(640, 80, (0, 0, 0, 90))
    picture.text(10, 10, "PREVIEW", 6, (255, 255, 255, 160))
    picture.save("band.png")
"""

import struct
import zlib

GLYPH_WIDTH = 5
GLYPH_HEIGHT = 7
GLYPH_GAP = 1             # empty dots between two letters
LINE_GAP = 3              # empty dots between two lines

_GLYPHS = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
    "-": (".....", ".....", ".....", ".###.", ".....", ".....", "....."),
    "_": (".....", ".....", ".....", ".....", ".....", ".....", "#####"),
    ".": (".....", ".....", ".....", ".....", ".....", ".##..", ".##.."),
    ",": (".....", ".....", ".....", ".....", ".##..", "..#..", ".#..."),
    ":": (".....", ".##..", ".##..", ".....", ".##..", ".##..", "....."),
    "/": ("....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."),
    "'": ("..#..", "..#..", ".#...", ".....", ".....", ".....", "....."),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    "?": (".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "=": (".....", ".....", "#####", ".....", "#####", ".....", "....."),
    "(": ("...#.", "..#..", ".#...", ".#...", ".#...", "..#..", "...#."),
    ")": (".#...", "..#..", "...#.", "...#.", "...#.", "..#..", ".#..."),
    "&": (".##..", "#..#.", "#.#..", ".#...", "#.#.#", "#..#.", ".##.#"),
    "@": (".###.", "#...#", "#.###", "#.#.#", "#.###", "#....", ".###."),
}


class PictureError(Exception):
    """The picture cannot be drawn; the message says why in plain words."""


def can_write(text):
    """True when every letter of the text is in the block-letter font."""
    return all(letter in _GLYPHS for letter in str(text).upper())


def missing_letters(text):
    """The letters of the text that the font does not have, each once, in order."""
    found = []
    for letter in str(text).upper():
        if letter not in _GLYPHS and letter not in found:
            found.append(letter)
    return found


def glyph(letter):
    return _GLYPHS[letter.upper()]


def text_size(text, dot):
    """(width, height) in pixels of one line of text drawn with dots of `dot` pixels."""
    count = len(str(text))
    if not count:
        return 0, GLYPH_HEIGHT * dot
    return (count * GLYPH_WIDTH + (count - 1) * GLYPH_GAP) * dot, GLYPH_HEIGHT * dot


def dot_for_width(text, width, largest=64):
    """The largest dot size at which the text is no wider than `width` pixels (at least 1)."""
    dots = max(1, text_size(text, 1)[0])
    return max(1, min(largest, int(width) // dots))


class Canvas:
    """A picture held in memory as RGBA bytes. (0, 0) is the top left corner."""

    def __init__(self, width, height, colour=(0, 0, 0, 0)):
        width, height = int(width), int(height)
        if width < 1 or height < 1 or width > 8192 or height > 8192:
            raise PictureError("a picture must be 1 to 8192 pixels on each side, not %dx%d" % (width, height))
        self.width, self.height = width, height
        self.rows = [bytearray(bytes(colour) * width) for _ in range(height)]

    def rect(self, x, y, width, height, colour):
        """Fill a box with one colour. Parts outside the picture are left out. No blending."""
        x0, y0 = max(0, int(x)), max(0, int(y))
        x1, y1 = min(self.width, int(x) + int(width)), min(self.height, int(y) + int(height))
        if x1 <= x0 or y1 <= y0:
            return
        strip = bytes(colour) * (x1 - x0)
        for row in range(y0, y1):
            self.rows[row][4 * x0:4 * x1] = strip

    def text(self, x, y, text, dot, colour):
        """Draw one line of block letters with its top left corner at (x, y).
        Each dot of a letter is a square of `dot` pixels. Returns the width drawn."""
        text = str(text).upper()
        gone = missing_letters(text)
        if gone:
            raise PictureError(
                "the block-letter font has no %s. It has only A to Z, 0 to 9 and a few marks, "
                "and no Hindi letters. Supply a ready PNG picture instead." % " ".join(repr(g) for g in gone))
        dot = int(dot)
        if dot < 1:
            raise PictureError("the letter size must be 1 or more")
        at = int(x)
        for letter in text:
            for row, line in enumerate(_GLYPHS[letter]):
                start = None
                for col in range(GLYPH_WIDTH + 1):
                    filled = col < GLYPH_WIDTH and line[col] == "#"
                    if filled and start is None:
                        start = col
                    elif not filled and start is not None:
                        self.rect(at + start * dot, int(y) + row * dot, (col - start) * dot, dot, colour)
                        start = None
            at += (GLYPH_WIDTH + GLYPH_GAP) * dot
        return text_size(text, dot)[0]

    def text_centred(self, y, text, dot, colour):
        width = text_size(text, dot)[0]
        self.text((self.width - width) // 2, y, text, dot, colour)

    def pixel(self, x, y):
        return tuple(self.rows[y][4 * x:4 * x + 4])

    def png_bytes(self):
        raw = b"".join(b"\x00" + bytes(row) for row in self.rows)

        def chunk(kind, data):
            return (struct.pack(">I", len(data)) + kind + data
                    + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

        head = struct.pack(">IIBBBBB", self.width, self.height, 8, 6, 0, 0, 0)   # 8-bit RGBA
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head)
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))

    def save(self, path):
        with open(path, "wb") as handle:
            handle.write(self.png_bytes())
        return path


def read_size(path):
    """(width, height) of a PNG file, or a PictureError when it is not a PNG."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(24)
    except OSError as err:
        raise PictureError("could not read %s: %s" % (path, err))
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise PictureError("%s is not a PNG picture" % path)
    return struct.unpack(">II", head[16:24])
