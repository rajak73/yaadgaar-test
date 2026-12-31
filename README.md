# Hand-test kit: family photo films, sold in WhatsApp chats

This folder is the kit for one two-week test, run by people. It is not an app.
The working name of the service is the `brand_name` value in `config.js`. It
is a working name only and has not been trademark-checked, so this file never
spells it. Change it in `config.js` and it changes everywhere.

Contents of this file:

1. What this kit is
2. What is in the folder
3. Rules that must stay true
4. Before the page goes live
5. The two-week hand test, day by day
6. Pass and kill numbers
7. Tasks only people can do
8. How to use each tool
9. One order, from first message to deleted photos
10. Not built, on purpose
11. For the next engineer (voice and video tools)
12. Known limits and open points


## 1. What this kit is

The test asks one question: will strangers pay for a short AI-assisted film
made from their family photos, with Hindi or Hinglish narration? For two weeks
the team makes every film by hand and sells it in WhatsApp chats. The tools
here only help people do that the same way every time:

| Part | What it does | AI used? |
|---|---|---|
| `index.html` + `config.js` | The offer page. Price first, one WhatsApp button, a source tag in the first message. | No |
| `policies/` | Six policy pages. All are drafts for a lawyer. | No |
| `whatsapp/message_pack.txt` + `tools/fill_pack.py` | Ready replies in Hinglish, Hindi and English, with the team's names filled in. Sends nothing. | No |
| `tools/tracker.py` | Counts every lead the same way and prints PASS, KILL or IN BETWEEN against the plan. | No |
| `tools/script_writer.py` | Drafts the narration script, a facts-used checklist and a list of gaps. | **Yes.** The draft comes from an AI writing service (Claude, made by Anthropic). A person reads every script. |
| `tools/voice.py` | Makes the "names only" clip and the narration, with a cache and a cost log. | **Yes.** The narrator is a computer voice. No voice service is chosen yet: the two voices shipped are stand-ins for testing. |
| `tools/film.py` | Builds one timeline from an order and renders it twice: the whole film as a small marked preview, and the clean Full HD film. | **Yes, in what it shows.** It joins the AI-drafted script's narration to the photos and puts an "AI-assisted" line on every frame. It calls no AI service itself. |
| `tools/delete_media.py` | Deletes one order's photos, audio and films on request, and the media of unpaid orders past 7 days. A dry run is the default. | No |
| `tools/check_pages.py` | Fails if a page carries a testimonial or review section. | No |

Every film is AI-assisted: the script is drafted by AI and the narrator's voice
will be an AI voice. Every page, every script sent to a buyer and every film
must say so.

Nothing in this kit sends a message, takes a payment or uploads a photo. People
do those things by hand.


## 2. What is in the folder

