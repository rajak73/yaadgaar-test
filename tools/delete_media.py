#!/usr/bin/env python3
"""Delete tools: remove a family's photos, audio and films from this computer.

Standard library only. No AI is used here. Nothing is sent anywhere.

TWO COMMANDS
    python3 tools/delete_media.py order 7
        One order, on request. Shows what would be deleted. Deletes nothing.
    python3 tools/delete_media.py order 7 --confirm
        Deletes it.
    python3 tools/delete_media.py unpaid
        Lists the unpaid orders whose photos arrived 7 or more days ago.
        Deletes nothing.
    python3 tools/delete_media.py unpaid --confirm
        Deletes the media of every order in that list.

A DRY RUN IS THE DEFAULT. Without --confirm both commands only look.

WHAT IS DELETED
Everything this kit holds for the order on this computer:
    orders/<order>/     photos, the voice step's audio, the buyer's own voice
                        message, and the order's text files (the buyer's
                        answers, the script, the name spellings), because those
                        hold names and family facts too
    renders/<order>/    the preview and the film
The files are removed outright, not moved to the Trash.

WHAT IS KEPT
    the tracker's row for the lead (it holds no name and no phone number)
    orders/voice_cost_log.csv (order number and counts only)
    orders/deletion_log.txt, which gains one line: the date and the order
    number. No name, no file name, no reason.

WHAT THIS TOOL CANNOT REACH. A person must do these by hand:
    the photos and films in the WhatsApp chat on the team's phone
    any copy somebody saved outside this kit's folders, and any backup
    a sample film on the web host (media/samples), which has its own consent
    a film made with --out-dir in some other folder

THE 7-DAY RULE
The founders' decision: an unpaid buyer's photos are deleted within 7 days.
"Unpaid" is read from the tracker: a stranger's lead with photos and no
payment. A day counts from the date the photos were logged. Run "unpaid" every
morning, so that an order is deleted on its 7th day and not after it. Families
the team knows (free sample films) are listed but not touched by "unpaid";
delete them with "order". A paid order is deleted within 30 days of delivery:
the tracker lists those (tracker.py list --delete-due), and "order" deletes them.

EXIT CODES
    0  done (or a dry run that only looked)
    2  the order number or the command is wrong; nothing was deleted
    5  something could not be deleted; the message says what is still there
"""

import argparse
import datetime as dt
import os
import re
import shutil
import sys

import film
import tracker

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ORDERS = os.path.join(ROOT, "orders")
LOG_NAME = "deletion_log.txt"
UNPAID_DAYS = tracker.UNPAID_DELETE_AFTER_DAYS
SOON_DAYS = 2                     # also show orders that fall due within this many days

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_FAILED = 5

PHOTO_ENDINGS = film.PHOTO_ENDINGS
SOUND_ENDINGS = (".wav", ".m4a", ".mp3", ".ogg", ".opus", ".aac", ".amr", ".flac")
FILM_ENDINGS = (".mp4", ".mov", ".mkv", ".webm", ".3gp")

BY_HAND = (
    "This tool cannot reach, so do these by hand:",
    "  - delete the photos and films in the WhatsApp chat on the team's phone",
    "  - delete any copy saved outside this kit's folders, and any backup",
    "  - tell the family it is done",
)


class DeleteError(Exception):
    """The order number or the command is wrong. Nothing was deleted."""


class DeleteFailed(Exception):
    """Something could not be deleted."""


