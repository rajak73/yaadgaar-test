#!/usr/bin/env python3
"""Next step: what is done, what is not, and the one command to run now.

Standard library only. It makes no script, voice or film itself, uses no AI and
sends nothing. It reads the order's files and the tracker and says what is next.

USE
    python3 tools/next_step.py
        Stage 0 as a whole: what the kit can see is done, and what is still open.
    python3 tools/next_step.py new --own-parents
        Start a sample film of your own parents: it adds the lead to the tracker
        and makes orders/<lead>/form.txt, with the questions of the message pack.
    python3 tools/next_step.py new --lead 7
        The same for a buyer who is already in the tracker as lead 7.
    python3 tools/next_step.py 7
        Where order 7 stands, and what to do next. When the form is new or was
        changed, this checks it and writes order.json from it.

What it cannot see it says so: consent on a parent's phone, a lawyer's answer,
money in an account. A person looks at those.

EXIT CODES
    0  done    2  the order or the command is wrong
"""

import argparse
import datetime as dt
import json
import os
import sqlite3
import sys

import film
import fill_pack
import kitconfig
import kitmedia
import order_form
import script_writer
import tracker
import voice
import voice_test_pack
import voice_test_run

ROOT = voice.ROOT
PHOTOS_WANTED = {60: (10, 15), 120: (20, 30)}      # message 02
DONE, NEXT, LATER = "done", "NEXT", "later"
SENT_AGAIN = "film-again"                          # the tracker note for a changed film that went out


class StepError(Exception):
    """The order or the command is wrong. The message says what to do."""


def shown(path):
    """A path as a person would type it from the top of the kit."""
    near = os.path.relpath(path, ROOT)
    return path if near.startswith("..") else near


def orders_dir(folder=None):
    return folder or os.path.join(ROOT, "orders")


# ---------------------------------------------------------------------------
# A new order: four short questions, then a form to fill in an editor
# ---------------------------------------------------------------------------
class Asker:
    """Asks on the screen, and asks again when an answer cannot be used."""

    def __init__(self, ask=input, tell=print):
        self.ask, self.tell = ask, tell

    def one_of(self, question, options):
        listed = "  ".join("%d) %s" % (n, option) for n, option in enumerate(options, 1))
        while True:
            answer = self.ask("%s  %s\n> " % (question, listed)).strip().lower()
            if answer in options:
                return answer
            if answer.isdigit() and 1 <= int(answer) <= len(options):
                return options[int(answer) - 1]
            self.tell("Type the number or the word.")


def ask_consent(asker, own_parents):
    """The yes that comes before anything else. Without it nothing is written."""
    if own_parents:
        asker.tell("\nCONSENT FIRST. Each parent answers the plain stage 0 consent in their own words, in writing,\n"
                   "from their own phone or on paper (docs/stage0/consent_stage0_plain.txt). A yes from you is not theirs.")
        if asker.one_of("Do you have the written yes of every parent who is in the film?", ("yes", "no")) == "no":
            raise StepError("ask them first. Nothing was written.")
        return "YES"
    asker.tell("\nCONSENT FIRST: the buyer's answer to message 04A.")
    reply = asker.ask("What did the buyer write? (HAAN or YES; anything else means no)\n> ").strip().upper()
    if reply not in script_writer.CONSENT_WORDS:
        raise StepError("no script is started before a HAAN or YES to message 04A. Nothing was written.")
    return reply