```
config.js                    the one config file: names, numbers, tracks, sample films
index.html                   offer page (static, inline CSS and plain JavaScript)
policies/                    about, contact, delivery, refund, terms, privacy (.html) + policy.js
docs/offer_v2.txt            the offer text the page was built from, for reference
whatsapp/message_pack.txt    29 ready replies, each in three languages
media/                       real photo, music and sample films go here; git ignores them
made_up/order_files/         four made-up families (one per occasion) for the dry run and tests
made_up/reply_files/         four fixed replies written by hand, for the dry run and tests
tools/kitconfig.py           reads config.js from Python
tools/fill_pack.py           shows a reply with names filled in
tools/tracker.py             order tracker and the day-14 report
tools/script_writer.py       script writer
tools/script_settings.json   word limits and model settings for the script writer
tools/voice.py               voice step: names-only clip, narration, cache, cost log
tools/voice_settings.json    which voice is used, pauses, cost per 1,000 characters
tools/kitmedia.py            shared sound and video helpers (runs ffmpeg, one at a time)
tools/film.py                film maker: one timeline, a marked preview and a clean final film
tools/film_settings.json     sizes, bitrates, the PREVIEW band and the sound marker, in one place
tools/kitpng.py              writes PNG pictures and block letters (this ffmpeg has no text filter)
tools/delete_media.py        delete tools: one order on request, and unpaid orders past 7 days
tools/check_pages.py         the testimonial and review check
tests/                       the tests (standard library, no network)
.github/workflows/ci.yml     runs the page check and the tests on every push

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

These come from the founder's plan. The tests and the CI check hold several of
them in place. Do not weaken a test to get around one.

- **Nothing false in front of a customer.** No invented number, review,
  testimonial, customer name, count of films or accuracy figure. Anywhere.
- **No testimonials, no review widgets, no star ratings.** The service has no
  customer reviews yet and the pages say so. `tools/check_pages.py` fails the
  build if such a section appears.
- **Sample films are real or absent.** `samples` in `config.js` ships empty.
  A film is listed only with the family's separate written consent to show it
  publicly, and the page prints the true count of that list.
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
put it live before all of this is true:

1. `config.js` holds the real name, photo, city, business name and WhatsApp
   Business number of the one person who fronts the service.
2. The working name has passed a trademark search and a web and Instagram
   search. If it is taken, change `brand_name`.
3. A lawyer has read the six policy pages, the consent messages (04A, 04B) and
   the AI label. Only then remove the DRAFT line and set `policy_date`.
4. A native Hindi speaker has read the Hinglish and Hindi text on the page and
   in the message pack. Write that person's name in `hinglish_checked_by`.
5. At least 3 real sample films are in `media/samples/` and in `samples`, each
   with a public-consent date.
6. Up to 6 licensed instrumental tracks are in `media/music/` and in
   `music_tracks`, and each licence covers paid films made for clients.
7. The payment account works: a Rs 1 payment and a refund have been tested.
8. A person has set the rupee amount for buyers abroad who pay by UPI. The plan
   gives $29 and $39 but no rupee amount (see the note on message 07B).


## 5. The two-week hand test, day by day

Dates are from the plan. Day 0 is 31 December 2026. Day 14 is 14 January 2027.

**Day 0 (31 December 2026)**
- People: free disk space on the laptop, get the SIM, start payment KYC, check
  the name, ask 3 to 5 known families for sample films, book the lawyer.

**Days 1 to 4 (1 to 4 January 2027): get ready**
- Pick the narrator voice and 6 tracks. Make 3 to 5 sample films for families
  the team knows. Time each one. Show them to the parents.
- The lawyer reads the consent text, the label and the policy pages.
- Log each sample film in the tracker as a lead with `--stranger no`, and mark
  it delivered with `--free-sample`. It never counts as an order, but its
  minutes tell you how long a film takes.
- Day 4: the page goes live with the true number of samples. Team members post
  once in their own groups. Friends and relatives may order. They do not count.
- Set the daily limit from the measured minutes per film. The plan starts at
  4 films and 8 previews a day.

**Days 5 to 14 (5 to 14 January 2027): sell**
- Meta click-to-WhatsApp ads, Rs 1,000 a day for 10 days. Rs 10,000 in total.
  Fixed. Do not add money.
- Every lead goes in the tracker the same day: source, stranger or not, each
  step, minutes of work. Enter each day's ad spend and clicks with `ad-day`.
- Every preview is promised in writing with a time (message 05A). Every film
  has a written delivery time (message 05B).
- Talk to every buyer and to every person who took a preview and did not pay.
- **Day 9 check**, after Rs 5,000 of ads: if fewer than 15 strangers have sent
  photos, pause for half a day and change the ad film or the first WhatsApp
  message once. Then spend the rest. This is the only change allowed mid-test.
  The report prints this check.
- **Day 14 evening**: print the report and decide.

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


## 6. Pass and kill numbers

These are the plan's numbers. The plan says: apply them exactly as written and
do not move them. The same numbers are constants at the top of
`tools/tracker.py`, and a test checks that this section and the tracker agree.

**PASS: 10 or more paid orders from strangers by the end of day 14
(14 January 2027).** Money received, not promised. A stranger is a buyer nobody
on the team knows personally. Three conditions go with it:

1. Ad spend stays at Rs 10,000, so ads cost Rs 1,000 or less per order.
2. No more than 2 of the first 10 buyers ask for their money back.
3. No family's function date is missed.

**KILL: 3 or fewer paid orders from strangers by the end of day 14, after the
full Rs 10,000 of ads has run.** Stop and spend nothing more. Also stop early
if, with at least 6 buyers, more than 1 in 3 asks for money back. Also stop if
two families' function dates are missed.

**IN BETWEEN: 4 to 9 orders** is neither pass nor kill. It allows one more
two-week round only, capped at Rs 15,000, changing one thing the data points
to. If that round does not reach 10, stop.

After a pass, the next gate is already fixed: by day 45, ad cost per order at
or under Rs 600, or at least 3 in 10 orders arriving without an ad. Only then
does a self-serve build start.

How the tracker reads the edges (choices made while building it; a person can
overrule the printout, the report only counts):

- The verdict is final only from day 14. Before that it prints NOT FINAL.
- A function date is missed when a paid film is delivered after the date, or is
  still undelivered once the date has passed. Families the team knows count
  here too. A delivery on the function day itself is flagged for a person to
  judge.
- 10 or more orders with a failed condition prints IN BETWEEN, with the reason.
- 3 or fewer orders before the full Rs 10,000 has run prints IN BETWEEN, not
  final, because the kill number is "after the full Rs 10,000 of ads".


## 7. Tasks only people can do

No tool here can do these, and no one should try to automate them.

- Free at least 5 GB of disk on the build laptop before any video work.
- Choose the one named person who fronts the service. Real name, photo and
  city on the page. A separate SIM with the WhatsApp Business app. Hours 9 am
  to 9 pm India time. Aim to reply within 1 hour.
- Check the working name: a trademark search and a web and Instagram search.
- Decide the business identity that shows on the payment page. Ask a chartered
  accountant which registration and tax rules apply, then write the true
  sentence in `tax_line_en` and `tax_line_hinglish`.
- Open the payment account and finish KYC. Make a UPI QR and a payment link.
  Test a Rs 1 payment and a refund.
- For buyers abroad: apply for foreign cards after domestic activation. Until
  it is approved, the page keeps its "not live yet" line. Set the rupee amount
  for UPI from abroad.
- Book one hour with a lawyer: the AI label (wording, size, position), the
  consent text (relatives in the photos, children, people who have died), the
  privacy, refund and terms drafts, whether the music licences cover paid
  client films, and what may be said about playing your own song.
- Recruit 3 to 5 families the team knows for free sample films. Written
  consent with two separate ticks: make the film, and show it publicly. Use
  their words on the page only if they agree in writing, and only after
  changing the page check on purpose (see section 8).
- Listen to candidate narrator voices and pick one. Have 3 Hindi speakers
  outside the team, one of them over 55, rate it. Test it on 20 common names.
  It must be a stock voice from the service's own list, never a copy of a
  person's voice. Then fill the `http` block in `tools/voice_settings.json`
  and `voice_service` in `config.js` (section 8, voice step).
- Pick 6 licensed instrumental tracks. Keep the licence receipts in one folder.
- Have a native Hindi speaker read every Hinglish and Hindi line: the page,
  the message pack, the fixed lines in the script writer.
- Read every script against the buyer's answers, and watch every film to the
  end, before it is sent. Check faces, names and facts.
- Run every chat by hand. Write the delivery date and time in the chat. Never
  ask for an OTP or PIN.
- Set up the Meta ad account and run the ads. Each ad shows a real consented
  sample film and states the price.
- Phone or voice-chat with every buyer and every person who took a preview and
  did not pay. Log exact words, without names. Aim for at least 15 talks.
- Pay any refund the same day it is asked for. Log it.
- Run the delete tool every morning (section 8). Then do what it cannot:
  delete the photos and films in the WhatsApp chat on the team's phone, and
  tell the family it is done.
- Create the AI service key, keep it out of every file, and read the service's
  data terms (section 8, script writer).
- Hold the decision meeting on day 14. Apply the pass and kill numbers exactly
  as written.


## 8. How to use each tool

Run every command from the top of this folder.

### config.js

One plain object. The browser and the Python tools both read it, so keep the
shape: `"key": value`, double quotes, no functions. A value in square brackets
means a person has not filled it yet. The keys:

| Key | What it is |
|---|---|
| `brand_name` | Working name. Not trademark-checked. |
| `founder_name` | The one real person who fronts the service. |
| `founder_photo` | Path to that person's real photo, for example `media/founder.jpg`. |
| `city` | City the team works from. |
| `business_name` | The name the buyer sees on the payment page. |
| `business_address` | Postal address for the Contact page. |
| `whatsapp_digits` | WhatsApp Business number, digits only, with country code, no plus sign. The button stays off until this is filled. |
| `whatsapp_display` | The same number as people read it. |
| `email` | Contact email. |
| `tax_line_en` | One true sentence about GST and bills, in English. |
| `tax_line_hinglish` | The same sentence in Hinglish. |
| `site_url` | The live address of the page. |
| `policy_date` | Date the lawyer-approved policies take effect. |
| `grievance_name` | Person who handles complaints and privacy requests. |
| `voice_service` | Name of the AI voice service the team chose. |
| `governing_law` | Law and courts line for the Terms. The lawyer fills it. |
| `hinglish_checked_by` | Name of the native speaker who read the Hinglish text. |
| `music_tracks` | Up to 6 licensed tracks: `{"title": "...", "file": "media/music/1.mp3"}`. |
| `samples` | Real sample films only: `{"title": "...", "video": "...", "poster": "...", "public_consent_date": "2027-01-03"}`. Ship it empty. |

From Python:

```
python3 tools/kitconfig.py
```

prints what is filled and what is still a placeholder. In code:
`from kitconfig import load_config, is_filled`.

### Offer page (index.html)

Open `index.html` in a browser. It is Hinglish first, with an English switch
(`?lang=en`). The WhatsApp button opens a chat with a prefilled first message
that ends in `(code: TAG)`. The tag comes from the page address:

| Page address | Tag in the message | Meaning |
|---|---|---|
| `?ref=K7Q2` | `ref-k7q2` | The link on a delivered film |
| `?src=ad-meta1` or `utm_medium=cpc` | `ad-meta1` | A paid ad |
| `?src=alumni-group` or `utm_source=...` | `organic-alumni-group` | A post, a group, a friend |
| nothing | `organic` | Came on their own |

Give each ad its own `?src=ad-NAME` link. Type the tag into the tracker as the
lead's `--source`. The sample-films section hides itself while `samples` is
empty. To host the page, copy `index.html`, `config.js`, `policies/` and the
`media/` files to any static host by hand.

### Policy pages (policies/)

Six static pages that take every name and number from `config.js`. Each starts
with the DRAFT line. They are a starting point for the lawyer and are not legal
advice. Do not link them from ads or the payment provider's form until the
lawyer has signed them off.

### WhatsApp message pack (tools/fill_pack.py)

`whatsapp/message_pack.txt` holds 29 replies (01 to 15, some with letters),
each in Hinglish, Hindi and English, with a note for the team on when to use
it. The tool fills in the team's names from `config.js` and prints the text to
copy. It sends nothing.

```
python3 tools/fill_pack.py --list
python3 tools/fill_pack.py --show 01 --lang hinglish --set "BUYER NAME=<their name>"
python3 tools/fill_pack.py --show 05A --lang hindi --set "DATE=6 January" --set "TIME=10"
python3 tools/fill_pack.py --show 07A --lang english --set "AMOUNT=999"
python3 tools/fill_pack.py --check
```

With `--show` and `--lang`, only the message goes to standard output, so on a
Mac `| pbcopy` puts it on the clipboard. The team note and any warning about
blanks still open go to standard error. If a blank is left, the tool says
NOT READY TO SEND. Edit the wording only in `message_pack.txt`, keep the three
languages saying the same thing, and run `--check` afterwards. Paste the
replies into the WhatsApp Business app's saved replies if that is easier.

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
python3 tools/tracker.py preview 1 --at "2027-01-06 09:40" --minutes 25 --tool-cost 12
python3 tools/tracker.py paid 1 --at "2027-01-06 13:05" --amount 999 --method upi-qr --promised "2027-01-07 13:00"
python3 tools/tracker.py delivered 1 --at "2027-01-07 11:20" --minutes 30 --tool-cost 20
python3 tools/tracker.py change-round 1 --at "2027-01-07 18:00" --minutes 15
python3 tools/tracker.py change-request 1 --type name --text "the grandfather's name is said wrongly" --at "2027-01-07 18:05"
python3 tools/tracker.py change-request 1 --type "a different ending" --at "2027-01-07 18:10"
python3 tools/tracker.py note 1 --tag song --text "asked for a film song, took the no-music version"
python3 tools/tracker.py ad-day 2027-01-05 --spend 1000 --clicks 70
python3 tools/tracker.py add-lead --source organic --stranger yes --occasion birthday --language bengali --at "2027-01-06 10:00"
python3 tools/tracker.py refund-asked 1 --reason not-happy --at "2027-01-08 10:00"
python3 tools/tracker.py refund-paid 1 --at "2027-01-08 12:00"
python3 tools/tracker.py minutes 1 5
python3 tools/tracker.py cost 1 8
python3 tools/tracker.py list --open
python3 tools/tracker.py show 1
python3 tools/tracker.py report --as-of "2027-01-08 21:00"
python3 tools/tracker.py photos-deleted 1 --on 2027-02-01
python3 tools/tracker.py list --delete-due
```

