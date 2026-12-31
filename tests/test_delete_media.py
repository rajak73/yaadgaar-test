"""Delete tools: one order on request, and the unpaid orders past 7 days. Made-up files only."""

import contextlib
import datetime as dt
import io
import json
import os
import re
import shutil
import tempfile
import unittest

from helpers import ROOT, make_order_folder, read

import delete_media
import film
import tracker

TODAY = dt.date(2027, 1, 13)


_BEFORE = {}


def _real_folders():
    """What is in the kit's real orders and renders folders (normally nothing, or not there at all)."""
    found = {}
    for name in ("orders", "renders"):
        path = os.path.join(ROOT, name)
        found[name] = sorted(os.listdir(path)) if os.path.isdir(path) else None
    return found


def setUpModule():
    _BEFORE.update(_real_folders())


def tearDownModule():
    if _real_folders() != _BEFORE:
        raise AssertionError("a delete test touched the kit's real orders or renders folder")


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = delete_media.main(argv)
    return code, out.getvalue(), err.getvalue()


class DeleteCase(unittest.TestCase):
    def setUp(self):
        # make_order_folder() gives <base>/work/<lead>/ with a made-up family's order.json and script.
        self.base, _ = make_order_folder(self, "anniversary", lead="1")
        self.orders = os.path.join(self.base, "work")
        self.db = os.path.join(self.orders, "t.sqlite")
        shutil.rmtree(os.path.join(self.orders, "1"))

    def fill(self, lead, family="anniversary"):
        """Put a made-up family's files where the kit would: photos, audio, a voice message, films."""
        _, made = make_order_folder(self, family, lead=str(lead))
        order_dir = os.path.join(self.orders, str(lead))
        shutil.move(made, order_dir)
        for folder in ("photos", os.path.join("audio", "cache")):
            os.makedirs(os.path.join(order_dir, folder))
        for name in ("photos/01.jpg", "photos/02.jpg", "photos/IMG-WA0003.jpeg", "audio/narration.wav",
                     "audio/names_only.m4a", "audio/cache/aa.wav", "voice_message.m4a", "film.json"):
            with open(os.path.join(order_dir, name), "wb") as handle:
                handle.write(b"made-up bytes, not a real file " * 10)
        renders = film.renders_dir_for(order_dir)
        os.makedirs(renders)
        for name in ("preview_360p.mp4", "film_1080p.mp4", "renders.json"):
            with open(os.path.join(renders, name), "wb") as handle:
                handle.write(b"made-up bytes " * 10)
        return order_dir, renders

    def book(self):
        book = tracker.Tracker(self.db)
        self.addCleanup(book.close)
        return book

    def log(self):
        path = os.path.join(self.orders, "deletion_log.txt")
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as handle:
            return handle.read()