def new_order(own_parents=False, lead=None, language=None, folder=None, db=None, ask=input, tell=print):
    """Ask for consent and what the tracker does not know, and lay out the form. Returns the order's folder."""
    asker = Asker(ask, tell)
    if own_parents == (lead is not None):
        raise StepError("say new --own-parents for a film of your own parents, or new --lead N for a buyer in the tracker")
    row = {}
    if lead is not None:
        row = film.tracker_lead(str(lead), db)
        if row is None:
            raise StepError("the tracker has no lead %s. Add the chat first: python3 tools/tracker.py add-lead ..." % lead)
        if row["deleted_on"]:
            raise StepError("the files of lead %s were deleted on %s. Nothing is started again for it." % (lead, row["deleted_on"]))
        for name in (order_form.NAME, "order.json"):
            if os.path.exists(os.path.join(orders_dir(folder), str(lead), name)):
                raise StepError("order %s has its %s already. Change that, then run: python3 tools/next_step.py %s" % (lead, name, lead))
    occasion, language, seconds = row.get("occasion"), language or row.get("language"), row.get("film_seconds")
    if language and language not in script_writer.LANGUAGES:
        raise StepError("%s narration is not ready. Send message 11. If the buyer then takes Hindi or Hinglish, run this again "
                        "with --language hindi or --language hinglish." % language.capitalize())
    if occasion not in script_writer.OCCASIONS:
        occasion = asker.one_of("Which occasion?", script_writer.OCCASIONS)
    if not language:
        language = asker.one_of("Which narration?", script_writer.LANGUAGES)
    if seconds not in script_writer.LENGTHS:
        seconds = int(asker.one_of("How long, in seconds?", tuple(map(str, script_writer.LENGTHS))))
    consent = ask_consent(asker, own_parents)
    if own_parents:
        book = tracker.Tracker(db)
        try:
            coming = os.path.join(orders_dir(folder), str(max([row["id"] for row in book.leads()] or [0]) + 1))
            if any(os.path.exists(os.path.join(coming, name)) for name in (order_form.NAME, "order.json")):
                raise StepError("%s holds an order already, but the tracker has no such lead. Is it the right tracker file? "
                                "Nothing was written." % shown(coming))
            tell(book.add_lead("team", False, occasion, None, language, seconds))
            lead = book.last_id
        finally:
            book.close()
    target = os.path.join(orders_dir(folder), str(lead))
    os.makedirs(os.path.join(target, "photos"), exist_ok=True)
    with open(os.path.join(target, order_form.NAME), "x", encoding="utf-8") as handle:
        handle.write(order_form.blank(lead, occasion, language, seconds, consent))
    tell("\nMade %s, with the questions the family was sent." % shown(os.path.join(target, order_form.NAME)))
    return target


# ---------------------------------------------------------------------------
# Where one order stands
# ---------------------------------------------------------------------------
def lane(*steps):
    """[(ok, what, what to do)] with a state on each: the first that is not done is NEXT."""
    out = []
    for ok, what, todo in steps:
        out.append((DONE if ok else (NEXT if all(state == DONE for state, _, _ in out) else LATER), what, todo))
    return out


def _read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _age(path):
    return os.path.getmtime(path) if os.path.exists(path) else 0


def said_by(info, provider):
    """True if this names clip or narration was made with the voice that is set now, and with the same standing."""
    return (info.get("provider"), info.get("voice"), bool(info.get("stand_in"))) == (provider.name, provider.voice, provider.stand_in)


def piece_name(provider, text):
    """The file name a spoken piece has in the cache. It changes with the voice and its speed."""
    return voice.Session.key(argparse.Namespace(provider=provider), " ".join(str(text).split())) + ".wav"


def names_clip_is_current(order_dir, record, provider, min_words, any_voice=False):
    """True if the clip says every name the way this voice would be given it now, or if there is no name to hear.
    any_voice: the film was agreed with the voice it has, so a later choice of another voice does not matter."""
    info, overrides = _read(os.path.join(order_dir, "audio", "names_only.json")), voice.load_overrides(order_dir)
    rows, missing = voice.name_table(record, overrides, provider.say_as_style)
    if provider.reads == "devanagari":
        rows = voice.devanagari_rows(rows, voice.load_voice_text(order_dir, record, min_words), overrides)
    wanted = [[row["written"], row["sent_to_voice"]] for row in rows if row["in_names_clip"]]
    if missing or not wanted:
        return not missing
    audio = os.path.join(order_dir, "audio")
    return ((any_voice or said_by(info, provider))
            and [[row.get("written"), row.get("sent_to_voice")] for row in info.get("names") or []] == wanted
            and os.path.isfile(os.path.join(audio, str(info.get("audio_file"))))
            and (any_voice or all(os.path.isfile(os.path.join(audio, "cache", piece_name(provider, sent))) for _, sent in wanted)))