Things to know:

- `--stranger yes` only if nobody on the team knows the person. This one answer
  decides whether an order counts.
- `paid` means money seen in the account. `--promised` is the delivery time
  written in the chat. It may not be later than payment plus 24 hours.
- `ad-day` sets the day's totals. Run it again to correct a day.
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

The report prints clicks, chats, leads with photos, previews sent, paid orders
from strangers, revenue, refunds, ad spend per order, the share delivered on
time, median minutes per film, languages asked for but not ready, the photos
due for deletion, and then PASS, KILL or IN BETWEEN with the reasons. Every
number is counted from the rows. Nothing is estimated.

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

For a real order, write `orders/<lead number>/order.json` by hand from the chat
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
  example after a person has corrected the script by hand.
- `--max-words N` changes the word limit for one run.

The key. The tool calls the service only when `ANTHROPIC_API_KEY` is set in
the environment. A person creates the key in the service's console. Never put
it in a file in this folder. This way keeps it out of the shell history too:

```
read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY
```

What is sent, and what is not. Sent: the occasion, language, film length, the
people (name, relation, what the family calls them, whether they have died),
the answers and the requests. Never sent: photos, phone numbers, the order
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
     "deceased": false}
  ],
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
| `people[].deceased` | Optional: `true` if the person has died. |
| `answers[]` | The question set (02A to 02D) and the buyer's answers, word for word. |
| `requests[]` | Anything else the buyer asked for. One request per line. |

