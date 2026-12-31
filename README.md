# Hand-test kit: family photo films, sold in WhatsApp chats

This folder is the kit for one test in three stages, run by people. It is not
an app.
The working name of the service is the `brand_name` value in `config.js`. It
is a working name only and has not been trademark-checked, so this file never
spells it. Change it in `config.js` and it changes everywhere.

Status: a test kit, not a running service. Nothing can be ordered here. Every
family in `made_up/` and in the tests is invented, and the policy pages and
consent forms are drafts that no lawyer has read. Never commit a real order,
photo, film or phone number: `orders/`, `renders/` and `media/` are ignored by
git for that reason.

Contents of this file:

1. What this kit is
2. What is in the folder
3. Rules that must stay true
4. Before the page goes live
5. The three stages, day by day
6. Stop rules and day-14 numbers
7. Tasks only people can do
8. How to use each tool
9. One order, from first message to deleted photos
10. Not built, on purpose
11. For the next engineer (voice and video tools)
12. Known limits and open points

Read "What changed in this version" first. It comes before section 1.


## What changed in this version (31 December 2026, offer v3)

The founders' decision of 31 December 2026 and the reader's list of changes
turned the kit from the first two-week plan into a test in three stages. This
is what is different, and where to read more. The code is in a public
repository. The service itself is not open: no page is live, no ad has run and
nobody has been sent anything.

**The offer (India).** `index.html` and `config.js` now carry offer v3:
Rs 999 for 60 seconds and Rs 1,499 for 2 minutes, paid by UPI after the buyer
has seen the whole film as a small marked preview; four fixed kinds of change
(a name, a fact, a photo, the music track); an unpaid buyer's photos deleted
within 7 days of the day they arrive. `docs/offer_v3.txt` says where each
line comes from and what was left out. Gone from every page, message and
policy: the 15-second clip, the buyer's own voice message, the version
without music, the three files, delivery to the parents' number, a number of
tracks, a number of sample films, "Nobody has bought yet", a reply-time
promise, and every moving-photo or paid add-on line.

**The abroad page and the two locks.** `abroad.html` is a separate page:
$49 and $69, by card. It ships locked. Two values in `config.js` are locks,
and only a person opens them:

| Lock | Closed while | What stays shut |
|---|---|---|
| `card_route_live` | it is anything but `true` | `abroad.html` (a visitor sees "This page is not open yet"), the abroad first reply (message 01-ABROAD) and the card payment reply (07B), the three abroad ads, the abroad lines of the policy pages, and `check_pages.py --publish abroad`, which refuses |
| `english_voice_checked_by` | it is empty | every mention of narration in English, on any page, message or ad |

The first opens only after a foreign card charge and a refund have both
worked and the provider has accepted the truthful description
(`docs/stage0/payment_application_text.txt`) in writing. The second opens
only after an English voice has been judged by outside listeners. The
everyday page check fails if either lock is weakened. Details: section 8,
"Abroad page (abroad.html) and the two locks".

**The page check has two modes.**

| Mode | Command | Use |
|---|---|---|
| Everyday | `python3 tools/check_pages.py` | Run on every change and in CI. Fails on a review or testimonial section, a broken page structure, an invented number, a phrase from the first plan, a wrongly stated delete period, or a weakened lock. Passes today. |
| Publish | `python3 tools/check_pages.py --publish` (India) or `--publish abroad` | Run before anything goes in front of a buyer. Also fails on every open blank and `[TEAM:` note, the notes for the lawyer left on a policy page, a missing or unconsented sample, a listed photo or track whose file is missing, licensed music promised with no track listed, a delete period one of the three places does not state, a text that promises a spoken "preview" while no recording is set, Hinglish no native speaker has signed for, a DRAFT banner, and a WhatsApp button with no number. Fails today, as it should: the list it prints is the team's to-do list. |

Details: section 8, "Page check (tools/check_pages.py)".

**The message pack** (`whatsapp/message_pack.txt`) is rewritten to offer v3:
34 replies. New ones cover a call about the preview (17), photos from a
brother or sister (18), someone else paying (19) and "can I make this myself"
(20). The consent message (04A) has two blanks only the team can fill; the
pack tool does not print it for sending while they are open (exit code 4).
A locked message exits with code 3.

**The policy drafts** say the same as the page and the pack: the product, the
two delete periods, both outside services by name, and the abroad lines
behind the card lock. They keep their DRAFT banner.

