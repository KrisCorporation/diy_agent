import unittest

from tests.base import ROOT, WORKSPACE

from app.tools.calculator import evaluate
from app.tools.registry import list_files, read_file
from app.tools.workspace import resolve_in_workspace, run_bash_in_workspace


class CalculatorTest(unittest.TestCase):
    def test_arithmetic(self):
        self.assertEqual(evaluate("2 + 2 * 3"), 8)
        self.assertEqual(evaluate("sqrt(16) + max(1, 5)"), 9)

    def test_refuses_code(self):
        for expression in (
            "().__class__.__base__.__subclasses__()",
            "__import__('os')",
            "'a' * 3",
            "[1] * 3",
            "9**9**9",
            "pow(9, 10**9)",
        ):
            with self.subTest(expression), self.assertRaises(ValueError):
                evaluate(expression)


class PathTest(unittest.TestCase):
    def setUp(self):
        (ROOT / "ws-secret").mkdir(exist_ok=True)
        (ROOT / "ws-secret" / "key").write_text("secret")

    def test_sibling_and_symlink_are_refused(self):
        link = WORKSPACE / "link"
        if not link.exists():
            link.symlink_to(ROOT / "ws-secret")
        for path in ("../ws-secret/key", "link/key", "/etc/passwd"):
            with self.subTest(path), self.assertRaises(ValueError):
                resolve_in_workspace(path)
        self.assertIn("Blocked", read_file.invoke({"path": "link/key"}))

    def test_glob_cannot_list_outside(self):
        self.assertNotIn("ws-secret", list_files.invoke({"pattern": "../*"}))


class SandboxTest(unittest.TestCase):
    def test_workspace_is_writable(self):
        self.assertEqual(run_bash_in_workspace("echo ok > f && cat f"), "ok")

    def test_outside_is_unreachable(self):
        (ROOT / "outside").write_text("secret")
        for command in (f"cat {ROOT}/outside", "cat ../outside", "ls ~krunch /home"):
            with self.subTest(command):
                output = run_bash_in_workspace(command)
                self.assertNotIn("secret", output)
                self.assertIn("[exit code", output)

    def test_no_socket(self):
        script = "python3 -c 'import socket; socket.socket(socket.{})'"
        for family in ("AF_INET", "AF_INET6", "AF_UNIX"):
            with self.subTest(family):
                self.assertIn("PermissionError", run_bash_in_workspace(script.format(family)))

    def test_pipes_still_work(self):
        self.assertEqual(run_bash_in_workspace("printf 'a\\nb\\n' | wc -l"), "2")

    def test_timeout(self):
        self.assertIn("timed out", run_bash_in_workspace("sleep 5", timeout=1))


if __name__ == "__main__":
    unittest.main()