def in_india(made_at):
    """A time from the render log (this computer's clock) as the tracker writes times."""
    return tracker.stamp(dt.datetime.fromisoformat(made_at).astimezone(tracker.IST)) if made_at else ""


def first_made(order_dir, kind, timeline, settings, went_out=False):
    """When the film of this kind was first made from the order as it is now (India time), or "" if it is not there.
    went_out: the family has its film, so a new end card or setting of the kit does not make it another film."""
    if not timeline:
        return ""
    out, first = film.renders_dir_for(order_dir), ""
    log = [row for row in film.read_render_log(out) if row.get("kind") == kind]
    if not log or not os.path.isfile(os.path.join(out, str(log[-1].get("file")))):
        return ""
    for row in reversed(log):
        same = (row.get("content_id") == timeline["content_id"] if went_out and row.get("content_id")
                else row.get("timeline_id") == timeline["id"])
        if not same or row.get("file") != film.output_name(timeline, settings, kind):
            break
        if kind == "preview" and row.get("marker", "") != str(settings["preview_marker"].get("file") or ""):
            break
        first = row.get("made_at") or first
    return in_india(first)


def last_sent(lead, db=None):
    """When the clean film last went out: the delivery, or a later note that says so. A round of changes in the
    tracker is not one: it says that the buyer asked."""
    book = tracker.Tracker(db)
    try:
        again = [row["at"] for row in book.events(lead["id"]) if (row["step"], row["tag"]) == ("note", SENT_AGAIN)]
    finally:
        book.close()
    return max([lead["delivered_at"]] + again) if lead["delivered_at"] else ""


