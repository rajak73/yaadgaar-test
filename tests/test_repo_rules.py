"""Rules for the whole repo, the team README and the CI file.

One brand name in one place, no secrets, AI said on every page, standard
library only, nothing the kit needs hidden by the ignore file, and a README
whose commands and numbers match the tools. No network.
"""

import ast
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT, html_pages, page_text, read

import fill_pack
import kitconfig
import script_writer
import tracker

# Folders that hold a family's data or local tool state. Never read, never committed.
PRIVATE_DIRS = {"orders", "renders", "media", "__pycache__", "node_modules"}
TEXT_ENDINGS = (".py", ".js", ".html", ".txt", ".md", ".json", ".yml", ".yaml", ".css", ".cfg", ".toml")
README = "README.md"
CI_FILE = os.path.join(".github", "workflows", "ci.yml")


def repo_files(private=False):
    """Every file in the repo as a path relative to the root. The .git folder,
    local tool folders and (unless private=True) the private folders are left out."""
    found = []
    for folder, dirs, files in os.walk(ROOT):
        rel_folder = os.path.relpath(folder, ROOT)
        keep = []
        for name in dirs:
            if name in (".git", ".claude", "__pycache__", "node_modules"):
                continue
            if not private and name in PRIVATE_DIRS:
                continue
            keep.append(name)
        dirs[:] = sorted(keep)
        for name in sorted(files):
            if name == ".DS_Store" or name.endswith(".pyc"):
                continue
            found.append(os.path.normpath(os.path.join(rel_folder, name)))
    return found


def text_files():
    names = [name for name in repo_files() if name.endswith(TEXT_ENDINGS) or os.path.basename(name) == ".gitignore"]
    names.append(os.path.join("media", "README.txt"))
    return names


def readme_blocks():
    """The lines inside the README's fenced code blocks."""
    lines, inside = [], False
    for line in read(README).split("\n"):
        if line.startswith("```"):
            inside = not inside
        elif inside:
            lines.append(line)
    return lines


def readme_commands(tool):
    """Argument lists of every 'python3 tools/<tool> ...' line in the README's code blocks."""
    prefix = "python3 tools/%s" % tool
    return [shlex.split(line)[2:] for line in readme_blocks() if line.strip().startswith(prefix)]


def readme_section(number):
    """Text of one numbered '## N. Title' section of the README."""
    text = read(README)
    start = re.search(r"^## %d\. .*$" % number, text, re.M)
    if not start:
        return ""
    rest = text[start.end():]
    end = re.search(r"^## \d+\. ", rest, re.M)
    return rest[:end.start()] if end else rest


class BrandNameInOnePlace(unittest.TestCase):
    def test_only_config_js_spells_the_brand_name(self):
        brand = kitconfig.load_config()["brand_name"]
        words = [re.escape(word) for word in brand.split()]
        self.assertTrue(words)
        pattern = re.compile(r"[\s_-]*".join(words), re.I)
        for name in text_files():
            if name == "config.js":
                continue
            with self.subTest(name):
                self.assertIsNone(pattern.search(read(name)),
                                  "%s spells the brand name. Read it from config.js instead." % name)

    def test_config_js_spells_it_once(self):
        brand = kitconfig.load_config()["brand_name"]
        self.assertEqual(read("config.js").count(brand), 1)


