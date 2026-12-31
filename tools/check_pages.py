#!/usr/bin/env python3
"""Page check, in two modes. Standard library only. No AI is used. No network.

EVERYDAY MODE (the tests and CI run this on every push)
    python3 tools/check_pages.py
Reads every page, the message pack and the ad drafts, and fails if:
  reviews     a page carries a testimonial or review section (the rules are below);
  structure   an offer page lost a part it must have: its sections, the sample
              block above all other text and shipped hidden, the one WhatsApp
              button, no form, no outside file, only config keys that exist;
  honesty     a page does not say "AI-assisted"; a page, message or ad counts
              customers or films, offers a moving photo or a paid extra, or
              pushes with a deadline;
  first-plan  a phrase of the first plan is left: $29 or $39, the 15-second
              clip, face movement, a provider's name, "6 tracks", the extra
              delivery files, the names recording, free rounds of changes;
  delete-period  a text states a delete period that is not the one in
              config.js (30 days for a buyer who did not pay was the first
              plan's), or does not say which buyers it is for, or does not say
              the unpaid period counts from the day the photos arrive;
  lock        one of the two locks has been weakened (below).

PUBLISH MODE (a person runs this before anything goes in front of a buyer)
    python3 tools/check_pages.py --publish            the India page, the policies,
                                                      the India messages and ads
    python3 tools/check_pages.py --publish abroad     the same for buyers abroad;
                                                      REFUSED while card_route_live
                                                      is false in config.js
Everything the everyday mode checks, and it also fails if:
  blank          a square-bracket blank is visible: a config.js value that is
                 still a [PLACEHOLDER], or a blank typed into the text;
  team-note      a note that starts "TEAM:" is visible, or a policy page still
                 carries its block "For the lawyer and the team (remove before
                 launch)";
  samples        the sample list in config.js is empty, or lists a file that is
                 not there;
  files          config.js names the front person's photo or a music track,
                 and the file is not there;
  music          the offer page says the film has music we hold a licence for,
                 but config.js lists no track;
  delete-period  the page, the policies and the messages do not all state the
                 two delete periods of config.js: one of the three places
                 leaves one out, so the three do not agree;
  marker         a text says a voice says "preview" in the preview, but
                 tools/film_settings.json names no marker recording, so the
                 preview would play a chime;
  native-speaker hinglish_checked_by is empty: nobody has read the Hindi and
                 Hinglish that AI wrote;
  draft          a policy page still carries its DRAFT line: no lawyer has
                 signed it off;
  button         the WhatsApp number is not set, so the button is off.
Publish mode reads files and prints. It publishes nothing.

OTHER USE
    python3 tools/check_pages.py index.html   named files: the review rules only
    exit 0: nothing found.  exit 1: something found.  exit 2: no page to check.

THE TWO LOCKS (held in both modes)
  card_route_live            While this value in config.js is not true, everything
                             for buyers abroad stays shut. On a page, dollar prices
                             and card payment may appear only inside an element with
                             data-lock="card_route_live" that starts hidden; no other
                             page links to abroad.html; a message or an ad for buyers
                             abroad carries the line "LOCK: card_route_live".
  english_voice_checked_by   While this value is empty, no page, message or ad may
                             mention narration in English.

THE REVIEW RULES
The service is new. It has no customer reviews, and the team has promised
never to write any. A page that shows reviews, star ratings or quoted praise
would be a lie to a buyer.

WHAT IT READS
Every .html file, and every .js file except config.js (config.js holds the
values a person fills in). Folders that start with a dot, and the folders
orders, renders and __pycache__, are left out.

WHAT FAILS
  label       an id, class, name, data- value or #link that names reviews,
              testimonials, ratings or stars (id="reviews")
  heading     a heading, FAQ question, link, button, form label or aria-label
              that names them ("What our customers say")
  quote       <blockquote>, <q> or <cite>: quoted words set out on a page
  rating      star symbols, "4.8/5", "5 stars", "rated 4.8"
  claim       a sentence about customer reviews or testimonials that is not
              one of the honest lines below
  structured  schema.org Review or AggregateRating markup, also in JSON-LD
  widget      a file loaded from a review-widget service
  script      a script or style block that names them
A section inside an HTML comment fails too: delete it, do not hide it.

WHAT IS ALLOWED
  "We have no customer reviews yet."  /  "Abhi koi customer review nahi hai."
  "DRAFT: a lawyer must review this before it goes live"
  The word "preview", and "review" used as a verb in an ordinary sentence
  ("A person reviews every script").
  A heading must not use the word at all, even as a verb: reword it. The one
  exception is a heading that says the honest line ("Why are there no reviews?").

If real buyers have written real reviews and the team decides to show them,
change this rule on purpose, in a commit that says so. Do not work around it.
"""

import json
import os
import re
import sys
from html.parser import HTMLParser

import fill_pack
import kitconfig

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"orders", "renders", "__pycache__", "node_modules"}
CONFIG_FILE = "config.js"
PACK_FILE = os.path.join("whatsapp", "message_pack.txt")
ADS_FILE = os.path.join("docs", "ad_drafts.txt")
INDIA_PAGE = "index.html"
ABROAD_PAGE = "abroad.html"

# --- the two locks -------------------------------------------------------------
# LOCK 1: everything for buyers abroad (dollars, by card) stays shut until this
# config value is true. LOCK 2: no narration language but Hindi and Hinglish is
# mentioned anywhere until this config value names the person who checked the voice.
CARD_LOCK = "card_route_live"
ENGLISH_LOCK = "english_voice_checked_by"
# Every page is held to the card lock: the offer pages and the policy pages.
POLICY_SCRIPT = "policies/policy.js"
# A price abroad can be written "$49", "USD 49" or "49 dollars", and a card can be
# a "credit card" or a "debit card": each of these is held behind the lock. The bare
# word "card" is not, because every page speaks of the film's end card.
ABROAD_WORDS = re.compile(
    r"\$\s?\d|\bUSD\b|\bUS dollars?\b|\bdollars?\b|\bby card\b|\bcard payment\b|\bpayment card se\b"
    r"|\b(?:credit|debit) cards?\b|\bcard se\b|कार्ड से|क्रेडिट कार्ड|डेबिट कार्ड|डॉलर", re.I)
ENGLISH_WORDS = re.compile(r"\benglish\b|\bangre[zj]i\b|अंग्रेज़ी|अंग्रेजी|इंग्लिश|इंगलिश", re.I)
# "English" in these phrases explains the word Hinglish. It offers nothing.
ENGLISH_ALLOWED = [re.compile(p, re.I) for p in (
    r"Hindi with some English words",
    r"Hindi-English mili-juli",
    r"हिंदी-इंग्लिश मिली-जुली",
)]
AD_PARTS = ("PICTURE OR CLIP", "PRIMARY TEXT", "HEADLINE")
AD_MARKETS = ("INDIA", "ABROAD")
FILM_SETTINGS = os.path.join("tools", "film_settings.json")

# --- structure of the two offer pages ---------------------------------------------
PAGE_SECTIONS = ("headline", "ai", "price", "steps", "promise", "film", "who", "faq")
# page -> id prefixes of its language copies ("" for a page in one language)
OFFER_PAGES = {INDIA_PAGE: ("hi-", "en-"), ABROAD_PAGE: ("",)}
BANNED_TAGS = ("form", "textarea", "select", "button", "iframe", "object", "embed", "link")
MEDIA_TAGS = ("video", "audio", "img", "picture", "source")

# --- honesty ------------------------------------------------------------------------
AI_WORDS = "AI-assisted"
COUNT_PATTERN = re.compile(
    r"\d[\d,]*\+?\s*(?:happy\s+|khush\s+)?(?:families|customers|buyers|parivar\w*|grahak\w*|films? made|"
    r"filmein ban|orders? (?:done|delivered))", re.I)