class OneOrderOnRequest(DeleteCase):
    def test_a_dry_run_is_the_default_and_deletes_nothing(self):
        order_dir, renders = self.fill(7)
        lines = delete_media.delete_order(self.orders, "7", today=TODAY)
        text = "\n".join(lines)
        self.assertIn("DRY RUN: nothing was deleted", text)
        self.assertIn("photos: 3 files", text)
        self.assertIn("audio: 4 files", text)
        self.assertIn("films: 2 files", text)
        self.assertIn("--confirm", text)
        self.assertTrue(os.path.isfile(os.path.join(order_dir, "photos", "01.jpg")))
        self.assertTrue(os.path.isfile(os.path.join(renders, "film_1080p.mp4")))
        self.assertEqual(self.log(), "")
        code, out, err = run_cli(["order", "7", "--orders-dir", self.orders, "--db", self.db])
        self.assertEqual(code, 0, err)
        self.assertIn("DRY RUN", out)
        self.assertTrue(os.path.isdir(order_dir))
        self.assertFalse(os.path.exists(self.db), "a dry run must not even make a tracker file")

    def test_confirm_deletes_photos_audio_films_and_the_text_files_of_that_order_only(self):
        order_dir, renders = self.fill(7)
        other_dir, other_renders = self.fill(8, "birthday")
        code, out, err = run_cli(["order", "7", "--confirm", "--orders-dir", self.orders, "--db", self.db,
                                  "--today", "2027-01-13"])
        self.assertEqual(code, 0, err)
        self.assertFalse(os.path.exists(order_dir))
        self.assertFalse(os.path.exists(renders))
        self.assertTrue(os.path.isfile(os.path.join(other_dir, "photos", "01.jpg")))
        self.assertTrue(os.path.isfile(os.path.join(other_dir, "order.json")))
        self.assertTrue(os.path.isfile(os.path.join(other_renders, "preview_360p.mp4")))
        self.assertIn("DELETED:", out)
        self.assertIn("WhatsApp chat on the team's phone", out)
        self.assertIn("tell the family it is done", out)

    def test_the_log_line_is_the_date_and_the_order_number_and_nothing_else(self):
        order_dir, _ = self.fill(7)
        with open(os.path.join(order_dir, "order.json"), encoding="utf-8") as handle:
            order = json.load(handle)
        delete_media.delete_order(self.orders, "7", confirm=True, today=TODAY)
        self.assertEqual(self.log(), "2027-01-13 order 7 deleted\n")
        for person in order["people"]:
            for word in person["name"].split():
                self.assertNotIn(word, self.log())
        self.assertNotIn(".jpg", self.log())
        self.fill(8, "birthday")
        delete_media.delete_order(self.orders, "8", confirm=True, today=dt.date(2027, 1, 14))
        self.assertEqual(self.log(), "2027-01-13 order 7 deleted\n2027-01-14 order 8 deleted\n")
        for line in self.log().splitlines():
            self.assertRegex(line, r"^\d{4}-\d{2}-\d{2} order [A-Za-z0-9_-]+ deleted$")

    def test_the_tracker_is_told_and_keeps_its_row(self):
        book = self.book()
        book.add_lead("ad-meta1", True, "anniversary", None, "hindi", 60, dt.datetime(2027, 1, 5, 9, 0))
        book.photos(1, dt.datetime(2027, 1, 5, 10, 0))
        self.fill(1)
        lines = delete_media.delete_order(self.orders, "1", confirm=True, today=TODAY, db_path=self.db)
        self.assertTrue(any(line.startswith("Tracker: Lead 1: photos, audio and renders deleted on 2027-01-13")
                            for line in lines))
        self.assertEqual(book.lead(1)["deleted_on"], "2027-01-13")
        self.assertEqual(book.lead(1)["source"], "ad-meta1")

    def test_a_lead_the_tracker_does_not_know_is_still_deleted(self):
        self.book()
        order_dir, _ = self.fill(44)
        lines = delete_media.delete_order(self.orders, "44", confirm=True, today=TODAY, db_path=self.db)
        self.assertFalse(os.path.exists(order_dir))
        self.assertTrue(any("not marked" in line for line in lines))
        self.assertIn("order 44 deleted", self.log())

    def test_an_order_that_is_not_there_is_said_plainly_and_not_logged(self):
        lines = delete_media.delete_order(self.orders, "99", confirm=True, today=TODAY)
        self.assertIn("nothing was found", lines[0])
        self.assertEqual(self.log(), "")
        self.fill(7)
        delete_media.delete_order(self.orders, "7", confirm=True, today=TODAY)
        again = delete_media.delete_order(self.orders, "7", confirm=True, today=dt.date(2027, 1, 20))
        self.assertIn("The log says it was deleted on 2027-01-13", again[0])
        self.assertEqual(self.log().count("order 7 deleted"), 1)

    def test_only_films_left_are_still_found_and_deleted(self):
        order_dir, renders = self.fill(7)
        shutil.rmtree(order_dir)
        delete_media.delete_order(self.orders, "7", confirm=True, today=TODAY)
        self.assertFalse(os.path.exists(renders))
        self.assertIn("order 7 deleted", self.log())

    def test_a_name_that_could_point_elsewhere_is_refused(self):
        self.fill(7)
        outside = os.path.join(self.base, "keep_me")
        os.makedirs(outside)
        for bad in ("../keep_me", "..", ".", "", "7/photos", "/etc", "a b", "-rf", "*"):
            with self.subTest(bad):
                with self.assertRaises(delete_media.DeleteError):
                    delete_media.delete_order(self.orders, bad, confirm=True, today=TODAY)
        code, out, err = run_cli(["order", "../keep_me", "--confirm", "--orders-dir", self.orders])
        self.assertEqual(code, 2)
        self.assertTrue(os.path.isdir(outside))
        self.assertTrue(os.path.isdir(os.path.join(self.orders, "7", "photos")))
        self.assertEqual(self.log(), "")

    def test_a_link_to_another_folder_is_not_followed(self):
        outside = os.path.join(self.base, "somewhere_else")
        os.makedirs(outside)
        with open(os.path.join(outside, "keep.txt"), "w", encoding="utf-8") as handle:
            handle.write("keep")
        os.symlink(outside, os.path.join(self.orders, "12"))
        with self.assertRaises(delete_media.DeleteError):
            delete_media.delete_order(self.orders, "12", confirm=True, today=TODAY)
        self.assertTrue(os.path.isfile(os.path.join(outside, "keep.txt")))