class NoSecretsInTheRepo(unittest.TestCase):
    SHAPES = (
        r"sk-ant-[A-Za-z0-9_-]{8,}",
        r"\bsk-[A-Za-z0-9]{20,}",
        r"rzp_(?:live|test)_[A-Za-z0-9]{6,}",
        r"\bAKIA[0-9A-Z]{16}\b",
        r"\bghp_[A-Za-z0-9]{20,}",
        r"\bEAA[A-Za-z0-9]{40,}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"(?:API_KEY|SECRET|TOKEN|PASSWORD)\s*[=:]\s*[\"']?[A-Za-z0-9_\-]{16,}",
    )

    def test_no_key_shaped_text_in_any_file(self):
        shapes = [re.compile(shape) for shape in self.SHAPES]
        for name in text_files():
            text = read(name)
            for shape in shapes:
                with self.subTest(name, shape=shape.pattern):
                    self.assertIsNone(shape.search(text))

    def test_no_env_file_is_kept_in_the_repo(self):
        for name in repo_files():
            self.assertFalse(os.path.basename(name).startswith(".env"), name)

    def test_the_ignore_file_keeps_private_things_out(self):
        lines = [line.strip() for line in read(".gitignore").split("\n")]
        for wanted in (".env", ".env.*", "*.sqlite", "*.db", "orders/", "renders/", "media/*"):
            self.assertIn(wanted, lines)

    def test_the_key_comes_from_the_environment_only(self):
        self.assertEqual(script_writer.KEY_ENV, "ANTHROPIC_API_KEY")
        source = read("tools", "script_writer.py")
        self.assertIn("environ.get(KEY_ENV)", source)
        self.assertNotRegex(source, r"x-api-key[\"']\s*:\s*[\"']")


class EveryPageSaysAiAssisted(unittest.TestCase):
    def test_each_page_says_it(self):
        pages = html_pages()
        self.assertEqual(len(pages), 10)
        self.assertIn("abroad.html", pages)
        for name in pages:
            with self.subTest(name):
                self.assertIn("AI-assisted", page_text(read(name)))


class PhotosStayStill(unittest.TestCase):
    """The founders' decision: photos stay still, no moving photos and no paid add-ons.
    Nothing a buyer or the person in the chat reads may offer either one. The refusal
    lines stay: "we do not make a person who has died speak or move"."""

    OFFERS = (
        r"face movement", r"moving[- ]photo", r"moving clip", r"photos? (that|which) moves?",
        r"chehre mein movement", r"movement maang", r"animated? (photo|face)",
        r"add-?ons?\b", r"paid extras?", r"extra charge", r"upgrade",
    )
    # What the kit's own notes say about the rule itself is not an offer.
    ALLOWED = (r"no moving[- ]photo", r"no paid extra", r"no paid add-?ons?", r"no moving photos")

    def customer_files(self):
        files = ["index.html", "abroad.html", "config.js", os.path.join("whatsapp", "message_pack.txt"),
                 os.path.join("docs", "ad_drafts.txt")]
        files += [os.path.join("policies", name) for name in sorted(os.listdir(os.path.join(ROOT, "policies")))]
        return files

    def test_no_page_offer_text_or_reply_offers_a_moving_photo_or_an_add_on(self):
        found = []
        for name in self.customer_files():
            for number, line in enumerate(read(name).splitlines(), 1):
                low = line.lower()
                for allowed in self.ALLOWED:
                    low = re.sub(allowed, "", low)
                for pattern in self.OFFERS:
                    if re.search(pattern, low):
                        found.append("%s:%d: %s" % (name, number, line.strip()[:90]))
                        break
        self.assertEqual(found, [], "photos stay still and there is no add-on; remove these lines")

    def test_the_refusal_lines_are_still_there(self):
        self.assertIn("We do not make a person who has died speak or move.", read("index.html"))
        self.assertIn("unhe hum bolta ya hilta hua nahi dikhate", read("index.html"))
        self.assertIn("What we never do:</b> make a face move or speak.", read("index.html"))
        self.assertIn("we do not make a person who has died speak or move", read("whatsapp", "message_pack.txt"))

    def test_the_page_still_says_photos_stay_as_they_are(self):
        page = read("index.html")
        self.assertIn("Your photos stay still, with slow zoom and pan.", page)
        self.assertIn("Aapki photos still rehti hain, bas halka zoom aur pan.", page)
        self.assertIn("Photos stay as they are.", page)
        self.assertIn("Photos jaisi hain waisi rehti hain.", page)


# The one file that runs in another Python with its own packages, outside this repo. No tool imports it.
LOCAL_VOICE_PROGRAM = os.path.join("tools", "local_voice", "speak.py")


class StandardLibraryOnly(unittest.TestCase):
    def test_the_local_voice_program_is_started_and_never_imported(self):
        self.assertIn(LOCAL_VOICE_PROGRAM, repo_files())
        for name in repo_files():
            if name.endswith(".py") and name != LOCAL_VOICE_PROGRAM:
                with self.subTest(name):
                    self.assertNotRegex(read(name), r"(?m)^\s*(import|from)\s+(speak|local_voice)\b")
        pinned = [line for line in read("tools", "local_voice", "requirements.txt").splitlines()
                  if line and not line.startswith("#")]
        self.assertTrue(pinned and all(re.fullmatch(r"[a-z-]+==[0-9.]+", line) for line in pinned), pinned)
        self.assertEqual(len(re.findall(r"\b[0-9a-f]{64}\b", read("tools", "local_voice", "setup.sh"))), 2)

    def test_every_import_is_standard_library_or_our_own(self):
        own = set()
        for folder in ("tools", "tests"):
            for name in os.listdir(os.path.join(ROOT, folder)):
                if name.endswith(".py"):
                    own.add(name[:-3])
        allowed = set(sys.stdlib_module_names) | own
        for name in repo_files():
            if not name.endswith(".py") or name == LOCAL_VOICE_PROGRAM:
                continue
            tree = ast.parse(read(name), filename=name)
            for node in ast.walk(tree):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    modules = [node.module or ""]
                for module in modules:
                    with self.subTest(name, module=module):
                        self.assertIn(module.split(".")[0], allowed)

    def test_no_package_list_and_no_build_step(self):
        for name in ("requirements.txt", "pyproject.toml", "setup.py", "Pipfile", "package.json", "Makefile"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, name)), name)