def order_steps(order_dir, db=None, environ=None):
    """[(state, what, what a person does and runs)], in order, and lines worth knowing."""
    environ = os.environ if environ is None else environ
    where, lead_no = shown(order_dir), os.path.basename(os.path.abspath(order_dir))
    settings, notes, steps = voice.load_settings(), [], []
    provider = voice.make_provider(settings, environ=environ)
    lead, run = film.tracker_lead(lead_no, db), "python3 tools/tracker.py "
    # After the payment, or after a known family has its film, a changed film goes out clean and needs no new preview.
    agreed = lead is not None and lead["preview_at"] and (lead["paid_at"] or lead["delivered_at"])

    def step(ok, what, todo):
        steps.append((ok, what, todo))

    # 1. the order file
    if lead is None and lead_no.isdigit():
        step(False, "In the tracker", "The tracker has no lead %s, so nothing here can say what is sent or paid. If another tracker file "
             "holds it, add --db FILE\nor set KIT_TRACKER_DB. If the chat was never added: python3 tools/tracker.py add-lead ...\n"
             "A film from made-up material is nobody's order: give its folder a name, not a number." % lead_no)
    order, problem = None, ""
    wrong, told = order_form.to_order(order_dir)
    if wrong:
        problem = "Fill %s/%s in a text editor (on a Mac: open -e %s/%s), save it, and run this again.\n- %s" % (
            where, order_form.NAME, where, order_form.NAME, "\n- ".join(wrong))
    else:
        try:
            order = script_writer.load_order(os.path.join(order_dir, "order.json"))
            if script_writer.dead_person_request(order):
                problem = ("a wish asks for a person who has died to speak or move. Send message 12A and take that wish out. "
                           "If these are two separate wishes, leave an empty line between them in the form.")
            elif script_writer.dead_person_across_requests(order):
                notes.append("READ THE WISHES: together they may ask for a person who has died to speak or move (message 12A).")
        except script_writer.OrderError as err:
            problem = str(err)
    if told:
        notes.append(told)
    step(not problem, "Order file", problem)
    # 2. photos, in the tracker and in the folder
    try:
        photos = len(film.list_photos(order_dir, film.load_film_file(order_dir))[0])
        trouble = ""
    except film.FilmError as err:
        photos, trouble = 0, str(err)
    step(photos, "Photos", trouble)
    if order and photos:
        low, high = PHOTOS_WANTED[order["seconds"]]
        if not low <= photos <= high:
            notes.append("%d photos are in the folder; message 02 asks for %d to %d." % (photos, low, high))
    if lead is not None:
        step(lead["photos_at"], "Photos logged", run + "photos %s --minutes N      (N = minutes the intake took)" % lead_no)
    # 3. the script
    record, problem = None, ""
    try:
        record = voice.load_script(order_dir)
    except voice.VoiceError as err:
        kept = _read(os.path.join(order_dir, "script.json"))
        problem = str(err) if kept else ""
        for line in (kept.get("problems") or [])[:3] + ([kept["refusal_reason"]] if kept.get("refusal_reason") else []):
            problem += "\n- " + str(line)
    write = "python3 tools/script_writer.py %s/order.json --save" % where
    if not environ.get(script_writer.KEY_ENV):
        write = "read -s %s && export %s      (paste the key, press Enter)\n%s" % (script_writer.KEY_ENV, script_writer.KEY_ENV, write)
    stale = bool(record and order and record.get("order_mark")) and record["order_mark"] != script_writer.order_mark(order)
    if stale:
        problem = ("The order was changed after the script was written. If the script is still right, keep it and run every check again:\n"
                   "python3 tools/script_writer.py %s/order.json --reply %s/script.json --save\nIf not, write it again:" % (where, where))
    step(record and not stale, "Script", (problem + "\n" if problem else "") + write +
         "\nThen a person reads it against the answers, line by line, and asks about every gap.")
    if record and not record.get("order_mark") and _age(os.path.join(order_dir, "order.json")) > _age(os.path.join(order_dir, "script.json")) + 1:
        notes.append("order.json was changed after the script was written. If a fact changed, write the script again.")
    if record and record.get("gaps"):
        notes.append("The script writer left %d gap(s) to ask about: see %s/script.txt." % (len(record["gaps"]), where))
    # 4. the voice text, for a voice that reads only Devanagari
    if provider.reads == "devanagari":
        problem = ""
        if record:
            try:
                voice.load_voice_text(order_dir, record, settings["min_words_per_line"])
            except voice.VoiceError as err:
                problem = str(err).split(" Run: ")[0]
        step(record and not problem, "Voice text (the script in Devanagari)",
             "python3 tools/voice_text.py %s --save\nThen a person reads each pair aloud.%s"
             % (where, "\n(%s)" % problem if problem and os.path.exists(os.path.join(order_dir, voice.VOICE_TEXT_NAME)) else ""))
    # 5. a voice people have passed, the names clip and the narration
    manifest, problem, kept = {}, "", False
    try:
        manifest = voice.load_narration(order_dir)
        first, said = manifest["lines"][0], manifest.get("complete")
        kept = bool(agreed and said and not manifest.get("stand_in"))
        if not said:
            problem = "only the first lines are made"
        elif not kept and (not said_by(manifest, provider)
                           or os.path.basename(first["file"]) != piece_name(provider, first.get("sent_to_voice") or "")):
            problem = "it was made with another voice, or before the voice was passed"
    except voice.VoiceError as err:
        problem = str(err).split(" Run: ")[0]
    if lead is not None or lead_no.isdigit():
        step(kept or not provider.stand_in, "A voice that listeners have passed",
             "The voice in tools/voice_settings.json is still a stand-in, and no family hears that one. Finish the voice test:\n"
             "python3 tools/next_step.py\nThe later steps can be tried out before that, for the team only.")
    try:
        clip = bool(record) and names_clip_is_current(order_dir, record, provider, settings["min_words_per_line"], kept)
    except voice.VoiceError:
        clip = False                                    # the step before says why
    step(clip, "Names clip", "python3 tools/voice.py names %s\nListen to every name against the voice note. A wrong one: "
         "write the right spelling in %s/say_as.json and run it again." % (where, where))
    step(not problem, "Narration", "python3 tools/voice.py narration %s --checked-by \"YOUR NAME\"%s"
         % (where, "\n(%s)" % problem if manifest else ""))
    # 6. the preview, from the order as it is now
    timeline, look = None, film.load_settings()
    if not problem and photos:
        try:
            timeline = film.build_timeline(order_dir, look)
            if not timeline["music"]:
                notes.append("No music is chosen (film.json), so the film has the voice only.")
        except film.FilmError as err:
            notes.append(str(err))
    out = shown(film.renders_dir_for(order_dir))
    chime, trial = lead is not None and lead["stranger"] and film.marker_sound_note(look), film.stand_in_marker(look)
    if lead is not None and (lead["stranger"] or trial):
        step(agreed or not (chime or trial), "The spoken word in the preview's sound marker",
             ("The page tells buyers that a soft voice says \"preview\". Now it is a chime.\n" if chime else
              "The word in the preview is said by a stand-in voice, and no family hears that one.\n") +
             "python3 tools/voice.py marker\nThen write the file it made into tools/film_settings.json, preview_marker.file.")
    preview = first_made(order_dir, "preview", timeline, look)
    step(agreed or preview, "Preview made",
         "python3 tools/film.py preview %s\nWatch it once to the end, with sound: faces, names, facts." % where)
    if lead is not None:
        again = "The film changed after the last preview went out. " if lead["preview_at"] else ""
        step(agreed or (preview and (lead["preview_at"] or "") >= preview), "Preview sent",
             again + ("Show it (%s)" if not lead["stranger"] else "Send it with message 06 (%s)") % out +
             ", then:\n" + run + "preview %s" % lead_no)
        if lead["stranger"]:
            step(lead["paid_at"], "Paid", "When the money is in the account:\n" + run + "paid %s --amount AMOUNT --method METHOD" % lead_no)
    # 7. the clean film
    final = first_made(order_dir, "final", timeline, look, went_out=lead is not None and bool(lead["delivered_at"]))
    step(final, "Clean film made",
         "python3 tools/film.py final %s%s\nWatch it once to the end." % (where, "" if lead is not None or lead_no.isdigit() else " --sample"))
    if lead is not None:
        step(final and last_sent(lead, db) >= final, "Clean film sent",
             "The film changed after the last one went out. Send the new one as a document, then:\n" + run +
             "note %s --tag %s" % (lead_no, SENT_AGAIN) if lead["delivered_at"] else
             "Send it as a document, then:\n" + run + "delivered %s%s"
             % (lead_no, "" if lead["stranger"] or lead["paid_at"] else " --free-sample"))
        missing = missing_minutes(lead_no, db)
        step(not missing, "Minutes and edits logged", "\n".join(missing))
        if lead["delete_photos_by"]:
            notes.append("Delete the photos by %s: python3 tools/delete_media.py order %s" % (lead["delete_photos_by"], lead_no))
    else:
        notes.append("The tracker has no lead %s, so nothing about sending, paying or minutes is shown." % lead_no)
    if not kept and (provider.stand_in or manifest.get("stand_in")):
        notes.append("STAND-IN VOICE: no listener has passed it yet. A film made with it is for the team only.")
    return lane(*steps), notes


