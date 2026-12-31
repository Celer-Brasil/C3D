"""O pipeline repete o Node sem threads de fundo quando o V8 cai ou trava, nunca um erro de script."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import noderun  # noqa: E402

# O falso Node decide por FAKE_MODE: "crash" cai ate receber --jitless,
# "hang" trava ate receber --single-threaded, "reject" sai com 1 e "always"
# nunca responde. Grava as flags de cada chamada.
FAKE = """import json, os, signal, sys, time
args = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps([a for a in args if a.startswith("--")]) + "\\n")
mode = os.environ.get("FAKE_MODE", "")
if mode == "crash" and "--jitless" not in args:
    os.kill(os.getpid(), signal.SIGSEGV)
if (mode == "hang" and "--single-threaded" not in args) or mode == "always":
    time.sleep(30)
if mode == "reject":
    print("app: 1 erro(s)", flush=True)
    sys.exit(1)
print(json.dumps({"args": args, "input": sys.stdin.read()}))
"""
CRASH, STABLE, JITLESS = [], ["--single-threaded"], ["--single-threaded", "--jitless"]


def fake_node(folder, name="node"):
    path = folder / name
    path.write_text(f"#!{sys.executable}\n{FAKE}")
    path.chmod(0o755)
    return path


class NodeRunTest(unittest.TestCase):
    def setUp(self):
        noderun.STABLE = False
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name)
        self.log = folder / "calls.log"
        self.env = dict(os.environ, C3D_NODE=str(fake_node(folder)), FAKE_LOG=str(self.log))

    def tearDown(self):
        noderun.STABLE = False

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def run_fake(self, mode, *args, **kwargs):
        with mock.patch.dict(os.environ, dict(self.env, FAKE_MODE=mode)), mock.patch("sys.stderr") as err:
            result = noderun.run_node(*args, **kwargs)
        notices = "".join(call.args[0] for call in err.write.call_args_list)
        return result, notices

    def test_crash_escalates_to_single_threaded_then_no_jit(self):
        result, notices = self.run_fake("crash", ["lint.js", "app"], input="payload", timeout=20)
        self.assertEqual((result.returncode, json.loads(result.stdout)["input"]), (0, "payload"))
        self.assertEqual(self.calls(), [CRASH, STABLE, JITLESS])
        self.assertIn("sinal 11", notices)
        self.assertIn("Repetindo com --single-threaded", notices)
        self.assertIn("Repetindo com --single-threaded --jitless", notices)

    def test_hang_retries_single_threaded_with_double_time(self):
        started = time.monotonic()
        result, notices = self.run_fake("hang", ["preview.js"], timeout=1)
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual((result.returncode, self.calls()), (0, [CRASH, STABLE]))
        self.assertIn("sem resposta em 1 s", notices)

    def test_first_crash_makes_the_next_calls_start_stable(self):
        """O defeito e do executavel: depois de uma queda, nenhuma chamada comeca pelo modo normal."""
        result, notices = self.run_fake("hang", ["a"], timeout=1)
        self.assertEqual((result.returncode, self.calls()), (0, [CRASH, STABLE]))
        self.assertIn("as chamadas seguintes comecam com --single-threaded", notices)
        self.run_fake("", ["b"])
        self.run_fake("hang", ["c"], timeout=1)
        self.assertEqual(self.calls()[2:], [STABLE, STABLE])

    def test_validation_error_is_not_retried_or_hidden(self):
        with mock.patch.dict(os.environ, dict(self.env, FAKE_MODE="reject")):
            result = noderun.run_node(["lint.js", "app"])
            with self.assertRaises(subprocess.CalledProcessError) as raised:
                result.check_returncode()
            with mock.patch("sys.stdout") as out, self.assertRaises(subprocess.CalledProcessError):
                noderun.node(["lint.js", "app"])
        self.assertEqual((raised.exception.returncode, len(self.calls())), (1, 2))
        self.assertTrue(all("--single-threaded" not in c for c in self.calls()))
        self.assertFalse(noderun.STABLE)
        self.assertIn("1 erro(s)", out.write.call_args_list[0].args[0])

    def test_success_runs_once_and_forwards_input(self):
        with mock.patch.dict(os.environ, self.env), mock.patch("sys.stdout") as out:
            noderun.node(["setup.js"], input="1 2")
        self.assertEqual(len(self.calls()), 1)
        self.assertIn('"input": "1 2"', out.write.call_args_list[0].args[0])

    def test_last_hang_raises_timeout(self):
        with mock.patch.dict(os.environ, dict(self.env, FAKE_MODE="always")), mock.patch("sys.stderr"):
            with self.assertRaises(subprocess.TimeoutExpired):
                noderun.run_node(["x"], timeout=1)
        self.assertEqual(self.calls(), [CRASH, STABLE, JITLESS])

    def test_explicit_stable_skips_the_first_attempt(self):
        with mock.patch.dict(os.environ, dict(self.env, FAKE_MODE="crash")), mock.patch("sys.stderr"):
            result = noderun.run_node(["a"], stable=True, timeout=20)
        self.assertEqual((result.returncode, self.calls()), (0, [STABLE, JITLESS]))

    def test_default_command_is_node_on_path(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("C3D_NODE", None)
            self.assertEqual(noderun.command(), "node")


if __name__ == "__main__":
    unittest.main()