MOVING_OR_EXTRA = [re.compile(p, re.I) for p in (
    r"face movement", r"moving[- ]photos?", r"moving clip", r"photos? (?:that|which) moves?",
    r"chehre mein movement", r"movement maang", r"animated? (?:photo|face)",
    r"add-?ons?\b", r"paid extras?", r"extra charge", r"\bupgrade",
)]
# The page's own promise that there is none is not an offer.
MOVING_OR_EXTRA_ALLOWED = [re.compile(p, re.I) for p in (
    r"no moving[- ]photos?", r"no paid extras?", r"no paid add-?ons?", r"no moving faces",
)]
PRESSURE = re.compile(r"\bhurry\b|offer ends|limited time|only \d+ (?:slots?|left)|last chance|jaldi kijiye", re.I)

# --- phrases of the first plan --------------------------------------------------------
FIRST_PLAN = [(re.compile(p, re.I), why) for p, why in (
    (r"\$\s?29\b|\$\s?39\b", "the first plan's prices abroad; the decision says $49 and $69"),
    (r"15[- ]second|15 sec\b|15 सेकंड", "the 15-second clip; the buyer now sees the whole film"),
    (r"face movement|chehre mein movement|moving[- ]photo", "face movement; photos stay still"),
    (r"razorpay", "a payment provider's name; the page says UPI and the name on the payment screen"),
    (r"\b6 (?:licensed )?(?:instrumental )?tracks\b|\b1 of 6\b|\b6 licensed dhun|6 लाइसेंस", "a count of 6 tracks"),
    (r"30[- ]second|vertical cut|status (?:video|cut)|plays with one tap|seedha chalne wala|स्टेटस वीडियो",
     "the extra delivery files; the buyer gets one clean film"),
    (r"names? recording|recording of the narrator saying|naamon ki recording|नामों की रिकॉर्डिंग",
     "the separate names recording; names are heard inside the whole-film preview"),
    (r"free rounds? of changes|round of changes|baar badlav|free round", "free rounds of changes; "
     "the decision fixes four change types and sets no number of rounds"),
    (r"Indian bank account|Indian account ke UPI", "UPI for buyers abroad; abroad is card only"),
    (r"20[- ]second voice message|20 second ka voice message", "the buyer's own voice message at the end"),
    (r"parents' number|Mummy-Papa ke number par", "timed delivery to the parents' number"),
)]
# Everything a buyer could read is held to the first-plan rules: every page
# (the offer pages and the policy pages), the message pack and the ad drafts.
FIRST_PLAN_PACK = True
FIRST_PLAN_ADS = True

# --- the two delete periods, said the standard way ------------------------------------
# unpaid buyers: within N days of the day the photos arrive (config: unpaid_delete_days)
# paid buyers:   within N days of the day the clean film is sent (config: paid_delete_days)
DELETE_WORDS = re.compile(r"delet|erase|डिलीट|मिटा", re.I)
DAY_COUNT = re.compile(r"(\d+)\s*(?:days?\b|din\b|दिन)", re.I)
UNPAID_WORDS = re.compile(
    r"do(?:es)? not buy|did not buy|not buy\b|unpaid|do(?:es)? not pay|did not pay|not paid|"
    r"nahi khareed|na khareed|pay nahi|नहीं ख़रीद|नहीं खरीद|न ख़रीद|न खरीद", re.I)
PAID_WORDS = re.compile(
    r"\bif you buy\b|\byou buy\b|\bbuyer who (?:has )?paid\b|\bpaid\b|after payment|"
    r"khareedte hain|khareed lete|khareed li\b|ख़रीदते हैं|खरीदते हैं|ख़रीद ली|खरीद ली", re.I)
ARRIVE_WORDS = re.compile(r"arriv|aane ke din|आने के दिन", re.I)

SPOKEN_PREVIEW = re.compile(
    r"says? \"preview\"|spoken \"preview\"|\"preview\" sunai|bole gaye \"preview\"|\"preview\" सुनाई|"
    r"spoken word|bole gaye shabd", re.I)
BLANK = re.compile(r"\[[^\[\]{}]{2,}\]")
# The policy drafts end with a block headed "For the lawyer and the team (remove before launch)".
INTERNAL_NOTE = re.compile(r"remove before (?:launch|use)|for the lawyer and the team", re.I)
LICENSED_MUSIC = re.compile(r"music we hold a licen[cs]e|music jiska licen[cs]e", re.I)
OPTIONAL_KEYS = ("card_consent_line",)

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "body", "br", "dd", "details",
    "div", "dl", "dt", "figcaption", "figure", "footer", "form", "h1", "h2",
    "h3", "h4", "h5", "h6", "head", "header", "hr", "html", "li", "main",
    "nav", "ol", "p", "section", "summary", "table", "td", "th", "title", "tr",
    "ul",
}
# Elements whose own text works as a title for what follows.
HEADING_TAGS = {
    "h1", "h2", "h3", "h4", "h5", "h6", "summary", "legend", "caption",
    "figcaption", "a", "button", "label",
}
QUOTE_TAGS = {"blockquote", "q", "cite"}
LABEL_ATTRS = {"id", "class", "name", "for", "aria-labelledby", "aria-describedby", "aria-controls"}
TITLE_ATTRS = {"aria-label", "title"}
TEXT_ATTRS = {"alt", "content", "placeholder", "value"}

# --- labels: id, class and friends -----------------------------------------
LABEL_EXACT = {"rating", "ratings", "rated", "star", "stars"}
LABEL_JOINED = (
    "testimonial", "socialproof", "starrating", "customerssay", "clientssay",
    "familiessay", "whattheysay", "whatpeoplesay", "happycustomers",
    "happyfamilies", "happyclients", "successstories", "customerstories",
    "walloflove", "aggregaterating", "trustpilot",
)

# --- headings ---------------------------------------------------------------
HEADING_PATTERNS = [re.compile(p, re.I) for p in (
    r"\btestimonials?\b",
    r"(?<![a-z])reviews?(?:ed|er|ers)?(?![a-z])",
    r"\bratings?\b",
    r"\brated\b",
    r"\bwhat (?:our |the |real )?(?:customers|clients|families|buyers|people|users|they|parents) (?:say|said|are saying|think)",
    r"\b(?:happy|satisfied|delighted) (?:customers|clients|families|buyers|parents)\b",
    r"\b(?:customer|client|family|buyer|success) stories\b",
    r"\bwall of love\b",
    r"\bloved by\b",
    r"\btrusted by\b",
    r"\bsocial proof\b",
    r"\bkind words\b",
    r"\bfeedback from\b",
    # Hinglish, best effort. A native speaker should add what is missing.
    r"\b(?:log|logon|grahak|grahakon|customers?|parivar|parivaron|families) (?:ne )?kya (?:kehte|kaha|bolte|keh rahe)",
    r"\b(?:grahak|grahakon|customers?|parivaron|logon) (?:ki|ke|ka) (?:rai|raay|ray|raaye|shabd|tareef|anubhav)\b",
    r"\btareef\b",
    # Hindi, best effort.
    r"समीक्षा", r"प्रशंसापत्र", r"रिव्यू", r"रेटिंग", r"तारीफ़?",
    r"(?:लोग|ग्राहक|परिवार)\S*\s+क्या कहते", r"ग्राहक.{0,14}(?:राय|अनुभव)",
)]