class NothingNeededIsHiddenByTheIgnoreFile(unittest.TestCase):
    """The ignore file skips every folder named orders or renders. A test
    fixture put in such a folder would be left out of the commit without a word."""

    KIT_FOLDERS = ("tools", "tests", "made_up", "whatsapp", "policies", "docs", ".github")

    def test_no_kit_folder_holds_an_ignored_folder_name(self):
        for top in self.KIT_FOLDERS:
            for folder, dirs, files in os.walk(os.path.join(ROOT, top)):
                for name in dirs:
                    with self.subTest(os.path.relpath(os.path.join(folder, name), ROOT)):
                        self.assertNotIn(name, ("orders", "renders", "media"))

    def test_the_made_up_families_are_where_the_tools_look(self):
        for name in script_writer.SAMPLE_NAMES:
            self.assertTrue(os.path.isfile(os.path.join(script_writer.MADE_UP_ORDERS, name + ".json")), name)
            self.assertTrue(os.path.isfile(os.path.join(script_writer.MADE_UP_REPLIES, name + ".json")), name)

    def test_git_ignores_nothing_outside_the_private_places(self):
        if not os.path.isdir(os.path.join(ROOT, ".git")) or not shutil.which("git"):
            self.skipTest("not a git checkout")
        done = subprocess.run(
            ["git", "-C", ROOT, "ls-files", "--others", "--ignored", "--exclude-standard"],
            capture_output=True, text=True, timeout=60)
        if done.returncode != 0:
            self.skipTest("git could not list the files: %s" % done.stderr.strip())
        for name in done.stdout.split("\n"):
            if not name:
                continue
            parts = name.split("/")
            private = (
                parts[0] in ("orders", "renders", "media", ".claude")
                or "__pycache__" in parts
                or parts[-1] == ".DS_Store"
                or parts[-1].startswith(".env")
                or parts[-1].endswith((".pyc", ".sqlite", ".db"))
            )
            with self.subTest(name):
                self.assertTrue(private, "git ignores %s, so it would be missing from a fresh checkout" % name)


class RepoStaysSmall(unittest.TestCase):
    def test_the_kit_without_media_is_under_100_mb(self):
        total = sum(os.path.getsize(os.path.join(ROOT, name)) for name in repo_files())
        self.assertLess(total, 100 * 1024 * 1024)


