"""Order tracker: made-up rows only. Every count and the PASS / KILL / IN BETWEEN rule."""

import contextlib
import datetime as dt
import io
import os
import re
import shutil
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
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="kit_tracker_test_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.path = os.path.join(self.folder, "t.sqlite")
        self.t = tracker.Tracker(self.path)
        self.addCleanup(self.t.close)

    def lead(self, day=5, stranger=True, source="ad-meta1", language="hindi",
             function_date="2027-01-25", seconds=60, occasion="anniversary"):
        self.t.add_lead(source, stranger, occasion, function_date, language, seconds, at(day, 9))
        return self.t.last_id

    def buyer(self, day=5, stranger=True, source="ad-meta1", amount=999, seconds=60,
              function_date="2027-01-25", minutes=50, deliver=True, deliver_hour=10):
        """A made-up lead taken through photos, preview, payment and (by default) delivery."""
        lead_id = self.lead(day, stranger, source, "hindi", function_date, seconds)
        self.t.photos(lead_id, at(day, 10))
        self.t.preview(lead_id, at(day, 11))
        self.t.paid(lead_id, amount, "upi-qr", None, None, None, at(day, 12))
        if deliver:
            self.t.delivered(lead_id, at(day + 1, deliver_hour), minutes=minutes)
        return lead_id

    def full_ads(self):
        for day in range(5, 15):
            self.t.ad_day("2027-01-%02d" % day, "1000", 77)

    def verdict(self, as_of=DAY14_EVENING):
        return self.t.verdict(self.t.numbers(as_of))


class PlanNumbers(unittest.TestCase):
    def test_the_numbers_are_the_plans(self):
        self.assertEqual(tracker.PASS_ORDERS, 10)
        self.assertEqual(tracker.KILL_ORDERS, 3)
        self.assertEqual(tracker.AD_BUDGET_INR, 10000)
        self.assertEqual(tracker.AD_COST_PER_ORDER_MAX_INR, 1000)
        self.assertEqual(tracker.FIRST_BUYERS, 10)
        self.assertEqual(tracker.MAX_REFUND_ASKS_IN_FIRST_BUYERS, 2)
        self.assertEqual(tracker.EARLY_KILL_MIN_BUYERS, 6)
        self.assertEqual(tracker.EARLY_KILL_REFUND_SHARE, (1, 3))
        self.assertEqual(tracker.EARLY_KILL_MISSED_DATES, 2)
        self.assertEqual(tracker.TEST_DAY0, dt.date(2026, 12, 31))
        self.assertEqual(tracker.TEST_END, dt.date(2027, 1, 14))
        self.assertEqual((tracker.TEST_END - tracker.TEST_DAY0).days, 14)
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
        self.assertIn("VERDICT: IN BETWEEN (NOT FINAL)", text)
        self.assertIn("Nothing is estimated.", text)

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
            "VERDICT: PASS (final)",
        ):
            self.assertIn(line, text)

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
        self.assertIn("0 strangers have sent photos after Rs 5,000 of ads: fewer than 15", text)


