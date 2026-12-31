#!/usr/bin/env python3
"""Order tracker for the two-week hand-run test. Standard library and SQLite only.

Every chat is logged here the same day, so that every lead is counted the same
way from day one. The report at the end applies the founder's pass and kill
numbers exactly as written in the plan.

It keeps NO buyer names and NO phone numbers. A lead is a number (lead 7).
Save the WhatsApp contact with that number in its name to find the chat.

All times are India time. The data file is orders/tracker.sqlite (git ignores
it). Use --db PATH or the KIT_TRACKER_DB environment variable for another file.

Commands (python3 tools/tracker.py COMMAND --help shows the options):
    add-lead       a new chat: source tag, stranger yes or no, occasion
    photos         photos and answers received
    preview        free preview sent
    paid           money seen in the account (not promised)
    delivered      film sent to the buyer
    change-round   the buyer asked for a round of changes
    change-request one change the buyer asked for: a name, a fact, a photo or the track
    refund-asked   the buyer asked for money back, or we were late
    refund-paid    the refund was paid
    ad-day         set ad spend and ad clicks for one day
    minutes        add minutes of hands-on work to a lead
    cost           add tool cost (rupees) to a lead
    photos-deleted the lead's photos, audio and renders were deleted
    note           log a tagged note (song, late-relative, led-wall ...)
    list           list leads
    show           show one lead with its history
    report         the numbers, and PASS, KILL or IN BETWEEN
"""

import argparse
import datetime as dt
import os
import re
import sqlite3
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, "orders", "tracker.sqlite")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

# ---------------------------------------------------------------------------
# THE PLAN'S NUMBERS. They come from the founder's plan of 31 December 2026.
# The plan says: "Apply the pass and kill numbers exactly as written here.
# Do not move them." Change the two dates only if the whole test starts late,
# and write down why.
# ---------------------------------------------------------------------------
TEST_DAY0 = dt.date(2026, 12, 31)         # day 0 of the test
TEST_END = dt.date(2027, 1, 14)           # day 14: orders paid by the end of this day count
PASS_ORDERS = 10                          # 10 or more paid orders from strangers
KILL_ORDERS = 3                           # 3 or fewer, after the full ad budget has run
AD_BUDGET_INR = 10000                     # ad spend stays at Rs 10,000
AD_COST_PER_ORDER_MAX_INR = 1000          # so ads cost Rs 1,000 or less per order
FIRST_BUYERS = 10                         # "the first 10 buyers"
MAX_REFUND_ASKS_IN_FIRST_BUYERS = 2       # no more than 2 of them ask for money back
EARLY_KILL_MIN_BUYERS = 6                 # with at least 6 buyers ...
EARLY_KILL_REFUND_SHARE = (1, 3)          # ... more than 1 in 3 asks for money back: stop
EARLY_KILL_MISSED_DATES = 2               # two families' function dates missed: stop
DAY9_AD_SPEND_INR = 5000                  # the one mid-test check: after Rs 5,000 of ads ...
DAY9_MIN_STRANGERS_WITH_PHOTOS = 15       # ... fewer than 15 strangers with photos: change once

READY_LANGUAGES = ("hindi", "hinglish")   # narration languages that are ready today
DELETE_AFTER_DAYS = 30                    # a paid order's photos are deleted within 30 days of delivery
UNPAID_DELETE_AFTER_DAYS = 7              # founders' decision: an unpaid buyer's photos go within 7 days
DELIVERY_HOURS = 24                       # the film is due within 24 hours of payment
PREVIEW_CUTOFF_HOUR = 18                  # photos in by 6 pm: preview by 10 am next day
OFFER_PRICES_INR = {60: 999, 120: 1499}   # the offer's India prices
FREE_ROUNDS = {60: 1, 120: 2}             # free rounds of changes per film length
OCCASIONS = ("anniversary", "birthday", "retirement", "wedding", "other")
REFUND_REASONS = ("late", "not-happy", "other")

# The founders' decision: changes are limited to four fixed types. Anything else a
# buyer asks for is recorded as "outside the fixed types" and no tool acts on it.
CHANGE_TYPES = ("name", "fact", "photo", "track")
OUTSIDE_FIXED_TYPES = "outside-fixed-types"
CHANGE_STEPS = {
    "name": "Correct how the name is said in the order's say_as.json (or its spelling in the order file "
            "and the script). Make the names clip and the narration again, then the film.",
    "fact": "Correct the fact in the order file and the script, and check the script again with the "
            "script writer (--reply). Make the narration again, then the film.",
    "photo": "Swap the picture in the order's photos folder, or change the list in film.json. "
             "Make the film again.",
    "track": 'Change "music" in film.json to another licensed track. Make the film again.',
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    source TEXT NOT NULL,
    stranger INTEGER NOT NULL,
    occasion TEXT NOT NULL,
    function_date TEXT,
    language TEXT NOT NULL,
    film_seconds INTEGER,
    photos_at TEXT,
    preview_at TEXT,
    paid_at TEXT,
    amount_inr INTEGER,
    payment_method TEXT,
    payment_ref TEXT,
    promised_delivery_at TEXT,
    delivered_at TEXT,
    free_sample INTEGER NOT NULL DEFAULT 0,
    change_rounds INTEGER NOT NULL DEFAULT 0,
    refund_asked_at TEXT,
    refund_reason TEXT,
    refund_paid_at TEXT,
    refund_amount_inr INTEGER,
    minutes_hands_on INTEGER NOT NULL DEFAULT 0,
    tool_cost_inr REAL NOT NULL DEFAULT 0,
    delete_photos_by TEXT,
    deleted_on TEXT
);
CREATE TABLE IF NOT EXISTS ad_days (
    day TEXT PRIMARY KEY,
    spend_inr INTEGER NOT NULL,
    clicks INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER,
    at TEXT NOT NULL,
    step TEXT NOT NULL,
    tag TEXT,
    text TEXT
);
"""


class TrackerError(Exception):
    """A command could not be carried out; the message says why in plain words."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def now_ist():
    return dt.datetime.now(IST).replace(tzinfo=None, second=0, microsecond=0)


def parse_time(text):
    """'2027-01-05 18:30' (India time) -> datetime. None -> now."""
    if text is None:
        return now_ist()
    text = text.strip().replace("T", " ")
    try:
        return dt.datetime.strptime(text, "%Y-%m-%d %H:%M")
    except ValueError:
        raise TrackerError('time must look like "2027-01-05 18:30" (India time), not %r' % text)


def parse_date(text):
    try:
        return dt.datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except (ValueError, AttributeError):
        raise TrackerError("date must look like 2027-01-05, not %r" % text)


def stamp(moment):
    return moment.strftime("%Y-%m-%dT%H:%M")


def unstamp(text):
    return dt.datetime.strptime(text, "%Y-%m-%dT%H:%M")


