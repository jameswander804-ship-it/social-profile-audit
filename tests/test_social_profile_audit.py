import unittest
from unittest.mock import patch

from social_profile_audit import MetadataParser, validate_profile_url


class ValidateProfileUrlTests(unittest.TestCase):
    def test_accepts_known_profile_and_strips_tracking_parameters(self):
        profile = validate_profile_url("https://www.instagram.com/example/?utm_source=test#bio")
        self.assertEqual(profile.platform, "Instagram")
        self.assertEqual(profile.identifier, "example")
        self.assertEqual(profile.url, "https://www.instagram.com/example/")

    def test_accepts_platform_specific_profile_paths(self):
        linkedin = validate_profile_url("https://www.linkedin.com/in/example")
        tiktok = validate_profile_url("https://www.tiktok.com/@example")
        self.assertEqual(linkedin.identifier, "in/example")
        self.assertEqual(tiktok.identifier, "@example")

    def test_rejects_non_https_and_unapproved_hosts(self):
        for url in (
            "http://github.com/octocat",
            "https://not-github.com/octocat",
            "https://127.0.0.1/octocat",
            "https://user:pass@github.com/octocat",
            "https://github.com:8443/octocat",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_profile_url(url)

    def test_rejects_non_profile_routes(self):
        for url in (
            "https://www.instagram.com/explore/",
            "https://x.com/search",
            "https://www.linkedin.com/jobs/example",
            "https://www.tiktok.com/@/",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_profile_url(url)


class MetadataParserTests(unittest.TestCase):
    def test_extracts_only_selected_metadata_and_normalizes_whitespace(self):
        parser = MetadataParser()
        parser.feed(
            '<html><head><title>  Example   Profile </title>'
            '<meta name="description" content="Public  profile">'
            '<meta property="og:title" content="Example OG">'
            '<meta property="og:description" content="OG details"></head></html>'
        )
        self.assertEqual(parser.title, "Example Profile")
        self.assertEqual(parser.description, "Public profile")
        self.assertEqual(parser.og_title, "Example OG")
        self.assertEqual(parser.og_description, "OG details")

    def test_metadata_values_are_limited_to_500_characters(self):
        parser = MetadataParser()
        parser.feed(f'<meta name="description" content="{"a" * 600}">')
        self.assertEqual(len(parser.description), 500)


if __name__ == "__main__":
    unittest.main()