def missing_minutes(lead_no, db=None):
    """Tracker commands for what only a person can log about a film's minutes."""
    book = tracker.Tracker(db)
    try:
        lead, logged = book.lead(int(lead_no)), book.step_minutes(int(lead_no))
    finally:
        book.close()
    lines = ["python3 tools/tracker.py minutes %s N --step %s" % (lead_no, name)
             for name in tracker.MINUTE_STEPS if name != "changes" and not logged.get(name)]
    if lead["script_edited"] is None or lead["film_edited"] is None:
        lines.append("python3 tools/tracker.py edited %s --script yes|no --film yes|no" % lead_no)
    return lines


def show(title, lanes, notes):
    """lanes: [(who, steps)]. Each lane has its own next step, because different people work side by side."""
    lines, todo = [title], []
    for who, steps in lanes:
        lines += [""] + ([who] if who else [])
        for state, what, text in steps:
            lines.append("  [%s] %s" % ({DONE: "x", NEXT: ">", LATER: " "}[state], what))
            if state == NEXT:
                todo.append((who, what, text))
    for who, what, text in todo:
        lines += ["", "NEXT%s: %s" % (", " + who if who else "", what)] + ["  " + line for line in str(text).split("\n")]
    if not todo:
        lines += ["", "Everything the kit can see is done."]
    if notes:
        lines += ["", "Worth knowing:"] + ["  - " + note for note in notes]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Stage 0 as a whole
