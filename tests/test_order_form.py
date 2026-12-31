"""The order form: what a person types in a text file becomes order.json, or a list of lines to put right. No network, no AI."""

import json
import os
import shutil
import tempfile
import unittest

from helpers import read

import order_form
import script_writer

PERSON = "name: Ramesh Gupta\nrelation: Papa\ncalled: Papa\naddress: Shri Ramesh Gupta ji\nsay_as: ra-MESH GUP-taa\ndied: no\n"


def filled(language="hinglish", people=PERSON, answers=("Ramesh Gupta aur Sunita Gupta", "Kanpur, 1987"), order="", wishes=""):
    """The blank form with a made-up family typed into it, the way an editor leaves it."""
    text = order_form.blank("7", "anniversary", language, 60, "HAAN")
    for answer in answers:
        text = text.replace("A: \n", "A: %s\n" % answer, 1)
    text = text.replace("name: \n", people + "\nname: \n", 1)
    text = text.replace("one name a line, as above.\n", "one name a line, as above.\n" + order, 1)
    return text.replace("one wish a line.\n", "one wish a line.\n" + wishes, 1)


class TheForm(unittest.TestCase):
    def wrong(self, text):
        return order_form.read(text)[1]

    def test_a_filled_form_is_an_order(self):
        two = PERSON + "\nname: Neha\nrelation: beti\ndied: No\n"
        raw, wrong = order_form.read(filled(people=two, order="2. Neha\nRamesh Gupta\n", wishes="music dheema ho\nlal rang\n"))
        self.assertEqual(wrong, [])
        order = script_writer.clean_order(raw)
        self.assertEqual((order["occasion"], order["language"], order["seconds"], raw["consent_reply"]), ("anniversary", "hinglish", 60, "haan"))
        self.assertEqual([(one["name"], one["deceased"]) for one in order["people"]], [("Ramesh Gupta", False), ("Neha", False)])
        self.assertEqual(order["people"][0]["address"], "Shri Ramesh Gupta ji")
        self.assertEqual((order["name_order"], order["requests"]), (["Neha", "Ramesh Gupta"], ["music dheema ho", "lal rang"]))
        self.assertEqual(len(order["answers"]), 2, "a question left out is not an answer")

    def test_the_questions_are_the_ones_the_family_was_sent(self):
        for occasion in order_form.QUESTIONS:
            for language in script_writer.LANGUAGES:
                asked, form = order_form.questions_for(occasion, language), order_form.blank("1", occasion, language, 60, "YES")
                self.assertEqual(len(asked), 6, occasion)
                for question in asked:
                    self.assertIn(question, read("whatsapp", "message_pack.txt"))
                    self.assertIn("Q: " + question, form)

    def test_a_long_answer_over_many_lines_is_kept_whole(self):
        long = "Pehla ghar Kidwai Nagar mein tha.\n\nWahan: ek kamra.\n# no 7\nBas."
        raw, wrong = order_form.read(filled(answers=(long,)))
        self.assertEqual((wrong, raw["answers"][0]["answer"]), ([], "Pehla ghar Kidwai Nagar mein tha. Wahan: ek kamra. # no 7 Bas."))

    def test_an_empty_form_says_what_is_missing(self):
        wrong = self.wrong(order_form.blank("7", "anniversary", "hinglish", 60, "HAAN"))
        self.assertEqual(len(wrong), 2, wrong)
        self.assertIn("at least one person", wrong[0])

    def test_nothing_typed_is_lost_without_a_word(self):
        question = order_form.questions_for("anniversary", "hinglish")[0]
        for text, why in (
                (filled().replace(question, question + " Ramesh"), "Write it after A:"),
                (filled().replace("A: Ramesh", "Ramesh"), "not after an A:"),
                (filled(people=PERSON + "Papa ke bhai\n"), "has none of these in front"),
                (filled(people=PERSON + "relation: chacha\n"), "twice for this person"),
                (filled(people="relation: chacha\n"), "starts with name:"),
                (filled(people="name:\nrelation: chacha\n"), "no name"),
                (filled().replace("== WISHES ==", "== WISH ==", 1), 'no part "WISH"'),
                (filled().replace("seconds: 60", "second: 60"), "does not belong under ORDER"),
                ("Ramesh\n" + filled(), "above the first part")):
            wrong = self.wrong(text)
            self.assertTrue(wrong and why in wrong[0], (why, wrong))
            self.assertRegex(wrong[0], r"^line \d+: ")

    def test_a_person_who_may_have_died_is_never_guessed(self):
        self.assertIn("write yes or no after died:", self.wrong(filled(people=PERSON.replace("died: no", "died:")))[0])
        self.assertTrue(order_form.read(filled(people=PERSON.replace("died: no", "died: YES")))[0]["people"][0]["deceased"])

    def test_a_hindi_film_takes_every_spoken_name_in_devanagari_only(self):
        hindi = PERSON.replace("Ramesh Gupta\nrel", "रमेश गुप्ता\nrel").replace("called: Papa", "called: पापा")
        self.assertIn("address", " ".join(self.wrong(filled("hindi", hindi))))
        self.assertEqual(self.wrong(filled("hindi", hindi.replace("Shri Ramesh Gupta ji", "श्री रमेश गुप्ता जी"))), [])
        self.assertEqual(len(self.wrong(filled("hindi"))), 3)

    def test_the_script_writers_own_checks_apply(self):
        for text, why in ((filled().replace("seconds: 60", "seconds: 90"), "60 or 120"), (filled().replace("consent: HAAN", "consent: ok"), "HAAN or YES"),
                          (filled(order="Rohit\n"), "Rohit"), (filled(answers=()), "no answer text")):
            self.assertIn(why, " ".join(self.wrong(text)))