def show_time(text):
    return text.replace("T", " ") if text else "-"


def long_date(day):
    return "%d %s %d" % (day.day, day.strftime("%B"), day.year)


def parse_amount(text, what="amount"):
    """'1,499' or 'Rs 1499' -> 1499 (whole rupees)."""
    cleaned = re.sub(r"(?i)^(rs\.?|inr|₹)\s*", "", str(text).strip()).replace(",", "")
    if not re.fullmatch(r"\d+", cleaned):
        raise TrackerError("%s must be whole rupees, for example 999 or 1,499, not %r" % (what, text))
    return int(cleaned)


def clean_source(text):
    tag = re.sub(r"[^a-z0-9-]", "", str(text or "").strip().lower())[:40]
    if not tag:
        raise TrackerError(
            "source is the code in the buyer's first message, for example ad-meta1, "
            "organic, organic-alumni or ref-k7q2. Use 'unknown' if there was none."
        )
    return tag


def source_kind(tag):
    if tag == "ad" or tag.startswith("ad-"):
        return "ad"
    if tag.startswith("ref-"):
        return "referral"
    if tag.startswith("organic"):
        return "organic"
    return "other"


def yes_no(text):
    value = str(text).strip().lower()
    if value in ("yes", "y", "haan", "1"):
        return 1
    if value in ("no", "n", "nahi", "0"):
        return 0
    raise TrackerError("answer yes or no, not %r" % text)


def rupees(amount):
    if float(amount) == int(amount):
        return "Rs {:,}".format(int(amount))
    return "Rs {:,.2f}".format(amount)


def count_of(number, thing):
    """1 paid order, 2 paid orders."""
    return "%d %s%s" % (number, thing, "" if number == 1 else "s")


def share(part, whole):
    if not whole:
        return "no data yet"
    return "%d of %d (%d%%)" % (part, whole, round(100.0 * part / whole))


def guard_no_contact_details(text):
    """The tracker keeps no names or numbers. Refuse a phone-like number in a note."""
    if text and re.search(r"\d{10,}|\b\d{5}[\s-]\d{5}\b", text):
        raise TrackerError("that looks like a phone number. The tracker keeps no phone numbers or names.")


