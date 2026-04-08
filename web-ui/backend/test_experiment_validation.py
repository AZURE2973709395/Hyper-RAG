import unittest

from experiment_validation import (
    ensure_supported_filename,
    ensure_supported_source_type,
)


class ExperimentValidationTest(unittest.TestCase):
    def test_supported_source_types_pass(self):
        for source_type in ["jsonl", "txt", "md", "mixed"]:
            ensure_supported_source_type(source_type)

    def test_unsupported_source_type_fails(self):
        with self.assertRaisesRegex(ValueError, "Unsupported source_type 'pdf'"):
            ensure_supported_source_type("pdf")

    def test_filename_suffix_must_match_source_type(self):
        self.assertEqual(ensure_supported_filename("jsonl", "dataset.jsonl"), ".jsonl")
        self.assertEqual(ensure_supported_filename("mixed", "note.md"), ".md")

        with self.assertRaisesRegex(ValueError, "not supported for source_type 'txt'"):
            ensure_supported_filename("txt", "note.jsonl")

    def test_filename_without_suffix_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Allowed suffixes"):
            ensure_supported_filename("md", "README")


if __name__ == "__main__":
    unittest.main()
