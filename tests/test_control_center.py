import unittest

from control_center import clean_control_prompt, is_authorized


class ControlCenterAuthTests(unittest.TestCase):
    def test_auth_requires_configured_strong_token(self):
        self.assertFalse(is_authorized("", "Bearer " + "x" * 40))
        self.assertFalse(is_authorized("short", "Bearer short"))

    def test_auth_requires_bearer_and_constant_value_match(self):
        token = "a" * 48
        self.assertTrue(is_authorized(token, "Bearer " + token))
        self.assertFalse(is_authorized(token, token))
        self.assertFalse(is_authorized(token, "Bearer " + "b" * 48))

    def test_prompt_is_bounded(self):
        self.assertEqual(clean_control_prompt("  diagnose this  "), "diagnose this")
        self.assertEqual(clean_control_prompt(""), "")
        self.assertEqual(clean_control_prompt("x" * 2501), "")


if __name__ == "__main__":
    unittest.main()
