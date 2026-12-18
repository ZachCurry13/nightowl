import re
import unittest
from pathlib import Path

from nightowl import __version__

JS = Path(__file__).resolve().parents[1] / "src" / "nightowl" / "static" / "whatsnew.js"


class WhatsNewTests(unittest.TestCase):
    def test_newest_entry_is_the_running_version(self):
        versions = re.findall(r'\{ v: "([0-9.]+)"', JS.read_text())
        self.assertTrue(versions)
        self.assertEqual(versions[0], __version__, "add a What's new entry to whatsnew.js for this release")