class UnpaidPastSevenDays(DeleteCase):
    def setUp(self):
        super().setUp()
        book = self.book()
        self.b = book

        def lead(day, stranger=True):
            book.add_lead("ad-meta1", stranger, "anniversary", None, "hindi", 60, dt.datetime(2027, 1, day, 9, 0))
            book.photos(book.last_id, dt.datetime(2027, 1, day, 10, 0))
            return book.last_id

        self.old_unpaid = lead(5)             # 8 days before 13 January: due
        self.just_due = lead(6)               # exactly 7 days: due
        self.young = lead(7)                  # 6 days: not yet
        self.paid = lead(4)                   # old, but paid
        book.preview(self.paid, dt.datetime(2027, 1, 4, 11, 0))
        book.paid(self.paid, 999, "upi-qr", None, None, None, dt.datetime(2027, 1, 4, 12, 0))
        self.known = lead(2, stranger=False)  # a family the team knows
        self.no_files = lead(3)               # due, but nothing on this computer
        for number in (self.old_unpaid, self.just_due, self.young, self.paid, self.known):
            self.fill(number)

    def test_it_lists_only_unpaid_strangers_whose_photos_are_seven_or_more_days_old(self):
        groups = delete_media.unpaid_orders(self.b, self.orders, TODAY)
        self.assertEqual([row["lead"] for row in groups["due"]], [self.old_unpaid, self.just_due, self.no_files])
        self.assertEqual([row["days"] for row in groups["due"]], [8, 7, 10])
        self.assertEqual([row["lead"] for row in groups["soon"]], [self.young])
        self.assertEqual([row["lead"] for row in groups["known"]], [self.known])
        self.assertEqual(delete_media.UNPAID_DAYS, 7)

    def test_without_confirm_it_only_lists(self):
        code, out, err = run_cli(["unpaid", "--orders-dir", self.orders, "--db", self.db, "--today", "2027-01-13"])
        self.assertEqual(code, 0, err)
        self.assertIn("lead %-4s photos arrived 2027-01-05 (8 days ago)" % self.old_unpaid, out)
        self.assertIn("(7 days ago)", out)
        self.assertIn("Due soon: lead %d" % self.young, out)
        self.assertIn("lead %d is a family the team knows" % self.known, out)
        self.assertIn("No files here for lead %d" % self.no_files, out)
        self.assertIn("DRY RUN: nothing was deleted", out)
        self.assertNotIn("lead %-4s photos arrived 2027-01-04" % self.paid, out)
        for number in (self.old_unpaid, self.just_due, self.young, self.paid, self.known):
            self.assertTrue(os.path.isdir(os.path.join(self.orders, str(number), "photos")))
        self.assertEqual(self.log(), "")

    def test_with_confirm_it_deletes_the_due_orders_and_leaves_the_rest(self):
        code, out, err = run_cli(["unpaid", "--confirm", "--orders-dir", self.orders, "--db", self.db,
                                  "--today", "2027-01-13"])
        self.assertEqual(code, 0, err)
        for number in (self.old_unpaid, self.just_due):
            self.assertFalse(os.path.exists(os.path.join(self.orders, str(number))), number)
            self.assertFalse(os.path.exists(os.path.join(self.base, "renders", str(number))), number)
            self.assertEqual(self.b.lead(number)["deleted_on"], "2027-01-13")
        for number in (self.young, self.paid, self.known):
            self.assertTrue(os.path.isfile(os.path.join(self.orders, str(number), "photos", "01.jpg")), number)
            self.assertTrue(os.path.isfile(os.path.join(self.base, "renders", str(number), "film_1080p.mp4")))
            self.assertIsNone(self.b.lead(number)["deleted_on"])
        self.assertIsNone(self.b.lead(self.no_files)["deleted_on"],
                          "with no files here the tool cannot know the chat copies are gone")
        self.assertEqual(self.log(), "2027-01-13 order %d deleted\n2027-01-13 order %d deleted\n"
                         % (self.old_unpaid, self.just_due))
        self.assertIn("WhatsApp chat on the team's phone", out)
        # The next morning the young order has turned 7 days old.
        lines = delete_media.sweep_unpaid(self.orders, confirm=False, today=dt.date(2027, 1, 14), db_path=self.db)
        self.assertIn("lead %-4s photos arrived 2027-01-07 (7 days ago)" % self.young, "\n".join(lines))
        self.assertNotIn("lead %-4s photos arrived 2027-01-05" % self.old_unpaid, "\n".join(lines))

    def test_a_folder_that_matches_no_lead_is_pointed_out_and_not_touched(self):
        stray, _ = self.fill("sample-x")
        lines = delete_media.sweep_unpaid(self.orders, confirm=True, today=TODAY, db_path=self.db)
        self.assertIn("folders that match no lead in the tracker: sample-x", "\n".join(lines))
        self.assertTrue(os.path.isdir(stray))

    def test_films_left_with_no_order_folder_and_no_lead_are_pointed_out_too(self):
        stray, stray_renders = self.fill("sample-y")
        shutil.rmtree(stray)
        lines = delete_media.sweep_unpaid(self.orders, confirm=True, today=TODAY, db_path=self.db)
        self.assertIn("folders that match no lead in the tracker: renders/sample-y", "\n".join(lines))
        self.assertTrue(os.path.isdir(stray_renders))

    def test_files_of_an_unpaid_lead_with_no_photos_date_are_pointed_out(self):
        # The person put the photos in the folder and never ran 'photos': the 7 days never began.
        self.b.add_lead("ad-meta1", True, "birthday", None, "hindi", 60, dt.datetime(2027, 1, 1, 9, 0))
        forgotten = self.b.last_id
        order_dir, _ = self.fill(forgotten)
        groups = delete_media.unpaid_orders(self.b, self.orders, TODAY)
        self.assertEqual([(row["lead"], row["why"]) for row in groups["unlogged"]], [(forgotten, "no photos date")])
        self.assertNotIn(forgotten, [row["lead"] for row in groups["due"]])
        code, out, err = run_cli(["unpaid", "--confirm", "--orders-dir", self.orders, "--db", self.db,
                                  "--today", "2027-01-13"])
        self.assertEqual(code, 0, err)
        self.assertIn("LOOK AT THIS: lead %d is unpaid and has 14 files here, but the tracker has no "
                      "photos date" % forgotten, out)
        self.assertIn("delete_media.py order %d" % forgotten, out)
        self.assertTrue(os.path.isfile(os.path.join(order_dir, "photos", "01.jpg")),
                        "without a photos date the sweep must not guess; a person decides")
        self.assertNotIn("order %d deleted" % forgotten, self.log())

    def test_files_that_came_back_after_a_lead_was_marked_deleted_are_pointed_out(self):
        self.b.photos_deleted(self.old_unpaid, "2027-01-12")
        lines = "\n".join(delete_media.sweep_unpaid(self.orders, confirm=False, today=TODAY, db_path=self.db))
        self.assertIn("LOOK AT THIS: lead %d is marked deleted in the tracker, but 14 files are here"
                      % self.old_unpaid, lines)

    def test_a_lead_with_no_photos_date_and_no_files_is_not_mentioned(self):
        self.b.add_lead("organic", True, "birthday", None, "hindi", 60, dt.datetime(2027, 1, 1, 9, 0))
        lines = "\n".join(delete_media.sweep_unpaid(self.orders, confirm=False, today=TODAY, db_path=self.db))
        self.assertNotIn("LOOK AT THIS", lines)

    def test_without_a_tracker_file_it_refuses_and_makes_none(self):
        missing = os.path.join(self.base, "nowhere.sqlite")
        code, out, err = run_cli(["unpaid", "--confirm", "--orders-dir", self.orders, "--db", missing])
        self.assertEqual(code, 2)
        self.assertIn("there is no tracker file", err)
        self.assertFalse(os.path.exists(missing))
        self.assertTrue(os.path.isdir(os.path.join(self.orders, str(self.old_unpaid))))


class Rules(unittest.TestCase):
    def test_wrong_use_exits_with_2(self):
        self.assertEqual(run_cli([])[0], 2)

    def test_the_real_orders_folder_is_the_default_and_the_tests_work_elsewhere(self):
        self.assertEqual(delete_media.DEFAULT_ORDERS, os.path.join(ROOT, "orders"))
        self.assertFalse(os.path.realpath(tempfile.gettempdir()).startswith(os.path.realpath(ROOT) + os.sep))

    def test_the_tool_removes_outright_and_only_through_one_function(self):
        source = read("tools", "delete_media.py")
        self.assertEqual(source.count("shutil.rmtree("), 1)
        self.assertNotIn("os.remove(", source)
        self.assertNotIn("subprocess", source)
        self.assertRegex(source, re.compile(r'"--confirm", action="store_true"'))


if __name__ == "__main__":
    unittest.main()
