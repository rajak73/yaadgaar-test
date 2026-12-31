"""Order tracker: made-up rows only. Every count, the minutes log and each stop rule."""

import contextlib
import datetime as dt
import io
import os
import re
import shutil
import sqlite3
import tempfile
import unittest

from helpers import ROOT, read

import fill_pack
import tracker


def at(day, hour=12, minute=0):
    """A time in January 2027, India time."""
    return dt.datetime(2027, 1, day, hour, minute)


DAY14_EVENING = at(14, 21)


class TrackerCase(unittest.TestCase):
    INDIA_DAY0 = "2026-12-31"

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="kit_tracker_test_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.path = os.path.join(self.folder, "t.sqlite")
        self.t = tracker.Tracker(self.path)
        self.addCleanup(self.t.close)
        # A stage has no day 0 of its own. These tests count an India stage whose
        # ads began on 31 December 2026, so its day 14 is 14 January 2027.
        if self.INDIA_DAY0:
            self.t.stage_start("india", self.INDIA_DAY0)

    def lead(self, day=5, stranger=True, source="ad-meta1", language="hindi",
             function_date="2027-01-25", seconds=60, occasion="anniversary", market="india"):
        self.t.add_lead(source, stranger, occasion, function_date, language, seconds, at(day, 9), market)
        return self.t.last_id

    def buyer(self, day=5, stranger=True, source="ad-meta1", amount=999, seconds=60,
              function_date="2027-01-25", minutes=50, deliver=True, deliver_hour=10, market="india"):
        """A made-up lead taken through photos, preview, payment and (by default) delivery."""
        lead_id = self.lead(day, stranger, source, "hindi", function_date, seconds, market=market)
        self.t.photos(lead_id, at(day, 10))
        self.t.preview(lead_id, at(day, 11))
        self.t.paid(lead_id, amount, "upi-qr", None, None, None, at(day, 12))
        if deliver:
            self.t.delivered(lead_id, at(day + 1, deliver_hour), minutes=minutes)
        return lead_id

    def full_ads(self):
        for day in range(5, 15):
            self.t.ad_day("2027-01-%02d" % day, "1000", 77)

    def viewer(self, day=5, stranger=True):
        """A made-up lead who was shown a preview and has not paid."""
        lead_id = self.lead(day, stranger)
        self.t.photos(lead_id, at(day, 10))
        self.t.preview(lead_id, at(day, 11))
        return lead_id

    def rule(self, key, as_of=DAY14_EVENING):
        """One of the four stop rules, by its key."""
        rules = {rule["key"]: rule for rule in self.t.stop_rules(self.t.numbers(as_of))}
        return rules[key]

    def day_14(self, market="india", as_of=DAY14_EVENING):
        return self.t.day_14(self.t.numbers(as_of))[market]


class FoundersNumbers(unittest.TestCase):
    def test_the_numbers_are_the_founders_decision(self):
        # Stage 1, India: at day 14, 10 or more paid strangers pass; 3 or fewer stop. Ads Rs 10,000 once.
        self.assertEqual(tracker.PASS_ORDERS, 10)
        self.assertEqual(tracker.KILL_ORDERS, 3)
        self.assertEqual(tracker.AD_BUDGET_INR, 10000)
        # Stage 2, abroad: 4 or fewer stop; 10 or more continue; 5 to 9 one more round of Rs 15,000.
        self.assertEqual(tracker.ABROAD_STOP_ORDERS, 4)
        self.assertEqual(tracker.ABROAD_CONTINUE_ORDERS, 10)
        self.assertEqual(tracker.ABROAD_AD_BUDGET_INR, 20000)
        self.assertEqual(tracker.ABROAD_EXTRA_ROUND_INR, 15000)
        # Stop rules that hold in every stage.
        self.assertEqual(tracker.STOP_PREVIEWS, 15)
        self.assertEqual(tracker.STOP_PREVIEWS_PAID_AT_MOST, 1)
        self.assertEqual(tracker.STOP_REFUND_SHARE, (1, 3))
        self.assertEqual(tracker.STOP_CARD_DISPUTES, 2)
        self.assertEqual(tracker.STOP_PAYOUT_HELD_DAYS, 14)
        self.assertEqual(tracker.STOP_MISSED_DATES, 2)
        self.assertEqual(tracker.STAGE_DAYS, 14)
        # No stage has a built-in day 0: only stage-start sets one.
        self.assertFalse(hasattr(tracker, "TEST_DAY0"))
        self.assertFalse(hasattr(tracker, "TEST_END"))
        self.assertEqual(tracker.MARKETS, ("india", "abroad"))
        self.assertEqual(tracker.MINUTE_STEPS, ("intake", "script-check", "name-check", "preview-watch", "changes"))
        self.assertEqual(tracker.MINUTES_PER_FILM_LIMIT, 120)
        self.assertEqual(tracker.DELETE_AFTER_DAYS, 30)
        self.assertEqual(tracker.UNPAID_DELETE_AFTER_DAYS, 7)
        self.assertEqual(tracker.DELIVERY_HOURS, 24)
        self.assertEqual(tracker.FREE_ROUNDS, {60: 1, 120: 2})
        self.assertEqual(tracker.OFFER_PRICES_INR, {60: 999, 120: 1499})
        self.assertEqual(tracker.READY_LANGUAGES, ("hindi", "hinglish"))


class Report(TrackerCase):
    def test_empty_tracker_prints_no_made_up_number(self):
        text = self.t.report_text(at(6))
        self.assertIn("Ad clicks ............................ 0", text)
        self.assertIn("Share delivered on time .............. no data yet", text)
        self.assertIn("Median minutes per film .............. no data yet", text)
        self.assertIn("Ad spend per order ................... no data yet", text)
        self.assertIn("Average human minutes per film ....... no data yet", text)
        self.assertIn("Films a person had to edit ........... no data yet", text)
        self.assertIn("Previews shown to strangers .......... 0, and 0 of those paid", text)
        self.assertIn("RESULT: NO STOP RULE IS HIT", text)
        self.assertEqual(text.count("NOT HIT"), 4)
        self.assertIn("Now: 0 paid strangers. NOT JUDGED YET. This is day 6 of 14.", text)
        self.assertIn("Now: 0 paid strangers. NOT STARTED. The abroad stage has not started. No start date is set "
                      "(stage-start abroad DATE).", text)
        self.assertIn("Nothing is estimated.", text)
        self.assertNotIn("VERDICT", text)

    def test_every_line_the_plan_asks_for(self):
        self.full_ads()
        for number in range(8):
            self.buyer(day=5 + number, minutes=40 + 10 * number)
        self.buyer(day=6, seconds=120, amount=1499, minutes=200)
        late = self.buyer(day=7, deliver_hour=13, source="ref-k7q2", minutes=60)
        self.t.refund_asked(late, "late", at(8, 14))
        self.t.refund_paid(late, None, at(8, 15))
        self.t.change_round(1, at(7, 9), minutes=10)
        self.buyer(day=6, stranger=False, source="organic-family")          # known: not counted
        vanished = self.lead(day=8)
        self.t.photos(vanished, at(8, 10))
        self.t.preview(vanished, at(8, 11), minutes=35)
        self.lead(day=9, language="bengali")
        self.lead(day=9, language="Bengali")
        self.lead(day=9, language="marathi", source="organic")
        self.t.note(vanished, "song", "asked for a film song")

        n = self.t.numbers(DAY14_EVENING)
        self.assertEqual(n["clicks"], 770)
        self.assertEqual(n["ad_spend"], 10000)
        self.assertEqual(n["chats"], 15)
        self.assertEqual(n["chats_strangers"], 14)
        self.assertEqual(n["with_photos"], 12)
        self.assertEqual(n["previews"], 12)
        self.assertEqual(n["orders"], 10)
        self.assertEqual(n["orders_known"], 1)
        self.assertEqual(n["revenue"], 9 * 999 + 1499 + 999)
        self.assertEqual(n["revenue_strangers"], 9 * 999 + 1499)
        self.assertEqual(n["refunds_asked"], 1)
        self.assertEqual(n["refunds_paid"], 1)
        self.assertEqual(n["refunds_paid_amount"], 999)
        self.assertEqual((n["delivery_on_time"], n["delivery_due"]), (10, 11))
        # 11 films, minutes sorted: 50 50 50 60 60 70 80 90 100 110 200 (lead 1 got +10 for its change round)
        self.assertEqual(n["median_minutes"], 70)
        self.assertEqual(n["languages_not_ready"], {"bengali": 2, "marathi": 1})
        self.assertEqual(n["vanished_after_preview"], 1)
        self.assertEqual(n["minutes_on_vanished"], 35)
        self.assertEqual(n["orders_from_referral"], 1)
        self.assertEqual(n["note_tags"], {"song": 1})
        self.assertEqual(n["missed_dates"], [])

        text = self.t.report_text(DAY14_EVENING)
        for line in (
            "Ad clicks ............................ 770",
            "Chats (leads) ........................ 15 (strangers 14)",
            "Leads with photos .................... 12 (strangers 11)",
            "Previews sent ........................ 12 (strangers 11)",
            "Previews shown to strangers .......... 11, and 10 of those paid",
            "Paid orders from strangers ........... 10 (money received by the end of day 14)",
            "Paid orders from known people ........ 1 (not counted)",
            "Revenue (money received) ............. Rs 11,489 (strangers Rs 10,490)",
            "Refunds asked ........................ 1 (late 1, not-happy 0, other 0)",
            "Refunds paid ......................... 1, Rs 999",
            "Ad spend ............................. Rs 10,000 of the fixed Rs 10,000",
            "Ad spend per order ................... Rs 1,000 (ad spend / paid orders from strangers)",
            "Share delivered on time .............. 10 of 11 (91%)",
            "Median minutes per film .............. 70 (from 11 delivered films with minutes logged)",
            "Asked for but not ready .............. bengali 2, marathi 1",
            "Function dates missed ................ 0 (all paid orders, known families too)",
            # 12 films were made (11 delivered, 1 preview that was not bought); their minutes: 920 + 35
            "Films made ........................... 12",
            "Average human minutes per film ....... 79.6 (from 12 of 12 films with minutes logged)",
            "Now: 11 previews shown to strangers, 10 of them paid. NOT HIT. The rule is judged from 15 previews.",
            "Now: 1 of 10 buyers asked for money back. NOT HIT.",
            "Now: 0 card disputes; no payout hold logged. NOT HIT.",
            "Now: 0 missed. NOT HIT.",
            "Now: 10 paid strangers. PASS. An India pass is not a pass abroad.",
            "RESULT: NO STOP RULE IS HIT",
        ):
            self.assertIn(line, text)
        self.assertNotIn("Paid orders from strangers abroad", text)      # nothing abroad yet: no abroad rows
        self.assertNotIn("Ad spend, abroad", text)

    def test_as_of_counts_only_what_had_happened_by_then(self):
        self.buyer(day=5)
        self.buyer(day=9)
        n = self.t.numbers(at(8, 9))
        self.assertEqual(n["chats"], 1)
        self.assertEqual(n["orders"], 1)
        self.assertEqual(n["day_number"], 8)
        self.assertFalse(n["test_over"])

    def test_report_says_when_a_refund_or_a_film_is_overdue(self):
        lead_id = self.buyer(day=5, deliver=False)
        text = self.t.report_text(at(7, 9))
        self.assertIn("LATE RIGHT NOW", text)
        self.assertIn("Share delivered on time .............. 0 of 1 (0%)", text)
        self.t.refund_asked(lead_id, "late", at(7, 10))
        self.assertIn("REFUNDS NOT YET PAID", self.t.report_text(at(7, 11)))

    def test_mid_test_check_line_after_half_the_ad_money(self):
        for day in range(5, 10):
            self.t.ad_day("2027-01-%02d" % day, 1000, 70)
        text = self.t.report_text(at(9, 20))
        self.assertIn("Mid-test check", text)
        self.assertIn("0 strangers have sent photos after Rs 5,000 of India ads: fewer than 15", text)


