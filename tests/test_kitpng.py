"""The small picture maker: PNG files written with zlib, and the block letters."""

import os
import shutil
import struct
import tempfile
import unittest
import zlib

from helpers import read

import kitpng


def decode(data):
    """Read back a PNG written by kitpng: (width, height, list of RGBA rows)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, chunks = 8, []
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        (crc,) = struct.unpack(">I", data[at + 8 + size:at + 12 + size])
        assert crc == zlib.crc32(kind + body) & 0xFFFFFFFF, "bad checksum in %r" % kind
        chunks.append((kind, body))
        at += 12 + size
    assert [kind for kind, _ in chunks] == [b"IHDR", b"IDAT", b"IEND"]
    width, height, depth, colour, _, _, _ = struct.unpack(">IIBBBBB", chunks[0][1])
    assert (depth, colour) == (8, 6)
    raw = zlib.decompress(chunks[1][1])
    step = 1 + 4 * width
    assert len(raw) == step * height
    rows = []
    for row in range(height):
        assert raw[row * step] == 0
        rows.append(raw[row * step + 1:(row + 1) * step])
    return width, height, rows


class Pictures(unittest.TestCase):
    def test_a_picture_is_a_real_png_with_the_pixels_that_were_drawn(self):
        picture = kitpng.Canvas(7, 5, (1, 2, 3, 4))
        picture.rect(2, 1, 3, 2, (250, 200, 150, 100))
        width, height, rows = decode(picture.png_bytes())
        self.assertEqual((width, height), (7, 5))
        self.assertEqual(rows[0], bytes((1, 2, 3, 4)) * 7)
        self.assertEqual(rows[1], bytes((1, 2, 3, 4)) * 2 + bytes((250, 200, 150, 100)) * 3 + bytes((1, 2, 3, 4)) * 2)
        self.assertEqual(rows[2], rows[1])
        self.assertEqual(rows[3], rows[0])

    def test_a_box_that_hangs_over_the_edge_is_cut_not_wrapped(self):
        picture = kitpng.Canvas(4, 4, (0, 0, 0, 0))
        picture.rect(-2, -2, 3, 3, (9, 9, 9, 9))
        picture.rect(3, 3, 10, 10, (7, 7, 7, 7))
        picture.rect(10, 10, 2, 2, (5, 5, 5, 5))
        self.assertEqual(picture.pixel(0, 0), (9, 9, 9, 9))
        self.assertEqual(picture.pixel(1, 0), (0, 0, 0, 0))
        self.assertEqual(picture.pixel(3, 3), (7, 7, 7, 7))
        self.assertEqual(picture.pixel(2, 3), (0, 0, 0, 0))

    def test_a_saved_picture_can_be_measured(self):
        folder = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = kitpng.Canvas(33, 21).save(os.path.join(folder, "a.png"))
        self.assertEqual(kitpng.read_size(path), (33, 21))
        with open(os.path.join(folder, "b.png"), "wb") as handle:
            handle.write(b"this is not a picture, it is text")
        with self.assertRaises(kitpng.PictureError):
            kitpng.read_size(os.path.join(folder, "b.png"))

    def test_a_silly_size_is_refused(self):
        for width, height in ((0, 5), (5, 0), (9000, 5)):
            with self.assertRaises(kitpng.PictureError):
                kitpng.Canvas(width, height)


class BlockLetters(unittest.TestCase):
    def test_every_letter_is_five_by_seven_and_no_two_are_alike(self):
        seen = {}
        for letter, rows in kitpng._GLYPHS.items():
            with self.subTest(letter):
                self.assertEqual(len(rows), kitpng.GLYPH_HEIGHT)
                for row in rows:
                    self.assertEqual(len(row), kitpng.GLYPH_WIDTH)
                    self.assertEqual(set(row) - set("#."), set())
                self.assertNotIn(rows, seen, "%r looks the same as %r" % (letter, seen.get(rows)))
                seen[rows] = letter
                if letter != " ":
                    self.assertIn("#", "".join(rows))

    def test_it_has_the_words_a_film_needs(self):
        for words in ("PREVIEW", "AI-ASSISTED", "AI-ASSISTED FILM", "MADE BY", "0123456789",
                      "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "example.invalid/film?ref=k7q2"):
            self.assertTrue(kitpng.can_write(words), words)

    def test_small_letters_are_drawn_as_capitals(self):
        small, big = kitpng.Canvas(60, 9), kitpng.Canvas(60, 9)
        small.text(1, 1, "preview", 1, (255, 255, 255, 255))
        big.text(1, 1, "PREVIEW", 1, (255, 255, 255, 255))
        self.assertEqual(small.png_bytes(), big.png_bytes())

    def test_a_letter_is_drawn_dot_for_dot(self):
        picture = kitpng.Canvas(12, 16, (0, 0, 0, 0))
        picture.text(1, 1, "T", 2, (255, 255, 255, 255))
        for row, line in enumerate(kitpng.glyph("T")):
            for col, mark in enumerate(line):
                for dy in (0, 1):
                    for dx in (0, 1):
                        got = picture.pixel(1 + 2 * col + dx, 1 + 2 * row + dy)
                        self.assertEqual(got[3], 255 if mark == "#" else 0, (row, col))

    def test_the_width_of_a_line_is_known_before_it_is_drawn(self):
        self.assertEqual(kitpng.text_size("AB", 1), (11, 7))
        self.assertEqual(kitpng.text_size("PREVIEW", 3), ((7 * 5 + 6) * 3, 21))
        self.assertEqual(kitpng.text_size("", 3), (0, 21))
        self.assertEqual(kitpng.dot_for_width("PREVIEW", 100), 2)
        self.assertEqual(kitpng.dot_for_width("PREVIEW", 10), 1)

    def test_hindi_letters_are_refused_with_a_plain_reason(self):
        self.assertFalse(kitpng.can_write("यादगार"))
        self.assertEqual(kitpng.missing_letters("AI फ़िल्म AI")[0], "फ")
        with self.assertRaises(kitpng.PictureError) as caught:
            kitpng.Canvas(50, 10).text(0, 0, "यादगार", 1, (255, 255, 255, 255))
        self.assertIn("no Hindi letters", str(caught.exception))
        self.assertIn("ready PNG", str(caught.exception))

    def test_the_module_uses_zlib_and_nothing_outside_the_standard_library(self):
        source = read("tools", "kitpng.py")
        self.assertIn("import zlib", source)
        self.assertNotIn("PIL", source)


if __name__ == "__main__":
    unittest.main()
