#!/usr/bin/env python3
"""Order tracker for the hand-run test. Standard library and SQLite only.

Every chat is logged here the same day, so that every lead is counted the same
way from day one. The report counts the human minutes per film and applies the
founders' stop rules exactly as written in their decision of 31 December 2026.

It keeps NO buyer names and NO phone numbers. A lead is a number (lead 7).
Save the WhatsApp contact with that number in its name to find the chat.

All times are India time. The data file is orders/tracker.sqlite (git ignores
it). Use --db PATH or the KIT_TRACKER_DB environment variable for another file.

Commands (python3 tools/tracker.py COMMAND --help shows the options):
    add-lead       a new chat: source tag, stranger yes or no, occasion, India or abroad
    photos         photos and answers received
    preview        free preview sent
    paid           money seen in the account (not promised)
    delivered      film sent to the buyer
    change-round   the buyer asked for a round of changes
    change-request one change the buyer asked for: a name, a fact, a photo or the track
    refund-asked   the buyer asked for money back, or we were late
    refund-paid    the refund was paid
    ad-day         set ad spend and ad clicks for one day
    minutes        add a person's minutes on a film, by step (intake, script-check ...)
    edited         did a person have to edit the script or the film: yes or no
    card-dispute   the card company opened a dispute on this order
    payout-hold    the payment provider is holding a payout since a date
    stage-start    set day 0 of the India stage or of the abroad stage
    cost           add tool cost (rupees) to a lead
    photos-deleted the lead's photos, audio and renders were deleted
    note           log a tagged note (song, late-relative, led-wall ...)
    second-sender  a brother or sister sends photos for this lead (no new lead)
    payer-other    someone else in the family will pay for this lead
    nonbuyer-call  the call to a person who saw a preview and did not buy:
                   talked, declined or not-reached, with their words
    list           list leads
    show           show one lead with its history
    report         the numbers, and each stop rule with its count and whether it is hit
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
# THE FOUNDERS' NUMBERS. They come from the founders' decision of 31 December
# 2026 (a three-stage test). It says: "Nobody moves these numbers after the
# test starts, and the season is not an excuse." Where the older two-week plan
# said something else, the decision wins.
# ---------------------------------------------------------------------------
MARKETS = ("india", "abroad")             # stage 1 is India by UPI, stage 2 is abroad in dollars
STAGE_DAYS = 14                           # each stage is judged at the end of its day 14
# No stage has a day 0 of its own. A person sets it with 'stage-start india DATE'
# or 'stage-start abroad DATE' on the day that stage's ads begin. Until then the
# stage has not started and its day-14 rule is not judged: stage 0 (no ads, the
# team's own parents) comes first and must never be counted as the India stage.

# India at day 14: 10 or more paid strangers, pass; 3 or fewer, stop;
# 4 to 9, no second India round, go to stage 2 only.
PASS_ORDERS = 10
KILL_ORDERS = 3
AD_BUDGET_INR = 10000                     # India: Rs 10,000 of ads, once
# Abroad at day 14: 4 or fewer paid strangers, stop; 10 or more, continue;
# 5 to 9, one more round of Rs 15,000, then stop if under 10.
ABROAD_STOP_ORDERS = 4
ABROAD_CONTINUE_ORDERS = 10
ABROAD_AD_BUDGET_INR = 20000              # abroad: ads Rs 20,000, fixed
ABROAD_EXTRA_ROUND_INR = 15000
AD_BUDGETS_INR = {"india": AD_BUDGET_INR, "abroad": ABROAD_AD_BUDGET_INR}

# Stop rules that hold in every stage.
STOP_PREVIEWS = 15                        # 15 full previews shown to strangers ...
STOP_PREVIEWS_PAID_AT_MOST = 1            # ... and 1 or fewer paid: stop
STOP_REFUND_SHARE = (1, 3)                # more than 1 buyer in 3 asks for money back: stop
STOP_CARD_DISPUTES = 2                    # 2 card disputes: stop
STOP_PAYOUT_HELD_DAYS = 14                # or a payout held more than 14 days: stop
STOP_MISSED_DATES = 2                     # 2 missed function dates: stop

# The decision: "The kit logs the human minutes per film and the share of films
# a person had to edit." These are the steps a person does on every film.
MINUTE_STEPS = ("intake", "script-check", "name-check", "preview-watch", "changes")
MINUTES_PER_FILM_LIMIT = 120              # stage 0: time per film is measured and is under 2 hours

# From the older plan, kept as a line of the report only: it decides nothing.
DAY9_AD_SPEND_INR = 5000                  # after Rs 5,000 of ads ...
DAY9_MIN_STRANGERS_WITH_PHOTOS = 15       # ... fewer than 15 strangers with photos: change once

READY_LANGUAGES = ("hindi", "hinglish")   # narration languages that are ready today
DELETE_AFTER_DAYS = 30                    # a paid order's photos are deleted within 30 days of delivery
UNPAID_DELETE_AFTER_DAYS = 7              # founders' decision: an unpaid buyer's photos go within 7 days
DELIVERY_HOURS = 24                       # the film is due within 24 hours of payment
PREVIEW_CUTOFF_HOUR = 18                  # photos in by 6 pm: preview by 10 am next day
OFFER_PRICES_INR = {60: 999, 120: 1499}   # the offer's India prices (abroad pays in dollars)
FREE_ROUNDS = {60: 1, 120: 2}             # free rounds of changes per film length
OCCASIONS = ("anniversary", "birthday", "retirement", "wedding", "other")
REFUND_REASONS = ("late", "not-happy", "other")

# The founders' decision: changes are limited to four fixed types. Anything else a
# buyer asks for is recorded as "outside the fixed types" and no tool acts on it.
CHANGE_TYPES = ("name", "fact", "photo", "track")
OUTSIDE_FIXED_TYPES = "outside-fixed-types"
# Stage 0, item 4 of the decision: the front person calls every person who saw
# a preview and did not buy. One of three results is logged, with their words.
CALL_RESULTS = ("talked", "declined", "not-reached")
NO_BUY_TAG = "no-buy"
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
    market TEXT NOT NULL DEFAULT 'india',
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
    deleted_on TEXT,
    script_edited INTEGER,
    film_edited INTEGER,
    second_senders INTEGER NOT NULL DEFAULT 0,
    payer_is_other INTEGER NOT NULL DEFAULT 0,
    nonbuyer_call TEXT
);
CREATE TABLE IF NOT EXISTS ad_days (
    day TEXT NOT NULL,
    market TEXT NOT NULL DEFAULT 'india',
    spend_inr INTEGER NOT NULL,
    clicks INTEGER NOT NULL,
    PRIMARY KEY (day, market)
);
CREATE TABLE IF NOT EXISTS step_minutes (
    lead_id INTEGER NOT NULL,
    step TEXT NOT NULL,
    minutes INTEGER NOT NULL,
    PRIMARY KEY (lead_id, step)
);
CREATE TABLE IF NOT EXISTS payout_holds (
    since TEXT PRIMARY KEY,
    released TEXT
);
CREATE TABLE IF NOT EXISTS stages (
    name TEXT PRIMARY KEY,
    day0 TEXT NOT NULL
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


# Columns added after the first version. A data file made before them gets them when it is opened.
ADDED_LEAD_COLUMNS = (
    ("market", "TEXT NOT NULL DEFAULT 'india'"),
    ("script_edited", "INTEGER"),
    ("film_edited", "INTEGER"),
    ("second_senders", "INTEGER NOT NULL DEFAULT 0"),
    ("payer_is_other", "INTEGER NOT NULL DEFAULT 0"),
    ("nonbuyer_call", "TEXT"),
)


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


# The relation of a second sender is one of these words and nothing else, so
# that no name or number can be typed into it.
RELATIONS = (
    "family member", "brother", "sister", "cousin", "son", "daughter", "husband", "wife",
    "mother", "father", "uncle", "aunt", "nephew", "niece", "grandchild",
    "brother-in-law", "sister-in-law", "son-in-law", "daughter-in-law", "friend",
)


def relation_word(text):
    """The relation as one word from RELATIONS; 'family member' when none is given."""
    word = " ".join(str(text or "").strip().lower().split())
    if not word:
        return "family member"
    if word not in RELATIONS:
        raise TrackerError(
            "the relation must be one of: %s. The tracker keeps no names or phone numbers, so nothing else "
            "is taken here. Leave --relation out if none fits. Nothing was changed." % ", ".join(RELATIONS))
    return word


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
        self._bring_up_to_date()
        self.db.executescript(SCHEMA)
        self.db.commit()
        self.last_id = None   # the lead number given by the last add_lead()

    def close(self):
        self.db.close()

    def _bring_up_to_date(self):
        """Add what a data file from an earlier version of this tool lacks. Nothing is lost."""
        def columns(table):
            return [row[1] for row in self.db.execute("PRAGMA table_info(%s)" % table)]

        have = columns("leads")
        if have:
            for name, kind in ADDED_LEAD_COLUMNS:
                if name not in have:
                    self.db.execute("ALTER TABLE leads ADD COLUMN %s %s" % (name, kind))
        ads = columns("ad_days")
        if ads and "market" not in ads:
            # Ad days were kept for India only. Keep every row, as India's.
            self.db.execute("ALTER TABLE ad_days RENAME TO ad_days_first_version")
            self.db.execute(
                "CREATE TABLE ad_days (day TEXT NOT NULL, market TEXT NOT NULL DEFAULT 'india', "
                "spend_inr INTEGER NOT NULL, clicks INTEGER NOT NULL, PRIMARY KEY (day, market))")
            self.db.execute("INSERT INTO ad_days (day, market, spend_inr, clicks) "
                            "SELECT day, 'india', spend_inr, clicks FROM ad_days_first_version")
            self.db.execute("DROP TABLE ad_days_first_version")
        self.db.commit()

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

    def _add_work(self, lead_id, minutes=None, tool_cost=None, step=None):
        """Add a person's minutes (to the lead's total, and to one step if it is named) and tool cost."""
        if minutes:
            if minutes < 0:
                raise TrackerError("minutes cannot be negative")
            self.db.execute(
                "UPDATE leads SET minutes_hands_on = minutes_hands_on + ? WHERE id = ?", (minutes, lead_id)
            )
            if step:
                self.db.execute(
                    "INSERT INTO step_minutes (lead_id, step, minutes) VALUES (?, ?, ?) "
                    "ON CONFLICT(lead_id, step) DO UPDATE SET minutes = minutes + excluded.minutes",
                    (lead_id, step, minutes),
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
                 seconds=None, at=None, market="india"):
        at = at or now_ist()
        market = str(market or "india").strip().lower()
        if market not in MARKETS:
            raise TrackerError("market is india (pays by UPI) or abroad (pays by card in dollars)")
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
            "INSERT INTO leads (created_at, source, stranger, occasion, function_date, language, "
            "film_seconds, market) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (stamp(at), source, 1 if stranger else 0, occasion, day, language, seconds, market),
        )
        lead_id = cursor.lastrowid
        self.last_id = lead_id
        self._log(lead_id, at, "add-lead")
        self.db.commit()
        lines = ["Lead %d added: %s, %s, %s, narration in %s%s." % (
            lead_id, source, "stranger" if stranger else "known to the team", occasion, language,
            ", buyer abroad" if market == "abroad" else "")]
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
            self._add_work(lead_id, minutes, tool_cost, step="intake")
            self._log(lead_id, at, "photos", text="more photos")
            self.db.commit()
            return "Lead %d: photos were already marked at %s. That time is kept. Delete the photos by %s." % (
                lead_id, show_time(lead["photos_at"]), lead["delete_photos_by"])
        # An unpaid buyer's photos are deleted within 7 days. A family the team knows
        # (a free sample film) is not a buyer: the 30-day rule applies to them.
        days = UNPAID_DELETE_AFTER_DAYS if lead["stranger"] else DELETE_AFTER_DAYS
        delete_by = (at.date() + dt.timedelta(days=days)).isoformat()
        self._set(lead_id, photos_at=stamp(at), delete_photos_by=delete_by)
        self._add_work(lead_id, minutes, tool_cost, step="intake")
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
            raise TrackerError("payment method is needed, for example upi-qr or card-link")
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
        if lead["market"] == "abroad":
            lines.append("A buyer abroad pays in dollars. The amount logged is the rupees that reached "
                         "the account: %s." % rupees(amount))
        elif amount != OFFER_PRICES_INR[seconds]:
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
        self._add_work(lead_id, minutes, tool_cost, step="changes")
        self._log(lead_id, at, "change-round", text="round %d" % rounds)
        self.db.commit()
        free = FREE_ROUNDS.get(lead["film_seconds"] or 60, 1)
        line = "Lead %d: change round %d at %s." % (lead_id, rounds, show_time(stamp(at)))
        if rounds > free:
            line += ("\nThis is more than the first plan's free rounds for this film (%d). The founders' decision "
                     "sets no number of rounds: it fixes four kinds of change. If the buyer asks for anything "
                     "else, see message 09B; if they keep asking, ask the founder." % free)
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
            self._add_work(lead_id, minutes, step="changes")
            self._log(lead_id, at, "change-request", tag=asked, text=text)
            self.db.commit()
            return "Lead %d: change request logged: %s.\n%s\nShow the buyer the new preview, or send the " \
                   "new film, and watch it first." % (lead_id, asked, CHANGE_STEPS[asked])
        said = "asked for: %s" % asked[:60]
        self._add_work(lead_id, minutes, step="changes")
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

    def ad_day(self, day, spend, clicks, market="india"):
        day = parse_date(day).isoformat()
        spend = parse_amount(spend, "ad spend")
        market = str(market or "india").strip().lower()
        if market not in MARKETS:
            raise TrackerError("market is india or abroad")
        if clicks < 0:
            raise TrackerError("clicks cannot be negative")
        self.db.execute(
            "INSERT INTO ad_days (day, market, spend_inr, clicks) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(day, market) DO UPDATE SET spend_inr = excluded.spend_inr, clicks = excluded.clicks",
            (day, market, spend, clicks),
        )
        self.db.commit()
        total = self.db.execute(
            "SELECT COALESCE(SUM(spend_inr), 0) FROM ad_days WHERE market = ?", (market,)).fetchone()[0]
        budget = AD_BUDGETS_INR[market]
        line = "%s ads on %s set to %s and %d clicks. Total %s ad spend so far: %s of %s." % (
            market.capitalize(), day, rupees(spend), clicks, market, rupees(total), rupees(budget))
        if total > budget:
            line += "\nWARNING: this is over the fixed budget. The founders' decision says: do not add money."
        return line

    def add_minutes(self, lead_id, minutes, at=None, step=None):
        """A person's minutes on one film. Name the step, so the report can show where the time goes."""
        at = at or now_ist()
        self.lead(lead_id)
        if minutes <= 0:
            raise TrackerError("minutes must be more than 0")
        if step is not None and step not in MINUTE_STEPS:
            raise TrackerError("step must be one of: %s" % ", ".join(MINUTE_STEPS))
        self._add_work(lead_id, minutes=minutes, step=step)
        self._log(lead_id, at, "minutes", tag=step, text=str(minutes))
        self.db.commit()
        line = "Lead %d: %d minutes added%s. Total: %d." % (
            lead_id, minutes, (" to %s" % step) if step else "", self.lead(lead_id)["minutes_hands_on"])
        if not step:
            line += ("\nNo step was named, so the report shows these as 'not split'. "
                     "Next time add --step %s." % " | ".join(MINUTE_STEPS))
        return line

    def step_minutes(self, lead_id):
        """{step: minutes} for one lead, plus 'not split' for minutes logged without a step."""
        rows = dict(self.db.execute(
            "SELECT step, minutes FROM step_minutes WHERE lead_id = ?", (lead_id,)).fetchall())
        out = {step: rows.get(step, 0) for step in MINUTE_STEPS}
        out["not split"] = max(0, self.lead(lead_id)["minutes_hands_on"] - sum(out.values()))
        return out

    def edited(self, lead_id, script=None, film=None, at=None):
        """Did a person have to edit what the software made? Asked for the script and for the film."""
        at = at or now_ist()
        lead = self.lead(lead_id)
        if not lead["photos_at"]:
            raise TrackerError("lead %d has no photos yet, so no script or film exists. Mark 'photos' first."
                               % lead_id)
        if script is None and film is None:
            raise TrackerError("say what was edited: --script yes or no, --film yes or no")
        fields = {}
        if script is not None:
            fields["script_edited"] = 1 if script else 0
        if film is not None:
            fields["film_edited"] = 1 if film else 0
        self._set(lead_id, **fields)
        said = ", ".join("%s %s" % (name.split("_")[0], "yes" if value else "no")
                         for name, value in fields.items())
        self._log(lead_id, at, "edited", text=said)
        self.db.commit()
        lead = self.lead(lead_id)
        missing = [name for name, column in (("--script", "script_edited"), ("--film", "film_edited"))
                   if lead[column] is None]
        line = "Lead %d: a person edited: %s." % (lead_id, said)
        if missing:
            line += "\nStill to answer for this film: %s yes or no." % " and ".join(missing)
        return line

    def card_dispute(self, lead_id, at=None):
        """The card company opened a dispute (a chargeback) on this order."""
        at = at or now_ist()
        lead = self.lead(lead_id)
        if not lead["paid_at"]:
            raise TrackerError("lead %d has not paid, so there is no payment to dispute" % lead_id)
        self._not_before(at, lead["paid_at"], "the payment")
        if any(event["step"] == "card-dispute" for event in self.events(lead_id)):
            raise TrackerError("lead %d already has a card dispute logged" % lead_id)
        self._log(lead_id, at, "card-dispute")
        self.db.commit()
        count = self.db.execute("SELECT COUNT(*) FROM events WHERE step = 'card-dispute'").fetchone()[0]
        line = "Lead %d: card dispute logged at %s. Card disputes so far: %d." % (
            lead_id, show_time(stamp(at)), count)
        if count >= STOP_CARD_DISPUTES:
            line += "\nSTOP RULE: %d card disputes. The founders' decision says: stop." % STOP_CARD_DISPUTES
        return line

    def payout_hold(self, since, released=None):
        """The payment provider is holding a payout since a date. --released closes the hold."""
        since_day = parse_date(since)
        released_day = parse_date(released) if released else None
        if released_day and released_day < since_day:
            raise TrackerError("the release date is before the date the hold began")
        self.db.execute(
            "INSERT INTO payout_holds (since, released) VALUES (?, ?) "
            "ON CONFLICT(since) DO UPDATE SET released = excluded.released",
            (since_day.isoformat(), released_day.isoformat() if released_day else None),
        )
        self.db.commit()
        if released_day:
            days = (released_day - since_day).days
            line = "Payout hold from %s released on %s: held %s." % (
                since_day.isoformat(), released_day.isoformat(), count_of(days, "day"))
            if days > STOP_PAYOUT_HELD_DAYS:
                line += "\nSTOP RULE: a payout was held more than %d days. The founders' decision says: stop." \
                        % STOP_PAYOUT_HELD_DAYS
            return line
        limit = since_day + dt.timedelta(days=STOP_PAYOUT_HELD_DAYS)
        return ("Payout hold logged from %s. If it is still held after %s (more than %d days), the stop rule "
                "is hit.\nWhen the money is released: payout-hold %s --released DATE"
                % (since_day.isoformat(), limit.isoformat(), STOP_PAYOUT_HELD_DAYS, since_day.isoformat()))

    def stage_start(self, market, day0, now=None):
        """Set day 0 of a stage. Day 14 follows from it. The numbers of the rules do not move.

        A day 0 that was typed wrongly can be corrected until that day comes. From
        day 0 on the stage has started and its day 0 stays: the founders' decision
        says nobody moves these numbers after the test starts."""
        market = str(market or "").strip().lower()
        if market not in MARKETS:
            raise TrackerError("stage is india or abroad")
        day = parse_date(day0)
        now = now or now_ist()
        row = self.db.execute("SELECT day0 FROM stages WHERE name = ?", (market,)).fetchone()
        moved_from = None
        if row:
            old = parse_date(row[0])
            if old == day:
                return "%s stage: day 0 is already %s, day %d is %s. Nothing was changed." % (
                    market.capitalize(), long_date(old), STAGE_DAYS, long_date(old + dt.timedelta(days=STAGE_DAYS)))
            if now.date() >= old:
                raise TrackerError(
                    "the %s stage started on %s (its day 0) and is judged at the end of %s. Day 0 is not moved "
                    "once the stage has started: nobody moves these numbers after the test starts. Nothing was "
                    "changed. If that date was typed wrongly, the founders decide what to do and write down why."
                    % (market, long_date(old), long_date(old + dt.timedelta(days=STAGE_DAYS))))
            moved_from = old
        self.db.execute(
            "INSERT INTO stages (name, day0) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET day0 = excluded.day0",
            (market, day.isoformat()),
        )
        self._log(None, now, "stage-start", tag=market, text=day.isoformat())
        self.db.commit()
        line = "%s stage: day 0 is %s, day %d is %s. Paid orders from strangers are counted to the end of that day." % (
            market.capitalize(), long_date(day), STAGE_DAYS, long_date(day + dt.timedelta(days=STAGE_DAYS)))
        if moved_from:
            line += ("\nDay 0 was %s before; the stage had not started yet, so it was changed. From day 0 on it "
                     "cannot be changed." % long_date(moved_from))
        else:
            line += "\nCheck the date now. It can be corrected until that day comes; from day 0 on it cannot be changed."
        return line

    def stage_days(self):
        """{market: (day 0, day 14, set by hand)}. A stage has no day 0 until 'stage-start' sets it."""
        rows = dict(self.db.execute("SELECT name, day0 FROM stages").fetchall())
        out = {}
        for market in MARKETS:
            day0 = parse_date(rows[market]) if market in rows else None
            end = day0 + dt.timedelta(days=STAGE_DAYS) if day0 else None
            out[market] = (day0, end, market in rows)
        return out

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

    def second_sender(self, lead_id, relation=None, at=None):
        """A brother or sister sends photos for this lead. They are linked to the lead; no new lead is made."""
        at = at or now_ist()
        lead = self.lead(lead_id)
        self._not_before(at, lead["created_at"], "the chat started")
        relation = relation_word(relation)
        count = lead["second_senders"] + 1
        self._set(lead_id, second_senders=count)
        self._log(lead_id, at, "second-sender", text=relation)
        self.db.commit()
        lines = [
            "Lead %d: a second sender (%s) is linked to this lead. Do not add a new lead for them." % (lead_id, relation),
            "Send them message 04A too, and use their photos only after their own HAAN or YES.",
        ]
        if lead["delete_photos_by"]:
            lines.append("The delete-by date stays %s: it counts from the day the first photos arrived."
                         % lead["delete_photos_by"])
        else:
            lines.append("Mark 'photos' once, when all photos and answers are in. The delete-by date counts from that day.")
        return "\n".join(lines)

    def payer_other(self, lead_id, at=None):
        """Someone else in the family will pay. The lead, the film and the count stay the buyer's."""
        at = at or now_ist()
        lead = self.lead(lead_id)
        self._not_before(at, lead["created_at"], "the chat started")
        self._set(lead_id, payer_is_other=1)
        self._log(lead_id, at, "payer-other")
        self.db.commit()
        lines = ["Lead %d: the payer is someone else in the family." % lead_id]
        if lead["market"] == "abroad":
            lines.append("The payer can watch the preview first. The price and the name on the card statement are the same.")
        else:
            lines.append("Send message 19. The payer can watch the preview first. The price and the name on the "
                         "payment screen are the same.")
        lines.append("Match the payment to this lead before marking 'paid'. A refund goes back to the account that paid.")
        return "\n".join(lines)

    def nonbuyer_call(self, lead_id, result, text=None, at=None):
        """The result of the call to a person who saw a preview and did not buy."""
        at = at or now_ist()
        lead = self.lead(lead_id)
        result = re.sub(r"[\s_]+", "-", str(result or "").strip().lower())
        if result not in CALL_RESULTS:
            raise TrackerError("the result of the call is one of: %s" % ", ".join(CALL_RESULTS))
        if not lead["preview_at"]:
            raise TrackerError("lead %d was not sent a preview. This call is for a person who saw a preview "
                               "and did not buy." % lead_id)
        if lead["paid_at"]:
            raise TrackerError("lead %d paid. This call is for a person who saw a preview and did not buy." % lead_id)
        self._not_before(at, lead["preview_at"], "the preview was sent")
        text = (text or "").strip()
        guard_no_contact_details(text)
        if result == "talked" and not text:
            raise TrackerError("write what the person said, in their own words, without names or numbers: --text")
        self._set(lead_id, nonbuyer_call=result)
        self._log(lead_id, at, "nonbuyer-call", tag=NO_BUY_TAG, text=result + ((": " + text) if text else ""))
        self.db.commit()
        line = "Lead %d: call to a non-buyer logged (%s, tag %s)." % (lead_id, result, NO_BUY_TAG)
        if result == "not-reached":
            line += "\nTry once more at another time of day, then leave it. Log each try."
        elif result == "declined":
            line += "\nDo not ask again."
        return line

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
        split = self.step_minutes(lead_id)
        lines.append("  minutes by step:       %s" % ", ".join("%s %d" % (step, split[step]) for step in split))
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
        stages = self.stage_days()
        leads = [lead for lead in self.leads() if lead["created_at"] <= now]

        def done(lead, column):
            return bool(lead[column]) and lead[column] <= now

        def in_time(lead):
            """A paid order counts for its stage when the money came by the end of the stage's day 14."""
            end = stages[lead["market"]][1]
            return end is None or lead["paid_at"] <= end.isoformat() + "T23:59"

        paid = sorted((l for l in leads if done(l, "paid_at")), key=lambda l: (l["paid_at"], l["id"]))
        paid_strangers = [l for l in paid if l["stranger"]]
        buyers = [l for l in paid_strangers if in_time(l)]
        paid_late = [l for l in paid_strangers if not in_time(l)]
        paid_known = [l for l in paid if not l["stranger"]]
        asked = [l for l in paid if done(l, "refund_asked_at")]
        refunded = [l for l in paid if done(l, "refund_paid_at")]

        stage = {}
        for market in MARKETS:
            day0, end, by_hand = stages[market]
            spend, clicks = self.db.execute(
                "SELECT COALESCE(SUM(spend_inr), 0), COALESCE(SUM(clicks), 0) FROM ad_days "
                "WHERE day <= ? AND market = ?", (today, market)).fetchone()
            stage[market] = {
                "day0": day0,
                "end": end,
                "set_by_hand": by_hand,
                "day_number": (as_of.date() - day0).days if day0 else None,
                "over": bool(end) and as_of.date() >= end,
                "orders": len([l for l in buyers if l["market"] == market]),
                "ad_spend": spend,
                "clicks": clicks,
            }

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

        # Human work per film. The buyer sees the whole film before paying, so a
        # film is made, and a person's minutes are spent, once its preview exists.
        made_timed = [l for l in previewed if l["minutes_hands_on"] > 0]
        step_totals = {step: 0 for step in MINUTE_STEPS + ("not split",)}
        for lead in made_timed:
            for step, minutes in self.step_minutes(lead["id"]).items():
                step_totals[step] += minutes
        edit_known = [l for l in previewed if l["script_edited"] is not None or l["film_edited"] is not None]
        edited = [l for l in edit_known if l["script_edited"] or l["film_edited"]]

        disputes = sorted({e["lead_id"] for e in self.events() if e["step"] == "card-dispute" and e["at"] <= now})
        holds = []
        for row in self.db.execute("SELECT since, released FROM payout_holds ORDER BY since").fetchall():
            if row["since"] > today:
                continue
            still = not row["released"] or row["released"] > today
            last = as_of.date() if still else parse_date(row["released"])
            holds.append({"since": row["since"], "days": (last - parse_date(row["since"])).days, "still_held": still})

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
        # The call to each person who saw a preview and did not buy: the last result logged.
        calls = {}
        for event in self.events():
            if event["step"] == "nonbuyer-call" and event["at"] <= now:
                result, _, words = (event["text"] or "").partition(": ")
                calls[event["lead_id"]] = (result, words)
        non_buyers = [l for l in vanished if not l["free_sample"]]
        call_counts = {result: 0 for result in CALL_RESULTS}
        for lead in non_buyers:
            if lead["id"] in calls and calls[lead["id"]][0] in call_counts:
                call_counts[calls[lead["id"]][0]] += 1
        linked = {e["lead_id"] for e in self.events() if e["step"] == "second-sender" and e["at"] <= now}
        other_payer = {e["lead_id"] for e in self.events() if e["step"] == "payer-other" and e["at"] <= now}
        delete_due = [
            l["id"] for l in leads
            if l["delete_photos_by"] and not l["deleted_on"] and l["delete_photos_by"] <= today
        ]
        holding = [l["id"] for l in leads if done(l, "photos_at") and not l["deleted_on"]]
        delivered_buyers = [l for l in buyers if done(l, "delivered_at")]

        return {
            "as_of": as_of,
            "stage": stage,
            "day_number": stage["india"]["day_number"],
            "test_over": stage["india"]["over"],
            "clicks": sum(stage[m]["clicks"] for m in MARKETS),
            "ad_spend": stage["india"]["ad_spend"],
            "ad_spend_abroad": stage["abroad"]["ad_spend"],
            "chats": len(leads),
            "chats_strangers": len([l for l in leads if l["stranger"]]),
            "chats_abroad": len([l for l in leads if l["market"] == "abroad"]),
            "with_photos": len([l for l in leads if done(l, "photos_at")]),
            "with_photos_strangers": len([l for l in leads if l["stranger"] and done(l, "photos_at")]),
            "previews": len(previewed),
            "previews_strangers": len([l for l in previewed if l["stranger"]]),
            "previews_strangers_paid": len([l for l in previewed if l["stranger"] and done(l, "paid_at")]),
            "orders": stage["india"]["orders"],
            "orders_abroad": stage["abroad"]["orders"],
            "orders_after_end": len(paid_late),
            "orders_known": len(paid_known),
            "orders_from_ads": len([l for l in buyers if source_kind(l["source"]) == "ad"]),
            "orders_from_referral": len([l for l in buyers if source_kind(l["source"]) == "referral"]),
            "orders_without_ad": len([l for l in buyers if source_kind(l["source"]) != "ad"]),
            "orders_counted": len(buyers),
            "revenue": sum(l["amount_inr"] for l in paid),
            "revenue_strangers": sum(l["amount_inr"] for l in paid_strangers),
            "refunds_asked": len(asked),
            "refunds_asked_by_reason": {r: len([l for l in asked if l["refund_reason"] == r]) for r in REFUND_REASONS},
            "buyers": len(paid_strangers),
            "refunds_asked_buyers": len([l for l in paid_strangers if done(l, "refund_asked_at")]),
            "refunds_waiting": [l["id"] for l in asked if not done(l, "refund_paid_at")],
            "refunds_paid": len(refunded),
            "refunds_paid_amount": sum(l["refund_amount_inr"] or 0 for l in refunded),
            "card_disputes": disputes,
            "payout_holds": holds,
            "missed_dates": missed,
            "same_day_deliveries": same_day,
            "delivery_due": due,
            "delivery_on_time": on_time,
            "late_now": late_now,
            "films": len(films),
            "free_samples": len([l for l in films if l["free_sample"]]),
            "minutes_timed_films": len(timed),
            "median_minutes": statistics.median(timed) if timed else None,
            "films_made": len(previewed),
            "films_made_timed": len(made_timed),
            "average_minutes": (sum(l["minutes_hands_on"] for l in made_timed) / len(made_timed)) if made_timed else None,
            "average_minutes_by_step": ({step: total / len(made_timed) for step, total in step_totals.items()}
                                        if made_timed else None),
            "films_at_limit": [l["id"] for l in made_timed if l["minutes_hands_on"] >= MINUTES_PER_FILM_LIMIT],
            "films_edit_known": len(edit_known),
            "films_edited": len(edited),
            "films_script_edited": len([l for l in edit_known if l["script_edited"]]),
            "films_film_edited": len([l for l in edit_known if l["film_edited"]]),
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
            "non_buyers": len(non_buyers),
            "non_buyer_calls": call_counts,
            "non_buyers_not_called": [l["id"] for l in non_buyers if l["id"] not in calls],
            "non_buyer_words": [(l["id"], calls[l["id"]][1]) for l in non_buyers
                                if l["id"] in calls and calls[l["id"]][1]],
            "leads_with_second_sender": len(linked),
            "leads_paid_by_someone_else": len(other_payer),
        }

    def stop_rules(self, n):
        """The four stop rules that hold in every stage, as the founders' decision writes them.

        Returns a list of dicts: key, rule (the decision's words), now (the count), hit, note.
        """
        rules = []
        shown, paid = n["previews_strangers"], n["previews_strangers_paid"]
        rules.append({
            "key": "previews",
            "rule": "%d full previews shown to strangers and %d or fewer paid: stop."
                    % (STOP_PREVIEWS, STOP_PREVIEWS_PAID_AT_MOST),
            "now": "%s shown to strangers, %d of them paid" % (count_of(shown, "preview"), paid),
            "hit": shown >= STOP_PREVIEWS and paid <= STOP_PREVIEWS_PAID_AT_MOST,
            "note": ("The rule is judged from %d previews." % STOP_PREVIEWS) if shown < STOP_PREVIEWS else "",
        })
        num, den = STOP_REFUND_SHARE
        buyers, asked = n["buyers"], n["refunds_asked_buyers"]
        hit = buyers > 0 and asked * den > buyers * num
        note = ""
        if not buyers:
            note = "No stranger has paid yet."
        elif hit and buyers < den:
            note = ("With fewer than %d buyers, one request is enough to hit the rule as written. "
                    "People decide." % den)
        rules.append({
            "key": "refunds",
            "rule": "More than %d buyer in %d asks for money back: stop." % (num, den),
            "now": "%d of %s asked for money back" % (asked, count_of(buyers, "buyer")),
            "hit": hit,
            "note": note,
        })
        disputes, holds = n["card_disputes"], n["payout_holds"]
        longest = max(holds, key=lambda hold: hold["days"]) if holds else None
        if longest:
            hold_text = "longest payout hold %s (%s)" % (
                count_of(longest["days"], "day"), "still held" if longest["still_held"] else "released")
        else:
            hold_text = "no payout hold logged"
        rules.append({
            "key": "disputes-payouts",
            "rule": "%d card disputes, or a payout held more than %d days: stop."
                    % (STOP_CARD_DISPUTES, STOP_PAYOUT_HELD_DAYS),
            "now": "%s%s; %s" % (
                count_of(len(disputes), "card dispute"),
                (" (leads %s)" % ", ".join(map(str, disputes))) if disputes else "", hold_text),
            "hit": len(disputes) >= STOP_CARD_DISPUTES or bool(longest and longest["days"] > STOP_PAYOUT_HELD_DAYS),
            "note": "",
        })
        missed = n["missed_dates"]
        rules.append({
            "key": "missed-dates",
            "rule": "%d missed function dates: stop." % STOP_MISSED_DATES,
            "now": "%d missed%s" % (len(missed), (" (leads %s)" % ", ".join(map(str, missed))) if missed else ""),
            "hit": len(missed) >= STOP_MISSED_DATES,
            "note": "",
        })
        return rules

    def day_14(self, n):
        """Each stage's count against its day-14 numbers.

        Returns {market: dict} with rule, now, state and stop. state is one of
        NOT STARTED, NOT JUDGED YET, PASS, CONTINUE, STOP, NO SECOND INDIA ROUND,
        ONE MORE ROUND.
        """
        out = {}
        for market in MARKETS:
            info = n["stage"][market]
            orders = info["orders"]
            if market == "india":
                rule = ("India at day %d: %d or more paid strangers, pass; %d or fewer, stop; %d to %d, "
                        "no second India round, go to stage 2 only."
                        % (STAGE_DAYS, PASS_ORDERS, KILL_ORDERS, KILL_ORDERS + 1, PASS_ORDERS - 1))
                reach, reached, stop_at = PASS_ORDERS, "PASS", KILL_ORDERS
                between = ("NO SECOND INDIA ROUND", "Go to stage 2 only.")
            else:
                rule = ("Abroad at day %d: %d or fewer paid strangers, stop; %d or more, continue; %d to %d, "
                        "one more round of %s, then stop if under %d."
                        % (STAGE_DAYS, ABROAD_STOP_ORDERS, ABROAD_CONTINUE_ORDERS, ABROAD_STOP_ORDERS + 1,
                           ABROAD_CONTINUE_ORDERS - 1, rupees(ABROAD_EXTRA_ROUND_INR), ABROAD_CONTINUE_ORDERS))
                reach, reached, stop_at = ABROAD_CONTINUE_ORDERS, "CONTINUE", ABROAD_STOP_ORDERS
                between = ("ONE MORE ROUND", "One more round of %s, then stop if under %d. The tracker counts "
                           "one round; people count the extra round by hand."
                           % (rupees(ABROAD_EXTRA_ROUND_INR), ABROAD_CONTINUE_ORDERS))
            now = count_of(orders, "paid stranger")
            stop = False
            if info["day0"] is None:
                state = "NOT STARTED"
                note = "The %s stage has not started. No start date is set (stage-start %s DATE)." % (
                    "India" if market == "india" else market, market)
            elif orders >= reach:
                state = reached
                note = "An India pass is not a pass abroad." if market == "india" else ""
            elif not info["over"]:
                state = "NOT JUDGED YET"
                if info["day_number"] < 0:
                    note = "The stage starts on %s." % long_date(info["day0"])
                else:
                    note = "This is day %d of %d. The count is judged at the end of day %d (%s)." % (
                        info["day_number"], STAGE_DAYS, STAGE_DAYS, long_date(info["end"]))
            elif orders <= stop_at:
                state, note, stop = "STOP", "", True
            else:
                state, note = between
            if info["end"] and n["as_of"].date() == info["end"] and orders < reach:
                note = (note + " " if note else "") + ("Money received later today still counts. Print the "
                                                      "report again after midnight if a payment is pending.")
            out[market] = {"rule": rule, "now": now, "state": state, "stop": stop, "note": note}
        return out

    def report_text(self, as_of=None):
        n = self.numbers(as_of)
        rules = self.stop_rules(n)
        stages = self.day_14(n)

        def row(label, value):
            return "  %s %s" % ((label + " ").ljust(38, "."), value)

        def whole(number):
            return "%g" % round(number, 1)

        stage_lines = []
        for market in MARKETS:
            info = n["stage"][market]
            if info["day0"] is None:
                stage_lines.append("The %s stage has not started: no start date is set yet. Only this command "
                                   "sets it: stage-start %s DATE." % ("India" if market == "india" else market, market))
                continue
            day = info["day_number"]
            if day < 0:
                where = "It has not started."
            elif info["over"]:
                where = "This is day %d. The stage is judged at the end of day %d." % (day, STAGE_DAYS)
            else:
                where = "This is day %d of %d." % (day, STAGE_DAYS)
            stage_lines.append("%s stage: day 0 is %s, day %d is %s. %s" % (
                market.capitalize(), long_date(info["day0"]), STAGE_DAYS, long_date(info["end"]), where))
        reason_bits = ", ".join("%s %d" % (r, n["refunds_asked_by_reason"][r]) for r in REFUND_REASONS)
        languages = ", ".join("%s %d" % (name, count) for name, count in sorted(n["languages_not_ready"].items()))
        tags = ", ".join("%s %d" % (name, count) for name, count in sorted(n["note_tags"].items()))
        median = n["median_minutes"]

        lines = [
            "ORDER TRACKER REPORT",
            "As of %s India time." % show_time(stamp(n["as_of"])),
        ] + stage_lines + [
            "Every number is counted from the tracker's own rows. Nothing is estimated.",
            "",
            "FUNNEL",
            row("Ad clicks", n["clicks"]),
            row("Chats (leads)", "%d (strangers %d)" % (n["chats"], n["chats_strangers"])),
            row("Leads with photos", "%d (strangers %d)" % (n["with_photos"], n["with_photos_strangers"])),
            row("Previews sent", "%d (strangers %d)" % (n["previews"], n["previews_strangers"])),
            row("Previews shown to strangers", "%d, and %d of those paid" % (
                n["previews_strangers"], n["previews_strangers_paid"])),
            row("Paid orders from strangers", "%d (money received by the end of day 14)" % n["orders"]),
        ]
        if n["chats_abroad"] or n["stage"]["abroad"]["day0"]:
            lines.append(row("Paid orders from strangers abroad", "%d (counted apart from India)" % n["orders_abroad"]))
        lines.append(row("Paid orders from known people", "%d (not counted)" % n["orders_known"]))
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
        for market in MARKETS:
            info = n["stage"][market]
            if market == "abroad" and not (info["ad_spend"] or n["chats_abroad"] or info["day0"]):
                continue
            name = "" if market == "india" else ", abroad"
            per_order = rupees(round(info["ad_spend"] / info["orders"])) if info["orders"] else "no data yet"
            lines += [
                row("Ad spend" + name, "%s of the fixed %s" % (rupees(info["ad_spend"]), rupees(AD_BUDGETS_INR[market]))),
                row("Ad spend per order" + name, "%s (ad spend / paid orders from strangers)" % per_order),
            ]
        lines += [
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
        lines.append(row("Films delivered", "%d (free samples for known families: %d)" % (n["films"], n["free_samples"])))

        lines += ["", "HUMAN WORK PER FILM (a film is counted once its preview is made)"]
        lines.append(row("Films made", n["films_made"]))
        if n["average_minutes"] is None:
            lines.append(row("Average human minutes per film", "no data yet"))
        else:
            lines.append(row("Average human minutes per film", "%s (from %d of %s with minutes logged)" % (
                whole(n["average_minutes"]), n["films_made_timed"], count_of(n["films_made"], "film"))))
            by_step = n["average_minutes_by_step"]
            lines.append(row("  of which, by step", ", ".join(
                "%s %s" % (step.replace("-", " "), whole(by_step[step])) for step in by_step)))
            lines.append(row("Films at 2 hours or more", "%d%s (stage 0 asks for under 2 hours per film)" % (
                len(n["films_at_limit"]),
                (", leads " + ", ".join(map(str, n["films_at_limit"]))) if n["films_at_limit"] else "")))
        lines.append(row("Median minutes per film", "no data yet" if median is None else "%g (from %s with minutes logged)" % (
            median, count_of(n["minutes_timed_films"], "delivered film"))))
        if not n["films_edit_known"]:
            lines.append(row("Films a person had to edit", "no data yet (answer with: edited LEAD --script yes|no --film yes|no)"
                             if n["films_made"] else "no data yet"))
        else:
            unknown = n["films_made"] - n["films_edit_known"]
            lines.append(row("Films a person had to edit", "%s; script %d, film %d%s" % (
                share(n["films_edited"], n["films_edit_known"]), n["films_script_edited"], n["films_film_edited"],
                ("; not answered for %s" % count_of(unknown, "film")) if unknown else "")))
            if n["films_edited"] * 2 > n["films_edit_known"]:
                lines.append("  A person edited most films. The founders' decision says: then it is a service "
                             "and is described as one.")
        lines += [
            "",
            "LANGUAGES",
            row("Asked for but not ready", languages or "none so far"),
            "",
            "ALSO RECORDED (no rule is set on these)",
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
            row("Orders that came without an ad", share(n["orders_without_ad"], n["orders_counted"])),
            row("Tagged notes", tags or "none so far"),
        ]
        lines += [
            row("Leads with a second sender", "%d (a brother or sister sent photos; still one lead)"
                % n["leads_with_second_sender"]),
            row("Leads where someone else pays", n["leads_paid_by_someone_else"]),
            "",
            "PEOPLE WHO SAW A PREVIEW AND DID NOT BUY (the decision: call every one of them)",
            row("Saw a preview, did not buy", n["non_buyers"]),
            row("Calls logged", ", ".join("%s %d" % (result.replace("-", " "), n["non_buyer_calls"][result])
                                          for result in CALL_RESULTS)),
            row("Not called yet", ("leads %s" % ", ".join(map(str, n["non_buyers_not_called"])))
                if n["non_buyers_not_called"] else "none"),
        ]
        for lead_id, words in n["non_buyer_words"]:
            lines.append("  Lead %d said: %s" % (lead_id, words))
        if n["ad_spend"] >= DAY9_AD_SPEND_INR and not n["test_over"]:
            state = "fewer than" if n["with_photos_strangers"] < DAY9_MIN_STRANGERS_WITH_PHOTOS else "at least"
            lines.append(row("Mid-test check", "%d strangers have sent photos after %s of India ads: %s %d. The "
                             "first plan allowed one change (the ad film or the first message) only if fewer."
                             % (n["with_photos_strangers"], rupees(n["ad_spend"]), state,
                                DAY9_MIN_STRANGERS_WITH_PHOTOS)))
        lines += [
            "",
            "PHOTOS",
            row("Leads whose photos we still hold", n["holding_photos"]),
            row("Past the delete-by date", ("leads %s: DELETE NOW" % ", ".join(map(str, n["delete_due"])))
                if n["delete_due"] else "none"),
            "",
            "STOP RULES (the founders' decision of 31 December 2026; they hold in every stage)",
        ]
        hits = []
        for number, rule in enumerate(rules, 1):
            lines.append("  %d. %s" % (number, rule["rule"]))
            lines.append("     Now: %s. %s%s" % (rule["now"], "HIT" if rule["hit"] else "NOT HIT",
                                               (". " + rule["note"]) if rule["note"] else "."))
            if rule["hit"]:
                hits.append("rule %d" % number)
        lines += ["", "AT DAY %d OF EACH STAGE" % STAGE_DAYS]
        for market in MARKETS:
            stage = stages[market]
            lines.append("  %s" % stage["rule"])
            lines.append("     Now: %s. %s%s" % (stage["now"], stage["state"],
                                               (". " + stage["note"]) if stage["note"] else "."))
            if stage["stop"]:
                hits.append("%s at day %d" % (market.capitalize() if market == "india" else market, STAGE_DAYS))
        lines += [
            "",
            ("RESULT: STOP (%s)" % ", ".join(hits)) if hits else "RESULT: NO STOP RULE IS HIT",
            "A stranger is someone nobody on the team knows personally. A buyer is a stranger who paid.",
            "Nobody moves these numbers after the test starts. People decide; this report only counts.",
        ]
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def build_parser():
    parser = argparse.ArgumentParser(
        prog="tracker.py",
        description="Order tracker for the hand-run test. All times are India time. "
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
    add.add_argument("--market", choices=MARKETS, default="india",
                     help="india (pays by UPI) or abroad (pays by card in dollars). Default: india")
    add.add_argument("--at", default=None, help='when the chat started (default: now)')

    step("photos", "photos and answers received")
    step("preview", "free preview sent")
    pay = step("paid", "money seen in the account", work=False)
    pay.add_argument("--amount", required=True, help="rupees received, for example 999")
    pay.add_argument("--method", required=True, help="upi-qr, upi-id, card-link ...")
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
    ads.add_argument("--market", choices=MARKETS, default="india", help="which stage's ads (default: india)")

    minutes = step("minutes", "add a person's minutes on a film, by step", work=False)
    minutes.add_argument("amount", type=int, help="minutes")
    minutes.add_argument("--step", choices=MINUTE_STEPS, default=None,
                         help="what the minutes went on. Without it they show as 'not split'.")
    edited = step("edited", "did a person have to edit the script or the film", work=False)
    edited.add_argument("--script", default=None, help="yes if a person changed the script's words, else no")
    edited.add_argument("--film", default=None,
                        help="yes if a person changed the film by hand (photo order, timing, sound), else no")
    step("card-dispute", "the card company opened a dispute on this order", work=False)
    hold = sub.add_parser("payout-hold", help="the payment provider is holding a payout")
    hold.add_argument("since", help="the date the hold began, 2027-01-05")
    hold.add_argument("--released", default=None, help="the date the money was released")
    start = sub.add_parser("stage-start", help="set day 0 of a stage; its day 14 follows")
    start.add_argument("market", choices=MARKETS)
    start.add_argument("day0", help="day 0 of the stage, 2027-01-10")
    cost = step("cost", "add tool cost in rupees", work=False)
    cost.add_argument("amount", help="rupees")
    deleted = step("photos-deleted", "photos, audio and renders were deleted", work=False)
    deleted.add_argument("--on", default=None, help="date of deletion (default: today)")
    note = step("note", "log a tagged note; no names or numbers", work=False)
    note.add_argument("--tag", required=True, help="song, late-relative, celebrity, led-wall, human-narrator ...")
    note.add_argument("--text", default=None, help="the buyer's words, without names or numbers")
    sender = step("second-sender", "a brother or sister sends photos for this lead; no new lead is added", work=False)
    sender.add_argument("--relation", default=None, help="one word from a fixed list: brother, sister, cousin, son, daughter ... (no names, no numbers)")
    step("payer-other", "someone else in the family will pay for this lead", work=False)
    call = step("nonbuyer-call", "the call to a person who saw a preview and did not buy", work=False)
    call.add_argument("--result", required=True, help="%s" % ", ".join(CALL_RESULTS))
    call.add_argument("--text", default=None,
                      help="what they said, in their own words, without names or numbers (needed with 'talked')")

    listing = sub.add_parser("list", help="list leads")
    listing.add_argument("--open", action="store_true", help="only leads with work or a refund waiting")
    listing.add_argument("--delete-due", action="store_true", help="only leads past their delete-by date")
    show = sub.add_parser("show", help="show one lead with its history")
    show.add_argument("lead", type=int)
    report = sub.add_parser("report", help="the numbers, and each stop rule with its count")
    report.add_argument("--as-of", default=None, help='count up to this time (default: now)')
    return parser


def run(args, tracker):
    command = args.command
    at = parse_time(getattr(args, "at", None))
    if command == "add-lead":
        return tracker.add_lead(args.source, yes_no(args.stranger), args.occasion, args.function_date,
                                args.language, args.seconds, at, args.market)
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
        return tracker.ad_day(args.day, args.spend, args.clicks, args.market)
    if command == "minutes":
        return tracker.add_minutes(args.lead, args.amount, at, args.step)
    if command == "edited":
        return tracker.edited(args.lead,
                              None if args.script is None else bool(yes_no(args.script)),
                              None if args.film is None else bool(yes_no(args.film)), at)
    if command == "card-dispute":
        return tracker.card_dispute(args.lead, at)
    if command == "payout-hold":
        return tracker.payout_hold(args.since, args.released)
    if command == "stage-start":
        return tracker.stage_start(args.market, args.day0)
    if command == "cost":
        return tracker.add_cost(args.lead, args.amount, at)
    if command == "photos-deleted":
        return tracker.photos_deleted(args.lead, args.on, at)
    if command == "note":
        return tracker.note(args.lead, args.tag, args.text, at)
    if command == "second-sender":
        return tracker.second_sender(args.lead, args.relation, at)
    if command == "payer-other":
        return tracker.payer_other(args.lead, at)
    if command == "nonbuyer-call":
        return tracker.nonbuyer_call(args.lead, args.result, args.text, at)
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
