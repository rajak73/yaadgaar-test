"""Six policy drafts: each marked DRAFT, each from config.js, nothing invented,
and in line with offer v3: the offer page, the message pack and config.js."""

import os
import re
import unittest

from helpers import ROOT, page_text, read, tags

import check_pages
import fill_pack
import kitconfig

PAGES = ["about", "contact", "delivery", "refund", "terms", "privacy"]
DRAFT_LINE = "DRAFT: a lawyer must review this before it goes live"


class PolicyPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = kitconfig.load_config()
        cls.html = {name: read("policies", name + ".html") for name in PAGES}
        cls.text = {name: page_text(html) for name, html in cls.html.items()}
        cls.tags = {name: tags(html) for name, html in cls.html.items()}

    def test_all_six_pages_exist(self):
        for name in PAGES:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "policies", name + ".html")))

    def test_draft_line_is_the_first_thing_on_every_page(self):
        for name in PAGES:
            self.assertTrue(
                self.text[name].startswith(DRAFT_LINE),
                "%s must start with the draft line" % name,
            )
            self.assertIn("DRAFT", self.html[name].split("<title>", 1)[1].split("</title>", 1)[0])

    def test_every_page_says_the_films_are_ai_assisted(self):
        for name in PAGES:
            self.assertIn("Every film we make is AI-assisted.", self.text[name])
            self.assertIn("The narrator is an AI voice.", self.text[name])

    def test_names_addresses_and_numbers_come_from_config(self):
        for name in PAGES:
            for _, attrs in self.tags[name]:
                if "data-cfg" in attrs:
                    self.assertIn(attrs["data-cfg"], self.cfg, name)
            text = self.text[name]
            self.assertNotRegex(text, r"\d{7,}", "%s: a phone-like number is typed in" % name)
            self.assertNotRegex(text, r"[\w.]+@[\w.]+\.\w+", "%s: an email is typed in" % name)
            self.assertNotIn(self.cfg["brand_name"], self.html[name])
            scripts = [a.get("src") for t, a in self.tags[name] if t == "script"]
            self.assertEqual(scripts, ["../config.js", "policy.js"])

    def test_placeholders_only_as_config_slots_or_marked_team_notes(self):
        for name in PAGES:
            left = re.findall(r"\[[^\]]*\]", self.text[name])
            for item in left:
                self.assertRegex(
                    item,
                    r"^\[(TEAM|LAWYER|ACCOUNTANT) (TO|\.\.\.)",
                    "%s: unexpected placeholder %s" % (name, item),
                )

    def test_contact_page_uses_config_for_every_detail(self):
        html = self.html["contact"]
        for key in ("whatsapp_display", "email", "business_name", "business_address",
                    "founder_name", "city", "grievance_name"):
            self.assertIn('data-cfg="%s"' % key, html)
        self.assertIn("We never ask for an OTP or PIN.", self.text["contact"])

    def test_privacy_covers_the_five_points(self):
        text = self.text["privacy"]
        self.assertIn("We use them only for your film.", text)
        self.assertIn("If you do not buy, we delete your photos within %d days of the day they arrive."
                      % self.cfg["unpaid_delete_days"], text)
        self.assertIn("If you buy, we delete your photos within %d days of the day we send the clean film, "
                      "or sooner if you ask." % self.cfg["paid_delete_days"], text)
        self.assertIn("Sooner, on request.", text)
        self.assertIn("For photos of children we need a parent's consent.", text)
        self.assertIn("We show a film as a sample only with separate written consent.", text)

    def test_privacy_says_where_ai_services_get_data(self):
        text = self.text["privacy"]
        self.assertIn("AI writing service", text)
        self.assertIn("Your photos are not sent to it.", text)
        self.assertIn("AI voice service", text)
        self.assertIn('data-cfg="voice_service"', self.html["privacy"])
        self.assertIn('data-cfg="writing_service"', self.html["privacy"])
        self.assertIn("We do not copy anyone's voice.", text)
        self.assertIn("Our film tools do not send your photos to any AI service", text)
        self.assertIn("Two outside AI services get text only", text)
        self.assertIn("Those two services may keep that text for their own period. We cannot delete it there.", text)
        self.assertIn("The small marked preview we sent you stays on your phone. We cannot take it back.", text)

    def test_delete_periods_agree_with_the_page_the_messages_and_config(self):
        kit = check_pages.load_kit()
        policies = sorted(rel for rel in kit["pages"] if rel.startswith("policies/"))
        places = {
            "the offer page": check_pages.customer_units(kit, pages=["index.html"], messages=False, ads=False,
                                                         market="india"),
            "the policy pages": check_pages.customer_units(kit, pages=policies, messages=False, ads=False,
                                                           market="india"),
            "the messages": check_pages.customer_units(kit, pages=[], messages=True, ads=False, market="india"),
        }
        for name, units in places.items():
            self.assertEqual([str(p) for p in check_pages.delete_period_problems(kit, units)], [], name)
            stated = {who for _, _, _, text, _ in units for _, _, who in check_pages.delete_statements(text)}
            self.assertEqual(stated, {"unpaid", "paid"}, name)
        # so publish mode has nothing to say about delete periods in the real kit
        self.assertEqual([p for p in check_pages.publish_problems(kit, "india") if p.kind == "delete-period"], [])

    def test_no_phrase_of_the_first_plan_is_left(self):
        kit = check_pages.load_kit()
        self.assertEqual([str(p) for p in check_pages.first_plan_problems(kit)], [])
        for name in PAGES:
            self.assertNotRegex(self.text[name],
                                r"(?i)voice message|parents' (?:WhatsApp )?number|watermark|limited number|"
                                r"within 1 hour|Never across a face|50th", name)

    def test_the_product_is_described_as_on_the_offer_page(self):
        page = read("index.html")
        changes = ("You can ask us to fix four things: a name, a fact, a photo or the music. If a fact is wrong, "
                   "we correct it or take it out. We do not reword the story. If the story does not feel right "
                   "to you, do not pay. You owe nothing.")
        self.assertIn(changes, page)
        self.assertIn(changes, self.text["refund"])
        self.assertIn(changes, self.text["terms"])
        self.assertIn(changes, fill_pack.find_message(fill_pack.load_pack(), "06")["text"]["english"])
        for name in ("about", "terms"):
            self.assertIn("A 60-second film (10 to 15 photos) or a 2-minute film (20 to 30 photos)", self.text[name])
            self.assertIn("Software writes the script, makes the narrator's voice and builds the film.",
                          self.text[name])
            self.assertIn("Photos stay still, with slow zoom and pan.", self.text[name])
        delivery = self.text["delivery"]
        self.assertIn("The preview is your whole film, start to end.", delivery)
        self.assertIn('a "PREVIEW" band that keeps moving across the picture', delivery)
        self.assertIn("One file: the clean Full HD film.", delivery)
        self.assertIn("We have not tested it on a large LED wall, so we do not promise it there.", delivery)
        self.assertIn("Rs 999 for 60 seconds. Rs 1,499 for 2 minutes.", self.text["terms"])

    def test_everything_for_buyers_abroad_is_behind_the_card_lock(self):
        kit = check_pages.load_kit()
        self.assertEqual([str(p) for p in check_pages.lock_problems(kit)], [])
        terms = kit["pages"]["policies/terms.html"]
        locked = [b["text"] for b in terms.blocks if b["lock"] == "card_route_live"]
        self.assertTrue(any("$49 for 60 seconds. $69 for 2 minutes." in text for text in locked))
        for name in PAGES:
            page = kit["pages"]["policies/%s.html" % name]
            for block in page.blocks:
                if block["lock"] != "card_route_live":
                    self.assertNotRegex(block["text"], r"\$\s?\d|US dollars|by card", name)
            for _, _, key, hidden in page.locks:
                self.assertEqual(key, "card_route_live")
                self.assertTrue(hidden, "%s: a locked part must ship hidden" % name)
        script = read("policies", "policy.js")
        self.assertIn("if (C.card_route_live === true) {", script)
        self.assertEqual(script.count(".hidden = false"), 1)

    def test_a_policy_script_that_opens_the_lock_too_easily_is_caught(self):
        import shutil
        import tempfile
        folder = tempfile.mkdtemp(prefix="kit_policy_test_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        shutil.copy(os.path.join(ROOT, "config.js"), folder)
        shutil.copytree(os.path.join(ROOT, "policies"), os.path.join(folder, "policies"))
        path = os.path.join(folder, "policies", "policy.js")
        with open(path, encoding="utf-8") as handle:
            script = handle.read()
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(script.replace("C.card_route_live === true", "C.card_route_live"))
        problems = [str(p) for p in check_pages.lock_problems(check_pages.load_kit(folder))]
        self.assertTrue(any("policies/policy.js" in line and "=== true" in line for line in problems), problems)

    def test_refund_page_keeps_the_promise_as_written(self):
        text = self.text["refund"]
        self.assertIn("Late: if the film misses the date and time we wrote in the chat, you get a full refund, "
                      "and you still get the film.", text)
        self.assertIn("Not happy: tell us within 3 days of getting the clean film. Full refund. "
                      "We start the refund the same day.", text)
        self.assertIn("You pay only after you have watched your whole film.", text)
        self.assertIn("We never ask for an OTP or PIN", text)
        self.assertIn("We never send a collect request.", text)
        # the same promise, in the same words, as the offer page
        page = read("index.html")
        self.assertIn("if the film misses the date and time we wrote in the chat, you get a full refund, "
                      "and you still get the film.", page)
        self.assertIn("tell us within 3 days of getting the clean film. Full refund. We start the refund the same day.",
                      page)

    def test_delivery_is_digital_on_whatsapp(self):
        text = self.text["delivery"]
        self.assertIn("Every film is a digital file.", text)
        self.assertIn("The clean film reaches you on WhatsApp within 24 hours of payment.", text)
        self.assertIn("Order at least 3 days before the function.", text)

    def test_terms_state_the_refusals(self):
        text = self.text["terms"]
        self.assertIn(
            "No film songs. No copied voices. No celebrity faces or voices. "
            "We do not make a person who has died speak or move.",
            text,
        )
        self.assertIn("HAAN or YES", text)

    def test_no_forms_no_outside_files_no_reviews(self):
        for name in PAGES:
            for tag, attrs in self.tags[name]:
                self.assertNotIn(tag, ("form", "input", "iframe", "img", "video", "link"))
                for key in ("id", "class"):
                    self.assertNotRegex(attrs.get(key) or "", r"review|rating|testimon")
            self.assertEqual(re.findall(r"https?://", self.html[name]), [], name)

    def test_pages_link_to_each_other_and_back(self):
        for name in PAGES:
            hrefs = [a.get("href") for t, a in self.tags[name] if t == "a"]
            self.assertIn("../index.html", hrefs)
            for other in PAGES:
                if other != name:
                    self.assertIn(other + ".html", hrefs, "%s does not link to %s" % (name, other))

    def test_offer_page_links_to_all_six(self):
        hrefs = [a.get("href") for t, a in tags(read("index.html")) if t == "a"]
        for name in PAGES:
            self.assertIn("policies/%s.html" % name, hrefs)

    def test_every_local_link_points_to_a_file_that_exists(self):
        pages = {"index.html": read("index.html")}
        pages.update({"policies/%s.html" % n: h for n, h in self.html.items()})
        for path, html in pages.items():
            base = os.path.dirname(os.path.join(ROOT, path))
            for tag, attrs in tags(html):
                target = attrs.get("href") if tag == "a" else attrs.get("src") if tag == "script" else None
                if not target or target.startswith("#"):
                    continue
                self.assertTrue(
                    os.path.isfile(os.path.normpath(os.path.join(base, target))),
                    "%s links to a missing file: %s" % (path, target),
                )

    def test_filler_script_writes_text_only(self):
        script = read("policies", "policy.js")
        self.assertIn("textContent", script)
        self.assertNotIn("innerHTML", script)


if __name__ == "__main__":
    unittest.main()