class Verdict(TrackerCase):
    def test_pass_needs_ten_strangers_and_all_three_conditions(self):
        self.full_ads()
        for number in range(10):
            self.buyer(day=5 + number % 8)
        word, final, reasons = self.verdict()
        self.assertEqual((word, final), ("PASS", True))
        self.assertIn("all three conditions hold", reasons[0])

    def test_known_people_do_not_count(self):
        self.full_ads()
        for number in range(7):
            self.buyer(day=5 + number)
        for number in range(3):
            self.buyer(day=6, stranger=False, source="organic")
        word, final, _ = self.verdict()
        self.assertEqual((word, final), ("IN BETWEEN", True))
        self.assertEqual(self.t.numbers(DAY14_EVENING)["orders"], 7)

    def test_money_promised_is_not_money_received(self):
        self.full_ads()
        for number in range(9):
            self.buyer(day=5 + number % 8)
        promised_only = self.lead(day=10)
        self.t.photos(promised_only, at(10, 10))
        self.t.preview(promised_only, at(10, 11))
        self.assertEqual(self.verdict()[0], "IN BETWEEN")

    def test_kill_at_three_or_fewer_after_the_full_ad_spend(self):
        self.full_ads()
        for number in range(3):
            self.buyer(day=5 + number)
        word, final, reasons = self.verdict()
        self.assertEqual((word, final), ("KILL", True))
        self.assertIn("stop and spend nothing more", reasons[0])

    def test_zero_orders_after_full_ads_is_kill(self):
        self.full_ads()
        self.assertEqual(self.verdict()[:2], ("KILL", True))

    def test_kill_range_without_the_full_ad_spend_is_not_called_kill(self):
        for day in range(5, 11):
            self.t.ad_day("2027-01-%02d" % day, 1000, 70)
        self.buyer(day=5)
        word, final, reasons = self.verdict()
        self.assertEqual((word, final), ("IN BETWEEN", False))
        self.assertIn("only Rs 6,000 of the Rs 10,000 of ads has run", reasons[0])

    def test_four_to_nine_is_in_between(self):
        self.full_ads()
        for number in range(4):
            self.buyer(day=5 + number)
        self.assertEqual(self.verdict()[:2], ("IN BETWEEN", True))
        for number in range(5):
            self.buyer(day=9 + number % 4)
        word, final, reasons = self.verdict()
        self.assertEqual((word, final), ("IN BETWEEN", True))
        self.assertIn("9 paid orders from strangers. 4 to 9 is neither pass nor kill.", reasons[0])
        self.assertIn("capped at Rs 15,000", reasons[1])

    def test_order_paid_after_day_14_does_not_count(self):
        self.full_ads()
        for number in range(9):
            self.buyer(day=5 + number % 8)
        self.buyer(day=15)
        n = self.t.numbers(at(16, 9))
        self.assertEqual(n["orders"], 9)
        self.assertEqual(n["orders_after_end"], 1)
        self.assertEqual(self.t.verdict(n)[0], "IN BETWEEN")

    def test_three_refund_asks_in_the_first_ten_is_not_a_pass(self):
        self.full_ads()
        buyers = [self.buyer(day=5 + number % 8) for number in range(10)]
        for lead_id in buyers[:2]:
            self.t.refund_asked(lead_id, "not-happy", at(13, 10))
        self.assertEqual(self.verdict()[0], "PASS")             # 2 of 10 is allowed
        self.t.refund_asked(buyers[2], "not-happy", at(13, 11))
        word, final, reasons = self.verdict()
        self.assertEqual((word, final), ("IN BETWEEN", True))
        self.assertIn("3 of the first 10 buyers asked for money back", reasons[0])
        self.assertIn("This is not a pass.", reasons[1])

    def test_more_than_one_in_three_refund_asks_stops_early(self):
        buyers = [self.buyer(day=5 + number) for number in range(6)]
        for lead_id in buyers[:2]:
            self.t.refund_asked(lead_id, "not-happy", at(11, 10))
        self.assertEqual(self.verdict(at(11, 12))[:2], ("IN BETWEEN", False))    # 2 of 6 is 1 in 3, not more
        self.t.refund_asked(buyers[2], "late", at(11, 11))
        word, final, reasons = self.verdict(at(11, 12))
        self.assertEqual((word, final), ("KILL", True))
        self.assertIn("3 of 6 buyers asked for money back", reasons[0])

    def test_refund_rule_needs_at_least_six_buyers(self):
        buyers = [self.buyer(day=5 + number) for number in range(5)]
        for lead_id in buyers[:3]:
            self.t.refund_asked(lead_id, "not-happy", at(11, 10))
        self.assertEqual(self.verdict(at(11, 12))[0], "IN BETWEEN")

    def test_one_missed_function_date_blocks_a_pass_and_two_stop_the_test(self):
        self.full_ads()
        for number in range(9):
            self.buyer(day=5 + number % 8)
        self.buyer(day=6, function_date="2027-01-06")          # delivered on 7 January: missed
        n = self.t.numbers(DAY14_EVENING)
        self.assertEqual(len(n["missed_dates"]), 1)
        word, _, reasons = self.t.verdict(n)
        self.assertEqual(word, "IN BETWEEN")
        self.assertIn("function date was missed", reasons[0])
        self.buyer(day=8, function_date="2027-01-09", deliver=False)   # never delivered, date passed
        word, final, reasons = self.verdict()
        self.assertEqual((word, final), ("KILL", True))
        self.assertIn("2 families' function dates were missed", reasons[0])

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

    def test_ad_spend_over_the_fixed_budget_is_not_a_pass(self):
        self.full_ads()
        self.t.ad_day("2027-01-04", 500, 30)
        for number in range(10):
            self.buyer(day=5 + number % 8)
        word, _, reasons = self.verdict()
        self.assertEqual(word, "IN BETWEEN")
        self.assertIn("over the fixed Rs 10,000", reasons[0])

    def test_before_day_14_nothing_is_final(self):
        self.buyer(day=5)
        word, final, reasons = self.verdict(at(8))
        self.assertEqual((word, final), ("IN BETWEEN", False))
        self.assertIn("Neither the pass number nor the kill number is met yet.", reasons[0])
        for number in range(9):
            self.buyer(day=5 + number % 3)
        word, final, reasons = self.verdict(at(9))
        self.assertEqual((word, final), ("PASS", False))
        self.assertIn("must still hold at the end of day 14", reasons[1])
        self.assertIn("VERDICT: PASS (NOT FINAL)", self.t.report_text(at(9)))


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
        self.assertIn("See message 09B", self.t.change_round(short, at(7, 13)))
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
            ("paid", "1", "--amount", "1,499", "--method", "razorpay-link", "--at", "2027-01-06 12:00"),
            ("delivered", "1", "--at", "2027-01-07 11:00", "--minutes", "40"),
            ("change-round", "1", "--at", "2027-01-07 15:00", "--minutes", "10"),
            ("change-request", "1", "--type", "fact", "--text", "the year was wrong", "--at", "2027-01-07 15:05"),
            ("change-request", "1", "--type", "a new ending", "--at", "2027-01-07 15:10"),
            ("refund-asked", "1", "--reason", "not-happy", "--at", "2027-01-08 10:00"),
            ("refund-paid", "1", "--at", "2027-01-08 12:00"),
            ("ad-day", "2027-01-05", "--spend", "1000", "--clicks", "80"),
            ("minutes", "1", "15"),
            ("cost", "1", "20"),
            ("note", "1", "--tag", "song"),
            ("photos-deleted", "1", "--on", "2027-01-20"),
        ]
        for argv in steps:
            code, out, err = self.run_cli(*argv)
            self.assertEqual(code, 0, "%s: %s" % (argv[0], err))
            self.assertTrue(out.strip())
        lead = self.t.lead(1)
        self.assertEqual(lead["minutes_hands_on"], 100)
        self.assertEqual(lead["tool_cost_inr"], 32.5)
        self.assertEqual(lead["refund_amount_inr"], 1499)
        self.assertEqual(lead["deleted_on"], "2027-01-20")
        code, out, _ = self.run_cli("report", "--as-of", "2027-01-09 10:00")
        self.assertEqual(code, 0)
        self.assertIn("Paid orders from strangers ........... 1", out)
        self.assertIn("Refunds paid ......................... 1, Rs 1,499", out)
        code, out, _ = self.run_cli("show", "1")
        self.assertIn("refund-paid", out)
        code, out, _ = self.run_cli("list")
        self.assertIn("retirement", out)

    def test_errors_go_to_standard_error_with_code_2(self):
        code, out, err = self.run_cli("photos", "7")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("there is no lead 7", err)
        code, _, err = self.run_cli("add-lead", "--source", "ad", "--stranger", "maybe", "--occasion", "birthday")
        self.assertEqual(code, 2)
        self.assertIn("answer yes or no", err)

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