class StopRules(TrackerCase):
    """The four rules that hold in every stage, exactly as the founders' decision writes them."""

    def test_fifteen_previews_to_strangers_and_one_or_fewer_paid(self):
        for number in range(14):
            self.viewer(day=5 + number % 8)
        self.viewer(day=6, stranger=False)                    # a known family's preview does not count
        rule = self.rule("previews")
        self.assertFalse(rule["hit"])
        self.assertEqual(rule["now"], "14 previews shown to strangers, 0 of them paid")
        self.assertIn("judged from 15 previews", rule["note"])
        last = self.viewer(day=9)
        rule = self.rule("previews")
        self.assertTrue(rule["hit"])
        self.assertEqual(rule["now"], "15 previews shown to strangers, 0 of them paid")
        self.t.paid(last, 999, "upi-qr", None, None, None, at(9, 12))
        self.assertTrue(self.rule("previews")["hit"])          # 1 paid is still "1 or fewer"
        self.t.paid(1, 999, "upi-qr", None, None, None, at(9, 12))
        rule = self.rule("previews")
        self.assertFalse(rule["hit"])                          # 2 paid
        self.assertEqual(rule["now"], "15 previews shown to strangers, 2 of them paid")

    def test_the_previews_rule_is_counted_as_of_a_time(self):
        for number in range(15):
            self.viewer(day=5 + number % 8)
        self.assertFalse(self.rule("previews", at(6, 9))["hit"])
        self.assertTrue(self.rule("previews", at(13, 9))["hit"])
        text = self.t.report_text(at(13, 9))
        self.assertIn("Now: 15 previews shown to strangers, 0 of them paid. HIT.", text)
        self.assertIn("RESULT: STOP (rule 1)", text)

    def test_more_than_one_buyer_in_three_asks_for_money_back(self):
        buyers = [self.buyer(day=5 + number) for number in range(6)]
        for lead_id in buyers[:2]:
            self.t.refund_asked(lead_id, "not-happy", at(11, 10))
        rule = self.rule("refunds", at(11, 12))
        self.assertFalse(rule["hit"])                          # 2 of 6 is 1 in 3, not more
        self.t.refund_asked(buyers[2], "late", at(11, 11))
        rule = self.rule("refunds", at(11, 12))
        self.assertTrue(rule["hit"])
        self.assertEqual(rule["now"], "3 of 6 buyers asked for money back")
        self.assertIn("RESULT: STOP (rule 2)", self.t.report_text(at(11, 12)))

    def test_the_refund_rule_has_no_smallest_number_of_buyers(self):
        rule = self.rule("refunds")
        self.assertFalse(rule["hit"])
        self.assertEqual(rule["note"], "No stranger has paid yet.")
        only = self.buyer(day=5)
        self.assertFalse(self.rule("refunds")["hit"])
        self.t.refund_asked(only, "not-happy", at(8))
        rule = self.rule("refunds")
        self.assertTrue(rule["hit"])                           # as written: 1 of 1 is more than 1 in 3
        self.assertIn("With fewer than 3 buyers", rule["note"])
        self.assertIn("People decide.", rule["note"])

    def test_a_known_family_is_not_a_buyer_in_the_refund_rule(self):
        for number in range(3):
            self.buyer(day=5 + number)
        known = self.buyer(day=6, stranger=False, source="organic")
        self.t.refund_asked(known, "not-happy", at(9))
        rule = self.rule("refunds")
        self.assertFalse(rule["hit"])
        self.assertEqual(rule["now"], "0 of 3 buyers asked for money back")
        self.assertEqual(self.t.numbers(DAY14_EVENING)["refunds_asked"], 1)     # the money row still counts it

    def test_two_card_disputes(self):
        first, second = self.buyer(day=5), self.buyer(day=6)
        self.assertIn("Card disputes so far: 1.", self.t.card_dispute(first, at(8)))
        rule = self.rule("disputes-payouts")
        self.assertFalse(rule["hit"])
        self.assertEqual(rule["now"], "1 card dispute (leads %d); no payout hold logged" % first)
        with self.assertRaisesRegex(tracker.TrackerError, "already has a card dispute"):
            self.t.card_dispute(first, at(9))
        self.assertIn("STOP RULE: 2 card disputes", self.t.card_dispute(second, at(9)))
        self.assertFalse(self.rule("disputes-payouts", at(8, 13))["hit"])       # as of before the second
        self.assertTrue(self.rule("disputes-payouts")["hit"])
        self.assertIn("RESULT: STOP (rule 3)", self.t.report_text(at(10)))

    def test_a_dispute_needs_a_payment(self):
        lead_id = self.viewer()
        with self.assertRaisesRegex(tracker.TrackerError, "no payment to dispute"):
            self.t.card_dispute(lead_id, at(6))

    def test_a_payout_held_more_than_14_days(self):
        said = self.t.payout_hold("2027-01-01")
        self.assertIn("still held after 2027-01-15 (more than 14 days)", said)
        rule = self.rule("disputes-payouts", at(15, 9))
        self.assertFalse(rule["hit"])                          # 14 days is not more than 14
        self.assertEqual(rule["now"], "0 card disputes; longest payout hold 14 days (still held)")
        rule = self.rule("disputes-payouts", at(16, 9))
        self.assertTrue(rule["hit"])
        self.assertEqual(rule["now"], "0 card disputes; longest payout hold 15 days (still held)")

    def test_a_released_hold_counts_the_days_it_was_held(self):
        self.t.payout_hold("2027-01-01")
        said = self.t.payout_hold("2027-01-01", "2027-01-10")
        self.assertIn("held 9 days", said)
        rule = self.rule("disputes-payouts", at(30, 9))
        self.assertFalse(rule["hit"])
        self.assertEqual(rule["now"], "0 card disputes; longest payout hold 9 days (released)")
        self.assertIn("STOP RULE", self.t.payout_hold("2027-01-03", "2027-01-20"))      # held 17 days
        self.assertTrue(self.rule("disputes-payouts", at(30, 9))["hit"])
        self.assertFalse(self.rule("disputes-payouts", at(12, 9))["hit"])               # then: 9 days
        with self.assertRaisesRegex(tracker.TrackerError, "before the date the hold began"):
            self.t.payout_hold("2027-01-05", "2027-01-04")

    def test_two_missed_function_dates(self):
        self.buyer(day=6, function_date="2027-01-06")          # delivered on 7 January: missed
        rule = self.rule("missed-dates")
        self.assertFalse(rule["hit"])
        self.assertEqual(rule["now"], "1 missed (leads 1)")
        self.buyer(day=8, function_date="2027-01-09", deliver=False)   # never delivered, date passed
        rule = self.rule("missed-dates")
        self.assertTrue(rule["hit"])
        self.assertEqual(rule["now"], "2 missed (leads 1, 2)")
        self.assertIn("RESULT: STOP (rule 4)", self.t.report_text(at(12)))

    def test_delivery_on_the_function_day_is_flagged_not_counted_as_missed(self):
        self.buyer(day=6, function_date="2027-01-07")
        n = self.t.numbers(at(8))
        self.assertEqual(n["missed_dates"], [])
        self.assertEqual(n["same_day_deliveries"], [1])
        self.assertIn("ask the family if it was in time", self.t.report_text(at(8)))

    def test_undelivered_film_is_not_missed_before_the_function_date(self):
        self.buyer(day=6, function_date="2027-01-10", deliver=False)
        self.assertEqual(self.t.numbers(at(10, 20))["missed_dates"], [])
        self.assertEqual(self.t.numbers(at(11, 1))["missed_dates"], [1])

    def test_the_report_prints_every_rule_in_the_decisions_words(self):
        text = self.t.report_text(at(6))
        for line in (
            "1. 15 full previews shown to strangers and 1 or fewer paid: stop.",
            "2. More than 1 buyer in 3 asks for money back: stop.",
            "3. 2 card disputes, or a payout held more than 14 days: stop.",
            "4. 2 missed function dates: stop.",
            "India at day 14: 10 or more paid strangers, pass; 3 or fewer, stop; 4 to 9, no second India round, "
            "go to stage 2 only.",
            "Abroad at day 14: 4 or fewer paid strangers, stop; 10 or more, continue; 5 to 9, one more round of "
            "Rs 15,000, then stop if under 10.",
            "Nobody moves these numbers after the test starts. People decide; this report only counts.",
        ):
            self.assertIn(line, text)