# --- sentences in the body text ----------------------------------------------
RATING_PATTERNS = [re.compile(p, re.I) for p in (
    r"[★☆⭐✩✪✭✮✯🌟]",
    r"(?<![\d/.])[0-5](?:\.\d)?\s*/\s*5(?![\d.]|\s*/)",
    r"\b[0-5](?:\.\d)?\s+out of\s+(?:5|five)\b",
    r"\b(?:[1-5](?:\.\d)?|one|two|three|four|five)[- ]stars?\b",
    r"\b(?:rated|rating of|rating:)\s*[0-5]\b",
)]
CLAIM_PATTERNS = [re.compile(p, re.I) for p in (
    r"\btestimonials?\b",
    r"\b(?:customer|client|buyer|user|google|verified|family|families|parent)s?['’]?\s+reviews?\b",
    r"\breviews?\s+(?:from|by)\s+(?:our\s+|real\s+)?(?:customers|clients|buyers|families|users|parents)\b",
    r"\b(?:read|see|check|all)\s+(?:our|the|all)\s+reviews\b",
    r"\b\d[\d,.]*\+?\s+reviews\b",
    r"\bwhat (?:our |the |real )?(?:customers|clients|families|buyers) (?:say|said|are saying)\b",
    r"\b(?:happy|satisfied|delighted) (?:customers|clients|families|buyers)\b",
    r"\b(?:customers?|grahak|grahakon) (?:ka |ke |ki )?(?:reviews?|rai|raay)\b",
    r"समीक्षा", r"प्रशंसापत्र", r"रिव्यू", r"रेटिंग",
)]
HONEST_PATTERNS = [re.compile(p, re.I) for p in (
    r"\bno (?:customer |buyer |user )?(?:reviews?|testimonials?|ratings?)\b",
    r"\bkoi (?:bhi )?(?:customer |grahak )?(?:review|testimonial|rating)s? (?:nahi|nahin)\b",
    r"\b(?:reviews?|testimonials?|ratings?) (?:abhi )?(?:nahi|nahin) (?:hai|hain)\b",
    r"\b(?:do not|don't|never|will not|won't) (?:write|invent|make up|buy|fake|show|use|have)\b[^.]{0,40}\b(?:reviews?|testimonials?)\b",
    r"कोई .{0,20}(?:रिव्यू|समीक्षा) नहीं",
)]

# --- structured data --------------------------------------------------------
ITEMTYPE = re.compile(r"schema\.org/(?:Review|AggregateRating|Rating|EndorsementRating)\b", re.I)
ITEMPROPS = {
    "review", "reviews", "reviewrating", "aggregaterating", "ratingvalue",
    "reviewcount", "ratingcount", "bestrating", "worstrating", "reviewbody",
}
JSON_LD = re.compile(
    r'"@type"\s*:\s*\[?\s*"(?:Review|AggregateRating|Rating)"'
    r'|"(?:aggregateRating|review|reviewRating|ratingValue|reviewCount)"\s*:', re.I)

# --- review-widget services ---------------------------------------------------
WIDGET_HOSTS = (
    "trustpilot", "elfsight", "judge.me", "yotpo", "stamped.io", "loox.io",
    "okendo", "reviews.io", "feefo", "bazaarvoice", "trustindex",
    "testimonial.to", "senja.io", "birdeye", "embedsocial", "tagembed",
    "famewall", "shapo.io", "trustmary", "endorsal", "sitejabber",
    "writereview", "g.page/r/",
)

# --- words inside scripts and styles -----------------------------------------
# "preview" never counts: the lookbehind skips a "review" that follows a p.
CODE_WORDS = re.compile(
    r"testimonial|(?<![p])review|\b(?:star[-_ ]?ratings?|ratings?)\b"
    r"|aggregateRating|ratingValue|reviewCount|[★☆⭐]", re.I)
# A title is short. Longer text caught by an unclosed tag is body text.
HEADING_MAX_CHARS = 300
REVIEW_KINDS = {"label", "heading", "quote", "rating", "claim", "structured", "widget", "script"}


class Problem:
    """One thing found on one line of one file."""

    def __init__(self, path, line, kind, message):
        self.path, self.line, self.kind, self.message = path, line, kind, message

    def key(self):
        return (self.path, self.line, self.kind, self.message)

    def __str__(self):
        return "%s:%d: %s: %s" % (self.path, self.line, self.kind, self.message)

    __repr__ = __str__


def squash(text):
    return re.sub(r"\s+", " ", text).strip()


def short(text, limit=70):
    text = squash(text)
    return text if len(text) <= limit else text[:limit - 3] + "..."


def label_tokens(value):
    """Words of an id or class: 'customerReviews-box' -> customer, reviews, box."""
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return [t for t in re.split(r"[^A-Za-z]+", value.lower()) if t]


def label_hit(value):
    """The part of an id, class or name that names reviews, or ''."""
    tokens = label_tokens(value)
    for token in tokens:
        if token in LABEL_EXACT or "testimon" in token:
            return token
        if "review" in token and "preview" not in token:
            return token
    joined = "".join(tokens)
    for word in LABEL_JOINED:
        if word in joined:
            return word
    return ""


def heading_hit(text):
    """The words of a title that name reviews, or ''. The honest line itself
    ("Why are there no reviews?") is allowed; anything left after it is not."""
    for pattern in HONEST_PATTERNS:
        text = pattern.sub(" ", text)
    for pattern in HEADING_PATTERNS:
        found = pattern.search(text)
        if found:
            return found.group(0)
    return ""


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?।])\s+", squash(text)) if s]


def sentence_problems(text):
    """(kind, sentence) for each sentence that shows a rating or claims reviews."""
    found = []
    for sentence in sentences(text):
        if any(p.search(sentence) for p in RATING_PATTERNS):
            found.append(("rating", sentence))
        elif any(p.search(sentence) for p in CLAIM_PATTERNS):
            if not any(p.search(sentence) for p in HONEST_PATTERNS):
                found.append(("claim", sentence))
    return found


def widget_hit(text):
    low = text.lower()
    for host in WIDGET_HOSTS:
        if host in low:
            return host
    return ""


def strip_js_comments(text):
    """Blank out /* */ and // comments, keeping the line count. '://' is kept."""
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    return re.sub(r"(?<![:\"'\\])//[^\n]*", "", text)


def code_problems(text, path, first_line, what):
    """Problems inside a script or a style block."""
    found = []
    for number, line in enumerate(text.split("\n")):
        host = widget_hit(line)
        if host:
            found.append(Problem(path, first_line + number, "widget",
                                 "%s names a review-widget service (%s)" % (what, host)))
    for number, line in enumerate(strip_js_comments(text).split("\n")):
        if CODE_WORDS.search(line):
            found.append(Problem(path, first_line + number, "script",
                                 "%s names reviews or ratings: %s" % (what, short(line.strip()))))
    return found