Four made-up examples are in `made_up/order_files/`.

### Voice step (tools/voice.py)

AI is used here: the narrator is a computer voice. It is not a human narrator
and not a relative.

**No voice service has been chosen yet.** Until a person picks one by ear and
reads its licence, the tool ships with two stand-ins for testing. Neither is
the voice customers will hear. Nothing made with a stand-in may be sent to a
buyer, and every file a stand-in makes has `STAND_IN_` at the front of its
name:

| Provider | What it is |
|---|---|
| `mac_say` | STAND-IN. The Mac's built-in `say` command with the Hindi voice Lekha. Offline, free. See the installed voices with `say -v "?"`. |
| `tone` | STAND-IN. A beep as long as the text. For tests, and for shells where `say` cannot make sound. Not a voice at all. |
| `http` | TEMPLATE for the service the team picks. It has never been run against a real service. Expect to edit it. |

```
python3 tools/voice.py providers
python3 tools/voice.py names orders/7
python3 tools/voice.py narration orders/7 --checked-by "[TEAM MEMBER NAME]" --first 2
python3 tools/voice.py narration orders/7 --checked-by "[TEAM MEMBER NAME]"
python3 tools/voice.py cost orders/7
```

- `providers` lists the three and says whether each can run on this computer.
- `names` makes the "names only" clip (`audio/names_only.m4a`): the narrator
  says each name in the script, with a pause between them. It goes to the buyer
  with message 06, so they hear the names before they pay.