class ToOrder(unittest.TestCase):
    def setUp(self):
        base = tempfile.mkdtemp(prefix="kit_test_")
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        self.order = os.path.join(base, "7")
        os.makedirs(self.order)

    def save(self, text, name=order_form.NAME, encoding="utf-8"):
        with open(os.path.join(self.order, name), "w", encoding=encoding) as handle:
            handle.write(text)

    def load(self):
        with open(os.path.join(self.order, "order.json"), encoding="utf-8") as handle:
            return json.load(handle)

    def test_order_json_follows_the_form(self):
        self.assertEqual(order_form.to_order(self.order), ([], False), "an order without a form is left alone")
        self.save(filled())
        self.assertEqual(order_form.to_order(self.order), ([], True))
        self.assertEqual((self.load()["order_id"], script_writer.load_order(os.path.join(self.order, "order.json"))["seconds"]), ("7", 60))
        self.assertEqual(order_form.to_order(self.order), ([], False), "nothing changed, nothing written")
        self.save(filled(wishes="music dheema ho\n"))
        self.assertEqual(order_form.to_order(self.order), ([], True))
        self.assertEqual(self.load()["requests"], ["music dheema ho"])
        before = self.load()
        self.save(filled(people="Papa\n"))
        wrong, written = order_form.to_order(self.order)
        self.assertEqual((bool(wrong), written, self.load()), (True, False, before))

    def test_a_change_by_hand_is_never_written_over(self):
        self.save(filled())
        order_form.to_order(self.order)
        by_hand = dict(self.load(), requests=["added by hand"])
        self.save(json.dumps(by_hand), "order.json")
        self.assertEqual(order_form.to_order(self.order), ([], False))
        self.save(filled(wishes="music dheema ho\n"))
        wrong, written = order_form.to_order(self.order)
        self.assertEqual((written, "changed by hand" in wrong[0], self.load()), (False, True, by_hand))

    def test_a_form_in_another_text_code(self):
        self.save(filled(), encoding="utf-16")
        self.assertIn("UTF-8", order_form.to_order(self.order)[0][0])
        self.save(filled(), encoding="utf-8-sig")
        self.assertEqual(order_form.to_order(self.order), ([], True))


if __name__ == "__main__":
    unittest.main()
