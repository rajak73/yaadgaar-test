"""The page check's two modes.

Everyday mode: structure, honesty, no first-plan phrase, the locks.
Publish mode: all of that, and no visible blank or TEAM note, a sample film
listed, the same delete periods everywhere, and a real recording behind the
spoken "preview". Every kit here is a throwaway copy. No network.
"""

import io
import json
import os
import re
import shutil
import tempfile
import unittest

from helpers import ROOT, read

import check_pages
import kitconfig

MINIMAL_POLICY = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Privacy (AI-assisted films)</title></head>
<body><h1>Privacy</h1><p>Our films are AI-assisted.</p>
<p>If you do not buy, we delete your photos within 7 days of the day they arrive.</p>
<p>If you buy, we delete your photos within 30 days of the day we send the clean film.</p>
</body></html>
"""
MINIMAL_PACK = """=== 04A | CONSENT | before any work starts ===
--- HINGLISH ---
Agar aap film nahi khareedte, to hum aapki photos unke aane ke din se 7 din ke andar delete kar dete hain. Agar aap film khareedte hain, to saaf film bhejne ke din se 30 din ke andar photos delete kar dete hain. Main [FOUNDER NAME]. [BUYER NAME] ji, HAAN likhiye.
--- HINDI ---
अगर आप फ़िल्म नहीं ख़रीदते, तो हम आपकी फ़ोटो उनके आने के दिन से 7 दिन के अंदर डिलीट कर देते हैं। अगर आप फ़िल्म ख़रीदते हैं, तो साफ़ फ़िल्म भेजने के दिन से 30 दिन के अंदर फ़ोटो डिलीट कर देते हैं। मैं [FOUNDER NAME]। [BUYER NAME] जी, हाँ लिखिए।
--- ENGLISH ---
If you do not buy, we delete your photos within 7 days of the day they arrive. If you buy, we delete your photos within 30 days of the day we send the clean film. I am [FOUNDER NAME]. [BUYER NAME], please reply YES.
"""
MINIMAL_ADS = """=== IN-1 | INDIA | made-up ad ===
--- PICTURE OR CLIP ---
A frame of a sample film. AI-assisted.
--- PRIMARY TEXT ---
Poori film pehle dekhiye. Rs 999. Film AI ki madad se banti hai. [FOUNDER NAME] se baat kijiye.
--- HEADLINE ---
Poori film dekhiye
"""
ANCHOR = '<p style="margin-top:10px">We are a small new team in India.</p>'
ANCHOR_OPEN = ANCHOR[:-4] + " "
FILLED = {
    "founder_name": "Test Person", "founder_photo": "media/founder.jpg", "city": "Test City",
    "business_name": "Test Business", "business_address": "1 Test Road", "payment_name": "Test Payee",
    "whatsapp_digits": "910000000000", "whatsapp_display": "+91 00000 00000", "email": "test@example.invalid",
    "tax_line_en": "Made-up tax line.", "tax_line_hinglish": "Made-up tax line.",
    "site_url": "https://example.invalid", "policy_date": "1 January 2027", "grievance_name": "Test Person",
    "voice_service": "Test Voice Service", "governing_law": "Made-up law line",
    "hinglish_checked_by": "Test Reader", "card_provider": "Test Card Provider",
    "card_statement_name": "TEST PAYEE", "tax_line_abroad": "Made-up tax line.",
    "samples": [{"title": "Made-up", "video": "media/samples/1.mp4", "poster": "media/samples/1.jpg",
                 "page_consent_date": "2027-01-10"}],
    "music_tracks": [{"title": "Made-up track", "file": "media/music/1.mp3"}],
}


def write(folder, name, text):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def edit(folder, name, old, new):
    path = os.path.join(folder, name)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if old not in text:
        raise AssertionError("%s does not contain %r" % (name, old))
    write(folder, name, text.replace(old, new))


def set_config(folder, **values):
    config = kitconfig.load_config(os.path.join(folder, "config.js"))
    config.update(values)
    write(folder, "config.js", "window.KIT_CONFIG = " + json.dumps(config, ensure_ascii=False, indent=2) + ";\n")


def strip_team_notes(folder, name):
    """What a person does once each TEAM note is filled or confirmed: delete it."""
    path = os.path.join(folder, name)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    text = re.sub(r'<p class="team">\[TEAM:[^\]]*\]</p>\n', "", text)
    text = re.sub(r'\s*<p><span class="team">\[TEAM:[^\]]*\]</span></p>', "", text)
    text = re.sub(r' <span class="team">\[TEAM:[^\]]*\]</span>', "", text)
    write(folder, name, text)


def ready_kit(test):
    """A throwaway kit in which everything a person must do has been done (with made-up
    values): the real offer pages, and a small policy page, pack and ad that state the
    delete periods the standard way. Publish mode passes on it. Returns its folder."""
    folder = tempfile.mkdtemp(prefix="kit_publish_test_")
    test.addCleanup(shutil.rmtree, folder, ignore_errors=True)
    for name in ("config.js", "index.html", "abroad.html"):
        shutil.copy(os.path.join(ROOT, name), os.path.join(folder, name))
    write(folder, os.path.join("policies", "privacy.html"), MINIMAL_POLICY)
    write(folder, os.path.join("whatsapp", "message_pack.txt"), MINIMAL_PACK)
    write(folder, os.path.join("docs", "ad_drafts.txt"), MINIMAL_ADS)
    settings = json.loads(read("tools", "film_settings.json"))
    settings["preview_marker"]["file"] = "media/preview_word.wav"
    write(folder, os.path.join("tools", "film_settings.json"), json.dumps(settings))
    for name in ("media/preview_word.wav", "media/samples/1.mp4", "media/samples/1.jpg", "media/founder.jpg",
                 "media/music/1.mp3"):
        write(folder, name, "made-up bytes")
    set_config(folder, **FILLED)
    strip_team_notes(folder, "index.html")
    strip_team_notes(folder, "abroad.html")
    return folder


def publish(folder, market="india"):
    out = io.StringIO()
    argv = ["--publish"] + (["abroad"] if market == "abroad" else [])
    code = check_pages.main(argv, out=out, root=folder)
    return code, out.getvalue()


def everyday(folder):
    out = io.StringIO()
    code = check_pages.main([], out=out, root=folder)
    return code, out.getvalue()


class EverydayMode(unittest.TestCase):
    def test_the_real_kit_passes(self):
        code, text = everyday(ROOT)
        self.assertEqual(code, 0, text)
        self.assertIn("Structure, honesty and first-plan rules: nothing found.", text)
        self.assertIn("Both locks hold.", text)
        self.assertIn("run it with --publish", text)

    def test_the_ready_kit_passes_too(self):
        code, text = everyday(ready_kit(self))
        self.assertEqual(code, 0, text)

    def test_structure_a_missing_section_is_caught(self):
        folder = ready_kit(self)
        edit(folder, "index.html", '<section id="en-promise">', '<section id="en-pledge">')
        code, text = everyday(folder)
        self.assertEqual(code, 1)
        self.assertIn('index.html:1: structure: the section id="en-promise" is missing', text)

    def test_structure_the_sample_block_must_come_first_and_ship_hidden(self):
        folder = ready_kit(self)
        edit(folder, "index.html", '<section id="sample-top" hidden>', '<section id="sample-top">')
        self.assertIn("structure: the first thing in <main> must be", everyday(folder)[1])
        folder = ready_kit(self)
        edit(folder, "index.html", "<main>\n", "<main>\n<p>Welcome. AI-assisted.</p>\n")
        self.assertIn("structure: the first thing in <main> must be", everyday(folder)[1])

    def test_structure_a_typed_in_video_a_form_or_an_outside_file_is_caught(self):
        for added, wanted in (
            ('<video src="media/samples/1.mp4"></video>', "<video> typed into the page"),
            ('<form action="/order"><input name="phone"></form>', "<form> on an offer page"),
            ('<script src="https://example.invalid/a.js"></script>', "loads a script other than config.js"),
            ('<a href="https://wa.me/910000000000">Chat</a>', "exactly one WhatsApp button"),
        ):
            folder = ready_kit(self)
            edit(folder, "index.html", "</main>", added + "\n</main>")
            code, text = everyday(folder)
            with self.subTest(wanted):
                self.assertEqual(code, 1)
                self.assertIn(wanted, text)

    def test_structure_an_unknown_config_key_is_caught(self):
        folder = ready_kit(self)
        edit(folder, "index.html", "</main>", '<p data-cfg="no_such_key">x</p>\n</main>')
        self.assertIn('uses the config key "no_such_key"', everyday(folder)[1])

    def test_honesty_a_page_that_does_not_say_ai_assisted_is_caught(self):
        folder = ready_kit(self)
        write(folder, os.path.join("policies", "about.html"), "<h1>About</h1><p>We make films.</p>")
        code, text = everyday(folder)
        self.assertEqual(code, 1)
        self.assertIn('policies/about.html:1: honesty: the page never says "AI-assisted"', text)

    def test_honesty_counts_moving_photos_paid_extras_and_deadlines_are_caught(self):
        cases = (
            ("index.html", ANCHOR,
             ANCHOR_OPEN + "250 films made so far.</p>", "a count of customers or films"),
            ("index.html", ANCHOR,
             ANCHOR_OPEN + "Ask for face movement on one photo.</p>",
             "offers a moving photo or a paid extra"),
            ("index.html", "<p>One payment. No subscription. No paid extras.</p>",
             "<p>One payment. An HD upgrade costs Rs 200.</p>", "offers a moving photo or a paid extra"),
            ("index.html", ANCHOR,
             ANCHOR_OPEN + "Offer ends on Sunday.</p>", "pushes the buyer"),
            (os.path.join("docs", "ad_drafts.txt"), "Poori film dekhiye\n", "Poori film dekhiye. 500 happy families\n",
             "ad IN-1 (headline): a count of customers or films"),
            (os.path.join("whatsapp", "message_pack.txt"), "please reply YES.",
             "please reply YES. Hurry, only 2 slots left.", "message 04A (english): pushes the buyer"),
        )
        for name, old, new, wanted in cases:
            folder = ready_kit(self)
            edit(folder, name, old, new)
            code, text = everyday(folder)
            with self.subTest(wanted):
                self.assertEqual(code, 1, text)
                self.assertIn(wanted, text)
        # The page's own promise that there is none is not an offer.
        self.assertEqual(check_pages.offer_text("One payment. No subscription. No paid extras.").count("extra"), 0)

    def test_first_plan_phrases_are_caught(self):
        cases = (
            ("Abroad the price is $29.", '"$29"'),
            ("You get a 15-second preview clip.", '"15-second"'),
            ("We add face movement if you ask.", '"face movement"'),
            ("Pay by a Razorpay link.", '"Razorpay"'),
            ("Choose 1 of 6 licensed tracks.", '"1 of 6"'),
            ("You also get a 30-second vertical cut for status.", '"30-second"'),
            ("We send a short recording of the narrator saying each name.", '"recording of the narrator saying"'),
            ("One free round of changes on the film.", '"free round of changes"'),
            ("Abroad you can pay by UPI from an Indian bank account.", '"Indian bank account"'),
            ("Add your own 20-second voice message at the end.", '"20-second voice message"'),
        )
        for sentence, wanted in cases:
            folder = ready_kit(self)
            edit(folder, "index.html", ANCHOR,
                 ANCHOR_OPEN + "%s</p>" % sentence)
            code, text = everyday(folder)
            with self.subTest(sentence):
                self.assertEqual(code, 1, text)
                self.assertIn("first-plan:", text)
                self.assertIn(wanted, text)

    def test_first_plan_thirty_days_for_a_buyer_who_did_not_pay_is_caught(self):
        folder = ready_kit(self)
        edit(folder, "index.html", ANCHOR,
             "<p>If you do not buy, we delete your photos within 30 days of the day they arrive.</p>")
        code, text = everyday(folder)
        self.assertEqual(code, 1)
        self.assertIn("delete-period: unpaid buyers: says 30 days, config.js says 7", text)
        folder = ready_kit(self)
        edit(folder, "index.html", ANCHOR,
             "<p>Photos are deleted within 30 days.</p>")
        self.assertIn("a delete period that does not say which buyers it is for", everyday(folder)[1])

    def test_named_files_get_the_review_rules_only(self):
        folder = ready_kit(self)
        path = os.path.join(folder, "one.html")
        write(folder, "one.html", "<h1>Films</h1><p>You get a 15-second clip.</p>")
        out = io.StringIO()
        self.assertEqual(check_pages.main([path], out=out), 0)


class PublishMode(unittest.TestCase):
    def test_the_ready_kit_is_ready(self):
        folder = ready_kit(self)
        code, text = publish(folder)
        self.assertEqual(code, 0, text)
        self.assertIn("READY (india): nothing found", text)
        self.assertIn("Nothing was published: this tool only reads.", text)

    def test_the_real_kit_is_not_ready_and_says_why(self):
        code, text = publish(ROOT)
        self.assertEqual(code, 1)
        self.assertIn("NOT READY TO PUBLISH (india)", text)
        for kind in ("blank:", "team-note:", "samples:", "music:", "marker:", "native-speaker:", "draft:", "button:"):
            with self.subTest(kind):
                self.assertIn(" " + kind + " ", text)
        self.assertIn("founder_name is not filled, so a blank shows in: index.html", text)
        self.assertIn("the sample list is empty", text)
        # It reads only: nothing in the repo changed, and nothing for buyers abroad was looked at.
        self.assertNotIn("abroad.html:", text)

    def test_a_config_placeholder_is_a_visible_blank(self):
        folder = ready_kit(self)
        set_config(folder, payment_name="[NAME ON PAYMENT SCREEN]")
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("config.js:1: blank: payment_name is not filled, so a blank shows in: index.html", text)
        self.assertIn("1 thing to fix", text)

    def test_a_blank_typed_into_the_page_or_a_message_is_caught(self):
        folder = ready_kit(self)
        edit(folder, "index.html", ANCHOR,
             ANCHOR_OPEN[:-2] + ", in [TEAM CITY].</p>")
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("blank: a blank in the page text: [TEAM CITY]", text)
        folder = ready_kit(self)
        edit(folder, os.path.join("whatsapp", "message_pack.txt"), "please reply YES.",
             "please reply YES. Our services are [SERVICE NAMES].")
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("message 04A (english): a blank only the team can fill: [SERVICE NAMES]", text)
        # A blank filled for each buyer in the chat is not the team's blank.
        self.assertNotIn("[BUYER NAME]", text)

    def test_a_team_note_is_caught(self):
        folder = ready_kit(self)
        edit(folder, "index.html", ANCHOR,
             ANCHOR_OPEN + '<span class="team">[TEAM: confirm this.]</span></p>')
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("team-note: a TEAM note is visible: [TEAM: confirm this.]", text)
        # The three notes the real page ships with are each caught.
        self.assertEqual(len(re.findall(r"^index\.html:\d+: team-note:", publish(ROOT)[1], re.M)), 5)

    def test_an_empty_sample_list_or_a_missing_film_file_is_caught(self):
        folder = ready_kit(self)
        set_config(folder, samples=[])
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("samples: the sample list is empty", text)
        folder = ready_kit(self)
        set_config(folder, samples=[{"title": "x", "video": "media/samples/1.mp4", "page_consent_date": ""}])
        self.assertIn("samples: the sample list is empty", publish(folder)[1])   # no page consent, not listed
        folder = ready_kit(self)
        os.remove(os.path.join(folder, "media", "samples", "1.mp4"))
        self.assertIn("samples lists media/samples/1.mp4, which is not there", publish(folder)[1])

    def test_a_listed_photo_or_track_that_is_not_there_is_caught(self):
        folder = ready_kit(self)
        os.remove(os.path.join(folder, "media", "founder.jpg"))
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("files: founder_photo names media/founder.jpg, which is not there", text)
        folder = ready_kit(self)
        os.remove(os.path.join(folder, "media", "music", "1.mp3"))
        self.assertIn("files: music_tracks lists media/music/1.mp3, which is not there", publish(folder)[1])

    def test_a_page_that_speaks_of_licensed_music_needs_a_listed_track(self):
        folder = ready_kit(self)
        set_config(folder, music_tracks=[])
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertRegex(text, r"index\.html:\d+: music: says the film has music we hold a licence for, but "
                               r"music_tracks in config\.js lists no track")
        # The real kit lists no track yet, and the page says there is licensed music.
        self.assertIn(" music: ", publish(ROOT)[1])
        # A page that does not speak of licensed music is not asked for a track.
        folder = ready_kit(self)
        set_config(folder, music_tracks=[])
        for old, new in (("Music we hold a licence for. ", ""), ("Music jiska licence hamare paas hai. ", "")):
            edit(folder, "index.html", old, new)
        self.assertEqual(publish(folder)[0], 0, publish(folder)[1])

    def test_notes_for_the_lawyer_and_the_team_left_on_a_policy_page_are_caught(self):
        folder = ready_kit(self)
        edit(folder, os.path.join("policies", "privacy.html"), "</body>",
             "<aside><h2>For the lawyer and the team (remove before launch)</h2>"
             "<ul><li>Confirm the wording with the accountant.</li></ul></aside></body>")
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("policies/privacy.html:", text)
        self.assertIn("team-note: the notes for the lawyer and the team are still on the page", text)
        # Each of the six real drafts ends with such a block today.
        real = publish(ROOT)[1]
        self.assertEqual(len(re.findall(r"^policies/\w+\.html:\d+: team-note: the notes for the lawyer", real, re.M)), 6)

    def test_delete_periods_that_disagree_are_caught(self):
        # the policy says another number
        folder = ready_kit(self)
        edit(folder, os.path.join("policies", "privacy.html"), "within 7 days of the day they arrive",
             "within 30 days of the day they arrive")
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("policies/privacy.html:3: delete-period: unpaid buyers: says 30 days, config.js says 7", text)
        # a message says another number
        folder = ready_kit(self)
        edit(folder, os.path.join("whatsapp", "message_pack.txt"), "saaf film bhejne ke din se 30 din ke andar",
             "saaf film bhejne ke din se 60 din ke andar")
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("message 04A (hinglish): paid buyers: says 60 days, config.js says 30", text)
        # the config changes and the texts do not follow
        folder = ready_kit(self)
        set_config(folder, unpaid_delete_days=5)
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("unpaid buyers: says 7 days, config.js says 5", text)
        # the policies say nothing at all
        folder = ready_kit(self)
        write(folder, os.path.join("policies", "privacy.html"), "<h1>Privacy</h1><p>AI-assisted.</p>")
        text = publish(folder)[1]
        self.assertIn("the policy pages do not state the delete period for unpaid buyers", text)
        self.assertIn("the policy pages do not state the delete period for paid buyers", text)
        # the start of the 7 days is not said
        folder = ready_kit(self)
        edit(folder, os.path.join("policies", "privacy.html"), "within 7 days of the day they arrive", "within 7 days")
        self.assertIn("does not say the 7 days are counted from the day the photos arrive", publish(folder)[1])

    def test_a_spoken_preview_without_a_recording_is_caught(self):
        folder = ready_kit(self)
        settings = json.loads(read("tools", "film_settings.json"))
        self.assertEqual(settings["preview_marker"]["file"], "")       # the kit ships with no recording
        write(folder, os.path.join("tools", "film_settings.json"), json.dumps(settings))
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn('marker: says a voice says "preview" in the preview, but tools/film_settings.json names no '
                      "marker recording", text)
        self.assertIn("1 thing to fix", text)
        # a recording that is named but is not there is caught too
        folder = ready_kit(self)
        os.remove(os.path.join(folder, "media", "preview_word.wav"))
        self.assertIn("names media/preview_word.wav, which is not there", publish(folder)[1])

    def test_unread_hinglish_a_draft_policy_and_a_dead_button_are_caught(self):
        folder = ready_kit(self)
        set_config(folder, hinglish_checked_by="")
        self.assertIn("native-speaker: hinglish_checked_by is empty", publish(folder)[1])
        folder = ready_kit(self)
        edit(folder, os.path.join("policies", "privacy.html"), "<h1>Privacy</h1>",
             "<p>DRAFT: a lawyer must review this before it goes live</p><h1>Privacy</h1>")
        self.assertIn("draft: still carries its DRAFT line", publish(folder)[1])
        folder = ready_kit(self)
        set_config(folder, whatsapp_digits="")
        self.assertIn("button: whatsapp_digits is not set", publish(folder)[1])

    def test_everyday_problems_also_stop_a_publish(self):
        folder = ready_kit(self)
        edit(folder, "index.html", ANCHOR,
             ANCHOR_OPEN + "You get a 15-second preview clip.</p>")
        code, text = publish(folder)
        self.assertEqual(code, 1)
        self.assertIn("first-plan:", text)

    def test_abroad_is_refused_while_locked_and_checked_once_open(self):
        folder = ready_kit(self)
        code, text = publish(folder, "abroad")
        self.assertEqual(code, 1)
        self.assertIn("REFUSED: card_route_live is false in config.js.", text)
        self.assertNotIn("READY", text)
        set_config(folder, card_route_live=True)
        edit(folder, "abroad.html", '<meta name="robots" content="noindex">\n', "")
        code, text = publish(folder, "abroad")
        self.assertEqual(code, 0, text)
        self.assertIn("READY (abroad)", text)
        # and with the lock open a blank on the abroad page stops it
        set_config(folder, card_route_live=True, card_provider="[CARD PAYMENT PROVIDER]")
        code, text = publish(folder, "abroad")
        self.assertEqual(code, 1)
        self.assertIn("card_provider is not filled, so a blank shows in: abroad.html", text)

    def test_india_publish_does_not_read_what_the_card_lock_holds(self):
        folder = ready_kit(self)
        set_config(folder, card_provider="[CARD PAYMENT PROVIDER]")
        self.assertEqual(publish(folder)[0], 0)

    def test_wrong_use_is_explained(self):
        out = io.StringIO()
        self.assertEqual(check_pages.main(["--publish", "mars"], out=out, root=ROOT), 2)
        self.assertIn("--publish abroad", out.getvalue())

    def test_publish_mode_changes_no_file(self):
        folder = ready_kit(self)
        before = {name: os.path.getmtime(os.path.join(base, name))
                  for base, _, files in os.walk(folder) for name in files}
        publish(folder)
        after = {name: os.path.getmtime(os.path.join(base, name))
                 for base, _, files in os.walk(folder) for name in files}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
