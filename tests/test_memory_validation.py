
import unittest

import src.chat as chat


class MemoryValidationTests(unittest.TestCase):

    def test_normalize_memory_content(self):
        result = chat.normalize_memory_content(
            "User's BMW 530d!"
        )

        self.assertEqual(result, "user s bmw 530d")

    def test_should_extract_explicit_personal_fact(self):
        self.assertTrue(
            chat.should_extract_memory("I operate Haas VMCs.")
        )

    def test_should_not_extract_question(self):
        self.assertFalse(
            chat.should_extract_memory(
                "What is my favorite color?"
            )
        )

    def test_should_not_extract_empty_message(self):
        self.assertFalse(chat.should_extract_memory("   "))

    def test_automatic_fact_tokens_normalize_plurals(self):
        result = chat._automatic_fact_tokens(
            "cars and lasers"
        )

        self.assertIn("cars", result)
        self.assertIn("car", result)
        self.assertIn("lasers", result)
        self.assertIn("laser", result)

    def test_supported_fact_is_accepted(self):
        source = (
            "I operate Haas VMCs and make parts for customers "
            "mostly related to medicine, lasers and photonics."
        )

        fact = (
            "User operates Haas VMCs and makes parts related "
            "to medicine, lasers and photonics."
        )

        self.assertTrue(
            chat.is_supported_automatic_add(source, fact)
        )

    def test_invented_fact_details_are_rejected(self):
        self.assertFalse(
            chat.is_supported_automatic_add(
                "I operate Haas VMCs and make parts for customers.",
                "User manufactures aerospace components "
                "for defense customers."
            )
        )

    def test_isolated_fact_fragment_is_rejected(self):
        self.assertFalse(
            chat.is_supported_automatic_add(
                "I operate Haas VMCs and make parts.",
                "Lasers"
            )
        )

    def test_explicit_correction_allows_memory_update(self):
        self.assertTrue(
            chat.is_safe_automatic_update(
                "I sold my BMW 530d E61 and bought a BMW 530e G31.",
                "User owns a BMW 530d E61",
                "User owns a BMW 530e G31"
            )
        )

    def test_unconfirmed_change_does_not_update_memory(self):
        self.assertFalse(
            chat.is_safe_automatic_update(
                "My BMW 530e G31 is now my car.",
                "User owns a BMW 530d E61",
                "User owns a BMW 530e G31"
            )
        )

    def test_plausible_conflict_detects_related_facts(self):
        self.assertTrue(
            chat.is_plausible_conflict(
                "I now own an electric BMW car.",
                "User owns a diesel BMW car",
                "User owns an electric BMW car"
            )
        )

    def test_unrelated_facts_are_not_a_conflict(self):
        self.assertFalse(
            chat.is_plausible_conflict(
                "I enjoy woodworking.",
                "User owns a BMW 530d E61",
                "User enjoys woodworking"
            )
        )


if __name__ == "__main__":
    unittest.main()