class PageChecker(HTMLParser):
    """Walk one page and collect problems."""

    def __init__(self, path, first_line=1, note=""):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.first_line = first_line
        self.note = note
        self.problems = []
        self.captures = []      # open heading-like elements: [tag, line, [text]]
        self.code = None        # open <script> or <style>: [tag, kind, line, [text]]
        self.text = []          # body text since the last block boundary
        self.text_line = None

    # -- helpers ---------------------------------------------------------------
    def line(self):
        return self.first_line + self.getpos()[0] - 1

    def add(self, line, kind, message):
        self.problems.append(Problem(self.path, line, kind, message + self.note))

    def flush(self):
        if self.text:
            for kind, sentence in sentence_problems("".join(self.text)):
                if kind == "rating":
                    self.add(self.text_line, kind, "a star or rating figure: \"%s\"" % short(sentence))
                else:
                    self.add(self.text_line, kind,
                             "a sentence about reviews that is not one of the honest lines: \"%s\"" % short(sentence))
        self.text, self.text_line = [], None

    # -- parser callbacks --------------------------------------------------------
    def handle_starttag(self, tag, attrs):
        line = self.line()
        if tag in BLOCK_TAGS:
            self.flush()
        if tag in QUOTE_TAGS:
            self.add(line, "quote", "<%s>: quoted words set out on a page read as a testimonial" % tag)
        for name, value in attrs:
            value = value or ""
            self.check_attr(tag, name, value, line)
        attrs = dict(attrs)
        if tag in ("script", "style"):
            kind = (attrs.get("type") or "").lower()
            self.code = [tag, kind, line, []]
            return
        if tag in HEADING_TAGS:
            self.captures.append([tag, line, []])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def check_attr(self, tag, name, value, line):
        shown = "%s=\"%s\"" % (name, short(value, 50))
        if name in LABEL_ATTRS or name.startswith("data-") or (name == "href" and value.startswith("#")):
            hit = label_hit(value) or (label_hit(name[5:]) if name.startswith("data-") else "")
            if hit:
                self.add(line, "label", "<%s %s> is labelled as reviews or ratings (%s)" % (tag, shown, hit))
        if name in TITLE_ATTRS:
            hit = heading_hit(value)
            if hit:
                self.add(line, "heading", "<%s %s> names reviews or testimonials (%s)" % (tag, shown, hit))
        if name in TEXT_ATTRS or name in TITLE_ATTRS:
            for kind, sentence in sentence_problems(value):
                self.add(line, kind, "<%s %s> shows a rating or claims reviews" % (tag, shown))
        if name in ("itemtype", "typeof", "vocab") and ITEMTYPE.search(value):
            self.add(line, "structured", "<%s %s> is review markup" % (tag, shown))
        if name in ("itemprop", "property"):
            words = {w.split(":")[-1].lower() for w in value.split()}
            if words & ITEMPROPS:
                self.add(line, "structured", "<%s %s> is review markup" % (tag, shown))
        host = widget_hit(value)
        if host:
            self.add(line, "widget", "<%s %s> loads a review-widget service (%s)" % (tag, shown, host))

    def handle_endtag(self, tag):
        if self.code and tag == self.code[0]:
            self.close_code()
            return
        for index in range(len(self.captures) - 1, -1, -1):
            if self.captures[index][0] == tag:
                for name, line, parts in self.captures[index:]:
                    self.close_capture(name, line, parts)
                del self.captures[index:]
                break
        if tag in BLOCK_TAGS:
            self.flush()

    def close_capture(self, tag, line, parts):
        text = squash("".join(parts))
        hit = heading_hit(text) if len(text) <= HEADING_MAX_CHARS else ""
        if hit:
            self.add(line, "heading", "<%s> names reviews or testimonials: \"%s\"" % (tag, short(text)))

    def close_code(self):
        tag, kind, line, parts = self.code
        self.code = None
        text = "".join(parts)
        if tag == "script" and "json" in kind:
            if JSON_LD.search(text):
                self.add(line, "structured", "a JSON-LD block carries review or rating data")
            host = widget_hit(text)
            if host:
                self.add(line, "widget", "a data block names a review-widget service (%s)" % host)
            return
        for problem in code_problems(text, self.path, line, "a <%s> block" % tag):
            self.add(problem.line, problem.kind, problem.message)

    def handle_data(self, data):
        if self.code:
            self.code[3].append(data)
            return
        for capture in self.captures:
            capture[2].append(data)
        if data.strip() and self.text_line is None:
            self.text_line = self.line()
        self.text.append(data)

    def handle_comment(self, data):
        if not re.search(r"<\s*[A-Za-z]", data):
            return
        inner = PageChecker(self.path, first_line=self.line(),
                            note=" (inside an HTML comment: delete it, do not hide it)")
        inner.feed(data)
        inner.close()
        inner.finish()
        self.problems.extend(inner.problems)

    def finish(self):
        for name, line, parts in self.captures:
            self.close_capture(name, line, parts)
        self.captures = []
        if self.code:
            self.close_code()
        self.flush()


def unique(problems):
    """Sorted, without repeats. A title reported as a heading is not reported
    again as a sentence on the same line."""
    headings = {(p.path, p.line) for p in problems if p.kind == "heading"}
    seen, kept = set(), []
    for problem in sorted(problems, key=lambda p: p.key()):
        if problem.kind == "claim" and (problem.path, problem.line) in headings:
            continue
        if problem.key() not in seen:
            seen.add(problem.key())
            kept.append(problem)
    return kept


def check_html(text, path="page.html"):
    """Problems in the text of one .html page."""
    checker = PageChecker(path)
    checker.feed(text)
    checker.close()
    checker.finish()
    return unique(checker.problems)


def check_js(text, path="script.js"):
    """Problems in the text of one .js file."""
    return unique(code_problems(text, path, 1, "the script"))


def check_file(path, shown=None):
    shown = shown or path
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if path.endswith(".js"):
        return check_js(text, shown)
    return check_html(text, shown)