**The tracker.** A stage has no day 0 until a person runs `stage-start`;
before that the report says "The India stage has not started" and prints no
STOP for it. Once a stage has started, its day 0 cannot be moved. New commands: `second-sender` (a brother or sister sends photos
for the same lead), `payer-other` (someone else pays) and `nonbuyer-call`
(talked, declined or not reached, with the person's words).

**The film maker.** `film.py final` is refused for a lead the tracker does
not show as paid, unless the lead is a family the team knows or the film is
a sample that is nobody's order (`--sample`). The preview's sound marker now
sits in the nearest pause between narration lines to each 20-second point
and skips a pause where a name could lie under it.

**The stage 0 documents** are new, in `docs/stage0/`: the plain consent for
day 2, the longer consent form (not to be used before a lawyer has read it),
the ten-day runbook, the voice test protocol and score sheet, the time log,
the call script for people who did not buy, and the payment application
text. See the table in section 5.

**A real voice, and the letters it can read (added later the same day).** A
free Hindi voice model (Kokoro-82M) now runs on the laptop and sends nothing
anywhere. It is a candidate, not the chosen narrator: everything it makes is
marked STAND_IN until listeners have passed it. A Hindi voice reads Latin
letters as English ("ki" comes out as "kai") and says 1987 as a counting
number, so there is a new step between the script and the voice:
`tools/voice_text.py` writes the approved script in Devanagari with every
number in words, and checks it against the script word by word.
`tools/voice_test_pack.py` makes the coded clips for the voice test, and the two
test scripts are drafted. See section 8, "Voice text" and "Voice step".

**Where am I, and what is next? (added the same evening.)** Start here:

```
python3 tools/next_step.py
```

It shows what is done and gives each person their one next step. With a lead
number it does the same for one film, and with `new` it asks the questions and
writes the order file, so nobody has to write JSON by hand. The voice test now
has two pages that work on a phone without the internet: one on which a native
Hindi speaker corrects and signs the texts, and one that takes a person through
a session and writes the score sheet. `tools/voice_test_run.py` makes both and
counts the sheets by the founders' rule. The question a listener answers had
only an English wording, and its opening line said the voices came "from
different companies", which is not true of the free voices. It now has a
Hinglish wording, and that line is gone.

**Asked for and not built** is listed in section 10. **What only people can
do** is section 7, rewritten for the three stages.


## 1. What this kit is

The test asks one question: will strangers pay for a short AI-assisted film
made from their family photos, with Hindi or Hinglish narration? The tools
draft the script, make the voice and render the film. A person checks the
script against the buyer's answers, hears the names, watches every preview once
and sells in WhatsApp chats. The tools help people do that the same way every
time, and count how many minutes of a person each film takes:

| Part | What it does | AI used? |
|---|---|---|
| `index.html` + `config.js` | The offer page for India (offer v3). Sample films first, then the price, one WhatsApp button, a source tag in the first message. | No (the Hinglish text was written by AI and waits for a native speaker) |
| `abroad.html` | The offer page for buyers abroad: dollars, by card. Locked until the card route is live. | No |
| `docs/ad_drafts.txt` | Six ad drafts, three of them locked with the abroad page. Sends nothing. | No (the Hinglish ads were written by AI) |
| `policies/` | Six policy pages. All are drafts for a lawyer. | No |
| `whatsapp/message_pack.txt` + `tools/fill_pack.py` | Ready replies in Hinglish, Hindi and English, with the team's names filled in. Sends nothing. | No |
| `tools/tracker.py` | Counts every lead the same way, logs a person's minutes on each film, and prints each stop rule with its count and whether it is hit. | No |
| `tools/script_writer.py` | Drafts the narration script, a facts-used checklist and a list of gaps. | **Yes.** The draft comes from an AI writing service (Claude, made by Anthropic). A person reads every script. |
| `tools/voice_text.py` | Writes the approved script in the letters and number words a Hindi voice can read, and checks it word by word. | **Yes.** The draft comes from the same AI writing service. A person reads it next to the script. |
| `tools/voice.py` | Makes the "names only" clip and the narration, with a cache and a cost log. | **Yes.** The narrator is a computer voice. No voice has been passed by listeners yet: every voice here is marked as a stand-in. |
| `tools/next_step.py` + `tools/order_form.py` | Says what is done and what is next, for stage 0 and for one order. Lays out a text form for the answers and writes the order file from it. | No |
| `tools/voice_test_run.py` | Makes the page a native speaker signs, the page for a listening session, and the count of the sheets. | No (it plays the clips; the texts on both pages were drafted by AI) |
| `tools/voice_test_pack.py` | Makes the coded clips, the play sheet and the score sheet for the voice test. | **Yes.** Every clip is a computer voice, and the two test scripts were written by AI. |
| `tools/film.py` | Builds one timeline from an order and renders it twice: the whole film as a small marked preview, and the clean Full HD film. | **Yes, in what it shows.** It joins the AI-drafted script's narration to the photos and puts an "AI-assisted" line on every frame. It calls no AI service itself. |
| `tools/delete_media.py` | Deletes one order's photos, audio and films on request, and the media of unpaid orders past 7 days. A dry run is the default. | No |
| `tools/check_pages.py` | Page check in two modes. Everyday: reviews, structure, honesty, first-plan phrases, the two locks. Publish: also blanks, TEAM notes, samples, delete periods, the preview marker. | No |

Every film is AI-assisted: the script is drafted by AI and the narrator's voice
will be an AI voice. Every page, every script sent to a buyer and every film
must say so.

Nothing in this kit sends a message, takes a payment or uploads a photo. People
do those things by hand.


## 2. What is in the folder

```
config.js                    the one config file: names, numbers, tracks, sample films
index.html                   offer page for India: rupees, UPI (static, inline CSS and plain JavaScript)
abroad.html                  offer page for buyers abroad: dollars, card. LOCKED by card_route_live
policies/                    about, contact, delivery, refund, terms, privacy (.html) + policy.js
docs/offer_v3.txt            where the words on the offer page come from, and what was left out
docs/ad_drafts.txt           six ad drafts: three for India, three for abroad (locked)
docs/stage0/                 stage 0 documents: two consent drafts, the ten-day runbook, the voice
                             test, the time log, the non-buyer call script, the payment text
whatsapp/message_pack.txt    34 ready replies (offer v3), each in three languages
media/                       real photo, music and sample films go here; git ignores them
made_up/order_files/         four made-up families (one per occasion) for the dry run and tests
made_up/reply_files/         four fixed replies written by hand, for the dry run and tests
made_up/voice_replies/       four fixed voice texts for the same families, for the tests
tools/next_step.py           what is done and what is next, for stage 0 and for one order
tools/order_form.py          the text form for a family's answers, checked and turned into order.json
tools/kitconfig.py           reads config.js from Python
tools/fill_pack.py           shows a reply with names filled in
tools/tracker.py             order tracker: leads, minutes per film, stop rules, the report
tools/script_writer.py       script writer
tools/script_settings.json   word limits and model settings for the script writer
tools/voice_text.py          the approved script in Devanagari, numbers in words, checked word by word
tools/voice_words.txt        about 600 words whose Hindi spelling the check cannot work out by itself
tools/voice.py               voice step: names-only clip, narration, cache, cost log
tools/voice_test_pack.py     coded clips, play sheet and score sheet for the voice test
tools/voice_test_run.py      the reader page, the session page and the count of the voice test
tools/voice_test_pages/      the two pages, before their data is put in
tools/local_voice/           set-up and helper program of the free voice that runs on the laptop
tools/voice_settings.json    which voice is used, pauses, cost per 1,000 characters
tools/kitmedia.py            shared sound and video helpers (runs ffmpeg, one at a time)
tools/film.py                film maker: one timeline, a marked preview and a clean final film
tools/film_settings.json     sizes, bitrates, the PREVIEW band and the sound marker, in one place
tools/kitpng.py              writes PNG pictures and block letters (this ffmpeg has no text filter)
tools/delete_media.py        delete tools: one order on request, and unpaid orders past 7 days
tools/check_pages.py         the page check (everyday mode and publish mode)
tests/                       the tests (standard library, no network)
.github/workflows/ci.yml     installs ffmpeg, runs the page check and every test on every push

orders/                      NOT in git. Tracker data and each family's order files.
renders/                     NOT in git. Each order's preview and film files.
```

Git ignores every folder named `orders` or `renders`, everything in `media/`
except its note, and any `.env`, `.sqlite` or `.db` file. Family photos and
films must never enter git history, because history cannot be deleted when a
family asks.

Everything runs with Python 3 (written for 3.13) and nothing else. No packages
to install, no build step. The voice step and the film maker also use the
`ffmpeg` already installed on the build laptop.


## 3. Rules that must stay true

These come from the founder's plan and the founders' decision of 31 December
2026. The tests and the CI check hold several of
them in place. Do not weaken a test to get around one.

- **Nothing false in front of a customer.** No invented number, review,
  testimonial, customer name, count of films or accuracy figure. Anywhere.
- **No testimonials, no review widgets, no star ratings.** The service has no
  customer reviews yet and the pages say so. `tools/check_pages.py` fails the
  build if such a section appears.
- **Sample films are real or absent.** `samples` in `config.js` ships empty.
  A film is listed only with the written consent of the people in it to show
  it on the page, and the page prints no count of films or customers.
- **Details only the team knows are placeholders** in square brackets, such as
  `[FOUNDER NAME]`, until a person fills them in `config.js`.
- **Say where AI is used.** Every page and every film says "AI-assisted".
- **No film songs. No cloned voices. Nothing that makes a person who has died
  speak or move.** The script writer refuses such an order, and messages 12A,
  12B and 12C are the replies.
- **Photos stay still.** Slow pan and zoom only. There is no moving-photo
  option and no paid extra of any kind. Nothing in the tools can add one.
- **Policy pages are drafts.** Each one starts with
  "DRAFT: a lawyer must review this before it goes live".
- **No secrets in the repo.** Every key this kit uses comes from an
  environment variable.
- **The brand name lives only in `config.js`.**


## 4. Before the page goes live

The page shows a team note at the top until every placeholder is filled. Do not
put it live before all of this is true, and before this command prints READY:

```
python3 tools/check_pages.py --publish
```

It checks points 1, 3, 4, 5, 6 (that a track is listed and its file is
there, not its licence), 7 (the name only), 8 and 9 as far as a program can,
and lists what is left. Today it exits with code 1; that is expected.
The points a program cannot check stay with people:

1. `config.js` holds the real name, photo, city, business name and WhatsApp
   Business number of the one person who fronts the service.
2. The working name has passed a trademark search and a web and Instagram
   search. If it is taken, change `brand_name`.
3. A lawyer has read the six policy pages, the consent messages (04A, 04B) and
   the AI label. Only then remove the DRAFT line, delete the block "For the
   lawyer and the team (remove before launch)" at the foot of each policy
   page, and set `policy_date`.
4. A native Hindi speaker has read the Hinglish and Hindi text on the page and
   in the message pack. Write that person's name in `hinglish_checked_by`.
5. At least one real sample film is in `media/samples/` and in `samples`, with
   the parents' written consent for the page (`page_consent_date`). The films
   are the stage 0 films of the team's own parents; the page says so. The
   plain stage 0 consent does not cover the page: that needs tick B of the
   longer form, after a lawyer has read it.
6. The licensed instrumental tracks are in `media/music/` and in
   `music_tracks`, and each licence covers paid films made for clients.
7. The payment account works: a Rs 1 payment and a refund have been tested,
   and `payment_name` is the name that payment screen showed.
8. Every `[TEAM:` note in the page text is filled or confirmed and then
   deleted.
9. The offer pages, the message pack and the policy drafts say the same
   thing, and it is what the founders' decision of 31 December 2026 says.
   They were all rewritten to offer v3, and tests and the page check hold
   them together. If you change a promise in one, change it in all three.
10. The two blanks in the consent message (04A) are filled, in all three
    languages: the lawyer's line about photos that show people outside the
    family, and where a buyer's photos and voice notes are kept. The pack
    tool does not print 04A for sending until they are.


## 5. The three stages, day by day

The founders' decision of 31 December 2026 replaced the first two-week plan
with a test in three stages and a hard cap of Rs 65,000. Where the two differ,
the decision wins. No stage has a day 0 until a person sets it. Stage 0 comes
first and has no ads, so until day 0 is set the tracker's report says "The
India stage has not started" and prints no STOP for it. Set day 0 of each
stage on the day its ads begin; day 14 follows from it. Only this command
sets it:

```
python3 tools/tracker.py stage-start india 2027-01-05
python3 tools/tracker.py stage-start abroad 2027-02-01
```

**Stage 0: make it real. No ad money. Ends by day 10, or the test stops.**
- Three team members each make a film of their own parents, with written
  consent, and play it to them. Log each one as a lead with `--stranger no`
  and mark it delivered with `--free-sample`. It never counts as an order.
- Three Hindi speakers outside the team, one of them over 55, judge the voice.
  If two of the three reject it, change the voice once. Rejected again: stop.
- A named person opens the payment account in their own name: KYC done, and
  Rs 1 paid and refunded by day 7.
- A named person fronts WhatsApp from 9 am to 9 pm and calls every person who
  saw a preview and did not buy.
- Time per film is measured and is under 2 hours. Log the minutes of every
  step (section 8, order tracker); the report prints the average and names
  every film that took 2 hours or more.
- One hour each with a chartered accountant and a lawyer.
- If nobody on the team will make the parents' films, open the payment
  account and front WhatsApp, the test does not start.

The stage 0 documents are in `docs/stage0/`. They were drafted by AI agents
(the launch desk) and corrected where the desks disagreed with each other,
with the founders' decision or with the kit. Each one says at its top what it
is and what was corrected. None has been read by a lawyer, and none has been
used with a real person.

| Document | What it is | Before it is used |
|---|---|---|
| `docs/stage0/runbook_10_days.txt` | The ten days: what each person does, what is run with the kit, and the gate of each day. Holds the day 1 page, the steps for making a film of your own parents, and the stage 0 score sheet. | The team writes the real dates and the open readings on the day 1 page. The times in it are estimates. |
| `docs/stage0/consent_stage0_plain.txt` | The plain one-paragraph consent each parent gives on day 2, in English and Hinglish. It covers one thing: make the film and show it to the family only. Marked draft. | The team fills its blanks, among them where the photos are kept and when they are deleted. A native Hindi speaker reads the Hinglish. The lawyer reads it in the lawyer's hour. |
| `docs/stage0/consent_form_long_draft.txt` | The longer form with six separate ticks (family only, page, paid ads, social media, testers, quoted words). Its first line: "DRAFT FOR LAWYER REVIEW: do not use before a lawyer has read it". | A lawyer reads it and the team makes the changes. Until then no parent is asked for anything public. |
| `docs/stage0/voice_test_protocol.txt` | How three outside listeners judge the voice, in Hindi and in Hinglish, and what counts as a reject. | Make the clips with `tools/voice_test_pack.py` (section 8). |
| `docs/stage0/voice_test_scripts.json` | The two test scripts about a made-up family, the eight names, and the card: the words the person who runs a session says. Drafted by an AI assistant. | A native Hindi speaker reads them aloud, corrects them and signs, on the page made by `python3 tools/voice_test_run.py reader`. |
| `docs/stage0/voice_score_sheet.csv` | The sheet for that test: a header row, one row for each listener, voice and language. No names. | Copy it out of git before filling it. |
| `docs/stage0/time_log_columns.txt` | What is timed for each film, by stopwatch, and how "edited by a person" is kept as three separate facts. | The team writes its rule for "edited" and for "under 2 hours" on the day 1 page. |
| `docs/stage0/time_log.csv` | The sheet for that: a header row, one row for each film. | Copy it out of git before filling it. The same minutes go into the tracker. |
| `docs/stage0/non_buyer_call_script.txt` | The call to a person who saw a preview and did not buy: ask first (message 17), no selling, no discount, and how the result goes into the tracker. | A native Hindi speaker reads the Hinglish lines. The lawyer is asked whether the call needs anything more. |
| `docs/stage0/payment_application_text.txt` | The truthful description of the business for a payment provider. | A named person checks every sentence is still true, then sends it **unchanged** to every provider. A no is not answered with new wording. |

Two readings in these documents go beyond the founders' decision and wait for
the founders: a language is sold only with a voice that did not fail in it
(voice test), and a person who answers NO to message 17 is not called (call
script).

**Stage 1: India, paid by UPI.** Rs 999 for 60 seconds, Rs 1,499 for 2 minutes.
- Click-to-WhatsApp ads, Rs 10,000 in total, once. Do not add money.
- Every lead goes in the tracker the same day: source, stranger or not, each
  step, the minutes of each step, and whether a person had to edit the script
  or the film. Enter each day's ad spend and clicks with `ad-day`.
- The buyer sees the whole film, small and marked, before paying. Every
  preview is promised in writing with a time (message 05A). Every film has a
  written delivery time (message 05B).
- From the first plan, kept as one line of the report and deciding nothing:
  after Rs 5,000 of ads: if fewer than 15 strangers have sent photos, the ad
  film or the first WhatsApp message may be changed once.
- Day 14 evening: print the report and read the India line (section 6).

**Stage 2: abroad, paid by card in dollars.** $49 and $69. Hindi, Hinglish,
English. The buyer is a son or daughter abroad ordering for parents in India.
- It starts only when a foreign card charge and a refund have both worked, and
  the payment provider has accepted a truthful written description (real
  people's photos, an AI voice, a human check, WhatsApp). If the provider says
  no, the description is not re-worded. No written card route by day 21:
  abroad pauses.
- Ads Rs 20,000, fixed. Log abroad leads with `add-lead --market abroad` and
  abroad ads with `ad-day --market abroad`, so the two stages are counted
  apart.
- Day 14 evening of this stage: print the report and read the abroad line.

Print the report every evening. A stop rule can be hit on any day:

```
python3 tools/tracker.py report
```

Every morning: delete the media of unpaid orders whose photos arrived 7 or
more days ago. The first command only lists them; the second deletes.

```
python3 tools/delete_media.py unpaid
python3 tools/delete_media.py unpaid --confirm
```

Every week, and on day 14: list the paid orders whose photos are past their
delete-by date (30 days after delivery), and delete each one.

```
python3 tools/tracker.py list --delete-due
```


## 6. Stop rules and day-14 numbers

These are the numbers of the founders' decision of 31 December 2026. It says:
nobody moves these numbers after the test starts, and the season is not an
excuse. The same numbers are constants at the top of `tools/tracker.py`, and a
test checks that this section and the tracker agree. The first two-week plan's
PASS, KILL and IN BETWEEN verdict is gone from the report: the decision changed
its numbers (no kill "only after the full ad spend", no refund rule "only from
6 buyers", no second India round).

**Stop rules that hold in every stage.** The report prints each one with its
count now, and HIT or NOT HIT:

1. 15 full previews shown to strangers and 1 or fewer paid: stop.
2. More than 1 buyer in 3 asks for money back: stop.
3. 2 card disputes, or a payout held more than 14 days: stop.
4. 2 missed function dates: stop.

**India at day 14: 10 or more paid strangers, pass; 3 or fewer, stop; 4 to 9,
no second India round, go to stage 2 only.** Money received, not promised. A
stranger is someone nobody on the team knows personally. An India pass is not a
pass abroad: it shows the time per film, the refund rate and the name errors,
not the ad cost or the price abroad.

**Abroad at day 14: 4 or fewer paid strangers, stop; 10 or more, continue; 5 to
9, one more round of Rs 15,000, then stop if under 10.**

The report ends with one line: `RESULT: NO STOP RULE IS HIT`, or `RESULT: STOP`
with the rules that are hit. People decide; the report only counts.

Two more lines of the decision have no stop number. The report gives the
counts and people judge:

- "The kit logs the human minutes per film and the share of films a person had
  to edit. If a person edits most films, it is a service and is described as
  one." The report prints both, and says so when a person edited more than
  half of the films.
- "No self-serve app until ads cost half the price or less per order, or 3 in
  10 orders come without an ad." The report prints the ad spend per order and
  the share of orders that came without an ad.

How the tracker reads the edges (choices made while building it; a person can
overrule the printout):

- A buyer is a stranger who paid, whenever they paid. A family the team knows
  is not a buyer in rule 2. A refund logged as `late` counts as asking.
- Rule 1 counts every preview marked for a stranger, and how many of those
  strangers have paid. It is judged from the 15th preview. A preview sent
  yesterday may still be paid tomorrow; that is for people to weigh.
- Rule 2 has no smallest number of buyers in the decision, so the tracker
  applies none: if the only buyer asks for money back, the rule prints HIT,
  with a note that fewer than 3 buyers have paid.
- Rule 3: a payout hold is counted from the day it began to the day it was
  released, or to today while it is still held. More than 14 days is a hit
  even after the money is released.
- Rule 4: a function date is missed when a paid film is delivered after the
  date, or is still undelivered once the date has passed. Families the team
  knows count here too. A delivery on the function day itself is flagged for a
  person to judge.
- A stage's count is judged from its day 14. Before that the line prints NOT
  JUDGED YET. 10 or more prints PASS (India) or CONTINUE (abroad) as soon as it
  is reached. An order paid after the stage's day 14 is not counted for the
  stage; that buyer still counts in rule 2.
- Abroad has no line until its start date is set (NOT STARTED). The extra
  abroad round of Rs 15,000 is not counted by the tracker: people count it.
- `ad-day` warns when a stage's ad spend goes over its fixed amount
  (Rs 10,000 for India, Rs 20,000 abroad).


## 7. Tasks only people can do

No tool here can do these, and no one should try to automate them. Nothing in
this kit sends a message, signs anything, takes a payment or decides to stop.

**Before day 1**

- The founders answer what their decision leaves open (see "The founders
  still owe", below). Write the answers on the day 1 page of
  `docs/stage0/runbook_10_days.txt` before any film is timed.
- Name the people: the three who make a film of their own parents, the one
  who opens the payment account in their own name, the one who fronts
  WhatsApp from 9 am to 9 pm, and the native Hindi speaker who reads every
  Hindi and Hinglish text. If nobody will do the first three, the test does
  not start.
- Check the working name: a trademark search and a web and Instagram search.
  If it is taken, change `brand_name` in `config.js`.
- Free at least 5 GB of disk on the build laptop before any video work.

**Consent and the lawyer**

- Agree the wording of the plain stage 0 consent and fill its blanks
  (`docs/stage0/consent_stage0_plain.txt`), among them where the parents'
  photos are kept and the date they are deleted. Ask each parent yourself.
  Keep each parent's own written answer and its date.
- Hold one hour with a lawyer. The lawyer reads both consent documents, the
  consent messages (04A, 04B), the six policy drafts, the AI label (wording,
  size, position) and the call script for people who did not buy. Ask what
  is needed for other adults in a photo, for children and for people who
  have died; how long a buyer's photos may be kept after a paid film (the
  kit says 30 days); and what must happen, and how fast, if a phone or
  laptop with family photos is lost.
- Only after the lawyer's changes: ask each parent, separately, for the page,
  for paid ads and for social media (the ticks of
  `docs/stage0/consent_form_long_draft.txt`). Get a yes from every other
  adult shown, and a parent's yes for any child. Without a yes for paid ads
  there is no ad film.
- Fill the two blanks in message 04A, in all three languages.
- Remove a DRAFT banner only when the lawyer has read that page. Set
  `policy_date`.

**The voice and the language**

- Listen to the free local voices first (section 8, "Voice step"). If one is
  good enough for the voice test, no family's text has to leave the laptop
  for the voice.
- For any outside candidate, open an account. Read each licence: stock
  voices only, paid films for clients allowed, what happens to the text
  sent. Switch off any use of the text for training where the account
  allows it, before any real family's text is sent. Read the writing
  service's data terms too.
- Read the drafted voice test texts aloud (two scripts about a made-up
  family, eight names, and the card), correct them and sign them, on the
  reader page (section 8, "Voice test run").
- Run the voice test with three Hindi speakers outside the team, one over 55
  (`docs/stage0/voice_test_protocol.txt`). Choose the voice by ear. It must
  be a stock voice from the service's own list, never a copy of a person's
  voice. Then fill `tools/voice_settings.json` and `voice_service` in
  `config.js`. If the local voice is chosen, ask the lawyer to check the
  privacy page's lines about a voice service: with it, no text goes to one.
- Have the native Hindi speaker read every Hinglish and Hindi line: both
  pages, the message pack, the ads, the stage 0 consent, the call script
  and the script writer's fixed lines. Write that person's name in
  `hinglish_checked_by`.
- Record the spoken word "preview", or make it with the chosen voice
  (`python3 tools/voice.py marker`), put its path in
  `preview_marker.file` in `tools/film_settings.json`, and listen to it over
  one sample film. Until then the preview plays a soft tone and no text may
  promise a spoken word.
- English narration: choose and judge an English voice with outside
  listeners, with Indian names in the test, and write the judge's name in
  `english_voice_checked_by`. Or decide that English is not offered and
  leave the lock closed.

**Money**

- Decide the business form with a chartered accountant (one hour): which
  registration and tax rules apply, and whether an account in a person's own
  name can take foreign cards. Write the true tax sentences in `tax_line_en`,
  `tax_line_hinglish` and `tax_line_abroad`. This kit gives no tax advice.
- Open the payment account and finish KYC. Pay Rs 1 and refund it by day 7.
  Write the name the payment screen showed in `payment_name`.
- Check that every sentence of
  `docs/stage0/payment_application_text.txt` is still true, then send it
  unchanged to each provider. Keep every answer in writing. If a provider
  says no, do not re-word it.
- For the card route: make one foreign card charge and one refund, get the
  provider's written acceptance of that text, and only then set
  `card_route_live` to `true` and fill `card_provider` and
  `card_statement_name`. Nothing else opens the abroad page.
- One person keeps the spend list for every rupee (ads, tools, SIM, domain,
  lawyer, accountant, payment fees) against the Rs 65,000 cap. No tool
  checks the cap. From the first payment, look at disputes and payout dates
  every day and tell the tracker (`card-dispute`, `payout-hold`).
- Pay any refund the same day it is asked for. Log it.

**The front person**

- A separate SIM with the WhatsApp Business app, in the front person's real
  name. Real name, photo and city in `config.js`. Hours 9 am to 9 pm India
  time. The page promises no reply time.
- Decide whether the front person takes WhatsApp voice calls on request
  (`front_takes_calls`), and write every promised time in the buyer's local
  time as well as India time.
- Run every chat by hand. Never ask for an OTP or a PIN.
- Ask every person who saw a preview and did not buy for a short call
  (message 17), and call each one who does not say no
  (`docs/stage0/non_buyer_call_script.txt`). Write their words in the
  tracker, without names.
- Keep the front phone and the laptop safe for family photos: gallery
  auto-save off, cloud chat backup off or covered by the delete promise,
  disk encryption and screen lock on, no personal phones or shared drives.

**Films**

- Make the three stage 0 films with a stopwatch on every step
  (`docs/stage0/time_log_columns.txt`), play each to the parents, and write
  down their words, among them what they say about the voice and the music.
- Read every script against the buyer's answers, listen to every name, and
  watch every preview and every clean film to the end before it is sent:
  faces, names, facts, and that no sound marker lands on a name.
- Look at the account, then mark the payment in the tracker. The film maker
  makes the clean film only for a lead marked paid; it cannot see the bank.
- Pick the licensed instrumental tracks, at least one quiet one. Read each
  licence for four uses: paid films for clients, playing at a function, the
  buyer posting the film, and a paid ad. Keep the receipts. Never a film
  song.
- Play one sample film on a real TV and on a projector, and send the clean
  file through WhatsApp as a document to a second phone, before anyone tells
  a buyer it is right for those.
- Tell the tracker what only a person knows: the minutes spent on each step
  of each film, whether a person had to edit the script or the film, a
  second sender, a payer who is someone else.

**Before anything goes in front of a buyer**

- Fill every placeholder in `config.js` and every `[TEAM:` note, until
  `python3 tools/check_pages.py --publish` prints READY (section 4).
- Set up the Meta ad account and run the ads by hand. Each ad shows a real
  sample film whose family said yes to paid ads, and states the price. Read
  the ad rules, the WhatsApp Business policy and the click-to-WhatsApp rules
  in a browser; in Ads Manager look for an AI disclosure control and switch
  off automatic edits to pictures and text.
- Run `stage-start india DATE` on the day the India ads begin, and not
  before the stage 0 gate meeting.

**Every day of the test**

- Run the delete tool every morning (section 8). Then do what it cannot:
  delete the photos and films in the WhatsApp chat on the team's phone, sign
  the deletion log each week, and tell the family it is done.
- Read the report every evening. Hold the decision meeting on day 14 of each
  stage, and at once when the report prints a stop rule as HIT. Apply the
  numbers exactly as written. The stop decision is a person's.
- Create the AI service key, keep it out of every file, and give it to the
  tools by environment variable only.

**The founders still owe** (the decision does not say; the kit chose the
safest reading and marked it)

- "Under 2 hours": each film, or the median.
- Whether respelling a name for the voice counts as "a person had to edit".
- Item 1 of stage 0 with a team of two.
- The 15-previews stop rule: one count across the test, or one for each
  stage.
- How many rounds of the four fixed changes a buyer gets. The pages state no
  number.
- The delete period for a buyer who pays (the kit keeps 30 days from the day
  the clean film is sent), and for the parents' photos in stage 0.
- Whether a person who answers NO to message 17 is still called (the kit:
  no), and what happens when the voice passes in Hindi and fails in Hinglish
  (the kit: that language is not sold with that voice).
- What the front person answers when a buyer abroad asks for the India
  price, and whether a film in memory of someone is made at all. Neither
  answer is in the message pack.
- A real daily number of previews and films, if the page is ever to state
  one.


## 8. How to use each tool

Run every command from the top of this folder.

Not sure what comes next? `python3 tools/next_step.py` for stage 0 as a whole,
`python3 tools/next_step.py 7` for order 7.

The three things asked most often, each explained in full below:

- **Make a preview and a final film** (film maker): once the order has its
  script, its narration and its photos, `python3 tools/film.py preview
  orders/<lead>` makes the whole film small and marked, for the buyer to see
  before paying. After the money is in, `python3 tools/film.py final
  orders/<lead>` makes the clean Full HD film from the same timeline.
- **Delete a family's files** (delete tools): `python3 tools/delete_media.py
  order <lead>` lists what would go, and the same command with `--confirm`
  deletes it. `python3 tools/delete_media.py unpaid` does the same for unpaid
  orders whose photos are 7 or more days old.
- **Log minutes** (order tracker): `python3 tools/tracker.py minutes <lead> N
  --step intake` (or `script-check`, `name-check`, `preview-watch`, `changes`),
  and `python3 tools/tracker.py edited <lead> --script yes|no --film yes|no`.

### config.js

One plain object. The browser and the Python tools both read it, so keep the
shape: `"key": value`, double quotes, no functions. A value in square brackets
means a person has not filled it yet. The keys:

| Key | What it is |
|---|---|
| `brand_name` | Working name. Not trademark-checked. |
| `founder_name` | The front person: the one real person the buyer talks to, 9 am to 9 pm India time. |
| `founder_photo` | Path to that person's real photo, for example `media/founder.jpg`. |
| `front_takes_calls` | `true` only when the front person has agreed to take WhatsApp calls. The page then offers one. |
| `city` | City the team works from. |
| `business_name` | The seller's business name, shown with the address. |
| `business_address` | Postal address for the page and the Contact page. |
| `payment_name` | The name the buyer sees on the UPI payment screen. Copy it from a real Rs 1 test payment. |
| `card_route_live` | **Lock 1.** `false` keeps everything for buyers abroad shut. Set it to `true` only when a foreign card charge and a refund have both worked and the provider has accepted the truthful written description. |
| `card_provider` | The card payment provider whose page a buyer abroad pays on. |
| `card_statement_name` | The name a buyer abroad sees on the card statement. |
| `tax_line_abroad` | One true sentence: is any tax added to $49 and $69? Ask the accountant. |
| `card_consent_line` | Off while empty. A sentence the lawyer wants shown at card payment, if any. |
| `english_voice_checked_by` | **Lock 2.** While empty, no page, message or ad may mention narration in English. |
| `whatsapp_digits` | WhatsApp Business number, digits only, with country code, no plus sign. The button stays off until this is filled. |
| `whatsapp_display` | The same number as people read it. |
| `email` | Contact email. |
| `tax_line_en` | One true sentence about GST and bills, in English. |
| `tax_line_hinglish` | The same sentence in Hinglish. |
| `site_url` | The live address of the page. |
| `policy_date` | Date the lawyer-approved policies take effect. |
| `grievance_name` | Person who handles complaints and privacy requests. |
| `writing_service` | The AI writing service the script writer sends text to. The tool is built for this one service. |
| `voice_service` | Name of the AI voice service the team chose. |
| `unpaid_delete_days` | An unpaid buyer's photos are deleted within this many days of the day they arrive. The founders' decision: 7. |
| `paid_delete_days` | A paid buyer's photos are deleted within this many days of the day the clean film is sent. 30, from the policy drafts; the lawyer must confirm it. |
| `governing_law` | Law and courts line for the Terms. The lawyer fills it. |
| `hinglish_checked_by` | Name of the native speaker who read the Hinglish text. |
| `music_tracks` | Licensed tracks a buyer can play on the page: `{"title": "...", "file": "media/music/1.mp3"}`. |
| `samples` | Real sample films only, of the team's own parents: `{"title": "...", "video": "...", "poster": "...", "page_consent_date": "2027-01-10", "ads_consent_date": "", "social_consent_date": ""}`. Three separate consents. Ship it empty. |

From Python:

```
python3 tools/kitconfig.py
```

prints what is filled and what is still a placeholder. In code:
`from kitconfig import load_config, is_filled`.

### Next step (tools/next_step.py)

No AI is used here, and nothing is sent. The tool looks at the order's files,
the tracker and the settings, and prints what is done, what is not and the one
command to run now.

```
python3 tools/next_step.py
python3 tools/next_step.py new --own-parents
python3 tools/next_step.py new --lead 7
python3 tools/next_step.py 7
```

- With nothing after it: stage 0 as a whole, with a next step for each person,
  because the voice test, the three films, the front person and the payment
  account go on side by side.
- `new --own-parents` starts a sample film: it asks for the occasion, the
  narration, the length and the written yes of every parent. Then it adds the
  lead to the tracker as a family the team knows, makes the folder for the
  photos and lays out `orders/<lead>/form.txt`.
- `new --lead 7` does the same for a buyer who is in the tracker, and starts
  only with a HAAN or YES to message 04A. For a language that is not ready it
  points to message 11; `--language hinglish` goes on if the buyer takes that.
- The form is plain text, with the questions of the message pack, the people
  and the wishes. Fill it in a text editor (on a Mac: `open -e
  orders/7/form.txt`), not in the terminal, which cuts a long answer short.
- `7` shows where order 7 stands, from the form to the minutes. It first checks
  the form and names each line to put right; when all is well it writes
  `order.json` from it. Later changes go into the form too. If somebody changed
  `order.json` by hand, it is never written over: the tool says so.
- A step counts as done only if it still fits. After a change to the order, the
  script, a name, a photo or the voice, the later steps open again, and a film
  that went out before the change has to go out once more. After the clean film
  was delivered, that is marked with `tracker.py note 7 --tag film-again`; a
  `change-round` only says that the family asked. A film that a family has
  agreed to keeps its voice and its end card when the kit's settings change.
- No family hears a voice that listeners have not passed, and no buyer gets a
  preview with a chime where the page promises a spoken word: both are steps.

It cannot see consent on a parent's phone, money in an account, or whether a
person really read a script. It names those and leaves them to people.

Exit codes: `0` done, `2` the order or the command is wrong.

### Offer page (index.html)

Open `index.html` in a browser. This is the page for India: offer v3, rupees,
UPI. It is Hinglish first, with an English switch (`?lang=en`). The whole
offer is plain HTML, so it reads with JavaScript off; the script only fills
the names and numbers from `config.js`, shows the sample films and music
tracks that `config.js` lists, and builds the button. `docs/offer_v3.txt`
records where the words come from and which lines of the draft were left out.

What the page says: the buyer watches the whole film before paying (small,
marked "PREVIEW", a soft spoken "preview" about every 20 seconds); Rs 999 and
Rs 1,499 by UPI; four fixed change types; the money-back terms; the delete
periods (unpaid buyers within 7 days of the day the photos arrive, paid buyers
within 30 days of the day the clean film is sent); what AI does and does not
do; what the team never does; and the one person the buyer talks to. A block
at the very top shows the real sample films listed in `samples`. The list
ships empty, so the block ships hidden.

Three kinds of blank are left for people. Values in `config.js` that are still
`[PLACEHOLDERS]`. Notes in the page text that start `[TEAM:`: one above the
Hinglish text (written by AI, to be read by a native Hindi speaker), one
beside the "What AI does here" block (a person confirms it is true), and one
in the answer about photos (where a buyer's photos are kept: only the team
knows). And the two optional lines: the offer of a WhatsApp call shows only
when `front_takes_calls` is `true`, and the line about listening to the tracks
shows only when `music_tracks` lists some.

The WhatsApp button opens a chat with a prefilled first message
that ends in `(code: TAG)`. The tag comes from the page address:

| Page address | Tag in the message | Meaning |
|---|---|---|
| `?ref=K7Q2` | `ref-k7q2` | The link on a delivered film |
| `?src=ad-meta1` or `utm_medium=cpc` | `ad-meta1` | A paid ad |
| `?src=alumni-group` or `utm_source=...` | `organic-alumni-group` | A post, a group, a friend |
| nothing | `organic` | Came on their own |

Give each ad its own `?src=ad-NAME` link. Type the tag into the tracker as the
lead's `--source`. To host the page, copy `index.html`, `config.js`,
`policies/` and the `media/` files to any static host by hand.

### Abroad page (abroad.html) and the two locks

`abroad.html` is the page for a son or daughter outside India: $49 and $69,
by card, written from offer v3. It is in English. It ships **locked**.

**Lock 1: `card_route_live` in `config.js`, `false` by default.** The founders'
decision says abroad starts only when a foreign card charge and a refund have
both worked and the provider has accepted a truthful written description.
While the value is anything but `true`:

- `abroad.html` shows a visitor only "This page is not open yet". The whole
  offer sits in one element marked `data-lock="card_route_live"` that starts
  hidden; the page script opens it only for the value `true`. The WhatsApp
  button stays off, and search engines are told not to list the page.
- `python3 tools/fill_pack.py --show 01-ABROAD --lang english` prints nothing
  and exits with code 3. A message for buyers abroad carries the line
  `LOCK: card_route_live` in the pack.
- The abroad ads in `docs/ad_drafts.txt` carry the same line.
- `python3 tools/check_pages.py --publish abroad` refuses, and names what is
  locked.
- The everyday page check fails if the lock is weakened: the `hidden`
  attribute or the `data-lock` taken off, a script that opens on anything but
  `true`, a link to `abroad.html` from another page, a dollar price or card
  payment outside a locked element, or an abroad message or ad without its
  `LOCK:` line.

To open it, a person changes the one value to `true`, for the reason above and
no other. Nothing else is edited by hand.

**Lock 2: `english_voice_checked_by` in `config.js`, empty by default.** Stage
0 tests the voice with Hindi speakers only, and no English voice has been
chosen or judged. While the value is empty, the page check fails if any page,
message or ad mentions narration in English. The pages say "Hindi or Hinglish"
and nothing else. The only uses of the word that pass are the page's language
switch and the line that explains Hinglish ("Hindi with some English words").
When an English voice has been judged by outside listeners, with Indian names
in the test, write that person's name in the value; only then may the pages,
messages and ads be changed to offer it.

### Policy pages (policies/)

Six static pages that take every name and number from `config.js`. Each starts
with the DRAFT line. They are a starting point for the lawyer and are not legal
advice. Do not link them from ads or the payment provider's form until the
lawyer has signed them off.

They describe the product of offer v3, in the offer page's words: the whole
film as a small marked preview before payment, one clean Full HD film after
it, four fixed kinds of change, photos that stay still, no paid extra. The
privacy draft gives the two delete periods of `config.js` in the same
sentences as the offer page and the consent message (04A): 7 days from the
day the photos arrive for a buyer who does not buy, 30 days from the day the
clean film is sent for a buyer who buys. It names the two outside AI services
(`writing_service`, `voice_service`), says they get text only and may keep it
for their own period, and says the preview on the buyer's phone cannot be
taken back. A test compares the three places.

The lines for buyers abroad (the dollar prices in the terms, the card refund
line, the card payment provider in the privacy draft, a short section in the
delivery draft) sit in elements marked `data-lock="card_route_live"` that
ship hidden. `policies/policy.js` shows them only when `card_route_live` is
exactly `true`; the page check fails if that script is loosened.

Each page ends with a yellow box "For the lawyer and the team". It lists what
the lawyer, the accountant and the team must still fill or confirm, and it
must be removed before launch. Publish mode of the page check lists every
blank that is still open.

### WhatsApp message pack (tools/fill_pack.py)

`whatsapp/message_pack.txt` holds 34 replies (01 to 20, some with letters),
each in Hinglish, Hindi and English, with a note for the team on when to use
it. They follow offer v3: the short first reply, the whole-film preview
described in full (05A), one clean film (08A), the four fixed kinds of change
(09A, 09B), two deletion notices (16A, 16B), the request to call a person who
did not buy (17), photos from a brother or sister (18), someone else pays
(19) and "Can I make this myself?" (20). The tool fills in the team's names
from `config.js` and prints the text to copy. It sends nothing.

The Hinglish and Hindi in every message were written by AI, and every message
carries a note that says so. A native Hindi speaker on the team must read them
before use.

```
python3 tools/fill_pack.py --list
python3 tools/fill_pack.py --show 01 --lang hinglish --set "BUYER NAME=<their name>"
python3 tools/fill_pack.py --show 05B --lang hindi --set "DATE=6 January" --set "TIME=10"
python3 tools/fill_pack.py --show 07A --lang english --set "AMOUNT=999"
python3 tools/fill_pack.py --check
```

With `--show` and `--lang`, only the message goes to standard output, so on a
Mac `| pbcopy` puts it on the clipboard. The team note and any warning about
blanks still open go to standard error. If a blank is left, the tool says
NOT READY TO SEND. Edit the wording only in `message_pack.txt`, keep the three
languages saying the same thing, and run `--check` afterwards. Paste the
replies into the WhatsApp Business app's saved replies if that is easier.

Four things stop a message from being printed for sending (`--show` with
`--lang`). Nothing goes to standard output in any of them:

| Exit code | Why |
|---|---|
| 3 | The message is for buyers abroad (`LOCK: card_route_live`) and the card route is not live: 01-ABROAD and 07B. |
| 4 | The message holds a blank that starts `[TEAM:`. Only the team can fill it, once, in the pack file, in all three languages. Today that is the consent message 04A: the lawyer's line about photos that show people outside the family, and where a buyer's photos and voice notes are kept. |
| 5 | The message tells the buyer that a soft voice says "preview" in the preview (today 05A, and 08A, which says the clean film has no spoken "preview"), and `tools/film_settings.json` names no recording of the word (`preview_marker.file`), or the file is not there. Until the team records it the film maker plays a chime, so the message would not be true. |
| 2 | No such message, or a `--set` name that is not a per-buyer blank. |

Not in the pack, on purpose: an answer for a buyer abroad who asks for the
India price, and an answer for a family that asks for a memorial film. The
founders have not decided either. Refund messages in dollars are not written
either; write them before the card route is opened.

### Order tracker (tools/tracker.py)

One SQLite file, `orders/tracker.sqlite` (use `--db PATH` or the
`KIT_TRACKER_DB` environment variable for another file). It keeps **no names
and no phone numbers**. A lead is a number. Save the WhatsApp contact with that
number in its name ("Lead 7") to find the chat. All times are India time.
Leave out `--at` and the time is now.

The steps must happen in order: photos, preview, paid, delivered. A lead cannot
be marked paid before its preview was sent, because the offer says you pay only
after the preview.

A worked example with made-up rows:

```
python3 tools/tracker.py add-lead --source ad-meta1 --stranger yes --occasion anniversary --function-date 2027-01-20 --language hindi --seconds 60 --at "2027-01-05 11:00"
python3 tools/tracker.py photos 1 --at "2027-01-05 17:30" --minutes 10
python3 tools/tracker.py minutes 1 12 --step script-check --at "2027-01-06 09:00"
python3 tools/tracker.py minutes 1 4 --step name-check --at "2027-01-06 09:15"
python3 tools/tracker.py minutes 1 3 --step preview-watch --at "2027-01-06 09:35"
python3 tools/tracker.py edited 1 --script yes --film no --at "2027-01-06 09:36"
python3 tools/tracker.py preview 1 --at "2027-01-06 09:40" --tool-cost 12
python3 tools/tracker.py paid 1 --at "2027-01-06 13:05" --amount 999 --method upi-qr --promised "2027-01-07 13:00"
python3 tools/tracker.py delivered 1 --at "2027-01-07 11:20" --tool-cost 20
python3 tools/tracker.py change-round 1 --at "2027-01-07 18:00"
python3 tools/tracker.py change-request 1 --type name --text "the grandfather's name is said wrongly" --at "2027-01-07 18:05" --minutes 15
python3 tools/tracker.py change-request 1 --type "a different ending" --at "2027-01-07 18:10"
python3 tools/tracker.py note 1 --tag song --text "asked for a film song, was told we use licensed instrumental music only"
python3 tools/tracker.py ad-day 2027-01-05 --spend 1000 --clicks 70
python3 tools/tracker.py add-lead --source organic --stranger yes --occasion birthday --language bengali --at "2027-01-06 10:00"
python3 tools/tracker.py refund-asked 1 --reason not-happy --at "2027-01-08 10:00"
python3 tools/tracker.py refund-paid 1 --at "2027-01-08 12:00"
python3 tools/tracker.py cost 1 8
python3 tools/tracker.py list --open
python3 tools/tracker.py show 1
python3 tools/tracker.py report --as-of "2027-01-08 21:00"
python3 tools/tracker.py photos-deleted 1 --on 2027-02-01
python3 tools/tracker.py list --delete-due
```

In this made-up example the only buyer asks for money back, so the report
prints stop rule 2 as HIT. That is the rule as written (section 6).

**How to log minutes.** After each step of a film, add the minutes a person
spent on it. There are five steps:

| `--step` | What a person did |
|---|---|
| `intake` | Read the photos and the answers, filled the form, asked about gaps. |
| `script-check` | Read the script against the buyer's answers. |
| `name-check` | Listened to the names clip, fixed `say_as.json`. |
| `preview-watch` | Watched the preview to the end. |
| `changes` | Did what the buyer's change requests asked. |

```
python3 tools/tracker.py minutes 1 10 --step intake
python3 tools/tracker.py minutes 1 6 --step changes
python3 tools/tracker.py edited 1 --script yes --film no
```

`--minutes` on `photos` counts as `intake`, and on `change-round` and
`change-request` as `changes`. Minutes given without a step are kept and shown
as "not split". `edited` answers two questions for each film, once it is
known: did a person have to change the script's words (`--script yes`), and
did a person have to change the film by hand, such as the photo order, the
timing or the sound (`--film yes`)? Answer `no` when the software's work went
out as it was. A film with no answer is never counted as "not edited". Count
only a person's time, not the minutes the computer spends rendering.

**Rare events.** A card dispute is logged on the order. A payout the provider
holds back is logged with the day it began, and again when it is released.
Neither stores a name, a card number or a payment ID.

```
python3 tools/tracker.py card-dispute 1 --at "2027-01-09 10:00"
python3 tools/tracker.py payout-hold 2027-01-08
python3 tools/tracker.py payout-hold 2027-01-08 --released 2027-01-12
```

**Family, and people who did not buy.** Photos may come from a brother or
sister: link that person to the buyer's lead and do not add a lead. Someone
else in the family may pay: flag it, so the payment is matched to the right
lead. The founders' decision says the front person calls every person who saw
a preview and did not buy: log the result of each call, one of `talked`,
`declined` or `not-reached`, with the person's own words and no names or
numbers. `talked` needs the words. The event carries the tag `no-buy`.

```
python3 tools/tracker.py add-lead --source ad-meta1 --stranger yes --occasion retirement --language hindi --seconds 60 --at "2027-01-06 12:00"
python3 tools/tracker.py second-sender 3 --relation sister --at "2027-01-06 12:30"
python3 tools/tracker.py payer-other 3 --at "2027-01-06 12:35"
python3 tools/tracker.py photos 3 --at "2027-01-06 16:00"
python3 tools/tracker.py preview 3 --at "2027-01-07 09:30"
python3 tools/tracker.py nonbuyer-call 3 --result not-reached --at "2027-01-09 11:00"
python3 tools/tracker.py nonbuyer-call 3 --result talked --text "liked it, but the family wanted a film song" --at "2027-01-09 18:00"
```

The report counts the people who saw a preview and did not buy, the calls by
result, who has not been called yet, and prints what each person said.

Things to know:

- `--stranger yes` only if nobody on the team knows the person. This one answer
  decides whether an order counts.
- `paid` means money seen in the account. `--promised` is the delivery time
  written in the chat. It may not be later than payment plus 24 hours.
- `ad-day` sets the day's totals. Run it again to correct a day. Add
  `--market abroad` for the abroad stage's ads.
- `add-lead --market abroad` for a buyer who pays by card in dollars. `paid
  --amount` is then the rupees that reached the account. India is the default.
- `stage-start india DATE` and `stage-start abroad DATE` set day 0 of a stage.
  Day 14 follows. Nothing else sets it: not a lead, not a payment, not an ad
  day. Until India's is set, the report says the India stage has not started,
  and its day-14 rule prints NOT STARTED, never STOP. A date typed wrongly
  can be corrected until that day comes. From day 0 on the command refuses to
  change it: the decision says nobody moves these numbers after the test
  starts.
- A language other than Hindi or Hinglish is only counted ("asked for but not
  ready"). Send message 11 and take no order in it.
- `refund-asked --reason late` when the team missed the written time. The buyer
  does not have to ask.
- `note` is for the things the plan wants counted: `--tag song`,
  `late-relative`, `celebrity`, `led-wall`, `human-narrator`. Write the buyer's
  words without names or numbers. The tool refuses text that looks like a
  phone number.
- `change-request` logs one change the buyer asked for. There are four fixed
  types: `name`, `fact`, `photo`, `track`. For each, the tracker prints the
  step the tools take. Anything else given as `--type` (the second example
  above) is recorded as "outside the fixed types": no tool acts on it, the
  tracker prints no step, and the report counts it. A change can be logged
  from the moment the buyer has seen the preview.
- `delivered --free-sample` is only for a family the team knows.
- `python3 tools/tracker.py COMMAND --help` shows every option.

The report prints clicks, chats, leads with photos, previews sent, the
previews shown to strangers and how many of those paid, paid orders from
strangers, revenue, refunds asked and paid, ad spend per order, the share
delivered on time, function dates missed, the average human minutes per film
with the average for each step, the share of films a person had to edit,
languages asked for but not ready, change requests by type, the photos due for
deletion, and then each stop rule with its count and HIT or NOT HIT, each
stage's day-14 line, and one RESULT line (section 6). A film is counted in the
minutes and the edited share once its preview is made, whether or not it was
bought. Every number is counted from the rows. Nothing is estimated.

A data file made by an earlier version of the tracker opens as it is: the new
columns are added and every row is kept.

### Script writer (tools/script_writer.py)

AI is used here. The tool sends the order's facts to an AI writing service
(Claude, made by Anthropic), gets back a draft script, and then checks the
draft with its own rules. A person must still read every script against the
buyer's answers before it is sent.

Try it with no key. This uses a made-up family and a fixed reply written by
hand, and calls nothing:

```
python3 tools/script_writer.py --dry-run
python3 tools/script_writer.py --dry-run --sample retirement
```

For a real order, fill the form of `tools/next_step.py new`, or write
`orders/<lead number>/order.json` by hand from the chat
(format below), then:

```
python3 tools/script_writer.py orders/7/order.json --check
python3 tools/script_writer.py orders/7/order.json --save
python3 tools/script_writer.py orders/7/order.json --reply orders/7/corrected.json --save
```

- `--check` needs no key and sends nothing. It checks the file, applies the
  refusal rule, and prints exactly what would be sent.
- `--save` calls the service and writes `script.json` and `script.txt` next to
  the order file. Without `--save` the result is only printed.
- `--reply FILE` runs every check on a reply file in place of a call, for
  example after a person has corrected the script by hand. `script.json` works
  as FILE too. That keeps the script and checks it against the order as it is
  now: do it when a spelling, or a fact the script does not use, was changed.
- `--max-words N` changes the word limit for one run.

The key. The tool calls the service only when `ANTHROPIC_API_KEY` is set in
the environment. A person creates the key in the service's console. Never put
it in a file in this folder. This way keeps it out of the shell history too:

```
read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY
```

What is sent, and what is not. Sent: the occasion, language, film length, the
people (name, relation, what the family calls them, how they are addressed,
whether they have died), the order of names, the answers and the requests. Never sent: photos, phone numbers, the order
number. Nothing is sent unless the order file records the buyer's HAAN or YES
to the consent message (04A). The default model needs 30-day data retention on
the service's side; it is not offered with zero retention. A person must read
the service's current data terms and make sure the privacy page says the same
before a real family's answers are sent.

The hard rules, in the prompt and checked again by the tool:

- Use only facts from the order. Invent no events, places, dates or praise.
- Nothing about religion, caste or health unless the buyer wrote it.
- A person who has died never speaks or moves. If a line in `requests` asks
  for that, the tool refuses the order before anything is sent (exit code 3).
  Send message 12A. Write one request per line in `requests`.
- No film songs and no imitation of one. The narrator is not a relative.
- The form of address and the order of names. A script that uses the bare name
  of a person who has an `address`, never uses the address, or first names the
  people in `name_order` in another order is not ready. The draft goes back to
  the service once with the reason. The tool checks this itself; how often the
  service gets it right on the first try is not known, because the paid service
  has not been called.
- Word limits: 140 words for 60 seconds and 280 for 120 seconds. These are a
  starting point. Tune them in `tools/script_settings.json` once the real
  voice has been timed.

What comes out. A part FOR THE TEAM (status, word count, warnings, gaps to ask
the buyer about) and, only when the status is READY, a part FOR THE BUYER: an
AI-assisted line, the script, and the facts-used checklist listing every name,
place, year and relation in the script for the buyer to confirm. If the draft
breaks a rule, the tool asks the service once more with the problems listed.
If it still breaks a rule, nothing is marked ready.

Exit codes: `0` ready for a person to read, `2` the order file or command is
wrong, `3` refused, `4` a script came back but broke a rule, `5` the service
could not be used.

Settings (`tools/script_settings.json`): `word_limits`, `model`, `effort`,
`max_tokens`, `use_fallbacks`, `timeout_seconds`. If the service rejects the
request and names the `anthropic-beta` header or `fallbacks`, set
`use_fallbacks` to `false` and run again.

#### The order file

```
{
  "order_id": "7",
  "occasion": "anniversary",
  "language": "hinglish",
  "seconds": 60,
  "consent_reply": "HAAN",
  "people": [
    {"name": "[NAME AS WRITTEN IN THE SCRIPT]",
     "say_as": "[SAY-IT-LIKE-THIS SPELLING]",
     "relation": "Papa",
     "called": "Papa",
     "called_say_as": "",
     "address": "[HOW THE NARRATOR MUST NAME THEM]",
     "address_say_as": "",
     "deceased": false}
  ],
  "name_order": ["[NAMES FROM people, IN THE ORDER THE BUYER ASKED FOR]"],
  "answers": [{"question": "...", "answer": "..."}],
  "requests": ["one request per line, in the buyer's words"]
}
```

| Field | Rule |
|---|---|
| `order_id` | The tracker's lead number. Never sent to the service. |
| `occasion` | `anniversary`, `birthday`, `retirement` or `wedding`. |
| `language` | `hindi` or `hinglish`. For a Hindi film write the names in Devanagari. |
| `seconds` | `60` or `120`. |
| `consent_reply` | The buyer's answer to message 04A: `HAAN` or `YES`. Required. |
| `people[].name` | As it should be written in the script. |
| `people[].say_as` | Say-it-like-this spelling, from the buyer's voice note (message 03). The voice step reads this. |
| `people[].relation` | Relation to the buyer. |
| `people[].called`, `called_say_as` | Optional: what the family calls them, and how to say it. |
| `people[].address`, `address_say_as` | Optional: the form of address the buyer asked for in message 03 ("Sharma ji", "Shri Ramesh Gupta ji", "Swargiya Dadaji"), and how to say it. |
| `people[].deceased` | Optional: `true` if the person has died. |
| `name_order` | Optional: names from `people`, in the order the buyer wants the family named. |
| `answers[]` | The question set (02A to 02D) and the buyer's answers, word for word. |
| `requests[]` | Anything else the buyer asked for. One request per line. |

Four made-up examples are in `made_up/order_files/`.

### Voice text (tools/voice_text.py)

AI is used here: the draft comes from the same AI writing service as the
script. It runs once the script is final, before the voice step.

A Hindi voice reads only Devanagari. It says Latin letters as English and
digits as long counting numbers, so a Hinglish script cannot be given to it as
it is. This tool writes the same words in Devanagari, with every number in the
words families use (1987 is "unnees sau sattaasi", not "one thousand nine
hundred"), and saves them in `orders/7/voice_text.json`. The buyer never sees
this text; they approve the script.

```
python3 tools/voice_text.py orders/7 --check
python3 tools/voice_text.py orders/7 --save
python3 tools/voice_text.py orders/7 --reply corrected.json --save
```

- `--check` shows what would be sent and calls nothing. What is sent: the
  script's lines, the names in it and the number words. Never the order number,
  photos or a phone number. Nothing is sent before the buyer's HAAN or YES.
- The tool checks every line: no Latin letters and no digits; every number,
  amount and clock time said with the right words (1.5 lakh is "dedh laakh",
  10:30 is "saadhe das"); every name spelled one way, and no two names alike;
  every word, name and number in its own place, nothing left out and nothing
  added. A draft that breaks a rule goes back once with the reason.
- It prints the script and the voice text side by side. **A person reads each
  pair aloud.** The word check compares rough sounds, so it helps the reader
  and does not replace one. Measured once on 31 December 2026, on eight made-up
  narrations written by an AI agent that had not seen the check: 2 of 3,536
  planted mistakes (a word dropped, added, replaced or moved) got past it. It
  also stopped 11 of 86 right lines and 2 of 53 right names, mostly on English
  words it did not know, so expect one or two such stops in each script. The
  words seen there have been added since.
- To correct a line, change the draft file (or put `lines` and `names` in a
  file of your own) and give it with `--reply`.
- The check can stop on a word that is right, most often an English word it
  does not know. After a person has compared the two aloud, the tool's own
  ready-made command allows it: a name as it is (`--allow Iyer`), any other
  word with its line number, once for each side (`--allow 3:WORD`). It counts
  for that line only, and what was allowed is printed and written in the file.
  A wrong number can only be corrected. If the word will come again, add it to
  `tools/voice_words.txt`.
- When the script changes, the voice step refuses the old voice text. Run this
  again: lines that did not change, and every name, stay as they were, with
  your corrections (`--fresh` starts from nothing). Only the changed lines are
  spoken again.
- The voice step runs the same checks on the file each time, so a slip made in
  it by hand is stopped. A draft that breaks a rule is saved apart, as
  `voice_text_draft.json`, and never takes the place of a ready one.

Exit codes: `0` ready for a person to read, `2` the order folder or the command
is wrong, `4` a rule is broken, `5` the AI service could not be used.

### Voice step (tools/voice.py)

AI is used here: the narrator is a computer voice. It is not a human narrator
and not a relative.

**No voice has been passed by listeners yet.** Until one has, every voice here
is a stand-in. Nothing made with a stand-in may be sent to a buyer, and every
file a stand-in makes has `STAND_IN_` at the front of its name:

| Provider | What it is |
|---|---|
| `local` | The first real candidate, and the default. Kokoro-82M, a free Hindi voice model that runs on the laptop and sends nothing anywhere. A STAND-IN until a person fills the three `voice_test_passed_` settings, and again if the voice or its speed is changed. Voices: `hf_alpha`, `hf_beta` (female), `hm_omega`, `hm_psi` (male). |
| `mac_say` | STAND-IN. The Mac's built-in `say` command with the Hindi voice Lekha. Offline, free. See the installed voices with `say -v "?"`. |
| `tone` | STAND-IN. A beep as long as the text. For tests, and for shells where `say` cannot make sound. Not a voice at all. |
| `http` | TEMPLATE for the service the team picks. It has never been run against a real service. Expect to edit it. A STAND-IN, like `local`, until listeners have passed its voice and a person writes that down. |

```
python3 tools/voice.py providers
python3 tools/voice.py names orders/7
python3 tools/voice.py narration orders/7 --checked-by "[TEAM MEMBER NAME]" --first 2
python3 tools/voice.py narration orders/7 --checked-by "[TEAM MEMBER NAME]"
python3 tools/voice.py cost orders/7
python3 tools/voice.py marker
```

- `providers` lists them all and says whether each can run on this computer.
- `names` makes the "names only" clip (`audio/names_only.m4a`): the narrator
  says each name in the script, with a pause between them. It is for the team:
  listen to every name before the preview is made. It is not sent. The buyer
  hears the names in the preview (message 06), before they pay.
- `narration` makes the narration one line at a time. The preview is the
  whole film, so the whole narration is needed before the buyer pays.
  `--first 2` makes only the first two lines: a cheap way to hear the voice on
  this script first. Run it again without `--first`; the two lines are not made
  or paid for again. The film maker refuses a narration that is not whole.
- `--checked-by` is asked for every time. It is the team member who read the
  script against the buyer's answers: type that person's own name in place of
  the square brackets (the tool refuses the brackets). No audio is made from
  a script nobody has read, or from a `script.json` that is not marked `ready`.
- `cost` shows what the voice has cost for this order.
- Add `--to-tracker` to `names` or `narration` to add the run's new cost to the
  lead's tool cost in the tracker. Without it the tool prints the tracker
  command to run.
- `marker` says the one word "preview" and saves it in `media/`, for
  `preview_marker.file` in `tools/film_settings.json`. A person listens first.
- `--provider tone` (or `local`, `mac_say`, `http`) picks a provider for one run.

Setting up the local voice, once: `tools/local_voice/setup.sh`. It needs Python
3.10 or newer and about 500 MB. It puts the model and its own Python packages in
`~/kit-voice` (or the folder in `KIT_VOICE_DIR`), outside this repo, and checks
the two model files against known sums. The model and its voices are under the
Apache 2.0 licence, and its page welcomes commercial use; it names no licence
for the sound itself and does not say whose recordings the Hindi voices were
trained on, so put that to the lawyer. One of its helper packages (espeak-ng) is
GPL 3.0; it is installed beside the kit and not copied into it. Its makers grade
the four Hindi voices C. On an 8 GB M1 laptop a line takes about one and a half
times as long to make as to say.

Which letters the voice reads. A provider with `"reads": "devanagari"` (`local`
and `http`) is given the voice text from the step above, never the script. If
there is none, or a Latin letter or a digit is left in it, the tool stops.

How names are said. The order file gives each name a say-it-like-this spelling
(`say_as`), written from the buyer's voice note. The voice is given that
spelling in place of the written name: "ra-MESH GUP-taa" goes to the voice as
"ramesh guptaa". A name in the script with no spelling stops the tool: ask the
buyer, do not guess. A family word such as Papa with no spelling is said as
written. If the buyer says a name still sounds wrong, write exactly what the
voice should be given in `orders/7/say_as.json` and run `names` again:

```
{"Ramesh Gupta": "रमेश गुप्ता", "Kiara": "कियारा"}
```

A voice that reads Devanagari cannot use "ra-MESH". It is given the name's
spelling in the voice text, or `say_as.json`, or a `say_as` that is itself in
Devanagari; the Latin spelling is then only for the person who listens to the
names clip against the buyer's voice note.

Only the changed names are made again. Everything else comes from the cache.

The cache and the cost log. Each spoken piece is stored once in
`orders/7/audio/cache/`. The same text in the same voice is never made or paid
for twice, so a change round costs only the changed lines. Every run adds one
row to `orders/voice_cost_log.csv`: time, order number, provider, pieces made,
pieces from the cache, characters sent, the rate and the cost. The log holds
no names and no script text, and it stays when the order's files are deleted.
The cost is characters sent times `cost_per_1000_chars_inr`. While that rate is
empty the log says the cost is not known. It never guesses a number.

When the local voice has passed the voice test: in the `local` block of
`tools/voice_settings.json`, write the name of the person who ran it in
`voice_test_passed_by`, and the voice and speed the listeners heard in
`voice_test_passed_voice` and `voice_test_passed_speed`. From then on its files
are no stand-ins. Another voice or speed is a stand-in again.

When an outside service is chosen instead. One person does this, once:

1. Put the service's name in `voice_service` in `config.js`. The privacy page
   shows it.
2. In the `http` block of `tools/voice_settings.json`: set `voice` to the id of
   a stock voice from the service's own list, list the same id in
   `stock_voices_confirmed` and write your name in `stock_voice_confirmed_by`
   (it confirms the voice is not a copy of any person's voice), set `body` and `reply_is` to match the service's documents,
   and set `cost_per_1000_chars_inr` from its price page. When listeners have
   passed this voice, write who ran the test in `voice_test_passed_by` and the
   voice in `voice_test_passed_voice`. Until then its files are stand-ins: a
   stock voice is not yet a voice that a family likes.
3. Set `provider` to `http`.
4. Give the address and the key in the shell, never in a file:

```
read -s VOICE_API_KEY && export VOICE_API_KEY
export VOICE_API_URL="[ADDRESS FROM THE SERVICE'S DOCUMENTS]"
```

5. Run one made-up order before the first real family. The template is a
   starting point: if the service needs more than one POST with a JSON body,
   edit `HttpTemplate` in `tools/voice.py` or add a provider beside it.

What is sent to an outside voice service: the script lines with the names in
them, and the voice's id. Never photos, phone numbers or the order number.
Nothing is sent unless `order.json` records the buyer's HAAN or YES. The other
three run on the laptop and send nothing anywhere.

Exit codes: `0` done, `2` the order's files or the command are wrong, `5` the
voice could not be used.

Settings (`tools/voice_settings.json`): `provider`, `min_words_per_line`,
`pause_between_lines_seconds`, `pause_between_names_seconds`, and one block per
provider with `stand_in`, `voice`, `reads` (`as_written` or `devanagari`),
`say_as_style` (`plain`, `spaced` or `as_written`) and
`cost_per_1000_chars_inr`. `local` also has `speed`, `threads` and `folder`.

### Voice test pack (tools/voice_test_pack.py)

AI is used here: every clip is a computer voice. The tool makes what day 2 of
the runbook needs: a Hindi script, a Hinglish script and eight names, said by
two or three voices, all at the same loudness, under the codes K, M and T.

```
python3 tools/voice_test_pack.py --check
python3 tools/voice_test_pack.py --voices local:hf_alpha,local:hf_beta,local:hm_omega
```

The pack goes to `orders/voice_test_round_1/`, which git ignores: nine clips,
`play_sheet.txt` (who hears which code first), `score_sheet.csv` with one row
for each listener, voice and language, and `key/`. The person who runs the
sessions does not open `key/` before all the sheets are in. The tool never
writes over a pack. An outside service can be a candidate too:
`http:ITS_VOICE_ID`, once its settings are filled.

Exit codes: `0` done, `2` the scripts or the command are wrong, `5` a voice
could not be used.

### Voice test run (tools/voice_test_run.py)

The tool uses no AI itself. What it plays is a computer voice, and an AI
assistant drafted the texts on both pages.

```
python3 tools/voice_test_run.py reader
python3 tools/voice_test_run.py reader-back answer.json
python3 tools/voice_test_run.py session
python3 tools/voice_test_run.py result
python3 tools/voice_test_run.py result --open-key
```

1. `reader` makes `orders/voice_test_reader.html`. Send it to a native Hindi
   speaker. They correct the two scripts, the names and the card, sign with
   their initials (the file is public), and send back a short text.
2. `reader-back` puts that text into `docs/stage0/voice_test_scripts.json`,
   after the same checks the pack tool makes. A line changed in one place only
   is refused, and nothing is written. If a word the voice says has changed,
   the clips must be made again. Do not paste a long answer into the terminal.
   Name the file, or on a Mac copy the message and run `pbpaste | python3
   tools/voice_test_run.py reader-back -`.
3. `session` makes `session.html` in the pack's folder, with all nine clips
   inside it. The person who runs the test opens it in Chrome on a phone. It
   shows the card line to read, plays the clips in the listener's own order,
   stops after each name, asks for what is missing and saves the sheet as
   `L1_scores.csv`. It is refused until the texts are signed; `--practice`
   makes a page to rehearse with, and its rows never count. Whoever runs the
   real sessions should not rehearse on it: they must not know the voices.
   An answer that is none of the three choices is saved as `hedged`: it is
   neither a reject nor a "happy".
4. Put the three files in the pack's folder. `result` checks them against the
   protocol (these very clips, three people, Hindi first, one 55 or over, the
   right order, a runner who did not know the codes) and applies the founders'
   rule. Capitals, spaces and numbers that a spreadsheet changed are put right;
   anything else that is wrong is named, row by row.
   `--open-key` then says which voice each code is, and writes
   `all_sheets.csv`. Without three whole sheets the key stays closed.

Both pages hold no address to send to, and the browser is told to block one.
What is typed stays on that phone until it is erased there. The two pages were
tried in Chrome at phone size; nobody has yet run a real session with them.

Exit codes: `0` done, `2` a file or the command is wrong, `4` the sheets are not
complete, `5` the sound of a clip could not be read.

### Film maker (tools/film.py)

AI is used in every film: the script was drafted by AI and the narrator is a
computer voice. The film maker puts a small "AI-assisted" line on screen for
the whole film and on the end card. It calls no AI service itself, and it sends
nothing anywhere.

It reads one order's folder and works out **one timeline**: which photo is on
screen when, where the narration starts, where the music fades, where the
buyer's own voice message goes, and the end card. Then it renders that timeline
two ways **with the same code**. Only a block of numbers differs:

| | `preview` | `final` |
|---|---|---|
| When | Before payment. The buyer sees the whole film. | After payment. Refused for a lead the tracker does not show as paid. |
| Picture | 640x360, low bitrate | 1920x1080 (Full HD) |
| Sound | mono | stereo |
| PREVIEW band | Two see-through bands that keep moving down and across the frame for the whole length | none |
| Sound marker | A soft two-note tone about every 20 seconds, placed in a pause between two narration lines | none |
| "AI-assisted" line | on screen throughout, drawn above the band | on screen throughout |
| End card | yes | yes |

```
python3 tools/film.py check
python3 tools/film.py plan orders/7
python3 tools/film.py preview orders/7
python3 tools/film.py final orders/7
python3 tools/film.py final orders/sample-anniversary --sample
python3 tools/film.py timing
```

- `check` says whether this computer's ffmpeg has what the film maker needs.
- `plan` prints the timeline and every warning, and makes no film.
- `preview` makes `renders/7/preview_360p.mp4`. **Watch it once to the end
  before it goes to the buyer:** faces, names, facts.
- `final` makes `renders/7/film_1080p.mp4`. Send it only after the money is in
  the account. If a photo, the script, the voice or the music changed since
  the last preview, the tool says so.
- **`final` is refused for a lead the tracker does not show as paid.** The
  order's number is the tracker's lead number. Before it renders anything, the
  tool looks that lead up in the tracker (`orders/tracker.sqlite`; another
  file with `--db PATH` or `KIT_TRACKER_DB`). It only reads; it changes nothing
  there.

  | The tracker shows | `final` |
  |---|---|
  | the lead, marked `paid` | made |
  | the lead, a family the team knows (`--stranger no`), not paid | made, with a note saying why |
  | the lead, a stranger, not paid | refused: "the tracker does not show lead 7 as paid". `--sample` does not change this. |
  | no such lead, or no tracker file | refused, unless `--sample` is given |

  `--sample` is for a film made from the team's own or made-up material that
  is nobody's order (a folder such as `orders/sample-anniversary`). The reason
  a clean film was allowed (`paid`, `known` or `sample`) is written in
  `renders.json`. A refusal exits with code 2 and makes no file.
- `timing` makes a made-up 60-second film both ways, prints how long each
  took, and deletes everything it made.
- `--threads N` and `--out-dir FOLDER` are there for `preview` and `final`;
  `--db PATH` and `--sample` for `final` only.

What the film maker needs in the order's folder:

```
orders/7/script.json      from the script writer, marked ready
orders/7/audio/           from the voice step: the WHOLE narration (no --first)
orders/7/photos/          the buyer's photos (.jpg, .jpeg, .png, .webp), shown in file-name order
orders/7/film.json        optional, written by hand
```

`film.json`:

```
{
  "photos": ["03.jpg", "01.jpg", "02.jpg"],
  "music": "media/music/1.mp3",
  "music_licence_checked_by": "[TEAM MEMBER NAME]",
  "voice_message": "voice_message.m4a",
  "voice_message_photo": "12.jpg",
  "end_card_png": "end_card_hi.png"
}
```

| Field | Rule |
|---|---|
| `photos` | Optional. The order to show the photos in. Left out: every picture in `photos/`, by name (2 before 10). |
| `music` | The track, as a path inside the order's folder or from the kit's folder. Empty or left out: narration only. |
| `music_licence_checked_by` | Required with `music`. The team member who read the licence. It confirms the track is an instrumental licensed for paid client films. **Never a film song.** |
| `voice_message` | Optional. The buyer's own recording. It plays after the narration, over a photo, before the end card. Nothing is done to it: no music under it, no change to its level. (In the preview the marker can still sound over it: only the narration's lines and names are kept clear.) |
| `voice_message_photo` | Optional. The photo shown while it plays. Left out: the last photo. |
| `end_card_png` | Optional. A ready end card picture, for example in Hindi. The "AI-assisted" line still sits on top of it. |

Any other field stops the tool. There is no moving-photo field and no paid
extra.

Things to know:

- **Photos stay still.** Each photo is shown whole, never cropped, with a slow
  pan or zoom. A tall photo gets a dark blur of itself at the sides.
- **Words on the film are pictures.** The ffmpeg on the build laptop has no
  text filter (`drawtext` is missing; `python3 tools/film.py check` reports
  it). The band, the "AI-assisted" line and the end card are PNG pictures drawn
  by `tools/kitpng.py` in block capitals and laid over the film. The block
  letters are Latin only. The end card says "AI-ASSISTED FILM" and "MADE BY"
  with the working name from `config.js`, plus the site address once it is
  filled. For Hindi words, supply `end_card_png`.
- **The sound marker is a tone, not a spoken word.** The founders asked for a
  soft spoken "preview". No voice is chosen yet, so the tool ships a soft tone.
  To use a recording of the word, put its path in `preview_marker.file` in the
  settings. Until then every preview the tool makes says so in its output: the
  page and message 05A promise a spoken word, so a preview with the tone is not
  for a buyer.
- **The sound marker sits in the pauses, and never over a name.** A marker is
  wanted about every 20 seconds (`first_at_seconds`, then every
  `interval_seconds`). For each of those points that falls inside the
  narration, the tool takes the nearest pause between two narration lines and
  centres the marker in it; the silence just before the first line and just
  after the last count as well. A marker never starts inside a line. The
  shipped tone is 0.6 seconds long and the voice step's pause between lines is
  0.35 seconds, so the marker covers about an eighth of a second of the end of
  one line and of the start of the next. A pause is therefore **not used** when
  a name from the order (a person's name, what the family calls them, or the
  form the script uses) could lie under that edge: the tool estimates where
  each name is said from its place in the line's text and keeps a quarter of a
  second clear around it. Then it takes the next nearest pause. `plan` prints
  every marker's time and place.
  - This is an estimate, because the film maker has no timing for single
    words. A name the order does not list is not known to the tool. **The
    person who watches the preview to the end is the check.**
  - If no pause near a point is clear of a name, that stretch has no sound
    marker and the tool says so in a warning. The moving PREVIEW band is still
    on every frame.
  - A marker sound much longer than the pause covers more of both lines; the
    tool warns ("Use a shorter marker sound"). To keep the marker wholly in
    silence, record a marker shorter than the pause, or raise
    `pause_between_lines_seconds` in the voice settings and make the narration
    again.
- **A stand-in voice marks the film.** If the narration was made with a
  stand-in voice, both files get `STAND_IN_` at the front of their names and
  the tool prints a warning. Such a film is for testing only.
- **The preview cannot be un-marked by a setting.** The tool refuses settings
  that take the band or the marker off the preview, put either on the final
  film, make the preview larger than 640x360, or remove the AI line.
- Each render is logged in `renders/7/renders.json` with its time, length,
  size and timeline id. No names.

Settings (`tools/film_settings.json`), all in this one file: `renders` (size,
frames a second, bitrate or quality, sound, file name for each of the two),
`preview_band` (`band_opacity`, `text_opacity`, `height_share`, `bands`,
`seconds_to_cross_frame`), `preview_marker` (`interval_seconds`,
`first_at_seconds`, `tone_level`, `file`), `ai_line`, `end_card`, the pauses
at the start and end, `fade_seconds`, `zoom_most`, `music_level` and `threads`.

Measured on the build laptop (8 GB of memory) on 31 December 2026 with
`python3 tools/film.py timing`: a made-up 60-second film from 12 generated
pictures took about 6 seconds as a preview (1.8 MB) and about 47 seconds as
the final film (7.3 MB), with ffmpeg using at most about 420 MB of memory.
That was with the laptop doing nothing else. Measured again the same day
while other programs were running: 9 to 20 seconds for the preview and 72 to
98 seconds for the final film. A made-up 2-minute film (`--seconds 120`)
took 15 seconds as a preview (3.7 MB) and 108 seconds as the final film
(13 MB). Real photos are busier than generated ones, so expect a real final
film to take longer and be larger. Measure again with real photos.

Exit codes: `0` done, `2` the order's files or the command are wrong, `5`
ffmpeg is missing or failed.

### Delete tools (tools/delete_media.py)

No AI is used here. The tool removes files from this computer and sends
nothing anywhere. **A dry run is the default:** without `--confirm` it only
looks and says what it would delete.

```
python3 tools/delete_media.py order 7
python3 tools/delete_media.py order 7 --confirm
python3 tools/delete_media.py unpaid
python3 tools/delete_media.py unpaid --confirm
```

- `order 7` is for one order, on request: a family asks, or a paid order has
  reached 30 days after delivery. It shows what is there (how many photos,
  audio files, films and text files, and their size). With `--confirm` it
  deletes them.
- `unpaid` lists the unpaid orders whose photos arrived 7 or more days ago,
  the orders that fall due in the next 2 days, and anything it will not touch.
  With `--confirm` it deletes the media of every order in the first list.
  **Run it every morning**, so that an order goes on its 7th day and not
  after it. This is the founders' rule: an unpaid buyer's photos are deleted
  within 7 days.

What is deleted: the order's whole folder (`orders/7/`: photos, the voice
step's audio, the buyer's own voice message, and the order's text files,
because the answers, the script and the name spellings hold names and family
facts too) and its films folder (`renders/7/`). The files are removed outright,
not moved to the Trash.

What is kept: the tracker's row (no name, no phone number),
`orders/voice_cost_log.csv` (order number and counts), and
`orders/deletion_log.txt`, which gains one line per deletion:

```
2027-01-12 order 7 deleted
```

The date and the order number. No name, no file name, no reason. After a
deletion the tool also marks the lead in the tracker (`photos-deleted`).

How "unpaid" is read. From the tracker: a stranger's lead with photos logged
and no payment. Days count from the date the photos were logged. The command
needs the tracker file and refuses to run without it. It does not touch:

- a paid order (30 days after delivery applies; use `order`);
- a family the team knows, such as a free sample film (listed; use `order`);
- a folder in `orders/` or `renders/` that matches no lead in the tracker
  (listed; look at it by hand);
- an unpaid lead that has files here but no photos date in the tracker. The
  7 days are counted from the day `photos` was logged, so files put in the
  folder without that step are never due. The tool prints LOOK AT THIS for
  each one, with the date of its oldest file: log `photos` with the true
  date, or delete it with `order`. **Log `photos` the day the photos come.**
- files of a lead the tracker already marks as deleted (LOOK AT THIS too);
- a lead with no files on this computer (listed; if the photos are only in
  the chat, delete them there and mark the tracker by hand).

What the tool cannot reach, so a person does it by hand after every deletion:

- the photos and films in the WhatsApp chat on the team's phone;
- any copy saved outside this kit's folders, and any backup of the laptop;
- a sample film on the web host (`media/samples/`), which has its own consent;
- a film that was made with `--out-dir` into some other folder.

Options: `--orders-dir FOLDER`, `--db FILE` (the tracker file) and
`--today 2027-01-12` (for a dry run of another day).

Exit codes: `0` done, or a dry run that only looked; `2` the order number or
the command is wrong, nothing deleted; `5` something could not be deleted, and
the message says what is still there.

### Page check (tools/check_pages.py)

The check has two modes. It reads files and prints. It never publishes, sends
or changes anything, and it uses no AI and no network.

**Everyday mode.** The tests and CI run it on every push.

```
python3 tools/check_pages.py
```

It reads every `.html` page, every `.js` file except `config.js`, the message
pack and the ad drafts, and fails (exit code 1) if it finds any of these:

| Rule | What fails |
|---|---|
| reviews | A testimonial or review section: an id or class that names reviews, testimonials, ratings or stars; a heading, FAQ question, link or button that names them; a `<blockquote>`, `<q>` or `<cite>`; star symbols or a score such as 4.8/5; a sentence that claims customer reviews; schema.org review markup; a file loaded from a review-widget service. A section hidden in an HTML comment fails too. |
| structure | An offer page (`index.html`, `abroad.html`) lost a part it must have: one of its sections; the sample block as the first thing in the page body, shipped hidden; exactly one WhatsApp button; no form, no typed-in video, no file loaded from outside; only config keys that exist in `config.js`. |
| honesty | A page that never says "AI-assisted"; a page, message or ad that counts customers or films, offers a moving photo or a paid extra, or pushes the buyer with a deadline or "only N left". |
| first-plan | A phrase of the first plan: $29 or $39, the 15-second clip, face movement, a payment provider's name, "6 tracks", the extra delivery files, the names recording, free rounds of changes, UPI for buyers abroad. |
| delete-period | A text states a delete period that is not the one in `config.js` (30 days for a buyer who did not pay was the first plan's), or does not say which buyers it is for, or does not say that the unpaid period counts from the day the photos arrive. |
| lock | One of the two locks is weakened (see "Abroad page (abroad.html) and the two locks"). |

The first-plan and delete-period rules read everything a buyer could read:
the two offer pages, the six policy pages, the message pack and the ad drafts.

The review rules allow the honest lines the pages carry today ("We have no
customer reviews yet."), the DRAFT line, the word "preview", and "review" used
as a verb in an ordinary sentence. A heading may not use the word for anything
but the honest line: reword it. The Hinglish and Hindi patterns are a best
effort and a native speaker should extend them.

**Publish mode.** A person runs it before anything goes in front of a buyer.

```
python3 tools/check_pages.py --publish
python3 tools/check_pages.py --publish abroad
```

The first line is for India: the India page, the policy pages, the India
messages and the India ads. The second is for buyers abroad, and it is refused
(exit code 1, "REFUSED") while `card_route_live` is false. Publish mode checks
everything the everyday mode checks, and it also fails if:

| Rule | What fails |
|---|---|
| blank | A square-bracket blank is visible: a `config.js` value that is still a `[PLACEHOLDER]` and shows on a page or in a message, or a blank typed into the text. Blanks filled per buyer in the chat, such as `[BUYER NAME]`, are not counted. |
| team-note | A note that starts `TEAM:` is visible. Fill or confirm what it asks, then delete the note. Also: a policy page still carries its block "For the lawyer and the team (remove before launch)". Delete the whole block. |
| samples | The sample list in `config.js` is empty (a sample counts only with a `page_consent_date`), or it lists a file that is not there. |
| files | `founder_photo` or a track in `music_tracks` names a file that is not there. |
| music | The offer page says the film has music the team holds a licence for, but `music_tracks` lists no track. The check cannot read a licence: a person does that before listing a track. |
| delete-period | The page, the policy pages and the messages do not all state the two delete periods of `config.js` (`unpaid_delete_days`, `paid_delete_days`): one of the three places leaves one out, so the three cannot be said to agree. (A period that is stated wrongly already fails the everyday mode.) |
| marker | A text says a voice says "preview" in the preview film, but `tools/film_settings.json` names no marker recording (`preview_marker.file`), or the file it names is not there. Without a recording the preview plays a chime, and the page would be wrong. |
| native-speaker | `hinglish_checked_by` is empty: nobody on the team has read the Hindi and Hinglish text that AI wrote. |
| draft | A policy page still carries its DRAFT line: no lawyer has signed it off. |
| button | The WhatsApp number is not set, so the button is off. |

Today the kit is, on purpose, not ready: publish mode exits with code 1 and
lists what only people can do (section 4). When it prints "READY", that means
only that this tool found nothing. It does not replace the lawyer, the native
speaker or a person reading the page on a phone.

Other use: `python3 tools/check_pages.py index.html` checks named files with
the review rules only. `python3 tools/check_pages.py --help` lists every rule.
Exit codes: 0 nothing found, 1 something found or refused, 2 nothing to check
or a wrong option.

If real buyers have written real reviews and the team decides to show them,
change this check on purpose, in a commit that says so. Never work around it,
and never write a review yourselves.

### Tests and CI

```
python3 -m unittest discover -s tests -v
```

The tests use only the standard library and never touch the network. One test
needs a working `node` to run the page's source-tag script and is skipped when
there is none. The sound tests need `ffmpeg`; on a computer without it they are
skipped and say so. The film tests make their own small pictures and a tone,
render about 5 seconds at 320x180 with two ffmpeg threads, check the result
with ffprobe and by reading frames and sound, and delete what they made. One
test tries the Mac's `say` command. Where `say` cannot
make sound (Linux, or a sandboxed shell on a Mac) it prints "VOICE TEST
SKIPPED" and the other tests use a generated tone in its place.
`.github/workflows/ci.yml` runs on every push and pull request. It installs
ffmpeg, runs `python3 tools/film.py check` to see that the runner's ffmpeg has
what the film maker needs, runs the page check, and then runs every test with
`KIT_REQUIRE_FFMPEG` set, so that the voice and film tests fail there instead
of being skipped. It also names every test file: a new test file must be added
to that list, and a test fails until it is. Run the page check and the tests
before every commit.


## 9. One order, from first message to deleted photos

1. A chat arrives. Read the tag at the end of the first message. Log it:
   `add-lead`. Reply with message 01, then 02 and the question set (02A to
   02D), 03 (say each name) and 04A (consent).
2. If the language asked for is not Hindi or Hinglish: message 11. If the date
   is too close for the team to be sure: message 12D, at once, before any
   photos are sent. If photos will come from a brother or sister: message 18. If the buyer wants
   a late relative to speak, a film song or a celebrity: 12A, 12B, 12C, and a
   `note` with the tag.
3. Photos, answers and the HAAN or YES are all in: `photos`. The tracker
   prints the preview time the offer promises. Write it in the chat with
   message 05A.
4. `python3 tools/next_step.py new --lead <lead>` lays out the form
   `orders/<lead>/form.txt`. Fill it from the chat. `python3
   tools/next_step.py <lead>` then writes `order.json` from it, and says what
   is next at every step. Run the script writer. Read the script
   against the answers. Ask the buyer about every gap. Log the minutes:
   `minutes <lead> N --step intake` and `--step script-check`.
5. Run the voice step: `names`, then the whole `narration`. Listen to the
   names. Put the photos in `orders/<lead>/photos/`, write `film.json`, and
   make the preview: `python3 tools/film.py preview orders/<lead>`. It is the
   whole film, small and marked. Watch it once to the end. Send the preview
   with message 06: `preview`. (The names clip is for the team to listen to.
   The buyer hears the names in the preview.) If the buyer
   corrects a name, fix it in `say_as.json`, and make the names clip, the
   narration and the preview again. Log `minutes` for `name-check` and
   `preview-watch`, and answer `edited <lead> --script yes|no --film yes|no`.
6. The buyer likes it: message 07A (if someone else in the family will pay,
   message 19 first). When the money is in the account: `paid`.
   Write the delivery time in the chat with message 05B.
7. Make the clean film from the same timeline:
   `python3 tools/film.py final orders/<lead>`. Watch it to the end. Send it
   with message 08A, as a document: `delivered`. Log `minutes` (the step is
   `preview-watch` for watching the film) and `cost`.
8. Changes asked: message 09A or 09B, `change-round`, and one
   `change-request` for each change with its type (`name`, `fact`, `photo` or
   `track`), with `--minutes` for the time it took. Follow the step the
   tracker prints, then make the preview or the film again. A request of any other kind is logged the same way and is
   recorded as outside the fixed types; nothing is changed for it.
9. Money back asked, or the film was late: message 10A or 10B, `refund-asked`,
   pay it the same day, `refund-paid`.
10. No payment within 7 days of the photos: `python3 tools/delete_media.py
    unpaid --confirm` deletes the order's media (run it every morning).
    A paid order: within 30 days of delivery (the tracker prints the date),
    `python3 tools/delete_media.py order <lead> --confirm`. A family asks:
    the same command, at once. Each one marks the tracker and adds a line to
    the deletion log. Then delete the copies in the WhatsApp chat by hand,
    and only then tell the buyer: message 16A (did not buy) or 16B (bought).


## 10. Not built, on purpose

The dollar page for buyers abroad (stage 2) is built and locked: see "Abroad
page (abroad.html) and the two locks". No card checkout is built; the buyer
pays on the provider's own page, from a link sent in the chat.

The plan lists these as "do not build yet". None of them is in this kit:

- A self-serve app with upload, accounts and automatic checkout.
- Any regional language. The tracker only counts who asks.
- A WhatsApp bot, the WhatsApp Business API or a CRM.
- A separate international checkout.
- AI story films or any coded AI video generation.
- A poster maker, a teaser fee, a low-price status-video tier, a premium
  wedding tier, a human-narrator product.
- A referral payout system, coupons or subscriptions.
- Review widgets or a testimonials section.
- Never, at any stage: copying a person's voice, making a person who has died
  speak or move, celebrity faces or voices, or film songs without a licence.


**Asked for by the reader of the launch desk's work, and not built in this
version.** Each needs a person's decision first, or could not be tested here
without a paid service:

- A refusal to render a customer preview while no recording of the spoken
  word "preview" is set. Today the preview plays a soft tone, and the publish
  check fails any text that promises a spoken word.
- In the tracker: a label for "kept the preview", a count of languages and of
  films in memory of someone that were asked for, a line for the abroad
  stage's extra round, and a check of the Rs 65,000 cap.
- In the delete tool: the checklist for what it cannot reach (the chat on the
  phone, backups).
- A check that a sample or an ad carries the right consent tick beyond the
  dates in `config.js`.
- A preflight for the voice service's settings.
- A check of the clean film's size against WhatsApp's document limit beyond
  the note the film maker prints.
- Answers in the message pack for the India price asked from abroad and for a
  film in memory of someone; refund replies in dollars.


## 11. For the next engineer (voice and video tools)

The voice step and the film maker are built. The film maker follows the
founders' decision of 31 December 2026, which replaced items 8 and 9 of the
older plan: the preview is the whole film, there is one Full HD file, and
there is no moving-photo option, no status cut and no separate WhatsApp copy.
What exists and what you can rely on:

**Layout.** Tools go in `tools/` as single Python files using only the standard
library and the ffmpeg already on the laptop. Tests go in `tests/` as
`test_*.py`. `tests/helpers.py` puts `tools/` on the import path and has
`ROOT`, `read`, `page_text`, `tags` and `html_pages`. Made-up inputs go in
`made_up/`.

**The ignore trap.** Git ignores every folder named `orders` or `renders`, at
any depth. That is on purpose, to protect families. It also means a test
fixture in a folder with one of those names is silently left out of the commit.
A test (`tests/test_repo_rules.py`) fails if that happens.

**One order's files.** Everything for one lead sits in two folders, and the
delete tool removes both:

```
orders/tracker.sqlite          tracker data
orders/voice_cost_log.csv      one row per voice run: order number and counts, no names
orders/<lead>/form.txt         the family's answers, filled in by a person
orders/<lead>/order.json       written from the form by next_step.py, or by hand (section 8)
orders/<lead>/script.json      written by script_writer.py --save
orders/<lead>/script.txt       the same, as text for people
orders/<lead>/voice_text.json  written by voice_text.py --save: each line and name as the voice gets it
orders/<lead>/voice_text_draft.json  a voice text that broke a rule, kept apart from the ready one
orders/<lead>/say_as.json      optional, by hand: what the voice is given for a name
orders/<lead>/audio/           voice step output: names clip, narration, narration.json
orders/<lead>/audio/cache/     one sound file per spoken piece
orders/<lead>/photos/          the buyer's photos, put there by hand
orders/<lead>/film.json        optional, by hand: photo order, music, voice message, end card
orders/<lead>/<voice message>  the buyer's own recording, if any, named in film.json
renders/<lead>/                preview_360p.mp4, film_1080p.mp4 and renders.json
orders/deletion_log.txt        written by delete_media.py: date and order number only
```

**`audio/narration.json`.** Written by the voice step and read by the film
maker through `voice.load_narration(order_dir)`, which refuses audio made from
an older script. It holds `stand_in` (true for a testing voice: do not make a
customer's film from it), `complete` (false after `--first N`), `lines` (each
with its text, its sound file and its length in seconds) and
`script_checked_by`. All working sound is WAV, mono, 16-bit, 48,000 Hz;
`tools/kitmedia.py` joins, measures and converts it and holds the one function
(`run`) through which every ffmpeg call goes, one at a time.

**The film maker's parts.** `film.build_timeline(order_dir, settings)` returns
the timeline as a plain dict (segments, narration, music, voice message, end
card, total length, warnings, id). `film.render(timeline, kind, settings,
out_path)` makes a file; `kind` is `preview` or `final` and picks a block of
numbers from the settings, nothing else. `film.band_rows` and
`film.marker_places(settings, timeline, marker_seconds)` give the band's place
and the marker's times with the same sums the render uses, so tests can check a
frame or a stretch of sound. `film.marker_times` gives the 20-second points the
marker is wanted near; `timeline["narration"]` carries `lines` (each line's
start, length and text), `pause` and `names` for the placing.
`film.final_allowed(order_id, db_path, sample)` is the paid check; `film.make`
calls it before it renders a final film.

**`script.json`.** Fields: `order_id`, `order_mark` (which state of the order the
script was written for), `occasion`, `language`, `seconds`,
`ai_assisted` (always true), `status` (`ready`, `refused` or `not_ready`),
`script`, `word_count`, `word_limit`, `names` (a list of `name`, `say_as`,
`called`, `called_say_as`, `address`, `address_say_as`, `in_script`), `facts`, `gaps`, `not_done`,
`problems`, `warnings`, `refusal_reason`, `source`, `model`, `calls`, `usage`,
`written_at`. Make audio only when `status` is `ready` and a person has read
the script. The voice step should speak `say_as` (and `called_say_as`) for each
name where `in_script` is true. A name in the script with an empty `say_as`
is listed in `gaps`: ask the buyer, do not guess.

**Config names.** Read names through `tools/kitconfig.py`, never by spelling
them. `voice_service` is shown on the pages, so fill it with the service really
used. `music_tracks` lists the licensed
tracks (`title`, `file`). `brand_name`, `whatsapp_digits` and `site_url` are
what the film's end card and its referral link need. The referral link is the
page address with `?ref=CODE`; the page turns it into the tag `ref-code`, and
the tracker counts such orders as coming from a delivered film's link.

**Tracker hooks.** `tracker.Tracker(path)` has `leads()`, `lead(id)`,
`add_minutes`, `add_cost` and `photos_deleted`. Log the voice cost per order
with `add_cost`. `list --delete-due` gives the leads past their delete-by date
(a stranger who has not paid: 7 days after the photos arrived; a paid order:
30 days after delivery; a family the team knows: 30 days), and
`photos-deleted` records the date. The delete tool calls `photos_deleted`
itself. The privacy draft promises a deletion log that holds the order number
and date only, and that is all `tools/delete_media.py` writes.

**Settings.** Per-tool settings sit next to the tool as JSON, like
`tools/script_settings.json`. Keys for outside services come from environment
variables only. `KIT_TRACKER_DB` points the tracker at another data file.

**Rules your tools must keep.** Every clip and film carries an AI-assisted line
on screen throughout. No film songs. No copied voices. A person who has died
never speaks or moves: photos of them stay still. Test only on made-up images,
at small size, and delete the outputs. The laptop has 8 GB of memory: run one
heavy process at a time and put temporary files under `$TMPDIR`. The repo
without media must stay under 100 MB; a test checks it.

**Words.** In this repo "samples" means the real sample films in `config.js`
and `media/samples/`. Test data is "made-up". Do not mix the two.


## 12. Known limits and open points

- **The AI service call has never been run for real.** It was written from the
  service's current developer notes and is tested only against a stand-in. Run
  one made-up order with a real key before the first real family. The prompts
  themselves were tried on 31 December 2026: a fresh AI agent on the same model
  was given exactly what the tool would send, once for each of five new made-up
  orders. All five scripts passed every check on the first try, and so did the
  voice text of three; the other two were stopped by a fault in the check (the
  Hindi word for February), now fixed. Five is a small number, and an agent is
  not the service itself.
- **The Hinglish and Hindi text has not been read by a native speaker.** That
  covers the page, the message pack, the script writer's fixed lines and the
  hand-written sample scripts.
- **The policy pages are drafts** and are not legal advice.
- **The refusal rule is a word list.** It reads the `requests` lines for a
  person marked as having died together with speaking or moving words. A
  request phrased another way reaches the AI service, whose prompt carries the
  same rule, and then a person. The person reading the script is the real
  check.
- **No voice has been chosen.** The local voice works and is a candidate; no
  listener has judged it. The `http` provider is a template that has never been
  run against a real service. The word limits and the cost per film are not
  settled until a voice is picked.
- **The voice text's word check compares rough sounds.** It cannot tell a long
  vowel from a short one where the script does not show it ("din" is a day or a
  poor man, "log" may come back as "laug"), it takes Patil and Patel for one
  name, and it does not know if a Hindi spelling is the natural one. The person
  who reads the pairs aloud is the real check.
- **The Mac's `say` command makes no sound inside a sandboxed shell.** It exits
  without an error and writes an empty file; the tool reports that. Run the
  voice step in a normal Terminal window.
- **Say-it-like-this spellings are a best effort.** How well a voice follows
  "ramesh guptaa" depends on the voice. That is why the buyer hears the names
  first, and why `say_as.json` lets the team give the voice any text.
- **The paid check on the clean film is a check of the tracker, not of the
  bank.** `film.py final` trusts the tracker's `paid` mark. A person looks at
  the account, then marks the payment. `--sample` and "a family the team
  knows" are doors a person opens on purpose; the reason is written in
  `renders.json`.
- **"Never over a name" is an estimate.** The film maker places the preview's
  sound marker in pauses between narration lines and skips a pause when a name
  the order lists could lie under the marker's edge. It has no timing for
  single words and does not know names the order does not list. Watching the
  preview to the end stays the real check.
- **The film maker has only seen made-up pictures.** It has not been run on a
  real family's photos or with a real voice. Watch the first real films with
  care: the pan and zoom should look smooth (raise `still_scale` in the
  settings if it shakes), sideways phone photos should be upright, and the
  narration should sit well above the music.
- **The preview's sound marker is a tone, not a spoken word**, until a person
  supplies a recording (`preview_marker.file`).
- **The block letters are Latin capitals only.** A Hindi end card must be
  supplied as a PNG. The "AI-assisted" line on the film is in English.
- **A preview can still be screen-recorded.** The band and the marker make it
  not worth keeping; they do not make copying impossible.
- **CI does not test the local voice itself.** The tests use a small fake
  program in its place, because the model is too large to fetch on every push.
- **Two leftovers of the first plan are still in the tools, and nothing a
  buyer reads mentions them.** The film maker can still place a buyer's own
  recording (`voice_message` in `film.json`); offer v3 does not sell it, so
  leave the field out. The tracker still knows the first plan's free rounds
  of changes (one for 60 seconds, two for 2 minutes) and says so when a film
  goes past them; the offer states no number, and the founders have not set
  one.
- **The stage 0 documents have not been used with anyone.** They were drafted
  by AI agents and corrected against the decision and the kit. The times in
  the runbook are estimates. No lawyer has read either consent document.
- **The tracker stores no names.** Finding a chat depends on saving the contact
  with the lead number.
- **Token use is printed, cost in rupees is not.** Log the tool cost by hand
  with `cost`.
- **The paid buyer's delete period is the earlier draft's number.** The
  decision gives 7 days for a buyer who does not buy and no period for a
  buyer who buys. The kit keeps 30 days from the day the clean film is sent
  (`paid_delete_days`) until the lawyer sets it. The decision also does not
  say when the 7 days start; the kit counts from the day the photos arrive.
- **A stage starts only when a person says so.** Run `stage-start india DATE`
  on the day the India ads begin. If nobody does, the India day-14 rule is
  never judged; the report says "The India stage has not started" every day
  until then.
- **Stop rule 2 has no smallest number of buyers.** One buyer asking for money
  back, out of one or two, prints HIT. The decision writes no minimum, so the
  tracker does not add one.
- **Minutes and the edited answer are what a person types.** Nothing measures
  them. A film with no minutes is left out of the average and the report says
  how many films the average is from.
- **The abroad stage's extra round is not counted by the tracker**, and the
  Rs 65,000 cap on the whole test is not checked by any tool.