# ---------------------------------------------------------------------------
# The tracker
# ---------------------------------------------------------------------------
class Tracker:
    def __init__(self, path=None):
        self.path = path or os.environ.get("KIT_TRACKER_DB") or DEFAULT_DB
        if self.path != ":memory:":
            folder = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(folder, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()
        self.last_id = None   # the lead number given by the last add_lead()

    def close(self):
        self.db.close()

    # -- reading ----------------------------------------------------------
    def lead(self, lead_id):
        row = self.db.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if row is None:
            raise TrackerError("there is no lead %s. Use 'list' to see the leads." % lead_id)
        return row

    def leads(self):
        return self.db.execute("SELECT * FROM leads ORDER BY id").fetchall()

    def events(self, lead_id=None):
        if lead_id is None:
            return self.db.execute("SELECT * FROM events ORDER BY at, id").fetchall()
        return self.db.execute(
            "SELECT * FROM events WHERE lead_id = ? ORDER BY at, id", (lead_id,)
        ).fetchall()

    # -- writing ----------------------------------------------------------
    def _set(self, lead_id, **fields):
        names = ", ".join("%s = ?" % name for name in fields)
        self.db.execute("UPDATE leads SET %s WHERE id = ?" % names, list(fields.values()) + [lead_id])

    def _log(self, lead_id, at, step, tag=None, text=None):
        self.db.execute(
            "INSERT INTO events (lead_id, at, step, tag, text) VALUES (?, ?, ?, ?, ?)",
            (lead_id, stamp(at), step, tag, text),
        )

    def _add_work(self, lead_id, minutes=None, tool_cost=None):
        if minutes:
            if minutes < 0:
                raise TrackerError("minutes cannot be negative")
            self.db.execute(
                "UPDATE leads SET minutes_hands_on = minutes_hands_on + ? WHERE id = ?", (minutes, lead_id)
            )
        if tool_cost:
            if tool_cost < 0:
                raise TrackerError("tool cost cannot be negative")
            self.db.execute(
                "UPDATE leads SET tool_cost_inr = tool_cost_inr + ? WHERE id = ?", (tool_cost, lead_id)
            )

    def _not_before(self, at, earlier, what):
        if earlier and stamp(at) < earlier:
            raise TrackerError("that time is before %s (%s). Check --at." % (what, show_time(earlier)))

    def add_lead(self, source, stranger, occasion, function_date=None, language="hindi",
                 seconds=None, at=None):
        at = at or now_ist()
        source = clean_source(source)
        occasion = str(occasion).strip().lower()
        if occasion not in OCCASIONS:
            raise TrackerError("occasion must be one of: %s" % ", ".join(OCCASIONS))
        language = re.sub(r"[^a-z -]", "", str(language or "").strip().lower())
        if not language:
            raise TrackerError("language is the narration language the buyer asked for, for example hindi")
        if seconds not in (None, 60, 120):
            raise TrackerError("film length is 60 or 120 seconds")
        day = parse_date(function_date).isoformat() if function_date else None
        cursor = self.db.execute(
            "INSERT INTO leads (created_at, source, stranger, occasion, function_date, language, film_seconds) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (stamp(at), source, 1 if stranger else 0, occasion, day, language, seconds),
        )
        lead_id = cursor.lastrowid
        self.last_id = lead_id
        self._log(lead_id, at, "add-lead")
        self.db.commit()
        lines = ["Lead %d added: %s, %s, %s, narration in %s." % (
            lead_id, source, "stranger" if stranger else "known to the team", occasion, language)]
        if language not in READY_LANGUAGES:
            lines.append("%s is not ready. Send message 11 and take no order in it." % language.capitalize())
        if day and (parse_date(day) - at.date()).days < 3:
            lines.append("The function is less than 3 days away. Say yes only if you are sure (message 12D if not).")
        return "\n".join(lines)

    def photos(self, lead_id, at=None, minutes=None, tool_cost=None):
        at = at or now_ist()
        lead = self.lead(lead_id)
        self._not_before(at, lead["created_at"], "the chat started")
        if lead["photos_at"]:
            # More photos later: keep the first time, so the delete-by date does not move out.
            self._add_work(lead_id, minutes, tool_cost)
            self._log(lead_id, at, "photos", text="more photos")
            self.db.commit()
            return "Lead %d: photos were already marked at %s. That time is kept. Delete the photos by %s." % (
                lead_id, show_time(lead["photos_at"]), lead["delete_photos_by"])
        # An unpaid buyer's photos are deleted within 7 days. A family the team knows
        # (a free sample film) is not a buyer: the 30-day rule applies to them.
        days = UNPAID_DELETE_AFTER_DAYS if lead["stranger"] else DELETE_AFTER_DAYS
        delete_by = (at.date() + dt.timedelta(days=days)).isoformat()
        self._set(lead_id, photos_at=stamp(at), delete_photos_by=delete_by)
        self._add_work(lead_id, minutes, tool_cost)
        self._log(lead_id, at, "photos")
        self.db.commit()
        lines = ["Lead %d: photos received at %s. Delete the photos by %s%s." % (
            lead_id, show_time(stamp(at)), delete_by,
            (" if no payment comes (%d days)" % days) if lead["stranger"] else "")]
        if at <= at.replace(hour=PREVIEW_CUTOFF_HOUR, minute=0):
            lines.append(
                "The offer's rule: in by 6 pm, preview by 10 am next day. For this lead that is 10 am on %s."
                % long_date(at.date() + dt.timedelta(days=1))
            )
        else:
            lines.append(
                "These came after 6 pm. The offer gives a time only for photos in by 6 pm, "
                "so write a preview time you are sure of."
            )
        lines.append("Write the time in the chat (message 05A) only after the buyer's HAAN or YES to message 04A.")
        return "\n".join(lines)

    def preview(self, lead_id, at=None, minutes=None, tool_cost=None):
        at = at or now_ist()
        lead = self.lead(lead_id)
        if not lead["photos_at"]:
            raise TrackerError("lead %d has no photos yet. Mark 'photos' first." % lead_id)
        self._not_before(at, lead["photos_at"], "the photos arrived")
        self._set(lead_id, preview_at=stamp(at))
        self._add_work(lead_id, minutes, tool_cost)
        self._log(lead_id, at, "preview")
        self.db.commit()
        return "Lead %d: preview sent at %s." % (lead_id, show_time(stamp(at)))

    def paid(self, lead_id, amount, method, promised=None, ref=None, seconds=None, at=None):
        at = at or now_ist()
        lead = self.lead(lead_id)
        if not lead["preview_at"]:
            raise TrackerError(
                "lead %d has no preview yet. The offer says the buyer pays only after seeing "
                "the preview of their own film. Mark 'preview' first." % lead_id
            )
        if lead["paid_at"]:
            raise TrackerError("lead %d is already marked paid (%s)." % (lead_id, show_time(lead["paid_at"])))
        self._not_before(at, lead["preview_at"], "the preview was sent")
        amount = parse_amount(amount)
        if amount <= 0:
            raise TrackerError("amount must be the money actually received, more than 0")
        method = str(method or "").strip().lower()
        if not method:
            raise TrackerError("payment method is needed, for example upi-qr or razorpay-link")
        seconds = seconds or lead["film_seconds"]
        if seconds not in (60, 120):
            raise TrackerError("film length is needed: --seconds 60 or --seconds 120")
        promised = promised or (at + dt.timedelta(hours=DELIVERY_HOURS))
        if promised > at + dt.timedelta(hours=DELIVERY_HOURS):
            raise TrackerError(
                "the offer promises the film within %d hours of payment. %s is later than that."
                % (DELIVERY_HOURS, show_time(stamp(promised)))
            )
        if promised < at:
            raise TrackerError("the promised delivery time is before the payment time")
        # Paid: the 7-day rule for unpaid buyers no longer applies. Delivery sets the final date.
        delete_by = (at.date() + dt.timedelta(days=DELETE_AFTER_DAYS)).isoformat()
        self._set(
            lead_id, paid_at=stamp(at), amount_inr=amount, payment_method=method,
            payment_ref=(ref or None), promised_delivery_at=stamp(promised), film_seconds=seconds,
            delete_photos_by=delete_by,
        )
        self._log(lead_id, at, "paid")
        self.db.commit()
        lines = [
            "Lead %d: paid %s by %s at %s." % (lead_id, rupees(amount), method, show_time(stamp(at))),
            "Promised delivery: %s India time. Write exactly this in the chat (message 05B)."
            % show_time(stamp(promised)),
        ]
        if lead["function_date"] and promised.date() > parse_date(lead["function_date"]):
            lines.append("WARNING: that is after the function date (%s)." % lead["function_date"])
        if amount != OFFER_PRICES_INR[seconds]:
            lines.append("NOTE: the offer's price for a %d-second film in India is %s. Logged as received: %s."
                         % (seconds, rupees(OFFER_PRICES_INR[seconds]), rupees(amount)))
        return "\n".join(lines)

    def delivered(self, lead_id, at=None, free_sample=False, minutes=None, tool_cost=None):
        at = at or now_ist()
        lead = self.lead(lead_id)
        if free_sample:
            if lead["stranger"]:
                raise TrackerError("a free sample film is only for a family the team knows (stranger: no)")
            if lead["paid_at"]:
                raise TrackerError("lead %d has paid, so it is not a free sample" % lead_id)
        elif not lead["paid_at"]:
            raise TrackerError(
                "lead %d has not paid. Mark 'paid' first, or use --free-sample for a free film "
                "made for a family the team knows." % lead_id
            )
        if lead["delivered_at"]:
            raise TrackerError("lead %d is already marked delivered (%s). A changed film is a 'change-round'."
                               % (lead_id, show_time(lead["delivered_at"])))
        self._not_before(at, lead["paid_at"] or lead["created_at"], "the earlier step")
        delete_by = (at.date() + dt.timedelta(days=DELETE_AFTER_DAYS)).isoformat()
        self._set(lead_id, delivered_at=stamp(at), free_sample=1 if free_sample else 0,
                  delete_photos_by=delete_by)
        self._add_work(lead_id, minutes, tool_cost)
        self._log(lead_id, at, "delivered", tag="free-sample" if free_sample else None)
        self.db.commit()
        lines = ["Lead %d: delivered at %s. Delete the photos by %s." % (lead_id, show_time(stamp(at)), delete_by)]
        promised = lead["promised_delivery_at"]
        if promised and stamp(at) > promised:
            lines.append(
                "LATE: the promised time was %s. The offer says: full refund, and the buyer still "
                "gets the film. Send message 10A and pay the refund today." % show_time(promised)
            )
        return "\n".join(lines)

    def change_round(self, lead_id, at=None, minutes=None, tool_cost=None):
        at = at or now_ist()
        lead = self.lead(lead_id)
        if not lead["delivered_at"]:
            raise TrackerError("lead %d has no delivered film yet. Mark 'delivered' first." % lead_id)
        self._not_before(at, lead["delivered_at"], "the film was delivered")
        rounds = lead["change_rounds"] + 1
        self._set(lead_id, change_rounds=rounds)
        self._add_work(lead_id, minutes, tool_cost)
        self._log(lead_id, at, "change-round", text="round %d" % rounds)
        self.db.commit()
        free = FREE_ROUNDS.get(lead["film_seconds"] or 60, 1)
        line = "Lead %d: change round %d at %s." % (lead_id, rounds, show_time(stamp(at)))
        if rounds > free:
            line += "\nThe free rounds for this film (%d) are used. See message 09B." % free
        return line

    def change_request(self, lead_id, kind, text=None, at=None, minutes=None):
        """Record one change a buyer asked for. Only the four fixed types are acted on."""
        at = at or now_ist()
        lead = self.lead(lead_id)
        if not lead["preview_at"]:
            raise TrackerError("lead %d has seen no preview yet, so there is nothing to change. "
                               "Mark 'preview' first." % lead_id)
        self._not_before(at, lead["preview_at"], "the preview was sent")
        asked = re.sub(r"\s+", " ", str(kind or "").strip().lower())
        if not asked:
            raise TrackerError("say what kind of change it is: --type %s (anything else is recorded as "
                               "outside the fixed types)" % ", ".join(CHANGE_TYPES))
        guard_no_contact_details(asked)
        guard_no_contact_details(text)
        text = (text or "").strip() or None
        if asked in CHANGE_TYPES:
            self._add_work(lead_id, minutes)
            self._log(lead_id, at, "change-request", tag=asked, text=text)
            self.db.commit()
            return "Lead %d: change request logged: %s.\n%s\nShow the buyer the new preview, or send the " \
                   "new film, and watch it first." % (lead_id, asked, CHANGE_STEPS[asked])
        said = "asked for: %s" % asked[:60]
        self._add_work(lead_id, minutes)
        self._log(lead_id, at, "change-request", tag=OUTSIDE_FIXED_TYPES, text="%s%s" % (said, ("; " + text) if text else ""))
        self.db.commit()
        return ("Lead %d: recorded as OUTSIDE THE FIXED TYPES (%s).\n"
                "No tool acts on it. Changes are limited to: a name, a fact, a photo, the music track.\n"
                "Tell the buyer so in the chat. It is counted in the report."
                % (lead_id, said))

    def refund_asked(self, lead_id, reason, at=None):
        at = at or now_ist()
        lead = self.lead(lead_id)
        if not lead["paid_at"]:
            raise TrackerError("lead %d has not paid, so there is nothing to refund" % lead_id)
        if lead["refund_asked_at"]:
            raise TrackerError("lead %d already has a refund request (%s)" % (lead_id, show_time(lead["refund_asked_at"])))
        if reason not in REFUND_REASONS:
            raise TrackerError("reason must be one of: %s" % ", ".join(REFUND_REASONS))
        self._not_before(at, lead["paid_at"], "the payment")
        self._set(lead_id, refund_asked_at=stamp(at), refund_reason=reason)
        self._log(lead_id, at, "refund-asked", tag=reason)
        self.db.commit()
        lines = ["Lead %d: refund asked at %s (%s). Pay it today, then mark 'refund-paid'."
                 % (lead_id, show_time(stamp(at)), reason)]
        if reason == "not-happy" and lead["delivered_at"]:
            limit = unstamp(lead["delivered_at"]) + dt.timedelta(days=3)
            if at > limit:
                lines.append("This is more than 3 days after delivery. The founder decides; it is logged either way.")
        return "\n".join(lines)

    def refund_paid(self, lead_id, amount=None, at=None):
        at = at or now_ist()
        lead = self.lead(lead_id)
        if not lead["refund_asked_at"]:
            raise TrackerError("lead %d has no refund request. Mark 'refund-asked' first." % lead_id)
        if lead["refund_paid_at"]:
            raise TrackerError("lead %d's refund is already marked paid" % lead_id)
        self._not_before(at, lead["refund_asked_at"], "the refund request")
        amount = lead["amount_inr"] if amount is None else parse_amount(amount, "refund amount")
        if amount > lead["amount_inr"]:
            raise TrackerError("the refund (%s) is more than the buyer paid (%s)"
                               % (rupees(amount), rupees(lead["amount_inr"])))
        self._set(lead_id, refund_paid_at=stamp(at), refund_amount_inr=amount)
        self._log(lead_id, at, "refund-paid")
        self.db.commit()
        line = "Lead %d: refund of %s paid at %s." % (lead_id, rupees(amount), show_time(stamp(at)))
        if amount < lead["amount_inr"]:
            line += "\nNOTE: the offer promises a FULL refund. The buyer paid %s." % rupees(lead["amount_inr"])
        return line

    def ad_day(self, day, spend, clicks):
        day = parse_date(day).isoformat()
        spend = parse_amount(spend, "ad spend")
        if clicks < 0:
            raise TrackerError("clicks cannot be negative")
        self.db.execute(
            "INSERT INTO ad_days (day, spend_inr, clicks) VALUES (?, ?, ?) "
            "ON CONFLICT(day) DO UPDATE SET spend_inr = excluded.spend_inr, clicks = excluded.clicks",
            (day, spend, clicks),
        )
        self.db.commit()
        total = self.db.execute("SELECT COALESCE(SUM(spend_inr), 0) FROM ad_days").fetchone()[0]
        line = "Ads on %s set to %s and %d clicks. Total ad spend so far: %s of %s." % (
            day, rupees(spend), clicks, rupees(total), rupees(AD_BUDGET_INR))
        if total > AD_BUDGET_INR:
            line += "\nWARNING: this is over the fixed budget. The plan says: do not add money."
        return line

    def add_minutes(self, lead_id, minutes, at=None):
        at = at or now_ist()
        self.lead(lead_id)
        if minutes <= 0:
            raise TrackerError("minutes must be more than 0")
        self._add_work(lead_id, minutes=minutes)
        self._log(lead_id, at, "minutes", text=str(minutes))
        self.db.commit()
        return "Lead %d: %d minutes added. Total: %d." % (lead_id, minutes, self.lead(lead_id)["minutes_hands_on"])

    def add_cost(self, lead_id, amount, at=None):
        at = at or now_ist()
        self.lead(lead_id)
        try:
            amount = float(str(amount).replace(",", ""))
        except ValueError:
            raise TrackerError("tool cost must be a number of rupees, for example 42 or 42.50")
        if amount <= 0:
            raise TrackerError("tool cost must be more than 0")
        self._add_work(lead_id, tool_cost=amount)
        self._log(lead_id, at, "cost", text="%.2f" % amount)
        self.db.commit()
        return "Lead %d: %s tool cost added. Total: %s." % (
            lead_id, rupees(amount), rupees(self.lead(lead_id)["tool_cost_inr"]))

    def photos_deleted(self, lead_id, on=None, at=None):
        at = at or now_ist()
        lead = self.lead(lead_id)
        if not lead["photos_at"]:
            raise TrackerError("lead %d never sent photos" % lead_id)
        day = parse_date(on) if on else at.date()
        if day.isoformat() < lead["photos_at"][:10]:
            raise TrackerError("that date is before the photos arrived")
        self._set(lead_id, deleted_on=day.isoformat())
        self._log(lead_id, at, "photos-deleted", text=day.isoformat())
        self.db.commit()
        line = "Lead %d: photos, audio and renders deleted on %s." % (lead_id, day.isoformat())
        if lead["delete_photos_by"] and day.isoformat() > lead["delete_photos_by"]:
            line += "\nLATE: the promise was deletion by %s." % lead["delete_photos_by"]
        return line

    def note(self, lead_id, tag, text=None, at=None):
        at = at or now_ist()
        self.lead(lead_id)
        tag = re.sub(r"[^a-z0-9-]", "", str(tag or "").strip().lower())
        if not tag:
            raise TrackerError("a note needs a tag, for example song, late-relative, led-wall, human-narrator")
        guard_no_contact_details(text)
        self._log(lead_id, at, "note", tag=tag, text=(text or None))
        self.db.commit()
        return "Lead %d: note logged (%s)." % (lead_id, tag)

    # -- lists --------------------------------------------------------------
    def stage(self, lead):
        if lead["refund_paid_at"]:
            return "refund paid"
        if lead["refund_asked_at"]:
            return "REFUND ASKED"
        if lead["delivered_at"]:
            return "delivered"
        if lead["paid_at"]:
            return "PAID, film due %s" % show_time(lead["promised_delivery_at"])
        if lead["preview_at"]:
            return "preview sent"
        if lead["photos_at"]:
            return "photos in"
        return "chat"

    def list_text(self, only_open=False, delete_due=False, as_of=None):
        as_of = as_of or now_ist()
        lines = []
        for lead in self.leads():
            if only_open and (lead["delivered_at"] or not lead["photos_at"]) and not (
                    lead["refund_asked_at"] and not lead["refund_paid_at"]):
                continue
            if delete_due and not (
                    lead["delete_photos_by"] and not lead["deleted_on"]
                    and lead["delete_photos_by"] <= as_of.date().isoformat()):
                continue
            lines.append("%4d  %-16s %-8s %-12s %-10s %-10s %s" % (
                lead["id"], lead["source"], "stranger" if lead["stranger"] else "known",
                lead["occasion"], lead["function_date"] or "-", lead["language"], self.stage(lead)))
        if not lines:
            return "No leads to show."
        head = "%4s  %-16s %-8s %-12s %-10s %-10s %s" % (
            "lead", "source", "who", "occasion", "function", "language", "stage")
        return "\n".join([head] + lines)

    def show_text(self, lead_id):
        lead = self.lead(lead_id)
        lines = ["Lead %d" % lead_id]
        for key in lead.keys():
            if key != "id":
                lines.append("  %-22s %s" % (key, "-" if lead[key] is None else lead[key]))
        lines.append("  history:")
        for event in self.events(lead_id):
            extra = " ".join(part for part in (event["tag"], event["text"]) if part)
            lines.append("    %s  %s%s" % (show_time(event["at"]), event["step"], (" " + extra) if extra else ""))
        return "\n".join(lines)

    # -- the numbers ----------------------------------------------------------
    def numbers(self, as_of=None):
        """Count everything the report prints. Returns a dict of plain values."""
        as_of = as_of or now_ist()
        now = stamp(as_of)
        today = as_of.date().isoformat()
        end = TEST_END.isoformat() + "T23:59"
        leads = [lead for lead in self.leads() if lead["created_at"] <= now]

        def done(lead, column):
            return bool(lead[column]) and lead[column] <= now

        ads = self.db.execute(
            "SELECT COALESCE(SUM(spend_inr), 0), COALESCE(SUM(clicks), 0) FROM ad_days WHERE day <= ?", (today,)
        ).fetchone()
        paid = sorted((l for l in leads if done(l, "paid_at")), key=lambda l: (l["paid_at"], l["id"]))
        buyers = [l for l in paid if l["stranger"] and l["paid_at"] <= end]
        paid_late = [l for l in paid if l["stranger"] and l["paid_at"] > end]
        paid_known = [l for l in paid if not l["stranger"]]
        first = buyers[:FIRST_BUYERS]
        asked = [l for l in paid if done(l, "refund_asked_at")]
        refunded = [l for l in paid if done(l, "refund_paid_at")]

        # A function date is missed when a paid film went out after the date,
        # or the date has passed and the film has still not gone out.
        missed, same_day = [], []
        for lead in paid:
            day = lead["function_date"]
            if not day:
                continue
            if done(lead, "delivered_at"):
                sent = lead["delivered_at"][:10]
                if sent > day:
                    missed.append(lead["id"])
                elif sent == day:
                    same_day.append(lead["id"])
            elif today > day:
                missed.append(lead["id"])

        # On time: against the delivery time written in the chat.
        due = on_time = 0
        late_now = []
        for lead in paid:
            promised = lead["promised_delivery_at"]
            if not promised:
                continue
            if done(lead, "delivered_at"):
                due += 1
                if lead["delivered_at"] <= promised:
                    on_time += 1
            elif promised < now:
                due += 1
                late_now.append(lead["id"])

        films = [l for l in leads if done(l, "delivered_at")]
        timed = [l["minutes_hands_on"] for l in films if l["minutes_hands_on"] > 0]
        previewed = [l for l in leads if done(l, "preview_at")]
        vanished = [l for l in previewed if not done(l, "paid_at")]
        languages = {}
        for lead in leads:
            if lead["language"] not in READY_LANGUAGES:
                languages[lead["language"]] = languages.get(lead["language"], 0) + 1
        tags = {}
        for event in self.events():
            if event["step"] == "note" and event["at"] <= now:
                tags[event["tag"]] = tags.get(event["tag"], 0) + 1
        changes = {kind: 0 for kind in CHANGE_TYPES}
        changes_outside = 0
        for event in self.events():
            if event["step"] == "change-request" and event["at"] <= now:
                if event["tag"] in changes:
                    changes[event["tag"]] += 1
                else:
                    changes_outside += 1
        delete_due = [
            l["id"] for l in leads
            if l["delete_photos_by"] and not l["deleted_on"] and l["delete_photos_by"] <= today
        ]
        holding = [l["id"] for l in leads if done(l, "photos_at") and not l["deleted_on"]]
        delivered_buyers = [l for l in buyers if done(l, "delivered_at")]

        return {
            "as_of": as_of,
            "day_number": (as_of.date() - TEST_DAY0).days,
            "test_over": as_of.date() >= TEST_END,
            "clicks": ads[1],
            "ad_spend": ads[0],
            "chats": len(leads),
            "chats_strangers": len([l for l in leads if l["stranger"]]),
            "with_photos": len([l for l in leads if done(l, "photos_at")]),
            "with_photos_strangers": len([l for l in leads if l["stranger"] and done(l, "photos_at")]),
            "previews": len(previewed),
            "previews_strangers": len([l for l in previewed if l["stranger"]]),
            "orders": len(buyers),
            "orders_after_end": len(paid_late),
            "orders_known": len(paid_known),
            "orders_from_ads": len([l for l in buyers if source_kind(l["source"]) == "ad"]),
            "orders_from_referral": len([l for l in buyers if source_kind(l["source"]) == "referral"]),
            "orders_without_ad": len([l for l in buyers if source_kind(l["source"]) != "ad"]),
            "revenue": sum(l["amount_inr"] for l in paid),
            "revenue_strangers": sum(l["amount_inr"] for l in buyers + paid_late),
            "refunds_asked": len(asked),
            "refunds_asked_by_reason": {r: len([l for l in asked if l["refund_reason"] == r]) for r in REFUND_REASONS},
            "refunds_asked_buyers": len([l for l in buyers if done(l, "refund_asked_at")]),
            "refunds_asked_first_buyers": len([l for l in first if done(l, "refund_asked_at")]),
            "refunds_waiting": [l["id"] for l in asked if not done(l, "refund_paid_at")],
            "refunds_paid": len(refunded),
            "refunds_paid_amount": sum(l["refund_amount_inr"] or 0 for l in refunded),
            "missed_dates": missed,
            "same_day_deliveries": same_day,
            "delivery_due": due,
            "delivery_on_time": on_time,
            "late_now": late_now,
            "films": len(films),
            "free_samples": len([l for l in films if l["free_sample"]]),
            "minutes_timed_films": len(timed),
            "median_minutes": statistics.median(timed) if timed else None,
            "vanished_after_preview": len(vanished),
            "minutes_on_vanished": sum(l["minutes_hands_on"] for l in vanished),
            "tool_cost": sum(l["tool_cost_inr"] for l in leads),
            "languages_not_ready": languages,
            "note_tags": tags,
            "buyers_with_changes": len([l for l in delivered_buyers if l["change_rounds"] > 0]),
            "delivered_buyers": len(delivered_buyers),
            "change_requests": changes,
            "change_requests_outside": changes_outside,
            "delete_due": delete_due,
            "holding_photos": len(holding),
        }

    def verdict(self, n):
        """Apply the plan's numbers. Returns (word, final, reasons).

        word is PASS, KILL or IN BETWEEN. IN BETWEEN means that neither the
        pass number nor the kill number has been met as the plan writes them.
        """
        orders = n["orders"]
        reasons = []
        num, den = EARLY_KILL_REFUND_SHARE

        # Stop-early rules: they apply on any day.
        early = []
        if orders >= EARLY_KILL_MIN_BUYERS and n["refunds_asked_buyers"] * den > orders * num:
            early.append(
                "%d of %d buyers asked for money back. That is more than %d in %d with at least %d buyers: "
                "the plan says stop early." % (n["refunds_asked_buyers"], orders, num, den, EARLY_KILL_MIN_BUYERS)
            )
        if len(n["missed_dates"]) >= EARLY_KILL_MISSED_DATES:
            early.append(
                "%d families' function dates were missed (leads %s). The plan says stop at %d."
                % (len(n["missed_dates"]), ", ".join(map(str, n["missed_dates"])), EARLY_KILL_MISSED_DATES)
            )
        if early:
            return "KILL", True, early

        final = n["test_over"]
        if orders >= PASS_ORDERS:
            failed = []
            if n["ad_spend"] > AD_BUDGET_INR:
                failed.append("ad spend is %s, over the fixed %s" % (rupees(n["ad_spend"]), rupees(AD_BUDGET_INR)))
            elif n["ad_spend"] > orders * AD_COST_PER_ORDER_MAX_INR:
                failed.append("ads cost more than %s per order" % rupees(AD_COST_PER_ORDER_MAX_INR))
            if n["refunds_asked_first_buyers"] > MAX_REFUND_ASKS_IN_FIRST_BUYERS:
                failed.append("%d of the first %d buyers asked for money back (the limit is %d)" % (
                    n["refunds_asked_first_buyers"], FIRST_BUYERS, MAX_REFUND_ASKS_IN_FIRST_BUYERS))
            if n["missed_dates"]:
                failed.append("a family's function date was missed (lead %s)" % ", ".join(map(str, n["missed_dates"])))
            if not failed:
                reasons.append("%s from strangers, and all three conditions hold." % count_of(orders, "paid order"))
                if not final:
                    reasons.append("The three conditions must still hold at the end of day 14.")
                return "PASS", final, reasons
            reasons.append("%s from strangers, but a condition of the pass number failed: %s."
                           % (count_of(orders, "paid order"), "; ".join(failed)))
            reasons.append("The plan's pass needs all three conditions. This is not a pass.")
            return "IN BETWEEN", final, reasons

        if not final:
            reasons.append("Neither the pass number nor the kill number is met yet.")
            reasons.append(
                "%s from strangers so far. The count is judged at the end of day 14 (%s)."
                % (count_of(orders, "paid order"), long_date(TEST_END))
            )
            reasons.append("Pass is %d or more. Kill is %d or fewer after the full %s of ads."
                           % (PASS_ORDERS, KILL_ORDERS, rupees(AD_BUDGET_INR)))
            return "IN BETWEEN", False, reasons

        if orders <= KILL_ORDERS:
            if n["ad_spend"] >= AD_BUDGET_INR:
                reasons.append("%s from strangers after the full %s of ads. The plan says: "
                               "stop and spend nothing more." % (count_of(orders, "paid order"), rupees(AD_BUDGET_INR)))
                return "KILL", True, reasons
            reasons.append(
                "%s from strangers, which is in the kill range (%d or fewer), but only %s of the "
                "%s of ads has run. The kill number is written for the full ad spend, so it is not met as "
                "written. People must decide."
                % (count_of(orders, "paid order"), KILL_ORDERS, rupees(n["ad_spend"]), rupees(AD_BUDGET_INR))
            )
            return "IN BETWEEN", False, reasons

        reasons.append("%s from strangers. %d to %d is neither pass nor kill." % (
            count_of(orders, "paid order"), KILL_ORDERS + 1, PASS_ORDERS - 1))
        reasons.append("The plan allows one more two-week round only, capped at Rs 15,000. "
                       "If that round does not reach %d, stop." % PASS_ORDERS)
        return "IN BETWEEN", True, reasons

    def report_text(self, as_of=None):
        n = self.numbers(as_of)
        word, final, reasons = self.verdict(n)

        def row(label, value):
            return "  %s %s" % ((label + " ").ljust(38, "."), value)

        day = n["day_number"]
        if day < 0:
            where = "The test has not started."
        elif n["test_over"]:
            where = "This is day %d. The test ends at the end of day 14." % day
        else:
            where = "This is day %d of 14." % day
        per_order = (rupees(round(n["ad_spend"] / n["orders"])) if n["orders"] else "no data yet")
        reason_bits = ", ".join("%s %d" % (r, n["refunds_asked_by_reason"][r]) for r in REFUND_REASONS)
        languages = ", ".join("%s %d" % (name, count) for name, count in sorted(n["languages_not_ready"].items()))
        tags = ", ".join("%s %d" % (name, count) for name, count in sorted(n["note_tags"].items()))
        median = n["median_minutes"]

        lines = [
            "ORDER TRACKER REPORT",
            "As of %s India time. %s" % (show_time(stamp(n["as_of"])), where),
            "Test: day 0 is %s, day 14 is %s." % (long_date(TEST_DAY0), long_date(TEST_END)),
            "Every number is counted from the tracker's own rows. Nothing is estimated.",
            "",
            "FUNNEL",
            row("Ad clicks", n["clicks"]),
            row("Chats (leads)", "%d (strangers %d)" % (n["chats"], n["chats_strangers"])),
            row("Leads with photos", "%d (strangers %d)" % (n["with_photos"], n["with_photos_strangers"])),
            row("Previews sent", "%d (strangers %d)" % (n["previews"], n["previews_strangers"])),
            row("Paid orders from strangers", "%d (money received by the end of day 14)" % n["orders"]),
            row("Paid orders from known people", "%d (not counted)" % n["orders_known"]),
        ]
        if n["orders_after_end"]:
            lines.append(row("Paid by strangers after day 14", "%d (not counted)" % n["orders_after_end"]))
        lines += [
            "",
            "MONEY",
            row("Revenue (money received)", "%s (strangers %s)" % (rupees(n["revenue"]), rupees(n["revenue_strangers"]))),
            row("Refunds asked", "%d (%s)" % (n["refunds_asked"], reason_bits)),
            row("Refunds paid", "%d, %s" % (n["refunds_paid"], rupees(n["refunds_paid_amount"]))),
        ]
        if n["refunds_waiting"]:
            lines.append(row("REFUNDS NOT YET PAID", "leads %s. The offer says: the same day."
                             % ", ".join(map(str, n["refunds_waiting"]))))
        lines += [
            row("Ad spend", "%s of the fixed %s" % (rupees(n["ad_spend"]), rupees(AD_BUDGET_INR))),
            row("Ad spend per order", "%s (ad spend / paid orders from strangers)" % per_order),
            row("Tool cost, all leads", rupees(n["tool_cost"])),
            "",
            "DELIVERY",
            row("Share delivered on time", share(n["delivery_on_time"], n["delivery_due"])),
        ]
        if n["late_now"]:
            lines.append(row("LATE RIGHT NOW", "leads %s are past the written time" % ", ".join(map(str, n["late_now"]))))
        lines.append(row("Function dates missed", "%d%s (all paid orders, known families too)" % (
            len(n["missed_dates"]),
            (", leads " + ", ".join(map(str, n["missed_dates"]))) if n["missed_dates"] else "")))
        if n["same_day_deliveries"]:
            lines.append(row("Delivered on the function day", "leads %s: ask the family if it was in time; "
                             "the tracker cannot know" % ", ".join(map(str, n["same_day_deliveries"]))))
        lines.append(row("Median minutes per film", "no data yet" if median is None else "%g (from %s with minutes logged)" % (
            median, count_of(n["minutes_timed_films"], "delivered film"))))
        lines.append(row("Films delivered", "%d (free samples for known families: %d)" % (n["films"], n["free_samples"])))
        lines += [
            "",
            "LANGUAGES",
            row("Asked for but not ready", languages or "none so far"),
            "",
            "ALSO RECORDED (the plan sets no target for these)",
            row("Clicks that became chats", share(n["chats"], n["clicks"]) if n["clicks"] else "no clicks logged yet"),
            row("Chats that sent photos", share(n["with_photos"], n["chats"])),
            row("Previews that became paid", share(n["previews"] - n["vanished_after_preview"], n["previews"])),
            row("Took a preview and did not pay", "%d (%d minutes of work on them)" % (
                n["vanished_after_preview"], n["minutes_on_vanished"])),
            row("Buyers who asked for changes", share(n["buyers_with_changes"], n["delivered_buyers"])),
            row("Change requests, fixed types", "%d (%s)" % (
                sum(n["change_requests"].values()),
                ", ".join("%s %d" % (kind, n["change_requests"][kind]) for kind in CHANGE_TYPES))),
            row("Change requests outside the types", "%d (recorded, not acted on)" % n["change_requests_outside"]),
            row("Orders from a delivered film's link", n["orders_from_referral"]),
            row("Orders that came without an ad", share(n["orders_without_ad"], n["orders"])),
            row("Tagged notes", tags or "none so far"),
        ]
        if n["ad_spend"] >= DAY9_AD_SPEND_INR and not n["test_over"]:
            state = "fewer than" if n["with_photos_strangers"] < DAY9_MIN_STRANGERS_WITH_PHOTOS else "at least"
            lines.append(row("Mid-test check", "%d strangers have sent photos after %s of ads: %s %d. The plan allows "
                             "one change (the ad film or the first message) only if fewer."
                             % (n["with_photos_strangers"], rupees(n["ad_spend"]), state,
                                DAY9_MIN_STRANGERS_WITH_PHOTOS)))
        lines += [
            "",
            "PHOTOS",
            row("Leads whose photos we still hold", n["holding_photos"]),
            row("Past the delete-by date", ("leads %s: DELETE NOW" % ", ".join(map(str, n["delete_due"])))
                if n["delete_due"] else "none"),
            "",
            "VERDICT: %s (%s)" % (word, "final" if final else "NOT FINAL"),
        ]
        lines += ["  " + reason for reason in reasons]
        if n["as_of"].date() == TEST_END:
            lines.append("  Money received later today still counts. Print the report again after midnight "
                         "if a payment is pending.")
        lines += [
            "",
            "The plan's numbers, as written:",
            "  PASS: %d or more paid orders from strangers by the end of day 14, with ad spend at %s "
            "(%s or less per order)," % (PASS_ORDERS, rupees(AD_BUDGET_INR), rupees(AD_COST_PER_ORDER_MAX_INR)),
            "        no more than %d of the first %d buyers asking for money back, and no function date missed."
            % (MAX_REFUND_ASKS_IN_FIRST_BUYERS, FIRST_BUYERS),
            "  KILL: %d or fewer after the full %s of ads. Also stop early if, with at least %d buyers,"
            % (KILL_ORDERS, rupees(AD_BUDGET_INR), EARLY_KILL_MIN_BUYERS),
            "        more than %d in %d asks for money back, or if %d function dates are missed."
            % (EARLY_KILL_REFUND_SHARE[0], EARLY_KILL_REFUND_SHARE[1], EARLY_KILL_MISSED_DATES),
            "  IN BETWEEN: neither is met as written (%d to %d orders at the end, or a pass condition failed)."
            % (KILL_ORDERS + 1, PASS_ORDERS - 1),
            "A stranger is a buyer nobody on the team knows personally. People decide; this report only counts.",
        ]
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def build_parser():
    parser = argparse.ArgumentParser(
        prog="tracker.py",
        description="Order tracker for the two-week hand-run test. All times are India time. "
                    "Keeps no names and no phone numbers.",
    )
    parser.add_argument("--db", default=None, help="data file (default: orders/tracker.sqlite)")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    def step(name, help_text, work=True):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("lead", type=int, help="lead number")
        cmd.add_argument("--at", default=None, help='when it happened, "2027-01-05 18:30" India time (default: now)')
        if work:
            cmd.add_argument("--minutes", type=int, default=None, help="minutes of hands-on work to add")
            cmd.add_argument("--tool-cost", type=float, default=None, help="tool cost in rupees to add")
        return cmd

    add = sub.add_parser("add-lead", help="a new chat")
    add.add_argument("--source", required=True, help="the code in the buyer's first message: ad-..., organic..., ref-...")
    add.add_argument("--stranger", required=True, help="yes if nobody on the team knows this person, else no")
    add.add_argument("--occasion", required=True, choices=OCCASIONS)
    add.add_argument("--function-date", default=None, help="date of the function, 2027-01-12")
    add.add_argument("--language", default="hindi", help="narration language asked for (default: hindi)")
    add.add_argument("--seconds", type=int, choices=(60, 120), default=None, help="film length, if known")
    add.add_argument("--at", default=None, help='when the chat started (default: now)')

    step("photos", "photos and answers received")
    step("preview", "free preview sent")
    pay = step("paid", "money seen in the account", work=False)
    pay.add_argument("--amount", required=True, help="rupees received, for example 999")
    pay.add_argument("--method", required=True, help="upi-qr, razorpay-link ...")
    pay.add_argument("--promised", default=None, help="delivery time written in the chat (default: payment + 24 hours)")
    pay.add_argument("--ref", default=None, help="payment reference")
    pay.add_argument("--seconds", type=int, choices=(60, 120), default=None, help="film length")
    deliver = step("delivered", "film sent to the buyer")
    deliver.add_argument("--free-sample", action="store_true",
                         help="a free sample film for a family the team knows (no payment)")
    step("change-round", "the buyer asked for a round of changes")
    change = step("change-request", "one change the buyer asked for; only four fixed types are acted on", work=False)
    change.add_argument("--type", required=True, dest="kind",
                        help="%s. Anything else is recorded as outside the fixed types." % ", ".join(CHANGE_TYPES))
    change.add_argument("--text", default=None, help="what to change, without names or numbers")
    change.add_argument("--minutes", type=int, default=None, help="minutes of hands-on work to add")
    asked = step("refund-asked", "the buyer asked for money back, or we were late", work=False)
    asked.add_argument("--reason", required=True, choices=REFUND_REASONS)
    refund = step("refund-paid", "the refund was paid", work=False)
    refund.add_argument("--amount", default=None, help="rupees refunded (default: the full amount paid)")

    ads = sub.add_parser("ad-day", help="set ad spend and ad clicks for one day")
    ads.add_argument("day", help="2027-01-05")
    ads.add_argument("--spend", required=True, help="rupees spent on ads that day")
    ads.add_argument("--clicks", required=True, type=int, help="ad clicks that day")

    minutes = step("minutes", "add minutes of hands-on work", work=False)
    minutes.add_argument("amount", type=int, help="minutes")
    cost = step("cost", "add tool cost in rupees", work=False)
    cost.add_argument("amount", help="rupees")
    deleted = step("photos-deleted", "photos, audio and renders were deleted", work=False)
    deleted.add_argument("--on", default=None, help="date of deletion (default: today)")
    note = step("note", "log a tagged note; no names or numbers", work=False)
    note.add_argument("--tag", required=True, help="song, late-relative, celebrity, led-wall, human-narrator ...")
    note.add_argument("--text", default=None, help="the buyer's words, without names or numbers")

    listing = sub.add_parser("list", help="list leads")
    listing.add_argument("--open", action="store_true", help="only leads with work or a refund waiting")
    listing.add_argument("--delete-due", action="store_true", help="only leads past their delete-by date")
    show = sub.add_parser("show", help="show one lead with its history")
    show.add_argument("lead", type=int)
    report = sub.add_parser("report", help="the numbers, and PASS, KILL or IN BETWEEN")
    report.add_argument("--as-of", default=None, help='count up to this time (default: now)')
    return parser


def run(args, tracker):
    command = args.command
    at = parse_time(getattr(args, "at", None))
    if command == "add-lead":
        return tracker.add_lead(args.source, yes_no(args.stranger), args.occasion, args.function_date,
                                args.language, args.seconds, at)
    if command == "photos":
        return tracker.photos(args.lead, at, args.minutes, args.tool_cost)
    if command == "preview":
        return tracker.preview(args.lead, at, args.minutes, args.tool_cost)
    if command == "paid":
        promised = parse_time(args.promised) if args.promised else None
        return tracker.paid(args.lead, args.amount, args.method, promised, args.ref, args.seconds, at)
    if command == "delivered":
        return tracker.delivered(args.lead, at, args.free_sample, args.minutes, args.tool_cost)
    if command == "change-round":
        return tracker.change_round(args.lead, at, args.minutes, args.tool_cost)
    if command == "change-request":
        return tracker.change_request(args.lead, args.kind, args.text, at, args.minutes)
    if command == "refund-asked":
        return tracker.refund_asked(args.lead, args.reason, at)
    if command == "refund-paid":
        return tracker.refund_paid(args.lead, args.amount, at)
    if command == "ad-day":
        return tracker.ad_day(args.day, args.spend, args.clicks)
    if command == "minutes":
        return tracker.add_minutes(args.lead, args.amount, at)
    if command == "cost":
        return tracker.add_cost(args.lead, args.amount, at)
    if command == "photos-deleted":
        return tracker.photos_deleted(args.lead, args.on, at)
    if command == "note":
        return tracker.note(args.lead, args.tag, args.text, at)
    if command == "list":
        return tracker.list_text(only_open=args.open, delete_due=args.delete_due)
    if command == "show":
        return tracker.show_text(args.lead)
    if command == "report":
        return tracker.report_text(parse_time(args.as_of) if args.as_of else None)
    raise TrackerError("unknown command %r" % command)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 1
    tracker = None
    try:
        tracker = Tracker(args.db)
        print(run(args, tracker))
        return 0
    except TrackerError as err:
        print("tracker: %s" % err, file=sys.stderr)
        return 2
    except sqlite3.Error as err:
        print("tracker: the data file could not be used: %s" % err, file=sys.stderr)
        return 2
    finally:
        if tracker is not None:
            tracker.close()


if __name__ == "__main__":
    sys.exit(main())