- `narration` makes the narration one line at a time. The preview is the
  whole film, so the whole narration is needed before the buyer pays.
  `--first 2` makes only the first two lines: a cheap way to hear the voice on
  this script first. Run it again without `--first`; the two lines are not made
  or paid for again. The film maker refuses a narration that is not whole.
- `--checked-by` is asked for every time. It is the team member who read the
  script against the buyer's answers. No audio is made from a script nobody
  has read, or from a `script.json` that is not marked `ready`.
- `cost` shows what the voice has cost for this order.
- Add `--to-tracker` to `names` or `narration` to add the run's new cost to the
  lead's tool cost in the tracker. Without it the tool prints the tracker
  command to run.
- `--provider tone` (or `mac_say`, `http`) picks a provider for one run.

How names are said. The order file gives each name a say-it-like-this spelling
(`say_as`), written from the buyer's voice note. The voice is given that
spelling in place of the written name: "ra-MESH GUP-taa" goes to the voice as
"ramesh guptaa". A name in the script with no spelling stops the tool: ask the
buyer, do not guess. A family word such as Papa with no spelling is said as
written. If the buyer says a name still sounds wrong, write exactly what the
voice should be given in `orders/7/say_as.json` and run `names` again:

```
{"Ramesh Gupta": "ramesh gupta", "Kiara": "kiyaaraa"}
```