def clean_order_id(text):
    """An order number is a plain name. Anything that could point at another folder is refused."""
    name = str(text or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", name):
        raise DeleteError("an order number is digits, or letters, digits, - and _ (for example 7). "
                          "%r is not one." % (text,))
    return name


def folders_for(orders_dir, order_id):
    """(the order's folder, its films folder). Both must sit where the kit keeps them."""
    orders_dir = os.path.abspath(orders_dir)
    order_dir = os.path.join(orders_dir, clean_order_id(order_id))
    renders_dir = film.renders_dir_for(order_dir)
    for path, parent in ((order_dir, orders_dir), (renders_dir, os.path.dirname(renders_dir))):
        if os.path.islink(path):
            raise DeleteError("%s is a link to another place, not a folder. Look at it and delete it by hand." % path)
        if os.path.dirname(os.path.abspath(path)) != os.path.abspath(parent):
            raise DeleteError("%s is not inside %s" % (path, parent))
    return order_dir, renders_dir


def survey(order_dir, renders_dir):
    """Count what is there: {"photos": [files, bytes], "audio": ..., "films": ..., "text and other files": ...}."""
    found = {"photos": [0, 0], "audio": [0, 0], "films": [0, 0], "text and other files": [0, 0]}
    for top in (order_dir, renders_dir):
        if not os.path.isdir(top):
            continue
        for folder, _, files in os.walk(top):
            parts = os.path.relpath(folder, top).split(os.sep)
            for name in files:
                path = os.path.join(folder, name)
                low = name.lower()
                if parts[0] == "photos" or low.endswith(PHOTO_ENDINGS):
                    kind = "photos"
                elif parts[0] == "audio" or low.endswith(SOUND_ENDINGS):
                    kind = "audio"
                elif low.endswith(FILM_ENDINGS):
                    kind = "films"
                else:
                    kind = "text and other files"
                found[kind][0] += 1
                try:
                    found[kind][1] += os.path.getsize(path)
                except OSError:
                    pass
    return found


def total_files(found):
    return sum(count for count, _ in found.values())


def oldest_file_day(order_dir, renders_dir):
    """The date of the oldest file in an order's folders, or None. A hint for the person, nothing more."""
    oldest = None
    for top in (order_dir, renders_dir):
        if not os.path.isdir(top):
            continue
        for folder, _, files in os.walk(top):
            for name in files:
                try:
                    changed = os.path.getmtime(os.path.join(folder, name))
                except OSError:
                    continue
                oldest = changed if oldest is None else min(oldest, changed)
    return None if oldest is None else dt.datetime.fromtimestamp(oldest, tracker.IST).date()


def survey_text(found):
    bits = []
    for kind in ("photos", "audio", "films", "text and other files"):
        count, size = found[kind]
        if count:
            bits.append("%s: %d file%s, %.1f MB" % (kind, count, "" if count == 1 else "s", size / 1048576.0))
    return "; ".join(bits) if bits else "no files"


def log_path(orders_dir):
    return os.path.join(os.path.abspath(orders_dir), LOG_NAME)


def write_log(orders_dir, order_id, day):
    """One line: the date and the order number. Nothing else about the family is written."""
    os.makedirs(os.path.abspath(orders_dir), exist_ok=True)
    line = "%s order %s deleted\n" % (day.isoformat(), order_id)
    with open(log_path(orders_dir), "a", encoding="utf-8") as handle:
        handle.write(line)
    return line.strip()


def logged_days(orders_dir, order_id):
    """The dates on which this order was logged as deleted."""
    try:
        with open(log_path(orders_dir), encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return []
    return [line.split()[0] for line in lines if line.split()[1:] == ["order", str(order_id), "deleted"]]


def _remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)


def mark_tracker(order_id, day, db_path):
    """Tell the tracker the lead's files are gone. Returns a line for the person, or ""."""
    path = db_path or os.environ.get("KIT_TRACKER_DB") or tracker.DEFAULT_DB
    if not str(order_id).isdigit() or not os.path.exists(path):
        return ""
    book = None
    try:
        book = tracker.Tracker(path)
        return "Tracker: " + book.photos_deleted(int(order_id), day.isoformat()).splitlines()[0]
    except tracker.TrackerError as err:
        return ("Tracker: not marked (%s). Mark it by hand: python3 tools/tracker.py photos-deleted %s"
                % (err, order_id))
    finally:
        if book is not None:
            book.close()


def delete_order(orders_dir, order_id, confirm=False, today=None, db_path=None):
    """Delete one order's files, or with confirm=False only say what is there. Returns lines to print."""
    today = today or tracker.now_ist().date()
    order_id = clean_order_id(order_id)
    order_dir, renders_dir = folders_for(orders_dir, order_id)
    found = survey(order_dir, renders_dir)
    there = [path for path in (order_dir, renders_dir) if os.path.isdir(path)]
    lines = []
    if not there:
        earlier = logged_days(orders_dir, order_id)
        if earlier:
            lines.append("Order %s: nothing is here. The log says it was deleted on %s." % (order_id, earlier[-1]))
        else:
            lines.append("Order %s: nothing was found on this computer (%s and %s do not exist). "
                         "Check the order number." % (order_id, order_dir, renders_dir))
        return lines
    lines.append("Order %s: %s." % (order_id, survey_text(found)))
    for path in there:
        lines.append("  %s" % path)
    if not confirm:
        lines.append("DRY RUN: nothing was deleted. To delete all of it, run the same command with --confirm.")
        return lines
    for path in there:
        try:
            _remove(path)
        except OSError as err:
            raise DeleteFailed("order %s: %s could not be deleted (%s). Some files are still there. "
                               "Nothing was written to the log." % (order_id, path, err))
    left = [path for path in there if os.path.exists(path)]
    if left:
        raise DeleteFailed("order %s: still there after deleting: %s. Nothing was written to the log."
                           % (order_id, ", ".join(left)))
    lines.append("DELETED: %d file%s. Logged: %s" % (total_files(found), "" if total_files(found) == 1 else "s",
                                                     write_log(orders_dir, order_id, today)))
    marked = mark_tracker(order_id, today, db_path)
    if marked:
        lines.append(marked)
    return lines


def unpaid_orders(book, orders_dir, today):
    """Sort the tracker's leads for the 7-day rule.

    Returns {"due": [...], "soon": [...], "known": [...], "unlogged": [...], "strays": [names]}.
    Each row of due, soon and known: lead, photos_on (date), days (age in days), files (count
    on this computer). "unlogged" holds the unpaid leads that have files here but that the
    7-day count cannot see: the tracker has no photos date for them, or already marks them
    deleted. Each row: lead, files, oldest (date of the oldest file), why.
    """
    due, soon, known, unlogged = [], [], [], []
    seen = set()
    for lead in book.leads():
        seen.add(str(lead["id"]))
        if lead["paid_at"]:
            continue
        order_dir, renders_dir = folders_for(orders_dir, str(lead["id"]))
        files = total_files(survey(order_dir, renders_dir))
        if not lead["photos_at"] or lead["deleted_on"]:
            if files:
                unlogged.append({"lead": lead["id"], "files": files,
                                 "oldest": oldest_file_day(order_dir, renders_dir),
                                 "why": "marked deleted" if lead["deleted_on"] else "no photos date"})
            continue
        photos_on = dt.date.fromisoformat(lead["photos_at"][:10])
        days = (today - photos_on).days
        row = {"lead": lead["id"], "photos_on": photos_on, "days": days, "files": files}
        if not lead["stranger"]:
            if row["files"]:
                known.append(row)
        elif days >= UNPAID_DAYS:
            due.append(row)
        elif days >= UNPAID_DAYS - SOON_DAYS:
            soon.append(row)
    def folders_in(top):
        if not os.path.isdir(top):
            return []
        return [name for name in sorted(os.listdir(top))
                if os.path.isdir(os.path.join(top, name)) and name not in seen]

    strays = folders_in(orders_dir)
    renders_top = os.path.dirname(film.renders_dir_for(os.path.join(os.path.abspath(orders_dir), "x")))
    strays += ["renders/" + name for name in folders_in(renders_top) if name not in strays]
    return {"due": due, "soon": soon, "known": known, "unlogged": unlogged, "strays": strays}


def sweep_unpaid(orders_dir, confirm=False, today=None, db_path=None):
    """List the unpaid orders past 7 days, and with confirm=True delete their media. Returns lines."""
    today = today or tracker.now_ist().date()
    path = db_path or os.environ.get("KIT_TRACKER_DB") or tracker.DEFAULT_DB
    if not os.path.exists(path):
        raise DeleteError("there is no tracker file at %s. The 7-day rule reads the tracker to know who has "
                          "not paid. Use --db, or delete one order with: delete_media.py order NUMBER" % path)
    book = tracker.Tracker(path)
    try:
        groups = unpaid_orders(book, orders_dir, today)
    finally:
        book.close()
    lines = ["Unpaid orders whose photos arrived %d or more days ago (today is %s):" % (UNPAID_DAYS, today.isoformat())]
    if not groups["due"]:
        lines.append("  none")
    for row in groups["due"]:
        lines.append("  lead %-4s photos arrived %s (%d days ago)  %s" % (
            row["lead"], row["photos_on"].isoformat(), row["days"],
            ("%d file%s here" % (row["files"], "" if row["files"] == 1 else "s")) if row["files"]
            else "no files on this computer"))
    for row in groups["soon"]:
        lines.append("Due soon: lead %s, photos arrived %s, delete by %s if still unpaid." % (
            row["lead"], row["photos_on"].isoformat(),
            (row["photos_on"] + dt.timedelta(days=UNPAID_DAYS)).isoformat()))
    for row in groups["known"]:
        lines.append("Not touched: lead %s is a family the team knows (%d file%s, photos arrived %s). "
                     "Delete it with: delete_media.py order %s" % (
                         row["lead"], row["files"], "" if row["files"] == 1 else "s",
                         row["photos_on"].isoformat(), row["lead"]))
    for row in groups["unlogged"]:
        oldest = (" The oldest file here is from %s." % row["oldest"].isoformat()) if row["oldest"] else ""
        if row["why"] == "marked deleted":
            lines.append("LOOK AT THIS: lead %s is marked deleted in the tracker, but %d file%s are here.%s "
                         "Delete them with: delete_media.py order %s"
                         % (row["lead"], row["files"], "" if row["files"] == 1 else "s", oldest, row["lead"]))
        else:
            lines.append("LOOK AT THIS: lead %s is unpaid and has %d file%s here, but the tracker has no "
                         "photos date for it, so no delete-by date is being counted.%s Log the day the photos "
                         'came (python3 tools/tracker.py photos %s --at "DATE TIME"), or delete them with: '
                         "delete_media.py order %s"
                         % (row["lead"], row["files"], "" if row["files"] == 1 else "s", oldest,
                            row["lead"], row["lead"]))
    if groups["strays"]:
        lines.append("Not touched: folders that match no lead in the tracker: %s. Look at them by hand."
                     % ", ".join(groups["strays"]))
    with_files = [row for row in groups["due"] if row["files"]]
    without = [row for row in groups["due"] if not row["files"]]
    if without:
        lines.append("No files here for lead %s. If the photos are only in the WhatsApp chat, delete them "
                     "there, then run: python3 tools/tracker.py photos-deleted NUMBER"
                     % ", ".join(str(row["lead"]) for row in without))
    if not confirm:
        if with_files:
            lines.append("DRY RUN: nothing was deleted. To delete the media of lead %s, run the same "
                         "command with --confirm." % ", ".join(str(row["lead"]) for row in with_files))
        else:
            lines.append("DRY RUN: nothing was deleted, and there is nothing to delete today.")
        return lines
    failed = []
    for row in with_files:
        try:
            lines += delete_order(orders_dir, str(row["lead"]), confirm=True, today=today, db_path=path)
        except DeleteFailed as err:
            failed.append(str(err))
    if failed:
        raise DeleteFailed("\n".join(lines + failed))
    if with_files:
        lines += list(BY_HAND)
    else:
        lines.append("Nothing to delete today.")
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Delete a family's photos, audio and films from this computer. A dry run is the "
                    "default: nothing is deleted without --confirm.")
    commands = parser.add_subparsers(dest="command")

    def common(sub):
        sub.add_argument("--confirm", action="store_true", help="really delete (without it, only look)")
        sub.add_argument("--orders-dir", default=DEFAULT_ORDERS, help="the orders folder (default: orders/)")
        sub.add_argument("--db", default=None, help="tracker data file (default: the tracker's own)")
        sub.add_argument("--today", default=None, help="the date to use, 2027-01-12 (default: today, India time)")

    one = commands.add_parser("order", help="delete one order's photos, audio and films, on request")
    one.add_argument("order", help="the order number, for example 7")
    common(one)
    common(commands.add_parser("unpaid", help="unpaid orders whose photos are 7 or more days old"))
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return EXIT_USAGE
    try:
        today = tracker.parse_date(args.today) if args.today else None
        if args.command == "order":
            lines = delete_order(args.orders_dir, args.order, args.confirm, today, args.db)
            if args.confirm and lines and lines[-1].startswith(("DELETED", "Tracker")):
                lines += list(BY_HAND)
        else:
            lines = sweep_unpaid(args.orders_dir, args.confirm, today, args.db)
        print("\n".join(lines))
        return EXIT_OK
    except (DeleteError, tracker.TrackerError) as err:
        print("delete: %s" % err, file=sys.stderr)
        return EXIT_USAGE
    except DeleteFailed as err:
        print("delete: %s" % err, file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