# ---------------------------------------------------------------------------
def voice_lane(folder, settings, scripts):
    _, pieces, names, read_by = voice_test_run.load(scripts)
    packs = [n for n in (1, 2) if os.path.isfile(os.path.join(folder, "voice_test_round_%d" % n, "score_sheet.csv"))]
    outcome, why, current = "", "", False
    if packs:
        pack_dir = os.path.join(folder, "voice_test_round_%d" % packs[-1])
        try:
            rows = voice_test_run.read_sheets(pack_dir)
            outcome = voice_test_run.judge(voice_test_run.count(rows), packs[-1])[0]
        except (voice_test_run.NotComplete, voice_test_run.RunError) as err:
            why = "\n(%s)" % str(err).split("\n")[0]
        try:
            current = voice_test_run.same_words(pack_dir, pieces, names)
        except voice_test_run.RunError:
            pass
    extra = " --round 2" if packs and packs[-1] == 2 else ""
    stale = "The clips in %s say other words than the texts do now. If nobody has heard them, delete that folder first.\n" % (
        shown(pack_dir)) if packs and not current else ""
    return lane(
        (voice.is_signed(read_by), "Texts read and signed by a native Hindi speaker",
         "python3 tools/voice_test_run.py reader\nSend them the page. Then: python3 tools/voice_test_run.py reader-back FILE"),
        (outcome or current, "Clips made", stale + "python3 tools/voice_test_pack.py --voices local:hf_alpha,local:hf_beta,local:hm_omega" + extra),
        (outcome, "Three listeners heard the voices",
         "python3 tools/voice_test_run.py session%s\nOne person who does not know the codes runs it with three listeners, one of them "
         "55 or over.\nThen: python3 tools/voice_test_run.py result%s%s" % (extra, extra, why)),
        (outcome not in ("change", "stop") and not voice.make_provider(settings).stand_in, "Chosen voice written in the settings",
         {"change": "Every candidate failed in Hindi. Change the voice once and run round 2.",
          "stop": "Every candidate failed for the second time: the founders' rule stops the test."}.get(
              outcome, "python3 tools/voice_test_run.py result --open-key%s\nThen a person fills tools/voice_settings.json." % extra)))


def with_stand_in(orders, lead, db):
    """True or False: the film that went out had a voice no listener has passed. None: its render log is not there."""
    log, sent = film.read_render_log(film.renders_dir_for(os.path.join(orders, str(lead["id"])))), last_sent(lead, db)
    log = [row for row in log if row.get("kind") == "final" and in_india(row.get("made_at")) <= sent]
    return bool(log[-1].get("stand_in_voice")) if log else None


