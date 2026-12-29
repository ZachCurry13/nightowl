"""The page's own scripts, run by Node with stand-ins for the browser: the offline copy, the floating window's drawing, the camera screens, and what the share page may load."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


class ServiceWorkerBehaviorTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_offline_copy_logic_with_a_fake_cache_and_network(self):
        out = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "sw_behavior.mjs")], capture_output=True, text=True, timeout=60)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "ok"), out.stderr)


class PipLogicTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_floating_window_drawing_with_a_fake_canvas(self):
        out = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "pip_logic.mjs")], capture_output=True, text=True, timeout=60)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "ok"), out.stderr)


class ScreenTests(unittest.TestCase):
    """The page's own scripts, run by Node against a pretend page. Copied to a folder that says they are modules, so it works on any Node version."""
    STATIC = os.path.join(os.path.dirname(__file__), "..", "src", "nightowl", "static")

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_what_the_screens_do(self):
        """ui_behavior.mjs: the camera screens tell the truth and do not interrupt; ui_chart.mjs: reading a chart with a finger."""
        with tempfile.TemporaryDirectory() as d:
            for name in os.listdir(self.STATIC):
                if name.endswith(".js"):
                    shutil.copy(os.path.join(self.STATIC, name), d)
            with open(os.path.join(d, "package.json"), "w") as f:
                f.write('{"type": "module"}')
            for script in sorted(n for n in os.listdir(os.path.dirname(__file__)) if n.startswith("ui_")):
                with self.subTest(script):
                    out = subprocess.run(["node", os.path.join(os.path.dirname(__file__), script)], capture_output=True, text=True, timeout=60, env={**os.environ, "UI": os.path.realpath(d)})
                    self.assertEqual((out.returncode, out.stdout.strip()), (0, "ok"), out.stderr)

    def test_the_share_page_only_needs_files_a_signed_out_visitor_can_load(self):
        from nightowl.share_routes import PUBLIC_FILES
        todo, seen = ["share.js"], set()
        while todo:
            name = todo.pop()
            if name not in seen:
                seen.add(name)
                with open(os.path.join(self.STATIC, name)) as f:
                    todo += re.findall(r'(?:from|import)\s*\(?\s*"\./([^"]+\.js)"', f.read())
        self.assertEqual({f"/static/{n}" for n in seen} - set(PUBLIC_FILES), set())   # one private file is enough to leave the page empty


if __name__ == "__main__":
    unittest.main()