class DayFourteen(TrackerCase):
    """Each stage's count of paid strangers against its own day-14 numbers."""

    def test_india_ten_or_more_paid_strangers_is_a_pass(self):
        for number in range(10):
            self.buyer(day=5 + number % 8)
        stage = self.day_14()
        self.assertEqual((stage["state"], stage["stop"]), ("PASS", False))
        self.assertEqual(stage["now"], "10 paid strangers")
        self.assertIn("An India pass is not a pass abroad.", stage["note"])
        self.assertEqual(self.day_14(as_of=at(13))["state"], "PASS")       # reached: later days cannot undo it

    def test_known_people_do_not_count(self):
        for number in range(7):
            self.buyer(day=5 + number)
        for number in range(3):
            self.buyer(day=6, stranger=False, source="organic")
        self.assertEqual(self.t.numbers(DAY14_EVENING)["orders"], 7)
        self.assertEqual(self.day_14()["state"], "NO SECOND INDIA ROUND")

    def test_money_promised_is_not_money_received(self):
        for number in range(9):
            self.buyer(day=5 + number % 8)
        self.viewer(day=10)
        self.assertEqual(self.day_14()["now"], "9 paid strangers")
        self.assertEqual(self.day_14()["state"], "NO SECOND INDIA ROUND")

    def test_india_three_or_fewer_at_day_14_is_stop(self):
        for number in range(3):
            self.buyer(day=5 + number)
        stage = self.day_14()
        self.assertEqual((stage["state"], stage["stop"]), ("STOP", True))
        text = self.t.report_text(DAY14_EVENING)
        self.assertIn("Now: 3 paid strangers. STOP.", text)
        self.assertIn("RESULT: STOP (India at day 14)", text)

    def test_india_zero_orders_at_day_14_is_stop(self):
        self.assertEqual(self.day_14()["state"], "STOP")

    def test_india_four_to_nine_means_no_second_india_round(self):
        for number in range(4):
            self.buyer(day=5 + number)
        stage = self.day_14()
        self.assertEqual((stage["state"], stage["stop"]), ("NO SECOND INDIA ROUND", False))
        self.assertIn("Go to stage 2 only.", stage["note"])
        for number in range(5):
            self.buyer(day=9 + number % 4)
        self.assertEqual(self.day_14()["state"], "NO SECOND INDIA ROUND")
        self.assertIn("RESULT: NO STOP RULE IS HIT", self.t.report_text(DAY14_EVENING))

    def test_before_day_14_the_count_is_not_judged(self):
        self.buyer(day=5)
        stage = self.day_14(as_of=at(8))
        self.assertEqual((stage["state"], stage["stop"]), ("NOT JUDGED YET", False))
        self.assertIn("This is day 8 of 14. The count is judged at the end of day 14 (14 January 2027).",
                      stage["note"])
        self.assertIn("RESULT: NO STOP RULE IS HIT", self.t.report_text(at(8)))

    def test_on_day_14_money_received_later_that_day_still_counts(self):
        self.buyer(day=5)
        stage = self.day_14(as_of=at(14, 9))
        self.assertEqual(stage["state"], "STOP")
        self.assertIn("Money received later today still counts.", stage["note"])
        self.assertNotIn("Money received later", self.day_14(as_of=at(15, 9))["note"])

    def test_order_paid_after_day_14_does_not_count(self):
        for number in range(9):
            self.buyer(day=5 + number % 8)
        self.buyer(day=15)
        n = self.t.numbers(at(16, 9))
        self.assertEqual(n["orders"], 9)
        self.assertEqual(n["orders_after_end"], 1)
        self.assertEqual(self.t.day_14(n)["india"]["state"], "NO SECOND INDIA ROUND")
        self.assertEqual(n["buyers"], 10)                      # still a buyer for the money-back rule

    def test_stage_start_moves_the_india_dates(self):
        # The stage (day 0: 31 December 2026) has not started on 30 December, so the date can be corrected.
        said = self.t.stage_start("india", "2027-01-10", now=dt.datetime(2026, 12, 30, 12, 0))
        self.assertIn("Day 0 was 31 December 2026 before; the stage had not started yet, so it was changed.", said)
        self.assertIn("India stage: day 0 is 10 January 2027, day 14 is 24 January 2027.", said)
        stage = self.day_14()
        self.assertEqual(stage["state"], "NOT JUDGED YET")
        self.assertIn("This is day 4 of 14.", stage["note"])
        for number in range(4):
            self.buyer(day=16 + number)                        # paid 16 to 19 January: inside the new dates
        n = self.t.numbers(at(24, 21))
        self.assertEqual((n["orders"], n["orders_after_end"]), (4, 0))
        self.assertEqual(self.t.day_14(n)["india"]["state"], "NO SECOND INDIA ROUND")
        self.assertIn("India stage: day 0 is 10 January 2027, day 14 is 24 January 2027. This is day 14.",
                      self.t.report_text(at(24, 21)))

    def test_day_0_is_not_moved_once_the_stage_has_started(self):
        # "Nobody moves these numbers after the test starts." Day 0 here is 31 December 2026.
        for when in (dt.datetime(2026, 12, 31, 0, 0), at(3), at(14, 23), at(20)):
            with self.subTest(when):
                with self.assertRaisesRegex(tracker.TrackerError,
                                            "the india stage started on 31 December 2026 .* Day 0 is not moved "
                                            "once the stage has started: nobody moves these numbers"):
                    self.t.stage_start("india", "2027-01-10", now=when)
                self.assertEqual(self.t.stage_days()["india"][0], dt.date(2026, 12, 31))
        # A later day 0 would have put off the STOP that 0 paid strangers bring at day 14.
        self.assertEqual(self.day_14(as_of=DAY14_EVENING)["state"], "STOP")
        # The same date again changes nothing and is not an error.
        said = self.t.stage_start("india", "2026-12-31", now=at(20))
        self.assertIn("day 0 is already 31 December 2026", said)
        self.assertIn("Nothing was changed.", said)
        # The other stage is not touched by this: it can still be set for the first time.
        self.assertIn("Abroad stage: day 0 is 1 February 2027", self.t.stage_start("abroad", "2027-02-01", now=at(20)))

    def test_a_day_0_in_the_past_can_be_set_once_but_not_changed(self):
        self.t.stage_start("abroad", "2027-01-02", now=at(9))            # written down a week late: allowed
        self.assertEqual(self.t.stage_days()["abroad"][0], dt.date(2027, 1, 2))
        with self.assertRaisesRegex(tracker.TrackerError, "the abroad stage started on 2 January 2027"):
            self.t.stage_start("abroad", "2027-01-09", now=at(9))

    def test_abroad_is_not_started_until_its_date_is_set(self):
        stage = self.day_14("abroad")
        self.assertEqual((stage["state"], stage["stop"]), ("NOT STARTED", False))
        self.assertIn("The abroad stage has not started: no start date is set yet.", self.t.report_text(at(6)))
        with self.assertRaisesRegex(tracker.TrackerError, "stage is india or abroad"):
            self.t.stage_start("europe", "2027-01-10")
        with self.assertRaisesRegex(tracker.TrackerError, "date must look like"):
            self.t.stage_start("abroad", "10 Jan")

    def test_abroad_is_counted_apart_from_india(self):
        self.t.stage_start("abroad", "2027-01-15")             # day 14 is 29 January
        for number in range(5):
            self.buyer(day=16 + number, market="abroad", amount=4000)
        for number in range(2):
            self.buyer(day=5 + number)
        day14 = at(29, 21)
        n = self.t.numbers(day14)
        self.assertEqual((n["orders"], n["orders_abroad"], n["buyers"]), (2, 5, 7))
        stages = self.t.day_14(n)
        self.assertEqual(stages["india"]["state"], "STOP")
        self.assertEqual(stages["abroad"]["state"], "ONE MORE ROUND")
        self.assertIn("One more round of Rs 15,000, then stop if under 10.", stages["abroad"]["note"])
        text = self.t.report_text(day14)
        self.assertIn("Paid orders from strangers ........... 2 (money received by the end of day 14)", text)
        self.assertIn("Paid orders from strangers abroad .... 5 (counted apart from India)", text)
        self.assertIn("Now: 5 paid strangers. ONE MORE ROUND.", text)

    def test_abroad_four_or_fewer_at_day_14_is_stop_and_ten_is_continue(self):
        self.t.stage_start("abroad", "2027-01-15")
        for number in range(4):
            self.buyer(day=16 + number, market="abroad", amount=4000)
        self.assertEqual(self.day_14("abroad", at(28, 21))["state"], "NOT JUDGED YET")
        stage = self.day_14("abroad", at(29, 21))
        self.assertEqual((stage["state"], stage["stop"]), ("STOP", True))
        self.assertIn("abroad at day 14", self.t.report_text(at(29, 21)))
        for number in range(6):
            self.buyer(day=20 + number, market="abroad", amount=4000)
        stage = self.day_14("abroad", at(29, 21))
        self.assertEqual((stage["state"], stage["stop"]), ("CONTINUE", False))

    def test_a_buyer_abroad_is_not_told_the_india_price(self):
        lead_id = self.lead(market="abroad")
        self.t.photos(lead_id, at(5, 10))
        self.t.preview(lead_id, at(5, 11))
        said = self.t.paid(lead_id, 4000, "card-link", None, None, None, at(5, 12))
        self.assertIn("A buyer abroad pays in dollars.", said)
        self.assertNotIn("the offer's price", said)
        with self.assertRaisesRegex(tracker.TrackerError, "market is india"):
            self.t.add_lead("ad-x", True, "birthday", None, "hindi", None, at(5), "mars")

    def test_ad_spend_is_kept_apart_for_each_stage(self):
        self.t.ad_day("2027-01-05", "1,000", 80)
        said = self.t.ad_day("2027-01-05", "2,500", 40, "abroad")
        self.assertIn("Total abroad ad spend so far: Rs 2,500 of Rs 20,000.", said)
        self.assertNotIn("WARNING", self.t.ad_day("2027-01-06", "15,000", 100, "abroad"))
        self.assertIn("WARNING", self.t.ad_day("2027-01-07", "3,000", 10, "abroad"))      # over Rs 20,000
        n = self.t.numbers(at(8))
        self.assertEqual((n["ad_spend"], n["ad_spend_abroad"], n["clicks"]), (1000, 20500, 230))
        text = self.t.report_text(at(8))
        self.assertIn("Ad spend ............................. Rs 1,000 of the fixed Rs 10,000", text)
        self.assertIn("Ad spend, abroad ..................... Rs 20,500 of the fixed Rs 20,000", text)