def stage_lanes(folder=None, db=None, config=None, settings=None, scripts=None):
    config = kitconfig.load_config() if config is None else config
    settings = voice.load_settings() if settings is None else settings
    path, made, begun, heard = db or os.environ.get("KIT_TRACKER_DB") or tracker.DEFAULT_DB, [], [], {}
    if os.path.isfile(path):
        book = tracker.Tracker(path)
        try:
            own = [row for row in book.leads() if row["source"] == "team" and not row["stranger"]]
            heard = {row["id"]: with_stand_in(orders_dir(folder), row, path) for row in own if row["free_sample"]}
            made = [(row["id"], sum(book.step_minutes(row["id"]).values())) for row in own
                    if row["free_sample"] and not heard[row["id"]]]
            begun = [row["id"] for row in own if not row["delivered_at"] and not row["deleted_on"]]
        finally:
            book.close()

    def filled(*keys):
        return all(kitconfig.is_filled(config.get(key)) for key in keys)

    lanes = [
        ("The voice test", voice_lane(orders_dir(folder), settings, scripts)),
        ("The three film makers", lane((len(made) >= 3, "Films of the team's own parents: %d of 3 delivered" % len(made),
                                        "".join("python3 tools/next_step.py %d      (already begun)\n" % one for one in begun)
                                        + "python3 tools/next_step.py new --own-parents"))),
        ("The front person", lane((filled("founder_name", "whatsapp_digits", "whatsapp_display"), "Name and WhatsApp number in config.js",
                                   "Get the separate SIM and the WhatsApp Business app. Then fill founder_name, whatsapp_digits and "
                                   "whatsapp_display in config.js. That file is public."))),
        ("The payment owner", lane((filled("payment_name"), "Payment account tested: payment_name in config.js",
                                    "Open the account, finish KYC, pay Rs 1 and refund it. Then write the name the payment screen showed."))),
    ]
    notes = ["Sample film of lead %d: %s." % (one, "no minutes are logged" if not minutes else "%d minutes of a person's time%s" % (
        minutes, "" if minutes < tracker.MINUTES_PER_FILM_LIMIT else ", which is not under 2 hours")) for one, minutes in made]
    notes += ["The film of lead %d was sent with a stand-in voice, so it does not count as one of the three." % one for one in heard if heard[one]]
    notes += ["The film of lead %d is not on this computer, so nothing here shows that its voice was a passed one." % one
              for one in heard if heard[one] is None]
    notes.append("The kit cannot see these, so a person checks them: the day 1 page, each parent's written yes, the refund of the "
                 "Rs 1, the lawyer's hour, the accountant's hour, what the parents said.")
    return lanes, notes


def main(argv=None, ask=input):
    parser = argparse.ArgumentParser(description="What is done, what is not, and the one command to run now. Uses no AI, sends nothing.")
    parser.add_argument("what", nargs="?", default="", help="a lead number, or the word new. Nothing: stage 0 as a whole")
    parser.add_argument("--own-parents", action="store_true", help="new: a sample film of your own parents")
    parser.add_argument("--lead", type=int, default=None, help="new: the buyer's lead number in the tracker")
    parser.add_argument("--language", default=None, help="new: hindi or hinglish, if it is not the one in the tracker")
    parser.add_argument("--orders-dir", default=None, help="another orders folder")
    parser.add_argument("--db", default=None, help="another tracker file")
    args = parser.parse_args(argv)
    try:
        if args.what == "new":
            target = new_order(args.own_parents, args.lead, args.language, args.orders_dir, args.db, ask)
            args.what = os.path.basename(target)
            print()
        elif args.own_parents or args.lead is not None or args.language:
            raise StepError("--own-parents, --lead and --language go with the word new")
        if not args.what:
            print(show("STAGE 0: what the kit can see", *stage_lanes(args.orders_dir, args.db)))
            return 0
        order_dir = os.path.join(orders_dir(args.orders_dir), os.path.basename(args.what.rstrip("/")))
        lead = film.tracker_lead(os.path.basename(order_dir), args.db)
        if lead and lead["deleted_on"]:
            print("ORDER %s: its photos, sound and films were deleted on %s. Nothing is left to do here." % (lead["id"], lead["deleted_on"]))
            return 0
        if not os.path.isdir(order_dir):
            raise StepError("there is no order folder %s. Start one with: python3 tools/next_step.py new --lead N" % shown(order_dir))
        steps, notes = order_steps(order_dir, args.db)
        print(show("ORDER %s" % os.path.basename(order_dir), [("", steps)], notes))
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\nnext_step: stopped. Nothing was written.", file=sys.stderr)
        return 2
    except (StepError, script_writer.OrderError, voice.VoiceError, film.FilmError, tracker.TrackerError,
            voice_test_run.RunError, kitconfig.ConfigError, kitmedia.MediaError, fill_pack.PackError,
            sqlite3.Error, OSError) as err:
        print("next_step: %s" % err, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
