import json
import os
import subprocess
import sys
import unittest

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "no_sudo.py")


def run(command):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    return subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True, text=True).returncode


class NoSudo(unittest.TestCase):
    def test_blocks_sudo(self):
        self.assertEqual(run("sudo ls"), 2)

    def test_lets_the_rest_through(self):
        self.assertEqual(run("ls"), 0)


if __name__ == "__main__":
    unittest.main()
