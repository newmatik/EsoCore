from itertools import pairwise

from django.test import SimpleTestCase

from .versions import version_key


class VersionKeyTests(SimpleTestCase):
    def test_versions_sort_from_oldest_to_newest(self):
        ordered = [
            "",
            "nightly",
            "1.2",
            "1.2.8",
            "v1.9.0",
            "1.10.0-alpha",
            "1.10.0-beta.2",
            "1.10.0-beta.10",
            "1.10.0",
            "2.0.0+build.5",
        ]
        for older, newer in pairwise(ordered):
            with self.subTest(older=older, newer=newer):
                self.assertLess(version_key(older), version_key(newer))

    def test_prefix_build_and_missing_zeros_do_not_matter(self):
        for version in ("v1.4.0", "1.4", "1.4.0+build.7"):
            self.assertEqual(version_key(version), version_key("1.4.0"))