class ReadmeForTheTeam(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = read(README)

    def test_it_has_the_parts_the_team_needs(self):
        for heading in (
            "## 1. What this kit is",
            "## 2. What is in the folder",
            "## 3. Rules that must stay true",
            "## 4. Before the page goes live",
            "## 5. The three stages, day by day",
            "## 6. Stop rules and day-14 numbers",
            "## 7. Tasks only people can do",
            "## 8. How to use each tool",
            "## 9. One order, from first message to deleted photos",
            "## 10. Not built, on purpose",
            "## 11. For the next engineer (voice and video tools)",
            "## 12. Known limits and open points",
        ):
            self.assertIn("\n" + heading + "\n", self.text)

    def test_the_stop_rules_and_day_14_numbers_are_the_trackers(self):
        """Section 6 carries every rule in the words the report prints, built from the tracker's constants."""
        section = " ".join(readme_section(6).split())
        book = tracker.Tracker(":memory:")
        self.addCleanup(book.close)
        numbers = book.numbers()
        rules = book.stop_rules(numbers)
        self.assertEqual([rule["key"] for rule in rules], ["previews", "refunds", "disputes-payouts", "missed-dates"])
        for number, rule in enumerate(rules, 1):
            with self.subTest(rule["key"]):
                self.assertIn("%d. %s" % (number, rule["rule"]), section)
        for market, stage in book.day_14(numbers).items():
            with self.subTest(market):
                self.assertIn("**%s**" % stage["rule"], section)
        self.assertIn("RESULT: NO STOP RULE IS HIT", section)
        self.assertIn("RESULT: STOP", section)
        self.assertIn("(Rs {:,} for India, Rs {:,} abroad)".format(
            tracker.AD_BUDGET_INR, tracker.ABROAD_AD_BUDGET_INR), section)
        self.assertIn("More than %d days is a hit" % tracker.STOP_PAYOUT_HELD_DAYS, section)
        self.assertIn("judged from the %dth preview" % tracker.STOP_PREVIEWS, section)
        # The first plan's verdict words are gone from the tracker.
        report = book.report_text()
        for word in ("VERDICT", "IN BETWEEN", "KILL"):
            self.assertNotIn(word, report)

    def test_the_stages_are_the_founders_three(self):
        section = " ".join(readme_section(5).split())
        for wanted in (
            "**Stage 0: make it real. No ad money.",
            "**Stage 1: India, paid by UPI.** Rs {:,} for 60 seconds, Rs {:,} for 2 minutes.".format(
                tracker.OFFER_PRICES_INR[60], tracker.OFFER_PRICES_INR[120]),
            "Click-to-WhatsApp ads, Rs {:,} in total, once.".format(tracker.AD_BUDGET_INR),
            "**Stage 2: abroad, paid by card in dollars.**",
            "Ads Rs {:,}, fixed.".format(tracker.ABROAD_AD_BUDGET_INR),
            "Time per film is measured and is under %d hours." % (tracker.MINUTES_PER_FILM_LIMIT // 60),
        ):
            with self.subTest(wanted):
                self.assertIn(wanted, section)

    def test_how_to_log_minutes_names_every_step(self):
        section = readme_section(8)
        part = section[section.index("**How to log minutes.**"):section.index("**Rare events.**")]
        self.assertEqual(tuple(re.findall(r"^\| `([a-z][a-z-]*)` \|", part, re.M)), tracker.MINUTE_STEPS)
        self.assertIn("never counted as \"not edited\"", " ".join(part.split()))

    def test_the_dates_and_the_day_9_check_are_the_trackers(self):
        section = " ".join(readme_section(5).split())
        # No stage has a built-in day 0: the README says so, and the tracker agrees.
        self.assertIn("No stage has a day 0 until a person sets it.", section)
        self.assertIn('the tracker\'s report says "The India stage has not started" and prints no STOP for it',
                      section)
        self.assertIn("python3 tools/tracker.py stage-start india 2027-01-05", readme_section(5))
        with tempfile.TemporaryDirectory() as folder:
            fresh = tracker.Tracker(os.path.join(folder, "t.sqlite"))
            try:
                self.assertIn("The India stage has not started", fresh.report_text())
                self.assertNotIn("RESULT: STOP", fresh.report_text())
            finally:
                fresh.close()
        self.assertIn("after Rs {:,} of ads: if fewer than {} strangers have sent photos".format(
            tracker.DAY9_AD_SPEND_INR, tracker.DAY9_MIN_STRANGERS_WITH_PHOTOS), section)

    def test_it_says_where_ai_is_used_and_what_is_not_checked(self):
        flat = " ".join(self.text.split())
        for wanted in (
            "AI-assisted",
            "AI is used here",
            "A person must still read every script",
            "has never been run for real",
            "has not been read by a native speaker",
            "are not legal advice",
            "DRAFT: a lawyer must review this before it goes live",
            "ANTHROPIC_API_KEY",
            "python3 -m unittest discover -s tests -v",
        ):
            with self.subTest(wanted):
                self.assertIn(wanted, flat)

    def test_every_file_it_names_exists(self):
        named = set(re.findall(r"`((?:tools|tests|policies|whatsapp|docs|made_up|\.github)/[A-Za-z0-9_./-]+)`",
                               self.text))
        named |= set(re.findall(r"python3 (tools/[a-z_]+\.py)", self.text))
        self.assertGreater(len(named), 10)
        for name in sorted(named):
            with self.subTest(name):
                self.assertTrue(os.path.exists(os.path.join(ROOT, name.rstrip("/"))), name)

    def test_every_tool_is_explained(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "tools"))):
            if name.endswith((".py", ".json")):
                with self.subTest(name):
                    self.assertIn("tools/" + name, self.text)

    def test_the_config_table_lists_every_key_and_no_other(self):
        keys = set(kitconfig.load_config())
        start = self.text.index("### config.js")
        table = self.text[start:self.text.index("###", start + 5)]
        listed = set(re.findall(r"^\| `([a-z_]+)` \|", table, re.M))
        self.assertEqual(listed, keys)

    def test_the_order_file_table_matches_the_script_writer(self):
        start = self.text.index("#### The order file")
        part = self.text[start:self.text.index("### Page check", start)]
        block = part.split("```")[1]
        for field in ("order_id", "occasion", "language", "seconds", "consent_reply", "people", "answers",
                      "requests", "name", "say_as", "relation", "called", "called_say_as", "deceased"):
            with self.subTest(field):
                self.assertIn('"%s"' % field, block)
        # The made-up families carry exactly these fields, plus their "_note".
        for name in script_writer.SAMPLE_NAMES:
            order = script_writer.load_order(os.path.join(script_writer.MADE_UP_ORDERS, name + ".json"))
            for field in ("order_id", "occasion", "language", "seconds", "people", "answers", "requests"):
                self.assertIn(field, order)

    def test_the_word_limits_it_states_are_the_settings(self):
        limits = script_writer.load_settings()["word_limits"]
        self.assertIn("%d words for 60 seconds and %d for 120 seconds" % (limits["60"], limits["120"]),
                      " ".join(self.text.split()))

    def test_the_script_json_fields_it_lists_are_the_ones_written(self):
        order = script_writer.load_order(os.path.join(script_writer.MADE_UP_ORDERS, "anniversary.json"))
        reply = script_writer.load_reply_file(os.path.join(script_writer.MADE_UP_REPLIES, "anniversary.json"))
        result = script_writer.check_script(order, reply, 140)
        result.update(source="dry-run", model="", calls=0, usage={"input_tokens": 0, "output_tokens": 0})
        folder = tempfile.mkdtemp(prefix="kit_readme_test_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        script_writer.save(result, "text", folder)
        with open(os.path.join(folder, "script.json"), encoding="utf-8") as handle:
            written = json.load(handle)
        section = readme_section(11)
        part = section[section.index("**`script.json`.**"):section.index("**Config names.**")]
        listed = set(re.findall(r"`([a-z_]+)`", part)) - {"ready", "refused", "not_ready"}
        name_fields = set(written["names"][0])
        self.assertEqual(listed - name_fields, set(written) - name_fields)
        self.assertTrue(name_fields <= listed)
        self.assertIs(written["ai_assisted"], True)
        self.assertEqual(written["status"], "ready")


class ReadmeCommandsRun(unittest.TestCase):
    """Every command line in the README's code blocks is run here, so the
    README cannot drift away from the tools. Throwaway files only."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="kit_readme_test_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def test_the_tracker_walkthrough_runs_in_order(self):
        commands = readme_commands("tracker.py")
        self.assertGreaterEqual(len(commands), 30)
        database = os.path.join(self.folder, "t.sqlite")
        used = set()
        for argv in commands:
            used.add(argv[0])
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = tracker.main(["--db", database] + argv)
            with self.subTest(" ".join(argv)):
                self.assertEqual(code, 0, err.getvalue())
        every = {"add-lead", "photos", "preview", "paid", "delivered", "change-round", "change-request", "refund-asked",
                 "refund-paid", "ad-day", "minutes", "edited", "card-dispute", "payout-hold", "stage-start",
                 "cost", "photos-deleted", "note", "second-sender", "payer-other", "nonbuyer-call",
                 "list", "show", "report"}
        parser = tracker.build_parser()
        for action in parser._subparsers._group_actions:
            self.assertEqual(set(action.choices), every)       # every command the tracker has is shown
        self.assertEqual(used, every)

    def test_the_walkthrough_report_counts_what_was_entered(self):
        database = os.path.join(self.folder, "t.sqlite")
        report = ""
        for argv in readme_commands("tracker.py"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                tracker.main(["--db", database] + argv)
            if argv[0] == "report" and "--as-of" in argv:
                report = out.getvalue()
        self.assertRegex(report, r"Paid orders from strangers \.+ 1 ")
        self.assertRegex(report, r"Ad clicks \.+ 70")
        self.assertIn("bengali 1", report)
        self.assertIn("India stage: day 0 is 5 January 2027, day 14 is 19 January 2027. This is day 3 of 14.", report)
        self.assertIn("Previews shown to strangers .......... 1, and 1 of those paid", report)
        self.assertIn("Average human minutes per film ....... 44 (from 1 of 1 film with minutes logged)", report)
        self.assertIn("intake 10, script check 12, name check 4, preview watch 3, changes 15, not split 0", report)
        self.assertIn("Films a person had to edit ........... 1 of 1 (100%); script 1, film 0", report)
        self.assertIn("Change requests, fixed types ......... 1 (name 1, fact 0, photo 0, track 0)", report)
        # The only buyer asked for money back: the rule as written is hit, and the report says why.
        self.assertIn("Now: 1 of 1 buyer asked for money back. HIT. With fewer than 3 buyers", report)
        self.assertIn("RESULT: STOP (rule 2)", report)
        self.assertEqual(report.count("NOT HIT"), 3)

    def test_the_message_pack_commands_run(self):
        commands = readme_commands("fill_pack.py")
        self.assertGreaterEqual(len(commands), 5)
        for argv in commands:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = fill_pack.main(argv)
            with self.subTest(" ".join(argv)):
                self.assertEqual(code, 0)

    def test_the_script_writer_dry_runs_run_without_a_key(self):
        commands = [argv for argv in readme_commands("script_writer.py") if "--dry-run" in argv]
        self.assertGreaterEqual(len(commands), 2)
        for argv in commands:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = script_writer.main(argv, environ={})
            with self.subTest(" ".join(argv)):
                self.assertEqual(code, 0)
                self.assertIn("No AI service was called", out.getvalue())

    def test_the_other_script_writer_commands_use_real_options(self):
        commands = [argv for argv in readme_commands("script_writer.py") if "--dry-run" not in argv]
        self.assertGreaterEqual(len(commands), 3)
        known = {"--check", "--save", "--reply", "--max-words", "--settings"}
        for argv in commands:
            self.assertTrue(argv[0].startswith("orders/") and argv[0].endswith("/order.json"), argv)
            for word in argv[1:]:
                if word.startswith("--"):
                    self.assertIn(word, known)

    def test_the_voice_commands_are_real_and_the_placeholder_name_is_refused(self):
        import voice
        commands = readme_commands("voice.py")
        self.assertEqual({argv[0] for argv in commands}, {"providers", "names", "narration", "cost", "marker"})
        for argv in commands:
            if argv[0] in ("providers", "marker"):
                continue
            self.assertTrue(argv[1].startswith("orders/"), argv)
            out, err = io.StringIO(), io.StringIO()
            # No such order here: the tool must say so in its own words and make nothing.
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = voice.main([argv[0], os.path.join(self.folder, "no_such_order")] + argv[2:] + ["--provider", "tone"],
                                  environ={})
            with self.subTest(" ".join(argv)):
                self.assertEqual(code, 2)
                self.assertTrue(err.getvalue().startswith("voice: "), err.getvalue())
                if "[TEAM MEMBER NAME]" in argv:
                    self.assertIn("in place of the square brackets", err.getvalue())
        self.assertEqual(os.listdir(self.folder), [])

    def test_the_voice_text_commands_are_real(self):
        import voice_text
        commands = readme_commands("voice_text.py")
        self.assertEqual({flag for argv in commands for flag in argv[1:] if flag.startswith("--")},
                         {"--check", "--save", "--reply"})
        for argv in commands:
            self.assertTrue(argv[0].startswith("orders/"), argv)
            # No such order here: the tool must say so and make nothing.
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = voice_text.main([os.path.join(self.folder, "no_such_order")] + argv[1:], environ={})
            with self.subTest(" ".join(argv)):
                self.assertEqual(code, 2)
        self.assertEqual(os.listdir(self.folder), [])

    def test_the_voice_test_pack_commands_are_real_and_the_check_passes(self):
        import voice_test_pack
        commands = readme_commands("voice_test_pack.py")
        self.assertEqual([argv[0] for argv in commands], ["--check", "--voices"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(voice_test_pack.main(commands[0]), 0)
        for spec in commands[1][1].split(","):
            provider, name = spec.split(":")
            self.assertEqual(provider, "local", "the example must work without an account")
            self.assertIn(name, ("hf_alpha", "hf_beta", "hm_omega", "hm_psi"))

    def test_the_film_maker_commands_are_real_and_the_order_free_ones_run(self):
        import film
        commands = readme_commands("film.py")
        self.assertGreaterEqual(len(commands), 5)
        self.assertEqual({argv[0] for argv in commands}, {"check", "plan", "preview", "final", "timing"})
        for argv in commands:
            if argv[0] in ("plan", "preview", "final"):
                self.assertTrue(argv[1].startswith("orders/"), argv)
                # No such order here: the tool must say so and make nothing.
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    code = film.main([argv[0], os.path.join(self.folder, "no_such_order")] + argv[2:])
                with self.subTest(" ".join(argv)):
                    self.assertEqual(code, 2)
        self.assertEqual(os.listdir(self.folder), [])

    def test_the_delete_commands_run_and_the_ones_without_confirm_delete_nothing(self):
        import delete_media
        commands = readme_commands("delete_media.py")
        self.assertGreaterEqual(len(commands), 6)
        self.assertEqual({argv[0] for argv in commands}, {"order", "unpaid"})
        self.assertTrue(any("--confirm" in argv for argv in commands))
        orders = os.path.join(self.folder, "work")
        database = os.path.join(orders, "t.sqlite")
        book = tracker.Tracker(database)
        book.close()
        for argv in commands:
            lead = os.path.join(orders, "7", "photos")
            os.makedirs(lead, exist_ok=True)
            with open(os.path.join(lead, "made_up.jpg"), "wb") as handle:
                handle.write(b"made-up bytes")
            argv = [word.replace("<lead>", "7") for word in argv]
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = delete_media.main(argv + ["--orders-dir", orders, "--db", database])
            with self.subTest(" ".join(argv)):
                self.assertEqual(code, 0, err.getvalue())
                if argv[0] == "order":
                    self.assertEqual(os.path.isdir(lead), "--confirm" not in argv)
                if "--confirm" not in argv:
                    self.assertIn("DRY RUN", out.getvalue())
        with open(os.path.join(orders, "deletion_log.txt"), encoding="utf-8") as handle:
            lines = handle.read().splitlines()
        example = [line for line in readme_blocks() if line.endswith("order 7 deleted")]
        self.assertEqual(len(example), 1)
        for line in lines:
            self.assertRegex(line, r"^\d{4}-\d{2}-\d{2} order 7 deleted$")
            self.assertEqual(len(line), len(example[0]))

    def test_the_film_json_fields_it_lists_are_the_ones_the_tool_knows(self):
        text = read(README)
        start = text.index("`film.json`:")
        block = text[start:].split("```")[1]
        fields = set(json.loads(block))
        self.assertEqual(fields, {"photos", "music", "music_licence_checked_by", "voice_message",
                                  "voice_message_photo", "end_card_png"})
        source = read("tools", "film.py")
        for field in fields:
            self.assertIn('"%s"' % field, source)

    def test_a_real_order_without_a_key_sends_nothing(self):
        # The README says the tool calls the service only when the key is set.
        order = os.path.join(script_writer.MADE_UP_ORDERS, "anniversary.json")

        def no_call(*args, **kwargs):
            raise AssertionError("the service was called without a key")

        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = script_writer.main([order], environ={}, urlopen=no_call)
        self.assertEqual(code, 2)
        self.assertIn("ANTHROPIC_API_KEY is not set", err.getvalue())


class CiWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = read(CI_FILE)

    def test_it_runs_the_page_check_and_then_the_tests(self):
        check = self.text.index("run: python3 tools/check_pages.py")
        tests = self.text.index("run: python3 -m unittest discover -s tests -v")
        self.assertLess(check, tests)

    def test_it_installs_ffmpeg_and_does_not_let_the_sound_tests_be_skipped(self):
        install = self.text.index("apt-get install -y --no-install-recommends ffmpeg")
        tests = self.text.index("run: python3 -m unittest discover -s tests -v")
        self.assertLess(install, tests)
        self.assertIn('KIT_REQUIRE_FFMPEG: "1"', self.text)

    def test_it_checks_the_film_makers_ffmpeg_before_the_tests(self):
        install = self.text.index("apt-get install -y --no-install-recommends ffmpeg")
        check = self.text.index("run: python3 tools/film.py check")
        tests = self.text.index("run: python3 -m unittest discover -s tests -v")
        self.assertLess(install, check)
        self.assertLess(check, tests)

    def test_every_test_file_is_named_in_the_workflow(self):
        """The voice, film, delete-tool and tracker tests all run in CI: none can be left out unseen."""
        on_disk = sorted(name[:-3] for name in os.listdir(os.path.join(ROOT, "tests"))
                         if name.startswith("test_") and name.endswith(".py"))
        start = self.text.index("for name in \\")
        block = self.text[start:self.text.index("do\n", start)]
        listed = sorted(re.findall(r"\btest_[a-z_]+\b", block))
        self.assertEqual(listed, on_disk)
        for needed in ("test_voice", "test_film", "test_kitpng", "test_delete_media", "test_tracker"):
            self.assertIn(needed, listed)
        # The list is only a guard. The run itself discovers every file in tests/.
        self.assertLess(start, self.text.index("run: python3 -m unittest discover -s tests -v"))
        self.assertEqual(self.text.count("discover -s tests -v"), 1)

    def test_it_runs_on_every_push_and_pull_request(self):
        self.assertRegex(self.text, r"(?m)^on:\n  push:\n  pull_request:\n")

    def test_a_failure_cannot_be_waved_through(self):
        for banned in ("continue-on-error", "|| true", "if: always()", "if: failure()"):
            self.assertNotIn(banned, self.text)

    def test_it_uses_no_secret_and_can_only_read(self):
        self.assertNotIn("secrets.", self.text)
        self.assertNotIn("ANTHROPIC_API_KEY", self.text)
        self.assertRegex(self.text, r"(?m)^permissions:\n  contents: read\n")

    def test_it_is_plain_yaml_without_tabs(self):
        self.assertNotIn("\t", self.text)
        self.assertTrue(self.text.endswith("\n"))


if __name__ == "__main__":
    unittest.main()
