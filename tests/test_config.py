"""config.js: one place for names and numbers, readable by browser and Python."""

import unittest

from helpers import read

import kitconfig


class ConfigFile(unittest.TestCase):
    def setUp(self):
        self.cfg = kitconfig.load_config()

    def test_python_can_read_config_js(self):
        self.assertIsInstance(self.cfg, dict)
        self.assertTrue(self.cfg["brand_name"].strip())

    def test_team_only_details_ship_as_placeholders(self):
        for key in (
            "founder_name", "city", "business_name", "business_address",
            "payment_name", "whatsapp_display", "email", "tax_line_en", "tax_line_hinglish",
            "site_url", "policy_date", "grievance_name", "voice_service",
            "governing_law",
        ):
            value = self.cfg[key]
            self.assertRegex(value, r"^\[[A-Z /]+\]$", "%s must ship as a [PLACEHOLDER]" % key)
            self.assertFalse(kitconfig.is_filled(value))

    def test_no_number_photo_or_checker_is_made_up(self):
        self.assertEqual(self.cfg["whatsapp_digits"], "")
        self.assertEqual(self.cfg["founder_photo"], "")
        self.assertEqual(self.cfg["hinglish_checked_by"], "")

    def test_nobody_has_agreed_to_take_calls_yet(self):
        self.assertIs(self.cfg["front_takes_calls"], False)

    def test_delete_periods_are_the_trackers(self):
        import tracker
        self.assertEqual(self.cfg["unpaid_delete_days"], tracker.UNPAID_DELETE_AFTER_DAYS)
        self.assertEqual(self.cfg["paid_delete_days"], tracker.DELETE_AFTER_DAYS)
        self.assertEqual(self.cfg["unpaid_delete_days"], 7)       # the founders' decision

    def test_samples_and_music_ship_empty(self):
        self.assertEqual(self.cfg["samples"], [])
        self.assertEqual(self.cfg["music_tracks"], [])

    def test_no_secret_looking_value(self):
        text = read("config.js")
        self.assertNotRegex(text, r"sk-ant-|api[_-]?key|secret|password|token")

    def test_parser_forgives_trailing_comma_and_comment_lines(self):
        text = (
            "/* head { } */\nwindow.KIT_CONFIG = {\n"
            "  // a note\n"
            '  "brand_name": "X Y",\n'
            '  "site_url": "https://example.invalid/a",\n'
            '  "samples": [],\n'
            "};\n"
        )
        cfg = kitconfig.parse_config_text(text)
        self.assertEqual(cfg["brand_name"], "X Y")
        self.assertEqual(cfg["site_url"], "https://example.invalid/a")

    def test_parser_gives_a_plain_error(self):
        with self.assertRaises(kitconfig.ConfigError):
            kitconfig.parse_config_text("window.KIT_CONFIG = { brand_name: 'x' };")
        with self.assertRaises(kitconfig.ConfigError):
            kitconfig.parse_config_text("var other = {};")

    def test_is_filled(self):
        self.assertTrue(kitconfig.is_filled("Asha"))
        self.assertFalse(kitconfig.is_filled("[FOUNDER NAME]"))
        self.assertFalse(kitconfig.is_filled("  "))
        self.assertFalse(kitconfig.is_filled([]))


if __name__ == "__main__":
    unittest.main()