class IndiaStageNotStarted(TrackerCase):
    """Stage 0 comes first: no ads, the team's own parents. Until a person runs
    'stage-start india DATE' the India stage has no day 0, is not judged and
    never prints STOP, however late the calendar says it is."""

    INDIA_DAY0 = None

    def test_a_new_tracker_has_no_india_day_0(self):
        day0, end, by_hand = self.t.stage_days()["india"]
        self.assertEqual((day0, end, by_hand), (None, None, False))

    def test_the_report_says_the_india_stage_has_not_started(self):
        text = self.t.report_text(at(6))
        self.assertIn("The India stage has not started: no start date is set yet. Only this command sets it: "
                      "stage-start india DATE.", text)
        self.assertIn("Now: 0 paid strangers. NOT STARTED. The India stage has not started.", text)
        self.assertNotIn("day 0 is", text)
        self.assertNotIn("This is day", text)
        self.assertIn("RESULT: NO STOP RULE IS HIT", text)

    def test_no_stop_is_printed_for_india_however_much_time_has_passed(self):
        # Zero paid strangers. With a day 0 this would be STOP at the end of day 14.
        for as_of in (at(14, 21), at(31, 21), dt.datetime(2027, 6, 30, 21, 0)):
            stage = self.day_14(as_of=as_of)
            self.assertEqual((stage["state"], stage["stop"]), ("NOT STARTED", False), as_of)
            text = self.t.report_text(as_of)
            self.assertNotIn("RESULT: STOP", text)
            self.assertNotIn("India at day 14)", text)
            self.assertIn("RESULT: NO STOP RULE IS HIT", text)

    def test_stage_0_films_of_known_families_do_not_start_or_stop_the_india_stage(self):
        for day in (2, 3, 4):
            lead_id = self.lead(day, stranger=False)
            self.t.photos(lead_id, at(day, 10))
            self.t.preview(lead_id, at(day, 11))
            self.t.delivered(lead_id, at(day, 15), free_sample=True, minutes=90)
        stage = self.day_14(as_of=at(28, 21))
        self.assertEqual((stage["state"], stage["stop"]), ("NOT STARTED", False))
        self.assertEqual(self.t.stage_days()["india"][0], None)

    def test_only_stage_start_sets_day_0_and_then_the_rule_is_judged(self):
        # Leads, photos, payments and ad days do not set it.
        self.buyer(day=5)
        self.t.ad_day("2027-01-05", "1000", 50)
        self.assertIsNone(self.t.stage_days()["india"][0])
        said = self.t.stage_start("india", "2027-01-05")
        self.assertIn("India stage: day 0 is 5 January 2027, day 14 is 19 January 2027.", said)
        self.assertEqual(self.day_14(as_of=at(10, 21))["state"], "NOT JUDGED YET")
        stage = self.day_14(as_of=at(19, 21))
        self.assertEqual((stage["state"], stage["stop"]), ("STOP", True))        # 1 paid stranger, 3 or fewer
        self.assertIn("RESULT: STOP (India at day 14)", self.t.report_text(at(19, 21)))

    def test_the_command_line_report_says_so_too(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tracker.main(["--db", self.path, "report", "--as-of", "2027-03-01 12:00"])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("The India stage has not started", out.getvalue())
        self.assertNotIn("RESULT: STOP", out.getvalue())


class HumanMinutes(TrackerCase):
    """The decision: the kit logs the human minutes per film and the share of films a person had to edit."""

    def test_minutes_are_logged_by_step(self):
        lead_id = self.lead()
        self.t.photos(lead_id, at(5, 10), minutes=12)                          # with 'photos': intake
        self.t.preview(lead_id, at(5, 11))
        self.assertIn("9 minutes added to script-check. Total: 21.",
                      self.t.add_minutes(lead_id, 9, at(5, 11), "script-check"))
        self.t.add_minutes(lead_id, 4, at(5, 11), "name-check")
        self.t.add_minutes(lead_id, 3, at(5, 11), "name-check")
        self.t.add_minutes(lead_id, 6, at(5, 11), "preview-watch")
        self.t.change_request(lead_id, "name", None, at(5, 12), minutes=7)     # with a change: changes
        said = self.t.add_minutes(lead_id, 5, at(5, 13))                       # no step named
        self.assertIn("shows these as 'not split'", said)
        self.assertEqual(self.t.step_minutes(lead_id), {
            "intake": 12, "script-check": 9, "name-check": 7, "preview-watch": 6, "changes": 7, "not split": 5})
        self.assertEqual(self.t.lead(lead_id)["minutes_hands_on"], 46)
        self.assertIn("minutes by step:       intake 12, script-check 9, name-check 7, preview-watch 6, "
                      "changes 7, not split 5", self.t.show_text(lead_id))

    def test_a_step_must_be_one_of_the_five(self):
        lead_id = self.lead()
        with self.assertRaisesRegex(tracker.TrackerError, "step must be one of: intake, script-check, "
                                    "name-check, preview-watch, changes"):
            self.t.add_minutes(lead_id, 5, at(5), "tea-break")
        with self.assertRaisesRegex(tracker.TrackerError, "more than 0"):
            self.t.add_minutes(lead_id, 0, at(5), "intake")
        with self.assertRaisesRegex(tracker.TrackerError, "there is no lead 99"):
            self.t.add_minutes(99, 5, at(5), "intake")

    def test_average_minutes_per_film_counts_every_film_made(self):
        bought = self.buyer(day=5, minutes=None)
        self.t.add_minutes(bought, 30, at(5, 11), "script-check")
        self.t.add_minutes(bought, 10, at(5, 11), "preview-watch")
        not_bought = self.viewer(day=6)                        # the whole film was made; nobody paid
        self.t.add_minutes(not_bought, 20, at(6, 11), "script-check")
        chat_only = self.lead(day=7)
        self.t.add_minutes(chat_only, 50, at(7, 10), "intake")                 # no film was made: not counted
        untimed = self.viewer(day=7)                           # a film with no minutes logged
        n = self.t.numbers(at(8))
        self.assertEqual((n["films_made"], n["films_made_timed"]), (3, 2))
        self.assertEqual(n["average_minutes"], 30)
        self.assertEqual(n["average_minutes_by_step"], {
            "intake": 0, "script-check": 25, "name-check": 0, "preview-watch": 5, "changes": 0, "not split": 0})
        text = self.t.report_text(at(8))
        self.assertIn("Films made ........................... 3", text)
        self.assertIn("Average human minutes per film ....... 30 (from 2 of 3 films with minutes logged)", text)
        self.assertIn("of which, by step .................. intake 0, script check 25, name check 0, "
                      "preview watch 5, changes 0, not split 0", text)
        self.assertIn("Films at 2 hours or more ............. 0 (stage 0 asks for under 2 hours per film)", text)
        self.assertIsNotNone(untimed)

    def test_a_film_at_two_hours_or_more_is_named(self):
        slow = self.viewer(day=5)
        self.t.add_minutes(slow, 120, at(5, 12), "changes")
        quick = self.viewer(day=6)
        self.t.add_minutes(quick, 119, at(6, 12), "changes")
        self.assertEqual(self.t.numbers(at(8))["films_at_limit"], [slow])
        self.assertIn("Films at 2 hours or more ............. 1, leads %d" % slow, self.t.report_text(at(8)))

    def test_edited_is_answered_for_the_script_and_for_the_film(self):
        lead_id = self.lead()
        with self.assertRaisesRegex(tracker.TrackerError, "no photos yet"):
            self.t.edited(lead_id, script=True)
        self.t.photos(lead_id, at(5, 10))
        with self.assertRaisesRegex(tracker.TrackerError, "--script yes or no, --film yes or no"):
            self.t.edited(lead_id)
        said = self.t.edited(lead_id, script=True)
        self.assertIn("a person edited: script yes.", said)
        self.assertIn("Still to answer for this film: --film yes or no.", said)
        said = self.t.edited(lead_id, film=False)
        self.assertNotIn("Still to answer", said)
        lead = self.t.lead(lead_id)
        self.assertEqual((lead["script_edited"], lead["film_edited"]), (1, 0))
        self.t.edited(lead_id, script=False)                   # a wrong answer can be corrected
        self.assertEqual(self.t.lead(lead_id)["script_edited"], 0)

    def test_share_of_films_a_person_had_to_edit(self):
        films = [self.viewer(day=5 + number) for number in range(5)]
        self.t.edited(films[0], script=True, film=False)
        self.t.edited(films[1], script=False, film=True)
        self.t.edited(films[2], script=False, film=False)
        self.t.edited(films[3], script=False, film=False)
        n = self.t.numbers(at(12))
        self.assertEqual((n["films_edit_known"], n["films_edited"]), (4, 2))
        self.assertEqual((n["films_script_edited"], n["films_film_edited"]), (1, 1))
        text = self.t.report_text(at(12))
        self.assertIn("Films a person had to edit ........... 2 of 4 (50%); script 1, film 1; "
                      "not answered for 1 film", text)
        self.assertNotIn("A person edited most films.", text)                  # half is not most
        self.t.edited(films[4], script=True, film=True)
        text = self.t.report_text(at(12))
        self.assertIn("Films a person had to edit ........... 3 of 5 (60%); script 2, film 2", text)
        self.assertIn("A person edited most films. The founders' decision says: then it is a service and is "
                      "described as one.", text)

    def test_a_film_with_no_answer_is_never_counted_as_not_edited(self):
        self.viewer(day=5)
        n = self.t.numbers(at(8))
        self.assertEqual((n["films_made"], n["films_edit_known"], n["films_edited"]), (1, 0, 0))
        self.assertIn("Films a person had to edit ........... no data yet (answer with: edited LEAD",
                      self.t.report_text(at(8)))


class OlderDataFile(unittest.TestCase):
    """A data file made by the first version of the tracker opens, and nothing in it is lost."""

    FIRST_VERSION = """
    CREATE TABLE leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, source TEXT NOT NULL,
        stranger INTEGER NOT NULL, occasion TEXT NOT NULL, function_date TEXT, language TEXT NOT NULL,
        film_seconds INTEGER, photos_at TEXT, preview_at TEXT, paid_at TEXT, amount_inr INTEGER,
        payment_method TEXT, payment_ref TEXT, promised_delivery_at TEXT, delivered_at TEXT,
        free_sample INTEGER NOT NULL DEFAULT 0, change_rounds INTEGER NOT NULL DEFAULT 0,
        refund_asked_at TEXT, refund_reason TEXT, refund_paid_at TEXT, refund_amount_inr INTEGER,
        minutes_hands_on INTEGER NOT NULL DEFAULT 0, tool_cost_inr REAL NOT NULL DEFAULT 0,
        delete_photos_by TEXT, deleted_on TEXT);
    CREATE TABLE ad_days (day TEXT PRIMARY KEY, spend_inr INTEGER NOT NULL, clicks INTEGER NOT NULL);
    CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, at TEXT NOT NULL,
        step TEXT NOT NULL, tag TEXT, text TEXT);
    INSERT INTO leads (created_at, source, stranger, occasion, language, photos_at, preview_at,
        minutes_hands_on) VALUES ('2027-01-05T09:00', 'ad-meta1', 1, 'birthday', 'hindi',
        '2027-01-05T10:00', '2027-01-05T11:00', 40);
    INSERT INTO ad_days VALUES ('2027-01-05', 1000, 80);
    INSERT INTO ad_days VALUES ('2027-01-06', 900, 70);
    """

    def test_it_opens_and_keeps_every_row(self):
        folder = tempfile.mkdtemp(prefix="kit_tracker_old_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = os.path.join(folder, "old.sqlite")
        db = sqlite3.connect(path)
        db.executescript(self.FIRST_VERSION)
        db.commit()
        db.close()
        for _ in range(2):                                     # opening it a second time changes nothing
            book = tracker.Tracker(path)
            try:
                lead = book.lead(1)
                self.assertEqual((lead["market"], lead["script_edited"], lead["film_edited"]), ("india", None, None))
                n = book.numbers(at(8))
                self.assertEqual((n["ad_spend"], n["clicks"], n["ad_spend_abroad"]), (1900, 150, 0))
                self.assertEqual(n["average_minutes"], 40)
                self.assertEqual(book.step_minutes(1)["not split"], 40)
            finally:
                book.close()
        book = tracker.Tracker(path)
        self.addCleanup(book.close)
        book.ad_day("2027-01-06", 500, 20, "abroad")           # the same day can now hold both stages
        book.edited(1, script=True, film=False)
        book.add_minutes(1, 5, at(5, 12), "name-check")
        n = book.numbers(at(8))
        self.assertEqual((n["ad_spend"], n["ad_spend_abroad"]), (1900, 500))
        self.assertEqual(n["films_edited"], 1)


class Steps(TrackerCase):
    def test_pay_only_after_the_preview(self):
        lead_id = self.lead()
        self.t.photos(lead_id, at(5, 10))
        with self.assertRaisesRegex(tracker.TrackerError, "pays only after seeing the preview"):
            self.t.paid(lead_id, "999", "upi-qr", None, None, None, at(5, 12))

    def test_steps_must_come_in_order(self):
        lead_id = self.lead()
        with self.assertRaisesRegex(tracker.TrackerError, "no photos yet"):
            self.t.preview(lead_id, at(5, 11))
        with self.assertRaisesRegex(tracker.TrackerError, "has not paid"):
            self.t.delivered(lead_id, at(5, 12))
        with self.assertRaisesRegex(tracker.TrackerError, "nothing to refund"):
            self.t.refund_asked(lead_id, "late", at(5, 12))
        with self.assertRaisesRegex(tracker.TrackerError, "no delivered film"):
            self.t.change_round(lead_id, at(5, 12))
        with self.assertRaisesRegex(tracker.TrackerError, "there is no lead 99"):
            self.t.photos(99, at(5, 12))
        buyer = self.buyer(day=6)
        with self.assertRaisesRegex(tracker.TrackerError, "no refund request"):
            self.t.refund_paid(buyer, None, at(8))
        with self.assertRaisesRegex(tracker.TrackerError, "already marked paid"):
            self.t.paid(buyer, "999", "upi-qr", None, None, None, at(8))

    def test_a_time_before_the_earlier_step_is_refused(self):
        lead_id = self.lead(day=5)
        self.t.photos(lead_id, at(5, 10))
        with self.assertRaisesRegex(tracker.TrackerError, "before the photos arrived"):
            self.t.preview(lead_id, at(5, 9, 30))

    def test_promised_delivery_defaults_to_24_hours_and_cannot_be_later(self):
        lead_id = self.lead()
        self.t.photos(lead_id, at(5, 10))
        self.t.preview(lead_id, at(5, 11))
        with self.assertRaisesRegex(tracker.TrackerError, "within 24 hours of payment"):
            self.t.paid(lead_id, "999", "upi-qr", at(7, 12), None, None, at(5, 12))
        out = self.t.paid(lead_id, "Rs 999", "upi-qr", None, "ref123", None, at(5, 12))
        self.assertIn("Promised delivery: 2027-01-06 12:00 India time.", out)
        self.assertEqual(self.t.lead(lead_id)["promised_delivery_at"], "2027-01-06T12:00")
        self.assertEqual(self.t.lead(lead_id)["amount_inr"], 999)

    def test_late_delivery_reminds_the_team_of_the_refund_promise(self):
        lead_id = self.buyer(day=5, deliver=False)
        out = self.t.delivered(lead_id, at(6, 12, 1))
        self.assertIn("LATE", out)
        self.assertIn("full refund, and the buyer still gets the film", out)

    def test_refund_defaults_to_the_full_amount(self):
        lead_id = self.buyer(day=5, amount=1499, seconds=120)
        self.t.refund_asked(lead_id, "not-happy", at(7))
        self.assertIn("refund of Rs 1,499 paid", self.t.refund_paid(lead_id, None, at(7, 13)))
        other = self.buyer(day=6)
        self.t.refund_asked(other, "not-happy", at(8))
        with self.assertRaisesRegex(tracker.TrackerError, "more than the buyer paid"):
            self.t.refund_paid(other, "2000", at(8, 13))
        self.assertIn("FULL refund", self.t.refund_paid(other, "500", at(8, 13)))

    def test_change_rounds_follow_the_film_length(self):
        short = self.buyer(day=5, seconds=60)
        self.assertNotIn("09B", self.t.change_round(short, at(7)))
        said = self.t.change_round(short, at(7, 13))
        self.assertIn("see message 09B", said)
        self.assertIn("The founders' decision sets no number of rounds", said)
        long_film = self.buyer(day=5, seconds=120, amount=1499)
        self.t.change_round(long_film, at(7))
        self.assertNotIn("09B", self.t.change_round(long_film, at(7, 13)))
        self.assertEqual(self.t.lead(long_film)["change_rounds"], 2)

    def test_free_sample_only_for_a_known_family_and_never_an_order(self):
        stranger = self.lead(stranger=True)
        with self.assertRaisesRegex(tracker.TrackerError, "only for a family the team knows"):
            self.t.delivered(stranger, at(6), free_sample=True)
        known = self.lead(stranger=False, source="organic")
        self.t.photos(known, at(5, 10))
        self.t.delivered(known, at(6), free_sample=True, minutes=90)
        n = self.t.numbers(at(7))
        self.assertEqual((n["films"], n["free_samples"], n["orders"], n["revenue"]), (1, 1, 0, 0))
        self.assertEqual(n["median_minutes"], 90)

    def test_ad_day_sets_the_day_and_does_not_add(self):
        self.t.ad_day("2027-01-05", "1,000", 80)
        self.t.ad_day("2027-01-05", "900", 75)
        n = self.t.numbers(at(6))
        self.assertEqual((n["ad_spend"], n["clicks"]), (900, 75))
        self.assertIn("WARNING", self.t.ad_day("2027-01-06", "9500", 10))

    def test_delete_by_dates_and_deleted_on(self):
        no_order = self.lead(day=5)
        said = self.t.photos(no_order, at(5, 10))
        self.assertIn("Delete the photos by 2027-01-12 if no payment comes (7 days)", said)
        self.assertEqual(self.t.lead(no_order)["delete_photos_by"], "2027-01-12")   # unpaid: 5 Jan + 7
        self.t.photos(no_order, at(9, 10))                       # more photos: the date does not move
        self.assertEqual(self.t.lead(no_order)["delete_photos_by"], "2027-01-12")
        self.assertEqual(self.t.numbers(at(11, 9))["delete_due"], [])
        self.assertEqual(self.t.numbers(at(12, 9))["delete_due"], [no_order])
        known = self.lead(day=5, stranger=False)
        self.t.photos(known, at(5, 10))                          # a family the team knows: 30 days
        self.assertEqual(self.t.lead(known)["delete_photos_by"], "2027-02-04")
        self.t.photos_deleted(known, "2027-01-20")
        waiting = self.buyer(day=5, deliver=False)
        self.assertEqual(self.t.lead(waiting)["delete_photos_by"], "2027-02-04")  # paid 5 Jan + 30
        self.t.photos_deleted(waiting, "2027-01-20")
        order = self.buyer(day=5)
        self.assertEqual(self.t.lead(order)["delete_photos_by"], "2027-02-05")   # delivered 6 Jan + 30
        n = self.t.numbers(dt.datetime(2027, 2, 5, 9, 0))
        self.assertEqual(n["delete_due"], [no_order, order])
        self.assertIn("DELETE NOW", self.t.report_text(dt.datetime(2027, 2, 5, 9, 0)))
        self.assertIn(str(no_order), self.t.list_text(delete_due=True, as_of=dt.datetime(2027, 2, 5, 9, 0)))
        self.t.photos_deleted(no_order, "2027-02-03")
        self.assertIn("LATE", self.t.photos_deleted(order, "2027-02-07"))
        self.assertEqual(self.t.lead(no_order)["deleted_on"], "2027-02-03")
        self.assertEqual(self.t.numbers(dt.datetime(2027, 2, 8, 9, 0))["delete_due"], [])

    def test_preview_time_rule_is_only_stated_for_photos_in_by_six(self):
        early = self.lead(day=5)
        self.assertIn("10 am on 6 January 2027", self.t.photos(early, at(5, 18, 0)))
        late = self.lead(day=5)
        out = self.t.photos(late, at(5, 18, 1))
        self.assertIn("after 6 pm", out)
        self.assertNotIn("10 am on", out)

    def test_language_not_ready_and_close_date_are_called_out(self):
        out = self.t.add_lead("organic", True, "birthday", "2027-01-06", "Punjabi", None, at(5, 9))
        self.assertIn("Punjabi is not ready. Send message 11", out)
        self.assertIn("less than 3 days away", out)

    def test_bad_input_gives_plain_errors(self):
        with self.assertRaisesRegex(tracker.TrackerError, "occasion must be one of"):
            self.t.add_lead("organic", True, "housewarming", None, "hindi", None, at(5))
        with self.assertRaisesRegex(tracker.TrackerError, "source is the code"):
            self.t.add_lead("  ", True, "birthday", None, "hindi", None, at(5))
        with self.assertRaisesRegex(tracker.TrackerError, "date must look like"):
            self.t.add_lead("organic", True, "birthday", "12 Jan", "hindi", None, at(5))
        with self.assertRaisesRegex(tracker.TrackerError, "whole rupees"):
            tracker.parse_amount("nine hundred")
        with self.assertRaisesRegex(tracker.TrackerError, "time must look like"):
            tracker.parse_time("tomorrow")
        self.assertEqual(tracker.parse_amount("₹1,499"), 1499)

    def test_source_tags_match_the_offer_page(self):
        self.assertEqual(tracker.clean_source(" AD-Meta1 "), "ad-meta1")
        self.assertEqual(tracker.source_kind("ad-meta1"), "ad")
        self.assertEqual(tracker.source_kind("ad"), "ad")
        self.assertEqual(tracker.source_kind("ref-k7q2"), "referral")
        self.assertEqual(tracker.source_kind("organic-alumni"), "organic")
        self.assertEqual(tracker.source_kind("organic"), "organic")
        self.assertEqual(tracker.source_kind("unknown"), "other")


class ChangeRequests(TrackerCase):
    """The founders' decision: a change is a name, a fact, a photo or the track. Nothing else."""

    def previewed(self):
        lead_id = self.lead(day=5)
        self.t.photos(lead_id, at(5, 10))
        self.t.preview(lead_id, at(5, 11))
        return lead_id

    def test_there_are_exactly_four_fixed_types(self):
        self.assertEqual(tracker.CHANGE_TYPES, ("name", "fact", "photo", "track"))
        self.assertEqual(set(tracker.CHANGE_STEPS), set(tracker.CHANGE_TYPES))

    def test_each_fixed_type_is_logged_with_the_step_the_tools_take(self):
        lead_id = self.previewed()
        for kind, word in (("name", "say_as.json"), ("fact", "script writer"), ("photo", "photos folder"),
                           ("track", "film.json")):
            said = self.t.change_request(lead_id, kind, "made-up change", at(5, 12))
            with self.subTest(kind):
                self.assertIn("change request logged: %s." % kind, said)
                self.assertIn(word, said)
                self.assertNotIn("OUTSIDE", said)
        n = self.t.numbers(at(6))
        self.assertEqual(n["change_requests"], {"name": 1, "fact": 1, "photo": 1, "track": 1})
        self.assertEqual(n["change_requests_outside"], 0)
        tags = [event["tag"] for event in self.t.events(lead_id) if event["step"] == "change-request"]
        self.assertEqual(tags, ["name", "fact", "photo", "track"])

    def test_capital_letters_and_spaces_do_not_matter(self):
        lead_id = self.previewed()
        self.assertIn("logged: photo.", self.t.change_request(lead_id, "  Photo ", None, at(5, 12)))

    def test_anything_else_is_recorded_as_outside_the_fixed_types_and_not_acted_on(self):
        lead_id = self.previewed()
        for asked in ("faster music", "new script", "longer film", "moving photo", "names", "song"):
            said = self.t.change_request(lead_id, asked, None, at(5, 12))
            with self.subTest(asked):
                self.assertIn("OUTSIDE THE FIXED TYPES", said)
                self.assertIn("No tool acts on it.", said)
                self.assertIn("a name, a fact, a photo, the music track", said)
                for step in tracker.CHANGE_STEPS.values():
                    self.assertNotIn(step, said)
        events = [event for event in self.t.events(lead_id) if event["step"] == "change-request"]
        self.assertEqual({event["tag"] for event in events}, {tracker.OUTSIDE_FIXED_TYPES})
        self.assertEqual(events[0]["text"], "asked for: faster music")
        n = self.t.numbers(at(6))
        self.assertEqual(sum(n["change_requests"].values()), 0)
        self.assertEqual(n["change_requests_outside"], 6)

    def test_the_report_counts_both_kinds(self):
        lead_id = self.previewed()
        self.t.change_request(lead_id, "name", None, at(5, 12))
        self.t.change_request(lead_id, "name", None, at(5, 13))
        self.t.change_request(lead_id, "track", None, at(5, 14))
        self.t.change_request(lead_id, "new voice", None, at(5, 15))
        text = self.t.report_text(at(6))
        self.assertIn("Change requests, fixed types ......... 3 (name 2, fact 0, photo 0, track 1)", text)
        self.assertIn("Change requests outside the types .... 1 (recorded, not acted on)", text)
        self.assertEqual(self.t.numbers(at(5, 12, 30))["change_requests"]["name"], 1)

    def test_a_change_can_be_asked_after_the_preview_and_before_paying(self):
        lead_id = self.lead(day=5)
        self.t.photos(lead_id, at(5, 10))
        with self.assertRaises(tracker.TrackerError) as caught:
            self.t.change_request(lead_id, "name", None, at(5, 11))
        self.assertIn("no preview yet", str(caught.exception))
        self.t.preview(lead_id, at(5, 11))
        self.t.change_request(lead_id, "name", None, at(5, 12), minutes=7)
        self.assertEqual(self.t.lead(lead_id)["minutes_hands_on"], 7)
        self.assertIsNone(self.t.lead(lead_id)["paid_at"])

    def test_no_phone_number_and_no_empty_type(self):
        lead_id = self.previewed()
        with self.assertRaises(tracker.TrackerError):
            self.t.change_request(lead_id, "name", "call 9876543210", at(5, 12))
        with self.assertRaises(tracker.TrackerError):
            self.t.change_request(lead_id, "9876543210", None, at(5, 12))
        with self.assertRaises(tracker.TrackerError):
            self.t.change_request(lead_id, "  ", None, at(5, 12))


class FamilyAndNonBuyers(TrackerCase):
    """From the reader's list: a second sender linked to one lead, a flag that the
    payer is someone else, and the result of the call to a person who did not buy."""

    def test_a_second_sender_is_linked_to_the_lead_and_makes_no_new_lead(self):
        lead_id = self.lead()
        said = self.t.second_sender(lead_id, "Sister", at(5, 9, 30))
        self.assertIn("a second sender (sister) is linked to this lead. Do not add a new lead for them.", said)
        self.assertIn("their own HAAN or YES", said)
        self.assertEqual(len(self.t.leads()), 1)
        self.assertEqual(self.t.lead(lead_id)["second_senders"], 1)
        self.t.second_sender(lead_id, None, at(5, 9, 40))                # a second one, relation not given
        self.assertEqual(self.t.lead(lead_id)["second_senders"], 2)
        n = self.t.numbers(at(6))
        self.assertEqual((n["chats"], n["leads_with_second_sender"]), (1, 1))
        self.assertIn("second-sender sister", self.t.show_text(lead_id))
        self.assertIn("Leads with a second sender ........... 1", self.t.report_text(at(6)))

    def test_a_name_or_a_number_is_not_taken_as_the_relation(self):
        lead_id = self.lead()
        for typed in ("Sunita 9876543210", "Sunita", "sister Sunita", "98765 43210", "sister 2"):
            with self.assertRaises(tracker.TrackerError) as caught:
                self.t.second_sender(lead_id, typed, at(5, 9, 30))
            self.assertIn("The tracker keeps no names or phone numbers", str(caught.exception))
        self.assertEqual(self.t.lead(lead_id)["second_senders"], 0)
        self.assertNotIn("second-sender", self.t.show_text(lead_id))
        self.assertIn("(sister-in-law)", self.t.second_sender(lead_id, " Sister-in-Law ", at(5, 9, 40)))
        self.assertIn("(family member)", self.t.second_sender(lead_id, "  ", at(5, 9, 50)))

    def test_a_second_senders_photos_do_not_move_the_delete_by_date(self):
        lead_id = self.lead()
        self.t.photos(lead_id, at(5, 10))
        first = self.t.lead(lead_id)["delete_photos_by"]
        said = self.t.second_sender(lead_id, "brother", at(7, 10))
        self.assertIn("The delete-by date stays %s" % first, said)
        self.t.photos(lead_id, at(7, 11))                                # the brother's photos arrive
        self.assertEqual(self.t.lead(lead_id)["delete_photos_by"], first)
        self.assertEqual(first, "2027-01-12")                            # 7 days from the first photos

    def test_the_payer_can_be_someone_else_and_the_order_still_counts_once(self):
        lead_id = self.lead()
        said = self.t.payer_other(lead_id, at(5, 9, 30))
        self.assertIn("the payer is someone else in the family", said)
        self.assertIn("Send message 19.", said)
        self.assertIn("A refund goes back to the account that paid.", said)
        self.t.photos(lead_id, at(5, 10))
        self.t.preview(lead_id, at(5, 11))
        self.t.paid(lead_id, 999, "upi-qr", None, None, None, at(5, 12))
        n = self.t.numbers(at(6))
        self.assertEqual((n["orders"], n["leads_paid_by_someone_else"], n["chats"]), (1, 1, 1))
        self.assertEqual(self.t.lead(lead_id)["payer_is_other"], 1)
        self.assertIn("Leads where someone else pays ........ 1", self.t.report_text(at(6)))
        abroad = self.lead(market="abroad")
        self.assertIn("card statement", self.t.payer_other(abroad, at(5, 9, 30)))
        self.assertNotIn("message 19", self.t.payer_other(abroad, at(5, 9, 31)))

    def test_the_call_to_a_non_buyer_has_three_results_and_keeps_their_words(self):
        self.assertEqual(tracker.CALL_RESULTS, ("talked", "declined", "not-reached"))
        talked, declined, missed, silent = (self.viewer(day=5) for _ in range(4))
        said = self.t.nonbuyer_call(talked, "talked", "it was nice but the price is high for a slideshow", at(8, 18))
        self.assertIn("call to a non-buyer logged (talked, tag no-buy)", said)
        self.assertIn("Do not ask again.", self.t.nonbuyer_call(declined, "Declined", None, at(8, 18)))
        self.assertIn("Try once more", self.t.nonbuyer_call(missed, "not reached", None, at(8, 18)))
        n = self.t.numbers(at(9))
        self.assertEqual(n["non_buyers"], 4)
        self.assertEqual(n["non_buyer_calls"], {"talked": 1, "declined": 1, "not-reached": 1})
        self.assertEqual(n["non_buyers_not_called"], [silent])
        self.assertEqual(n["non_buyer_words"], [(talked, "it was nice but the price is high for a slideshow")])
        text = self.t.report_text(at(9))
        self.assertIn("Saw a preview, did not buy ........... 4", text)
        self.assertIn("Calls logged ......................... talked 1, declined 1, not reached 1", text)
        self.assertIn("Not called yet ....................... leads %d" % silent, text)
        self.assertIn("Lead %d said: it was nice but the price is high for a slideshow" % talked, text)
        event = [e for e in self.t.events(talked) if e["step"] == "nonbuyer-call"][0]
        self.assertEqual(event["tag"], "no-buy")
        self.assertEqual(self.t.lead(talked)["nonbuyer_call"], "talked")

    def test_the_last_result_is_the_one_counted(self):
        lead_id = self.viewer(day=5)
        self.t.nonbuyer_call(lead_id, "not-reached", None, at(8, 11))
        self.t.nonbuyer_call(lead_id, "talked", "we made one ourselves on the phone", at(8, 19))
        n = self.t.numbers(at(9))
        self.assertEqual(n["non_buyer_calls"], {"talked": 1, "declined": 0, "not-reached": 0})
        self.assertEqual(self.t.numbers(at(8, 12))["non_buyer_calls"]["not-reached"], 1)   # as of that noon

    def test_the_call_is_only_for_a_person_who_saw_a_preview_and_did_not_buy(self):
        no_preview = self.lead()
        with self.assertRaisesRegex(tracker.TrackerError, "was not sent a preview"):
            self.t.nonbuyer_call(no_preview, "talked", "x", at(8))
        buyer = self.buyer(day=5)
        with self.assertRaisesRegex(tracker.TrackerError, "paid"):
            self.t.nonbuyer_call(buyer, "talked", "x", at(8))
        viewer = self.viewer(day=5)
        with self.assertRaisesRegex(tracker.TrackerError, "one of: talked, declined, not-reached"):
            self.t.nonbuyer_call(viewer, "maybe", None, at(8))
        with self.assertRaisesRegex(tracker.TrackerError, "their own words"):
            self.t.nonbuyer_call(viewer, "talked", "  ", at(8))
        with self.assertRaisesRegex(tracker.TrackerError, "keeps no phone numbers"):
            self.t.nonbuyer_call(viewer, "talked", "call my son on 9876543210", at(8))
        with self.assertRaisesRegex(tracker.TrackerError, "before"):
            self.t.nonbuyer_call(viewer, "declined", None, at(5, 10, 30))

    def test_a_free_sample_family_is_not_a_non_buyer(self):
        lead_id = self.lead(stranger=False)
        self.t.photos(lead_id, at(5, 10))
        self.t.preview(lead_id, at(5, 11))
        self.t.delivered(lead_id, at(5, 15), free_sample=True)
        self.assertEqual(self.t.numbers(at(9))["non_buyers"], 0)

    def test_the_three_commands_work_from_the_command_line(self):
        lead_id = self.viewer(day=5)
        for argv in (
            ["second-sender", str(lead_id), "--relation", "sister", "--at", "2027-01-05 12:00"],
            ["payer-other", str(lead_id), "--at", "2027-01-05 12:05"],
            ["nonbuyer-call", str(lead_id), "--result", "talked", "--text", "wanted a film song",
             "--at", "2027-01-08 18:00"],
        ):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = tracker.main(["--db", self.path] + argv)
            self.assertEqual(code, 0, err.getvalue())
            self.assertIn("Lead %d:" % lead_id, out.getvalue())

    def test_an_older_data_file_gains_the_new_columns(self):
        columns = [row[1] for row in self.t.db.execute("PRAGMA table_info(leads)")]
        for column in ("second_senders", "payer_is_other", "nonbuyer_call"):
            self.assertIn(column, columns)
            self.assertIn(column, [name for name, _ in tracker.ADDED_LEAD_COLUMNS])


class Privacy(TrackerCase):
    def test_no_column_for_a_name_or_a_phone_number(self):
        columns = [row[1] for row in self.t.db.execute("PRAGMA table_info(leads)")]
        for column in columns:
            self.assertNotRegex(column, r"name|phone|mobile|whatsapp|email|address")
        for field in (
            "source", "stranger", "occasion", "function_date", "language", "photos_at", "preview_at",
            "paid_at", "delivered_at", "refund_asked_at", "refund_paid_at", "amount_inr", "payment_method",
            "promised_delivery_at", "minutes_hands_on", "tool_cost_inr", "delete_photos_by", "deleted_on",
        ):
            self.assertIn(field, columns)

    def test_a_phone_number_in_a_note_is_refused(self):
        lead_id = self.lead()
        with self.assertRaisesRegex(tracker.TrackerError, "keeps no phone numbers"):
            self.t.note(lead_id, "song", "call back on 9876543210")
        with self.assertRaisesRegex(tracker.TrackerError, "keeps no phone numbers"):
            self.t.note(lead_id, "song", "98765 43210")
        self.t.note(lead_id, "led-wall", "asked on 2027-01-05 at 18:30 for a big screen")

    def test_data_file_is_ignored_by_git(self):
        self.assertTrue(tracker.DEFAULT_DB.startswith(os.path.join(ROOT, "orders") + os.sep))
        ignore = read(".gitignore").splitlines()
        self.assertIn("orders/", ignore)
        self.assertIn("*.sqlite", ignore)


class CommandLine(TrackerCase):
    INDIA_DAY0 = None                    # the command line sets it below, once

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tracker.main(["--db", self.path] + list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_a_whole_order_from_the_command_line(self):
        steps = [
            ("add-lead", "--source", "ad-meta1", "--stranger", "yes", "--occasion", "retirement",
             "--function-date", "2027-01-12", "--seconds", "120", "--at", "2027-01-05 14:00"),
            ("photos", "1", "--at", "2027-01-05 17:00", "--minutes", "5"),
            ("preview", "1", "--at", "2027-01-06 09:30", "--minutes", "30", "--tool-cost", "12.5"),
            ("paid", "1", "--amount", "1,499", "--method", "upi-id", "--at", "2027-01-06 12:00"),
            ("delivered", "1", "--at", "2027-01-07 11:00", "--minutes", "40"),
            ("change-round", "1", "--at", "2027-01-07 15:00", "--minutes", "10"),
            ("change-request", "1", "--type", "fact", "--text", "the year was wrong", "--at", "2027-01-07 15:05"),
            ("change-request", "1", "--type", "a new ending", "--at", "2027-01-07 15:10"),
            ("refund-asked", "1", "--reason", "not-happy", "--at", "2027-01-08 10:00"),
            ("refund-paid", "1", "--at", "2027-01-08 12:00"),
            ("ad-day", "2027-01-05", "--spend", "1000", "--clicks", "80"),
            ("ad-day", "2027-01-06", "--spend", "500", "--clicks", "9", "--market", "abroad"),
            ("minutes", "1", "15"),
            ("minutes", "1", "8", "--step", "name-check"),
            ("edited", "1", "--script", "yes", "--film", "no"),
            ("card-dispute", "1", "--at", "2027-01-08 11:00"),
            ("payout-hold", "2027-01-06"),
            ("payout-hold", "2027-01-06", "--released", "2027-01-09"),
            ("stage-start", "india", "2027-01-01"),
            ("cost", "1", "20"),
            ("note", "1", "--tag", "song"),
            ("photos-deleted", "1", "--on", "2027-01-20"),
        ]
        for argv in steps:
            code, out, err = self.run_cli(*argv)
            self.assertEqual(code, 0, "%s: %s" % (argv[0], err))
            self.assertTrue(out.strip())
        lead = self.t.lead(1)
        self.assertEqual(lead["minutes_hands_on"], 108)
        self.assertEqual((lead["script_edited"], lead["film_edited"]), (1, 0))
        self.assertEqual(self.t.step_minutes(1)["name-check"], 8)
        self.assertEqual(lead["tool_cost_inr"], 32.5)
        self.assertEqual(lead["refund_amount_inr"], 1499)
        self.assertEqual(lead["deleted_on"], "2027-01-20")
        code, out, _ = self.run_cli("report", "--as-of", "2027-01-09 10:00")
        self.assertEqual(code, 0)
        self.assertIn("Paid orders from strangers ........... 1", out)
        self.assertIn("Refunds paid ......................... 1, Rs 1,499", out)
        self.assertIn("India stage: day 0 is 1 January 2027, day 14 is 15 January 2027. This is day 8 of 14.", out)
        self.assertIn("Now: 1 card dispute (leads 1); longest payout hold 3 days (released). NOT HIT.", out)
        self.assertIn("Films a person had to edit ........... 1 of 1 (100%); script 1, film 0", out)
        code, out, _ = self.run_cli("show", "1")
        self.assertIn("refund-paid", out)
        code, out, _ = self.run_cli("list")
        self.assertIn("retirement", out)

    def test_moving_day_0_of_a_started_stage_is_refused_on_the_command_line(self):
        code, out, _ = self.run_cli("stage-start", "india", "2020-01-01")       # long past on any clock
        self.assertEqual(code, 0)
        self.assertIn("It can be corrected until that day comes; from day 0 on it cannot be changed.", out)
        code, out, err = self.run_cli("stage-start", "india", "2020-03-01")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("Day 0 is not moved once the stage has started", err)
        self.assertEqual(self.t.stage_days()["india"][0], dt.date(2020, 1, 1))

    def test_errors_go_to_standard_error_with_code_2(self):
        code, out, err = self.run_cli("photos", "7")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("there is no lead 7", err)
        code, _, err = self.run_cli("add-lead", "--source", "ad", "--stranger", "maybe", "--occasion", "birthday")
        self.assertEqual(code, 2)
        self.assertIn("answer yes or no", err)
        self.run_cli("add-lead", "--source", "ad", "--stranger", "yes", "--occasion", "birthday",
                     "--market", "abroad", "--at", "2027-01-05 09:00")
        self.assertEqual(self.t.lead(1)["market"], "abroad")
        code, _, err = self.run_cli("edited", "1", "--script", "perhaps")
        self.assertEqual(code, 2)
        self.assertIn("answer yes or no", err)
        code, _, err = self.run_cli("payout-hold", "next week")
        self.assertEqual(code, 2)
        self.assertIn("date must look like", err)

    def test_every_tracker_command_named_in_the_message_pack_exists(self):
        parser = tracker.build_parser()
        commands = set()
        for action in parser._subparsers._group_actions:
            commands.update(action.choices)
        named = set()
        for message in fill_pack.load_pack():
            for note in message["notes"]:
                named.update(re.findall(r": tracker ([a-z]+(?:-[a-z]+)*)", note))
                if "tracker refund-asked and refund-paid" in note:
                    named.add("refund-paid")
        self.assertGreaterEqual(len(named), 8)
        self.assertEqual(sorted(named - commands), [])
        for name in ("add-lead", "photos", "preview", "paid", "delivered", "change-round",
                     "refund-asked", "refund-paid", "ad-day", "report"):
            self.assertIn(name, commands)


if __name__ == "__main__":
    unittest.main()