# ---------------------------------------------------------------------------
# What a visitor can read on a page, and the two locks
# ---------------------------------------------------------------------------
class Reader(HTMLParser):
    """The words a visitor can read on a page, block by block.

    blocks  dicts: line, text, lock. A value filled in from config.js shows as
            {cfg:key}. lock is the data-lock key the block sits inside, or "".
    tags    every start tag with its attributes, in page order
    locks   every element that carries data-lock: (line, tag, key, has hidden)
    links   every href: (line, href)
    cfg     every data-cfg key the page uses: (line, key, lock)
    Left out: scripts, styles, the hidden team note (id="team-note") and the
    language switch (<label class="lang">), which names a page language, not a
    narration language. Text that starts hidden is kept: the page may show it.
    """

    SKIP_TAGS = {"script", "style", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.locks, self.links, self.cfg, self.tags = [], [], [], [], []
        self.open = []                   # (tag, mode, lock): mode is "skip", "cfg" or "text"
        self.parts, self.part_line, self.part_lock = [], None, ""

    def line(self):
        return self.getpos()[0]

    def lock_now(self):
        for _, _, lock in reversed(self.open):
            if lock:
                return lock
        return ""

    def mode_now(self):
        modes = [mode for _, mode, _ in self.open]
        return "skip" if "skip" in modes else "cfg" if "cfg" in modes else "text"

    def cut(self):
        text = squash("".join(self.parts))
        if text:
            self.blocks.append({"line": self.part_line, "text": text, "lock": self.part_lock})
        self.parts, self.part_line = [], None

    def add(self, text):
        if self.part_line is None:
            self.part_line, self.part_lock = self.line(), self.lock_now()
        self.parts.append(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((self.line(), tag, attrs))
        if tag in BLOCK_TAGS or "data-lock" in attrs:
            self.cut()
        if "href" in attrs:
            self.links.append((self.line(), attrs["href"] or ""))
        if tag == "meta" and (attrs.get("name") or "").lower() == "description" and self.mode_now() != "skip":
            self.blocks.append({"line": self.line(), "text": squash(attrs.get("content") or ""),
                                "lock": self.lock_now()})
        if tag in VOID_TAGS:
            return
        lock = attrs.get("data-lock") or ""
        if "data-lock" in attrs:
            self.locks.append((self.line(), tag, lock, "hidden" in attrs))
        classes = (attrs.get("class") or "").split()
        if (tag in self.SKIP_TAGS or attrs.get("id") == "team-note"
                or (tag == "label" and "lang" in classes) or self.mode_now() == "skip"):
            mode = "skip"
        elif "data-cfg" in attrs or "data-needs" in attrs:
            # data-cfg: the script puts the config value here. data-needs: the
            # script replaces the placeholder (a photo) when the config value is set.
            key = attrs.get("data-cfg") or attrs.get("data-needs")
            mode = "cfg"
            if self.mode_now() == "text":
                self.cfg.append((self.line(), key, lock or self.lock_now()))
                self.open.append((tag, mode, lock))
                self.add("{cfg:%s}" % key)
                return
        else:
            mode = "text"
        self.open.append((tag, mode, lock))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        for index in range(len(self.open) - 1, -1, -1):
            if self.open[index][0] == tag:
                if tag in BLOCK_TAGS or any(lock for _, _, lock in self.open[index:]):
                    self.cut()
                del self.open[index:]
                break

    def handle_data(self, data):
        if self.mode_now() == "text":
            self.add(data)

    def finish(self):
        self.cut()


def read_page(text):
    """A Reader that has walked the text of one page."""
    reader = Reader()
    reader.feed(text)
    reader.close()
    reader.finish()
    return reader


class AdsError(Exception):
    """The ad drafts file is not in the expected shape."""


def parse_ads(text):
    """The ad drafts in file order: id, market, title, notes, lock and parts (name -> text)."""
    ads, current, part = [], None, None
    for number, line in enumerate(text.splitlines(), 1):
        head = re.match(r"^=== (.+) ===$", line)
        if head:
            fields = [field.strip() for field in head.group(1).split("|")]
            if len(fields) != 3 or not all(fields):
                raise AdsError("line %d: a heading must be '=== ID | INDIA or ABROAD | what the ad is ==='" % number)
            if fields[1] not in AD_MARKETS:
                raise AdsError("line %d: the market must be INDIA or ABROAD, not %r" % (number, fields[1]))
            current = {"id": fields[0], "market": fields[1], "title": fields[2], "notes": [], "lock": "",
                       "parts": {}, "line": number}
            ads.append(current)
            part = None
            continue
        if current is None:
            if line.strip() and not line.startswith("#"):
                raise AdsError("line %d: text before the first ad heading" % number)
            continue
        marker = re.match(r"^--- (.+) ---$", line)
        if marker:
            part = marker.group(1)
            if part not in AD_PARTS or part in current["parts"]:
                raise AdsError("line %d: ad %s: unknown or repeated part %r" % (number, current["id"], part))
            current["parts"][part] = []
            continue
        if part is None:
            if line.startswith("NOTE:"):
                current["notes"].append(line[5:].strip())
            elif line.startswith("LOCK:"):
                current["lock"] = line[5:].strip()
            elif line.strip():
                raise AdsError("line %d: ad %s: only NOTE and LOCK lines may come before the first part"
                               % (number, current["id"]))
            continue
        if line.startswith(("NOTE:", "LOCK:")):
            raise AdsError("line %d: ad %s: a NOTE or LOCK line inside the ad text" % (number, current["id"]))
        current["parts"][part].append(line)
    seen = set()
    for ad in ads:
        if ad["id"] in seen:
            raise AdsError("ad id %s is used twice" % ad["id"])
        seen.add(ad["id"])
        for name in AD_PARTS:
            body = "\n".join(ad["parts"].get(name, [])).strip("\n")
            if not body.strip():
                raise AdsError("ad %s has no %s" % (ad["id"], name))
            ad["parts"][name] = body
    return ads


def load_kit(root=ROOT):
    """Everything a buyer could read, loaded once: the config, each page as a
    Reader, the messages and the ad drafts. A file that is not there is left out."""
    kit = {"root": root, "config": {}, "pages": {}, "sources": {}, "messages": [], "ads": [], "problems": []}
    config_path = os.path.join(root, CONFIG_FILE)
    if os.path.isfile(config_path):
        try:
            kit["config"] = kitconfig.load_config(config_path)
        except kitconfig.ConfigError as err:
            kit["problems"].append(Problem(CONFIG_FILE, 1, "config", str(err)))
    for rel in find_files(root):
        if rel.endswith(".html"):
            with open(os.path.join(root, rel), encoding="utf-8") as handle:
                source = handle.read()
            kit["sources"][rel.replace(os.sep, "/")] = source
            kit["pages"][rel.replace(os.sep, "/")] = read_page(source)
    pack_path = os.path.join(root, PACK_FILE)
    if os.path.isfile(pack_path):
        try:
            kit["messages"] = fill_pack.load_pack(pack_path)
        except fill_pack.PackError as err:
            kit["problems"].append(Problem(PACK_FILE, 1, "pack", str(err)))
    ads_path = os.path.join(root, ADS_FILE)
    if os.path.isfile(ads_path):
        try:
            with open(ads_path, encoding="utf-8") as handle:
                kit["ads"] = parse_ads(handle.read())
        except AdsError as err:
            kit["problems"].append(Problem(ADS_FILE, 1, "ads", str(err)))
    return kit


def card_route_open(config):
    """Only the value true opens the card lock."""
    return config.get(CARD_LOCK) is True


def english_voice_open(config):
    """The second lock opens when a person's name is written in the config."""
    value = config.get(ENGLISH_LOCK)
    return isinstance(value, str) and kitconfig.is_filled(value)


def message_units(kit):
    """(file, line, where, text, lock) for every message text a buyer could be sent."""
    for message in kit["messages"]:
        for lang in fill_pack.LANGS:
            yield (PACK_FILE, 1, "message %s (%s)" % (message["id"], lang), message["text"][lang],
                   message.get("lock", ""))


def ad_units(kit):
    for ad in kit["ads"]:
        for part in AD_PARTS:
            yield (ADS_FILE, ad["line"], "ad %s (%s)" % (ad["id"], part.lower()), ad["parts"][part], ad["lock"])


def english_mention(text):
    """The word that mentions narration in English, or ''."""
    for pattern in ENGLISH_ALLOWED:
        text = pattern.sub(" ", text)
    found = ENGLISH_WORDS.search(text)
    return found.group(0) if found else ""


def lock_problems(kit):
    """Problems with the two locks. Run in the everyday check, so a lock cannot
    be weakened by accident: both locks ship shut."""
    config, problems = kit["config"], []
    card_open = card_route_open(config)

    def add(path, line, message):
        problems.append(Problem(path, line, "lock", message))

    # LOCK 1 on the pages: locked text sits inside an element that starts hidden,
    # and nothing outside such an element speaks of dollars or cards.
    for rel, page in sorted(kit["pages"].items()):
        for line, tag, key, hidden in page.locks:
            if key != CARD_LOCK:
                add(rel, line, "<%s data-lock=\"%s\">: unknown lock. The only page lock is %s" % (tag, key, CARD_LOCK))
            if not hidden:
                add(rel, line, "<%s data-lock=\"%s\"> must carry the hidden attribute: only config.js may open a lock"
                    % (tag, key))
        for block in page.blocks:
            found = ABROAD_WORDS.search(block["text"])
            if found and block["lock"] != CARD_LOCK:
                add(rel, block["line"], "\"%s\" is outside the card lock: dollar prices and card payment "
                    "may appear only inside an element with data-lock=\"%s\"" % (found.group(0), CARD_LOCK))
        if not card_open and rel != ABROAD_PAGE:
            for line, href in page.links:
                if href.split("?")[0].split("#")[0].split("/")[-1] == ABROAD_PAGE:
                    add(rel, line, "links to %s while %s is false" % (ABROAD_PAGE, CARD_LOCK))
    # The policy pages open their locked parts through one script. It may open
    # them only for the value true.
    policy_locks = [rel for rel, page in sorted(kit["pages"].items())
                    if rel.startswith("policies/") and page.locks]
    if policy_locks:
        script_path = os.path.join(kit["root"], POLICY_SCRIPT.replace("/", os.sep))
        script = ""
        if os.path.isfile(script_path):
            with open(script_path, encoding="utf-8") as handle:
                script = handle.read()
        if "C.%s === true" % CARD_LOCK not in script:
            add(POLICY_SCRIPT, 1, "%s hold parts behind the card lock, so this script must open them only when "
                "C.%s === true" % (", ".join(policy_locks), CARD_LOCK))
    abroad_path = os.path.join(kit["root"], ABROAD_PAGE)
    if os.path.isfile(abroad_path):
        with open(abroad_path, encoding="utf-8") as handle:
            source = handle.read()
        page = kit["pages"][ABROAD_PAGE]
        if not any(key == CARD_LOCK and hidden for _, _, key, hidden in page.locks):
            add(ABROAD_PAGE, 1, "the offer is not inside a hidden element with data-lock=\"%s\"" % CARD_LOCK)
        if "C.%s === true" % CARD_LOCK not in source:
            add(ABROAD_PAGE, 1, "the page script must open the lock only when C.%s === true" % CARD_LOCK)
        if not card_open and not re.search(r'<meta name="robots" content="noindex">', source):
            add(ABROAD_PAGE, 1, "while %s is false the page must carry <meta name=\"robots\" content=\"noindex\">"
                % CARD_LOCK)
        for block in page.blocks:
            if block["lock"] != CARD_LOCK and re.search(r"\bRs\b|₹", block["text"]):
                add(ABROAD_PAGE, block["line"], "a rupee price on the page for buyers abroad")

    # LOCK 1 on the messages and the ads.
    for path, line, where, text, lock in message_units(kit):
        found = ABROAD_WORDS.search(text)
        if (found or "ABROAD" in where.upper()) and lock != CARD_LOCK:
            add(path, line, "%s is for buyers abroad (%s) and must carry the line \"LOCK: %s\""
                % (where, found.group(0) if found else "its id", CARD_LOCK))
    for ad in kit["ads"]:
        if ad["lock"] and ad["lock"] != CARD_LOCK:
            add(ADS_FILE, ad["line"], "ad %s: unknown lock %r" % (ad["id"], ad["lock"]))
        if ad["market"] == "ABROAD" and ad["lock"] != CARD_LOCK:
            add(ADS_FILE, ad["line"], "ad %s is for buyers abroad and must carry the line \"LOCK: %s\""
                % (ad["id"], CARD_LOCK))
        if ad["market"] == "INDIA":
            for part in AD_PARTS:
                found = ABROAD_WORDS.search(ad["parts"][part])
                if found:
                    add(ADS_FILE, ad["line"], "ad %s is for India but says \"%s\"" % (ad["id"], found.group(0)))

    # LOCK 2: no mention of narration in English while nobody has checked an English voice.
    if not english_voice_open(config):
        note = " while %s is empty in config.js" % ENGLISH_LOCK
        for rel, page in sorted(kit["pages"].items()):
            for block in page.blocks:
                word = english_mention(block["text"])
                if word:
                    add(rel, block["line"], "mentions \"%s\"%s: \"%s\"" % (word, note, short(block["text"])))
        for path, line, where, text, _ in list(message_units(kit)) + list(ad_units(kit)):
            word = english_mention(text)
            if word:
                add(path, line, "%s mentions \"%s\"%s" % (where, word, note))
    return problems


def locked_items(kit):
    """What is behind the card lock, as short names for a message to the team."""
    items = []
    if ABROAD_PAGE in kit["pages"]:
        items.append(ABROAD_PAGE)
    for rel, page in sorted(kit["pages"].items()):
        if rel != ABROAD_PAGE and any(key == CARD_LOCK for _, _, key, _ in page.locks):
            items.append("the abroad lines of %s" % rel)
    items += ["message %s" % m["id"] for m in kit["messages"] if m.get("lock") == CARD_LOCK]
    items += ["ad %s" % ad["id"] for ad in kit["ads"] if ad["lock"] == CARD_LOCK]
    return items


def publish_refusal(kit):
    """Lines that refuse to publish anything for buyers abroad, or [] when the lock is open."""
    if card_route_open(kit["config"]):
        return []
    return [
        "REFUSED: %s is false in config.js." % CARD_LOCK,
        "Locked, and not to be published, sent or run as an ad: %s." % ", ".join(locked_items(kit)),
        "The founders' decision: abroad starts only when a foreign card charge and a refund have both",
        "worked and the provider has accepted the truthful written description. Then a person sets",
        "%s to true in config.js." % CARD_LOCK,
    ]


# ---------------------------------------------------------------------------
# Everyday mode: structure, honesty, first-plan phrases
# ---------------------------------------------------------------------------
def structure_problems(kit):
    """An offer page that lost a part it must have."""
    problems = []
    config = kit["config"]

    def add(rel, line, message):
        problems.append(Problem(rel, line, "structure", message))

    for rel, prefixes in OFFER_PAGES.items():
        page = kit["pages"].get(rel)
        if page is None:
            continue
        source = kit["sources"][rel]
        ids = [attrs["id"] for _, _, attrs in page.tags if "id" in attrs]
        for prefix in prefixes:
            places = []
            for name in PAGE_SECTIONS:
                if prefix + name not in ids:
                    add(rel, 1, "the section id=\"%s%s\" is missing" % (prefix, name))
                else:
                    places.append(ids.index(prefix + name))
            if places != sorted(places):
                add(rel, 1, "the sections are out of order; wanted: %s" % ", ".join(prefix + n for n in PAGE_SECTIONS))
        # The sample block comes before every other text of the offer, and ships hidden and empty.
        after_main = False
        first = None
        for line, tag, attrs in page.tags:
            if tag == "main":
                after_main = True
            elif after_main:
                first = (line, tag, attrs)
                break
        if first is None or first[2].get("id") != "sample-top" or "hidden" not in first[2]:
            add(rel, first[0] if first else 1,
                "the first thing in <main> must be <section id=\"sample-top\" hidden>: the sample films sit "
                "above all other text and show only when config.js lists real ones")
        for line, tag, attrs in page.tags:
            if tag in MEDIA_TAGS:
                add(rel, line, "<%s> typed into the page: sample films and tracks come only from config.js" % tag)
            if tag in BANNED_TAGS:
                add(rel, line, "<%s> on an offer page: one static file, one WhatsApp button, no form" % tag)
            if tag == "script" and "src" in attrs and attrs["src"] != CONFIG_FILE:
                add(rel, line, "loads a script other than %s (%s)" % (CONFIG_FILE, attrs["src"]))
            if tag == "input" and attrs.get("id") != "lang-en":
                add(rel, line, "an <input> other than the language switch")
        buttons = [attrs for _, tag, attrs in page.tags if attrs.get("id") == "wa"]
        if len(buttons) != 1 or source.count("wa.me/") != 1:
            add(rel, 1, "there must be exactly one WhatsApp button (id=\"wa\") and one wa.me link, built by the script")
        notes = [attrs for _, _, attrs in page.tags if attrs.get("id") == "team-note"]
        if len(notes) != 1 or "hidden" not in notes[0]:
            add(rel, 1, "the team note (id=\"team-note\") must be there and must ship hidden")
        outside = [url for url in re.findall(r"https?://[^\s\"'<>)]+", source) if url != "https://wa.me/"]
        for url in outside:
            add(rel, 1, "an outside address on the page: %s" % short(url))
    if config:
        for rel, page in sorted(kit["pages"].items()):
            for line, key, _ in page.cfg:
                if key not in config:
                    add(rel, line, "uses the config key \"%s\", which %s does not have" % (key, CONFIG_FILE))
    return problems


def offer_text(text):
    """Text with the kit's own "there is none" promises taken out, so that only an offer is left."""
    for pattern in MOVING_OR_EXTRA_ALLOWED:
        text = pattern.sub(" ", text)
    return text


def customer_units(kit, pages=None, messages=True, ads=True, market=None):
    """(file, line, where, text, lock) for every text a buyer could read.
    pages: None for every page, or the names wanted. market: None for all, or
    "india" (leave out what the card lock holds) or "abroad"."""
    units = []
    for rel, page in sorted(kit["pages"].items()):
        if pages is not None and rel not in pages:
            continue
        for block in page.blocks:
            if market == "india" and block["lock"] == CARD_LOCK:
                continue
            units.append((rel, block["line"], rel, block["text"], block["lock"]))
    if messages:
        for unit in message_units(kit):
            if market == "india" and unit[4] == CARD_LOCK:
                continue
            units.append(unit)
    if ads:
        for ad in kit["ads"]:
            if market and ad["market"] != market.upper():
                continue
            for part in AD_PARTS:
                units.append((ADS_FILE, ad["line"], "ad %s (%s)" % (ad["id"], part.lower()),
                              ad["parts"][part], ad["lock"]))
    return units


def honesty_problems(kit):
    """A page that does not say AI-assisted; a count, a moving photo, a paid extra or a deadline."""
    problems = []
    for rel, page in sorted(kit["pages"].items()):
        if not any(AI_WORDS in block["text"] for block in page.blocks):
            problems.append(Problem(rel, 1, "honesty", "the page never says \"%s\"" % AI_WORDS))
    for path, line, where, text, _ in customer_units(kit):
        shown = "" if where == path else where + ": "
        found = COUNT_PATTERN.search(text)
        if found:
            problems.append(Problem(path, line, "honesty", "%sa count of customers or films: \"%s\""
                                    % (shown, found.group(0))))
        for pattern in MOVING_OR_EXTRA:
            found = pattern.search(offer_text(text))
            if found:
                problems.append(Problem(path, line, "honesty", "%soffers a moving photo or a paid extra: \"%s\". "
                                        "Photos stay still and there is no add-on" % (shown, found.group(0))))
                break
        found = PRESSURE.search(text)
        if found:
            problems.append(Problem(path, line, "honesty", "%spushes the buyer: \"%s\"" % (shown, found.group(0))))
    return problems


def first_plan_units(kit):
    return customer_units(kit, pages=None, messages=FIRST_PLAN_PACK, ads=FIRST_PLAN_ADS)


def first_plan_problems(kit):
    """A phrase of the first plan that is still in a text brought to offer v3."""
    problems = []
    units = first_plan_units(kit)
    for path, line, where, text, _ in units:
        shown = "" if where == path else where + ": "
        for pattern, why in FIRST_PLAN:
            found = pattern.search(text)
            if found:
                problems.append(Problem(path, line, "first-plan", "%s\"%s\" is from the first plan: %s"
                                        % (shown, found.group(0), why)))
    if kit["config"]:
        # A delete period that is stated must be one of the two in config.js, said the
        # standard way. (30 days for a buyer who did not pay was the first plan's.)
        problems += delete_period_problems(kit, units)
    return problems


def sentences_of(text):
    return [part for part in re.split(r"(?<=[.!?।])\s+|\n+", text) if part.strip()]


def delete_statements(text):
    """Every sentence that gives a number of days for deleting: (sentence, [days], who).
    who is "unpaid", "paid" or "" when the sentence does not say which buyers it means."""
    found = []
    for sentence in sentences_of(text):
        if not DELETE_WORDS.search(sentence):
            continue
        days = [int(n) for n in DAY_COUNT.findall(sentence)]
        if not days:
            continue
        who = "unpaid" if UNPAID_WORDS.search(sentence) else "paid" if PAID_WORDS.search(sentence) else ""
        found.append((sentence, days, who))
    return found


def delete_period_problems(kit, units):
    """Delete periods in these texts that are not the config's, or not said the standard way."""
    config, problems = kit["config"], []
    periods = {"unpaid": config.get("unpaid_delete_days"), "paid": config.get("paid_delete_days")}
    for key, value in periods.items():
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            return [Problem(CONFIG_FILE, 1, "delete-period", "%s_delete_days must be a whole number of days" % key)]
    for path, line, where, text, _ in units:
        shown = "" if where == path else where + ": "
        for sentence, days, who in delete_statements(text):
            if not who:
                problems.append(Problem(path, line, "delete-period",
                                        "%sa delete period that does not say which buyers it is for. Say \"If you "
                                        "do not buy ...\" or \"If you buy ...\": \"%s\"" % (shown, short(sentence, 90))))
                continue
            wrong = [n for n in days if n != periods[who]]
            if wrong:
                problems.append(Problem(path, line, "delete-period",
                                        "%s%s buyers: says %s days, config.js says %d: \"%s\""
                                        % (shown, who, " and ".join(str(n) for n in wrong), periods[who],
                                           short(sentence, 90))))
            elif who == "unpaid" and not ARRIVE_WORDS.search(sentence):
                problems.append(Problem(path, line, "delete-period",
                                        "%sunpaid buyers: does not say the %d days are counted from the day the "
                                        "photos arrive: \"%s\"" % (shown, periods[who], short(sentence, 90))))
    return problems


def everyday_problems(kit):
    """Structure, honesty, first-plan phrases and the two locks. (The review rules
    are run file by file in check_tree.)"""
    return (list(kit["problems"]) + structure_problems(kit) + honesty_problems(kit)
            + first_plan_problems(kit) + lock_problems(kit))


# ---------------------------------------------------------------------------
# Publish mode
# ---------------------------------------------------------------------------
def listed_samples(config):
    """The samples the page would show: a film file and a page-consent date."""
    samples = config.get("samples")
    return [sample for sample in (samples if isinstance(samples, list) else [])
            if isinstance(sample, dict) and kitconfig.is_filled(sample.get("video"))
            and kitconfig.is_filled(sample.get("page_consent_date"))]


def marker_recording(root):
    """(name, is it there) of the spoken marker the film settings name; name is '' when none is set."""
    try:
        with open(os.path.join(root, FILM_SETTINGS), encoding="utf-8") as handle:
            name = str((json.load(handle).get("preview_marker") or {}).get("file") or "").strip()
    except (OSError, ValueError):
        return "", False
    if not name:
        return "", False
    path = name if os.path.isabs(name) else os.path.join(root, name)
    return name, os.path.isfile(path)


def publish_problems(kit, market="india"):
    """Everything that stops this market's pages, messages and ads from going in front of a buyer."""
    config, root = kit["config"], kit["root"]
    offer_page = INDIA_PAGE if market == "india" else ABROAD_PAGE
    policies = sorted(rel for rel in kit["pages"] if rel.startswith("policies/"))
    pages = [offer_page] + policies
    problems = []

    def add(path, line, kind, message):
        problems.append(Problem(path, line, kind, message))

    if offer_page not in kit["pages"]:
        add(offer_page, 1, "structure", "the offer page is not there")

    # 1. Blanks and TEAM notes a buyer would see. An unfilled config value is
    #    reported once, with the places it shows.
    unfilled = {}                       # config key -> places, in order

    def blank_from_config(key, place):
        places = unfilled.setdefault(key, [])
        if place not in places:
            places.append(place)

    for path, line, where, text, _ in customer_units(kit, pages=pages, market=market):
        shown = "" if where == path else where + ": "
        place = path if where == path else where.split(" (")[0]
        if path.endswith(".html"):
            for key in re.findall(r"\{cfg:([a-z_]+)\}", text):
                if key not in OPTIONAL_KEYS and not kitconfig.is_filled(config.get(key)):
                    blank_from_config(key, place)
            text = re.sub(r"\{cfg:[a-z_]+\}", " ", text)
        for blank in BLANK.findall(text):
            name = blank[1:-1]
            if name.startswith("TEAM:"):
                continue
            if path.endswith(".html"):
                add(path, line, "blank", "a blank in the page text: %s" % short(blank))
            elif name in fill_pack.CONFIG_BLANKS:
                key = fill_pack.CONFIG_BLANKS[name]
                if not kitconfig.is_filled(config.get(key)):
                    blank_from_config(key, place)
            elif name not in fill_pack.BUYER_BLANKS:
                add(path, line, "blank", "%sa blank only the team can fill: %s" % (shown, short(blank)))
        if "TEAM:" in text:
            note = re.search(r"\[?TEAM:[^\]]*\]?", text).group(0)
            add(path, line, "team-note", "%sa TEAM note is visible: %s" % (shown, short(note, 90)))
    for key in sorted(unfilled):
        add(CONFIG_FILE, 1, "blank", "%s is not filled, so a blank shows in: %s" % (key, ", ".join(unfilled[key])))

    # 2. The sample list.
    samples = listed_samples(config)
    if not samples:
        add(CONFIG_FILE, 1, "samples", "the sample list is empty: the page goes live only with a real sample film "
            "that has written consent for the page (samples, with page_consent_date)")
    for sample in samples:
        for key in ("video", "poster"):
            name = sample.get(key)
            if kitconfig.is_filled(name) and not os.path.isfile(os.path.join(root, name)):
                add(CONFIG_FILE, 1, "samples", "samples lists %s, which is not there" % name)

    # 2b. The other files config.js names. A photo or a track that is listed and
    #     not there would show as a broken picture or a dead player.
    photo = config.get("founder_photo")
    if kitconfig.is_filled(photo) and not os.path.isfile(os.path.join(root, photo)):
        add(CONFIG_FILE, 1, "files", "founder_photo names %s, which is not there" % photo)
    tracks = [track for track in (config.get("music_tracks") if isinstance(config.get("music_tracks"), list) else [])
              if isinstance(track, dict) and kitconfig.is_filled(track.get("file"))]
    for track in tracks:
        if not os.path.isfile(os.path.join(root, track["file"])):
            add(CONFIG_FILE, 1, "files", "music_tracks lists %s, which is not there" % track["file"])
    if not tracks and offer_page in kit["pages"]:
        for block in kit["pages"][offer_page].blocks:
            if LICENSED_MUSIC.search(block["text"]):
                add(offer_page, block["line"], "music", "says the film has music we hold a licence for, but "
                    "music_tracks in config.js lists no track. A person reads each licence, then lists the tracks")
                break

    # 2c. Notes written for the lawyer and the team that are still on a page.
    for rel in pages:
        for block in (kit["pages"][rel].blocks if rel in kit["pages"] else []):
            if INTERNAL_NOTE.search(block["text"]):
                add(rel, block["line"], "team-note", "the notes for the lawyer and the team are still on the page "
                    "(\"%s\"). Remove the whole block before the page goes live" % short(block["text"]))

    # 3. The delete periods: the same on the page, in the policies and in the messages.
    places = (("the offer page", customer_units(kit, pages=[offer_page], messages=False, ads=False, market=market)),
              ("the policy pages", customer_units(kit, pages=policies, messages=False, ads=False, market=market)),
              ("the messages", customer_units(kit, pages=[], messages=True, ads=False, market=market)))
    already = {(p.path, p.line, p.message) for p in first_plan_problems(kit)}
    for name, units in places:
        for problem in delete_period_problems(kit, units):
            if (problem.path, problem.line, problem.message) not in already:
                add(problem.path, problem.line, "delete-period", problem.message)
        stated = {who for _, _, _, text, _ in units for _, _, who in delete_statements(text)}
        for who in ("unpaid", "paid"):
            if who not in stated:
                first = units[0][0] if units else CONFIG_FILE
                add(first, 1, "delete-period", "%s do not state the delete period for %s buyers (%s days in "
                    "config.js), so they do not agree with the rest" % (name, who, config.get(who + "_delete_days")))

    # 4. A spoken "preview" is described: is there a recording of it?
    name, there = marker_recording(root)
    if not there:
        told = set()
        for path, line, where, text, _ in customer_units(kit, pages=pages, market=market):
            if SPOKEN_PREVIEW.search(text) and path not in told:
                told.add(path)
                state = ("names %s, which is not there" % name) if name else \
                    "names no marker recording (preview_marker.file is empty), so the preview plays a chime"
                add(path, line, "marker", "says a voice says \"preview\" in the preview, but %s %s"
                    % (FILM_SETTINGS.replace(os.sep, "/"), state))

    # 5. Things only a person can sign off.
    if not kitconfig.is_filled(config.get("hinglish_checked_by")):
        add(CONFIG_FILE, 1, "native-speaker", "hinglish_checked_by is empty: a native Hindi speaker has not read "
            "the Hindi and Hinglish text, which was written by AI")
    for rel in policies:
        for block in kit["pages"][rel].blocks:
            if re.search(r"\bDRAFT\b", block["text"]):
                add(rel, block["line"], "draft", "still carries its DRAFT line: a lawyer has not signed it off")
                break
    digits = re.sub(r"\D", "", str(config.get("whatsapp_digits") or ""))
    if not 10 <= len(digits) <= 15:
        add(CONFIG_FILE, 1, "button", "whatsapp_digits is not set: the WhatsApp button is off")
    return problems


def find_files(root):
    """Every page and script to check, as paths relative to root."""
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(folder, name), root)
            if name.endswith(".html") or (name.endswith(".js") and rel != CONFIG_FILE):
                found.append(rel)
    return found


def check_tree(root=ROOT):
    """(files checked, problems): the everyday mode. The review rules on every page
    and script under root, then structure, honesty, first-plan phrases and the two locks."""
    files = find_files(root)
    problems = []
    for rel in files:
        problems.extend(check_file(os.path.join(root, rel), rel))
    problems.extend(everyday_problems(load_kit(root)))
    return files, unique(problems)


def main(argv=None, out=None, root=None):
    argv = sys.argv[1:] if argv is None else argv
    out = out or sys.stdout
    root = root or ROOT
    if argv and argv[0] in ("-h", "--help"):
        out.write(__doc__)
        return 0
    publish = None
    if argv and argv[0] == "--publish":
        publish = argv[1] if len(argv) > 1 else "india"
        if publish not in ("india", "abroad") or len(argv) > 2:
            out.write("Use: check_pages.py --publish   or   check_pages.py --publish abroad\n")
            return 2
        argv = []
    if argv:
        files, problems = list(argv), []
        for path in files:
            if not os.path.isfile(path):
                out.write("No such file: %s\n" % path)
                return 2
            problems.extend(check_file(path))
        kit = None
    else:
        files, problems = check_tree(root)
        kit = load_kit(root)
    pages = [f for f in files if f.endswith(".html")]
    if not pages and not argv:
        out.write("No .html page found under %s. Nothing was checked.\n" % root)
        return 2
    if publish == "abroad":
        refusal = publish_refusal(kit)
        if refusal:
            out.write("\n".join(refusal) + "\n")
            return 1
    if publish:
        problems = unique(problems + publish_problems(kit, publish))
    for problem in problems:
        out.write(str(problem) + "\n")
    if publish:
        what = "the India page, the policies, the India messages and ads" if publish == "india" else \
            "the abroad page, the policies, the messages and the abroad ads"
        if problems:
            out.write("\nNOT READY TO PUBLISH (%s): %d thing%s to fix before %s go in front of a buyer.\n"
                      "Nothing was published: this tool only reads.\n"
                      % (publish, len(problems), "" if len(problems) == 1 else "s", what))
            return 1
        out.write("READY (%s): nothing found in %s. Nothing was published: this tool only reads.\n"
                  "A person still decides. Read section 4 of the README first.\n" % (publish, what))
        return 0
    if problems:
        bad = len({p.path for p in problems})
        out.write("\nFAILED: %d problem%s in %d of %d files.\n"
                  % (len(problems), "" if len(problems) == 1 else "s", bad, len(files)))
        kinds = {p.kind for p in problems}
        if kinds & REVIEW_KINDS:
            out.write("A page must not carry a testimonial or review section, a star rating or quoted praise.\n"
                      "We have no customer reviews yet, and we never write any ourselves.\n")
        if kinds - REVIEW_KINDS:
            out.write("structure: a part of an offer page is missing. honesty: a count, a moving photo, a paid "
                      "extra or a deadline.\nfirst-plan: words of the first plan. lock: one of the two locks "
                      "was weakened.\n")
        out.write("Run: python3 tools/check_pages.py --help\n")
        return 1
    scripts = len(files) - len(pages)
    out.write("OK: %d page%s and %d script%s checked. No testimonial or review section.\n"
              % (len(pages), "" if len(pages) == 1 else "s", scripts, "" if scripts == 1 else "s"))
    if not argv:
        out.write("Structure, honesty and first-plan rules: nothing found.\n")
        if not card_route_open(kit["config"]) and locked_items(kit):
            out.write("Both locks hold. Locked while %s is false: %s.\n" % (CARD_LOCK, ", ".join(locked_items(kit))))
        out.write("This is the everyday check. Before anything goes in front of a buyer, run it with --publish.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