Only the changed names are made again. Everything else comes from the cache.

The cache and the cost log. Each spoken piece is stored once in
`orders/7/audio/cache/`. The same text in the same voice is never made or paid
for twice, so a change round costs only the changed lines. Every run adds one
row to `orders/voice_cost_log.csv`: time, order number, provider, pieces made,
pieces from the cache, characters sent, the rate and the cost. The log holds
no names and no script text, and it stays when the order's files are deleted.
The cost is characters sent times `cost_per_1000_chars_inr`. While that rate is
empty the log says the cost is not known. It never guesses a number.

When the service is chosen. One person does this, once:

1. Put the service's name in `voice_service` in `config.js`. The privacy page
   shows it.
2. In the `http` block of `tools/voice_settings.json`: set `voice` to the id of
   a stock voice from the service's own list, write your name in
   `stock_voice_confirmed_by` (it confirms the voice is not a copy of any
   person's voice), set `body` and `reply_is` to match the service's documents,
   and set `cost_per_1000_chars_inr` from its price page.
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
Nothing is sent unless `order.json` records the buyer's HAAN or YES. The
stand-ins run on the laptop and send nothing anywhere.

Exit codes: `0` done, `2` the order's files or the command are wrong, `5` the
voice could not be used.

Settings (`tools/voice_settings.json`): `provider`, `min_words_per_line`,
`pause_between_lines_seconds`, `pause_between_names_seconds`, and one block per
provider with `stand_in`, `voice`, `say_as_style` (`plain`, `spaced` or
`as_written`) and `cost_per_1000_chars_inr`.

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
| When | Before payment. The buyer sees the whole film. | After payment. |
| Picture | 640x360, low bitrate | 1920x1080 (Full HD) |
| Sound | mono | stereo |
| PREVIEW band | Two see-through bands that keep moving down and across the frame for the whole length | none |
| Sound marker | A soft two-note tone about every 20 seconds | none |
| "AI-assisted" line | on screen throughout | on screen throughout |
| End card | yes | yes |

```
python3 tools/film.py check
python3 tools/film.py plan orders/7
python3 tools/film.py preview orders/7
python3 tools/film.py final orders/7
python3 tools/film.py timing
```

- `check` says whether this computer's ffmpeg has what the film maker needs.
- `plan` prints the timeline and every warning, and makes no film.
- `preview` makes `renders/7/preview_360p.mp4`. **Watch it once to the end
  before it goes to the buyer:** faces, names, facts.
- `final` makes `renders/7/film_1080p.mp4`. Send it only after the money is in
  the account. If a photo, the script, the voice or the music changed since
  the last preview, the tool says so.
- `timing` makes a made-up 60-second film both ways, prints how long each
  took, and deletes everything it made.
- `--threads N` and `--out-dir FOLDER` are there for `preview` and `final`.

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
| `voice_message` | Optional. The buyer's own recording. It plays after the narration, over a photo, before the end card. Nothing is done to it: no music under it, no change to its level. (In the preview the marker tone still sounds over it.) |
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
  settings.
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
Real photos are busier than generated ones, so expect a real final film to
take longer and be larger. Measure again with real photos.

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
- a folder in `orders/` that matches no lead in the tracker (listed; look at
  it by hand);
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

```
python3 tools/check_pages.py
```

Reads every `.html` page and every `.js` file except `config.js`, and fails
(exit code 1) if it finds a testimonial or review section: an id or class that
names reviews, testimonials, ratings or stars; a heading, FAQ question, link or
button that names them; a `<blockquote>`, `<q>` or `<cite>`; star symbols or a
score such as 4.8/5; a sentence that claims customer reviews; schema.org review
markup; or a file loaded from a review-widget service. A section hidden in an
HTML comment fails too.

It allows the honest lines the pages carry today ("We have no customer reviews
yet."), the DRAFT line, the word "preview", and "review" used as a verb in an
ordinary sentence. A heading may not use the word at all: reword it.
`python3 tools/check_pages.py --help` lists every rule. The Hinglish and Hindi
patterns are a best effort and a native speaker should extend them.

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
`.github/workflows/ci.yml` installs ffmpeg, runs the page check and then the
tests on every push and pull request. Run both before every commit.


## 9. One order, from first message to deleted photos

1. A chat arrives. Read the tag at the end of the first message. Log it:
   `add-lead`. Reply with message 01, then 02 and the question set (02A to
   02D), 03 (say each name) and 04A (consent).
2. If the language asked for is not Hindi or Hinglish: message 11. If the date
   is too close or the day's limit is reached: message 12D. If the buyer wants
   a late relative to speak, a film song or a celebrity: 12A, 12B, 12C, and a
   `note` with the tag.
3. Photos, answers and the HAAN or YES are all in: `photos`. The tracker
   prints the preview time the offer promises. Write it in the chat with
   message 05A.
4. Write `orders/<lead>/order.json`. Run the script writer. Read the script
   against the answers. Ask the buyer about every gap.
5. Run the voice step: `names`, then the whole `narration`. Listen to the
   names. Put the photos in `orders/<lead>/photos/`, write `film.json`, and
   make the preview: `python3 tools/film.py preview orders/<lead>`. It is the
   whole film, small and marked. Watch it once to the end. Send the script,
   the names clip and the preview with message 06: `preview`. If the buyer
   corrects a name, fix it in `say_as.json`, and make the names clip, the
   narration and the preview again.
6. The buyer likes it: message 07A. When the money is in the account: `paid`.
   Write the delivery time in the chat with message 05B.
7. Make the clean film from the same timeline:
   `python3 tools/film.py final orders/<lead>`. Watch it to the end. Send it
   with message 08A (or 08B and 08C): `delivered`. Log `minutes` and `cost`.
8. Changes asked: message 09A or 09B, `change-round`, and one
   `change-request` for each change with its type (`name`, `fact`, `photo` or
   `track`). Follow the step the tracker prints, then make the preview or the
   film again. A request of any other kind is logged the same way and is
   recorded as outside the fixed types; nothing is changed for it.
9. Money back asked, or the film was late: message 10A or 10B, `refund-asked`,
   pay it the same day, `refund-paid`.
10. No payment within 7 days of the photos: `python3 tools/delete_media.py
    unpaid --confirm` deletes the order's media (run it every morning).
    A paid order: within 30 days of delivery (the tracker prints the date),
    `python3 tools/delete_media.py order <lead> --confirm`. A family asks:
    the same command, at once. Each one marks the tracker and adds a line to
    the deletion log. Then delete the copies in the WhatsApp chat by hand.


## 10. Not built, on purpose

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
orders/<lead>/order.json       written by hand (section 8)
orders/<lead>/script.json      written by script_writer.py --save
orders/<lead>/script.txt       the same, as text for people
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
`film.marker_times` give the band's place and the marker's times with the same
sums ffmpeg uses, so tests can check a frame or a stretch of sound.

**`script.json`.** Fields: `order_id`, `occasion`, `language`, `seconds`,
`ai_assisted` (always true), `status` (`ready`, `refused` or `not_ready`),
`script`, `word_count`, `word_limit`, `names` (a list of `name`, `say_as`,
`called`, `called_say_as`, `in_script`), `facts`, `gaps`, `not_done`,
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
  one made-up order with a real key before the first real family.
- **The Hinglish and Hindi text has not been read by a native speaker.** That
  covers the page, the message pack, the script writer's fixed lines and the
  hand-written sample scripts.
- **The policy pages are drafts** and are not legal advice.
- **The refusal rule is a word list.** It reads the `requests` lines for a
  person marked as having died together with speaking or moving words. A
  request phrased another way reaches the AI service, whose prompt carries the
  same rule, and then a person. The person reading the script is the real
  check.
- **No voice service has been chosen.** The two voices shipped are stand-ins
  for testing. The `http` provider is a template that has never been run
  against a real service. Timings, the word limits and the cost per film are
  unknown until a real voice is picked.
- **The Mac's `say` command makes no sound inside a sandboxed shell.** It exits
  without an error and writes an empty file; the tool reports that. Run the
  voice step in a normal Terminal window.
- **Say-it-like-this spellings are a best effort.** How well a voice follows
  "ramesh guptaa" depends on the voice. That is why the buyer hears the names
  first, and why `say_as.json` lets the team give the voice any text.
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
- **The CI workflow has not run on GitHub yet.** Nothing was pushed.
- **The tracker stores no names.** Finding a chat depends on saving the contact
  with the lead number.
- **Token use is printed, cost in rupees is not.** Log the tool cost by hand
  with `cost`.
- **No rupee price for buyers abroad** is in the plan. A person must set it.
