#!/usr/bin/env python3
"""Tests for `kit consult` and `eval-delta --consult-log`."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "scripts", "kit")
EVAL_DELTA = os.path.join(ROOT, "scripts", "eval-delta")

passes = 0
failures = []


def check(name, ok, detail=""):
    global passes
    if ok:
        passes += 1
        print(f"ok    {name}")
        return
    failures.append(name)
    print(f"FAIL  {name}  {detail}")


def make_env(extra=None, path_override=None):
    env = {
        "HOME": os.environ.get("HOME", "/tmp"),
        "KIT_AGY_HOME": "/nonexistent-agy-home",
        "PATH": path_override if path_override is not None else os.environ.get("PATH", "/usr/bin:/bin"),
    }
    if extra:
        env.update(extra)
    return env


def run(cmd, env=None, input_text=None, cwd=None):
    return subprocess.run(cmd, env=env, input=input_text, capture_output=True, text=True, cwd=cwd)


def make_mock_agy(directory, capture_path, response_text="mock agy answer", status="SUCCESS", resumed_text=""):
    script = os.path.join(directory, "agy")
    body = f"""#!/usr/bin/env python3
import json, os, sys
added = ""
if "--add-dir" in sys.argv:
    folder = sys.argv[sys.argv.index("--add-dir") + 1]
    added = open(os.path.join(folder, "request.md"), encoding="utf-8").read()
resumed = "--conversation" in sys.argv
with open({capture_path!r}, "w", encoding="utf-8") as fh:
    json.dump({{
        "argv": sys.argv[1:],
        "cwd": os.getcwd(),
        "added": added,
        "disable_agy": os.environ.get("KIT_CONSULT_DISABLE_AGY"),
        "disable_fw": os.environ.get("KIT_CONSULT_DISABLE_FIREWORKS"),
        "env": sorted(os.environ),
    }}, fh)
print(json.dumps({{
    "status": {status!r},
    "conversation_id": "c1",
    "result": {resumed_text!r} if resumed else {response_text!r},
    "usage": {{"input_tokens": 120, "output_tokens": 45}},
    "costUsd": 0.0125
}}))
"""
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(body)
    os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR)
    return script


class FireworksHandler(BaseHTTPRequestHandler):
    captured = None

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        FireworksHandler.captured = {
            "path": self.path,
            "auth": self.headers.get("Authorization"),
            "api_key": self.headers.get("x-api-key"),
            "anthropic_version": self.headers.get("anthropic-version"),
            "body": json.loads(raw),
        }
        reply = {
            "model": "accounts/fireworks/models/deepseek-v4p1-flash",
            "content": [{"type": "text", "text": "mock fireworks answer"}],
            "usage": {"input_tokens": 1000, "output_tokens": 500},
        }
        encoded = json.dumps(reply).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, fmt, *args):
        return


def main():
    with tempfile.TemporaryDirectory() as tmp:
        empty_bin = os.path.join(tmp, "empty-bin")
        agy_bin = os.path.join(tmp, "agy-bin")
        os.makedirs(empty_bin)
        os.makedirs(agy_bin)
        capture_path = os.path.join(tmp, "agy-argv.json")
        make_mock_agy(agy_bin, capture_path)
        sys_path = f"{agy_bin}:/usr/bin:/bin"

        # 1. status matrix
        r = run([KIT, "consult", "status", "--json"], env=make_env({"FIREWORKS_API_KEY": "fw-test"}, path_override=sys_path))
        d = json.loads(r.stdout) if r.returncode == 0 else {}
        check("status both available", r.returncode == 0 and d.get("available") == ["agy", "fireworks"], r.stdout + r.stderr)

        r = run([KIT, "consult", "status", "--json"], env=make_env(path_override=sys_path))
        d = json.loads(r.stdout) if r.returncode == 0 else {}
        check("status agy only", r.returncode == 0 and d.get("available") == ["agy"], r.stdout + r.stderr)

        r = run([KIT, "consult", "status", "--json"], env=make_env({"FIREWORKS_API_KEY": "fw-test"}, path_override=f"{empty_bin}:/usr/bin:/bin"))
        # If /usr/bin/agy happens to exist, disable it explicitly
        if d.get("available"):
            pass
        r = run(
            [KIT, "consult", "status", "--json"],
            env=make_env({"FIREWORKS_API_KEY": "fw-test", "KIT_CONSULT_DISABLE_AGY": "1"}, path_override=f"{empty_bin}:/usr/bin:/bin"),
        )
        d = json.loads(r.stdout) if r.returncode == 0 else {}
        check("status fireworks only", r.returncode == 0 and d.get("available") == ["fireworks"], r.stdout + r.stderr)

        r = run(
            [KIT, "consult", "status", "--json"],
            env=make_env({"KIT_CONSULT_DISABLE_AGY": "1", "KIT_CONSULT_DISABLE_FIREWORKS": "1"}, path_override=f"{empty_bin}:/usr/bin:/bin"),
        )
        d = json.loads(r.stdout) if r.returncode == 0 else {}
        check("status none available", r.returncode == 0 and d.get("available") == [], r.stdout + r.stderr)

        # 2. unavailable exits 3
        r = run(
            [KIT, "consult", "ask", "--role", "architecture", "--prompt", "hi"],
            env=make_env({"KIT_CONSULT_DISABLE_AGY": "1", "KIT_CONSULT_DISABLE_FIREWORKS": "1"}, path_override=f"{empty_bin}:/usr/bin:/bin"),
        )
        check("ask exits 3 when unavailable", r.returncode == 3 and "CONSULT_UNAVAILABLE" in r.stderr, f"rc={r.returncode} err={r.stderr!r}")

        # 3. agy read-only vs implement + --file + telemetry
        sample_file = os.path.join(tmp, "sample.diff")
        with open(sample_file, "w", encoding="utf-8") as fh:
            fh.write("+def foo():\n+    return 42\n")
        log_path = os.path.join(tmp, "consult.jsonl")

        target = os.path.join(tmp, "target")
        os.makedirs(target)
        subprocess.run(["git", "init", "-q", target], check=True)
        target = os.path.realpath(target)

        def captured():
            with open(capture_path, encoding="utf-8") as fh:
                cap = json.load(fh)
            return cap, cap["argv"]

        def option(argv, name):
            return argv[argv.index(name) + 1] if name in argv else None

        high = {"orchestrator": {"planner": "gemini-4-neon-high", "executor": "gemini-4-hydrogen-high"}}
        for role in ("architecture", "plan", "review"):
            r = run(
                [KIT, "consult", "ask", "--provider", "agy", "--role", role, "--file", sample_file, "--prompt", f"check {role}", "--log", log_path, "--json"],
                env=make_env(path_override=sys_path), cwd=target,
            )
            cap_agy, argv = captured()
            out = json.loads(r.stdout) if r.returncode == 0 else {}
            check(
                f"agy {role} reads the repository in plan mode on the high orchestrator",
                r.returncode == 0
                and option(argv, "--mode") == "plan"
                and option(argv, "--model") == "gemini-pro-orchestrator-neon"
                and json.loads(option(argv, "--settings") or "{}") == high
                and "--effort" not in argv
                and "--disable-slash-commands" not in argv
                and os.path.realpath(cap_agy["cwd"]) == target
                and cap_agy.get("disable_agy") == "1"
                and cap_agy.get("disable_fw") == "1"
                and "def foo()" in option(argv, "-p")
                and out.get("response") == "mock agy answer",
                f"rc={r.returncode} cap={cap_agy} out={r.stdout!r} err={r.stderr!r}",
            )

        secrets = {"FIREWORKS_API_KEY": "x", "EXPO_TOKEN": "x", "DATABASE_URL": "x", "AWS_SECRET_ACCESS_KEY": "x",
                   "GOOGLE_CLIENT_SECRET": "x", "CLAUDE_CODE_MESSAGING_TOKEN": "x", "XDG_SECRET": "x"}
        needed = {"HTTPS_PROXY": "http://127.0.0.1:9", "LC_ALL": "C.UTF-8", "XDG_RUNTIME_DIR": "/run/user/1",
                  "DBUS_SESSION_BUS_ADDRESS": "unix:path=/x", "GEMINI_API_KEY": "own"}
        r = run(ask_agy, env=make_env({**secrets, **needed}, path_override=sys_path), cwd=target)
        names = set(captured()[0]["env"])
        check(
            "agy receives none of the session's secrets, and what it needs to sign in and connect",
            r.returncode == 0 and not names & set(secrets) and names >= set(needed) | {"HOME", "PATH"},
            f"rc={r.returncode} env={sorted(names)} err={r.stderr!r}",
        )

        r = run(
            [KIT, "consult", "ask", "--provider", "agy", "--role", "implement", "--prompt", "do task", "--log", log_path],
            env=make_env(path_override=sys_path), cwd=target,
        )
        cap_agy, argv = captured()
        check(
            "agy implement passes --mode auto on the same orchestrator and disables agy recursion",
            r.returncode == 0
            and option(argv, "--mode") == "auto"
            and option(argv, "--model") == "gemini-pro-orchestrator-neon"
            and cap_agy.get("disable_agy") == "1"
            and "mock agy answer" in r.stdout,
            f"rc={r.returncode} cap={cap_agy} out={r.stdout!r} err={r.stderr!r}",
        )

        ask_agy = [KIT, "consult", "ask", "--provider", "agy", "--role", "review", "--prompt", "check", "--no-log"]
        r = run(ask_agy + ["--model", "gemini-4-neon-low", "--no-repo"], env=make_env(path_override=sys_path), cwd=target)
        cap_agy, argv = captured()
        check(
            "--no-repo keeps agy out of the repository, and another model gets no orchestrator settings",
            r.returncode == 0 and os.path.realpath(cap_agy["cwd"]) != target and "--settings" not in argv
            and "without calling tools" in option(argv, "-p"),
            f"rc={r.returncode} cap={cap_agy} err={r.stderr!r}",
        )

        big_file = os.path.join(tmp, "big.diff")
        with open(big_file, "w", encoding="utf-8") as fh:
            fh.write("+x = 1\n" * 40000 + "+last_line\n")
        r = run(ask_agy + ["--file", big_file], env=make_env(path_override=sys_path), cwd=target)
        cap_agy, argv = captured()
        check(
            "a request over the argument limit goes to agy whole, as a file",
            r.returncode == 0 and "--add-dir" in argv and len(option(argv, "-p")) < 5000
            and "+last_line\n" in cap_agy["added"] and "truncated" not in cap_agy["added"],
            f"rc={r.returncode} err={r.stderr[-300:]!r}",
        )

        locked_home = os.path.join(tmp, "locked-agy-home")
        os.makedirs(locked_home)
        os.chmod(locked_home, 0o500)
        if not os.access(locked_home, os.W_OK):
            env = make_env({"KIT_AGY_HOME": locked_home}, path_override=sys_path)
            r_status = run([KIT, "consult", "status"], env=env)
            r = run([KIT, "consult", "ask", "--prompt", "hi", "--no-log"], env=env)
            check(
                "a sandbox that locks the agy home reads as unavailable, with the way out",
                "available: none" in r_status.stdout and r.returncode == 3 and "outside the sandbox" in r.stderr,
                f"{r_status.stdout!r} rc={r.returncode} err={r.stderr!r}",
            )

        login_bin = os.path.join(tmp, "login-bin")
        os.makedirs(login_bin)
        with open(os.path.join(login_bin, "agy"), "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\necho 'You are not logged into Antigravity.' >&2\nexit 1\n")
        os.chmod(os.path.join(login_bin, "agy"), 0o755)
        r = run(ask_agy, env=make_env(path_override=f"{login_bin}:/usr/bin:/bin"), cwd=target)
        check("a missing agy login exits 3", r.returncode == 3 and "CONSULT_UNAVAILABLE" in r.stderr,
              f"rc={r.returncode} err={r.stderr!r}")

        denied_bin = os.path.join(tmp, "denied-bin")
        os.makedirs(denied_bin)
        make_mock_agy(denied_bin, os.path.join(tmp, "denied-argv.json"), response_text="", resumed_text="late answer")
        r = run(ask_agy, env=make_env(path_override=f"{denied_bin}:/usr/bin:/bin"), cwd=target)
        check("an empty turn is resumed once for its answer", r.returncode == 0 and "late answer" in r.stdout,
              f"rc={r.returncode} out={r.stdout!r} err={r.stderr!r}")

        # Empty response / non-SUCCESS status from agy fails loudly
        empty_agy_bin = os.path.join(tmp, "empty-agy-bin")
        os.makedirs(empty_agy_bin)
        make_mock_agy(empty_agy_bin, os.path.join(tmp, "empty-agy-argv.json"), response_text="")
        r_empty = run(
            [KIT, "consult", "ask", "--provider", "agy", "--role", "review", "--prompt", "check", "--no-log"],
            env=make_env(path_override=f"{empty_agy_bin}:/usr/bin:/bin"),
        )
        check(
            "agy empty response exits 1",
            r_empty.returncode == 1 and "empty response" in r_empty.stderr,
            f"rc={r_empty.returncode} err={r_empty.stderr!r}",
        )

        # 4. fireworks mock server
        server = HTTPServer(("127.0.0.1", 0), FireworksHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            r = run(
                [KIT, "consult", "ask", "--provider", "fireworks", "--role", "review", "--prompt", "diff here", "--log", log_path, "--json"],
                env=make_env(
                    {
                        "FIREWORKS_API_KEY": "fw-secret-token",
                        "KIT_FIREWORKS_URL": f"http://127.0.0.1:{port}/inference/v1/messages",
                    },
                    path_override=f"{empty_bin}:/usr/bin:/bin",
                ),
            )
        finally:
            server.shutdown()
            server.server_close()

        cap = FireworksHandler.captured or {}
        out = json.loads(r.stdout) if r.returncode == 0 else {}
        expected_cost = round((1000 * 0.20 + 500 * 0.60) / 1_000_000, 6)
        check(
            "fireworks sends Anthropic-compatible request and parses usage",
            r.returncode == 0
            and cap.get("path") == "/inference/v1/messages"
            and cap.get("auth") == "Bearer fw-secret-token"
            and cap.get("api_key") == "fw-secret-token"
            and cap.get("anthropic_version") == "2023-06-01"
            and (cap.get("body") or {}).get("messages", [{}])[0].get("content") == "diff here"
            and out.get("response") == "mock fireworks answer"
            and out.get("input_tokens") == 1000
            and out.get("output_tokens") == 500
            and out.get("est_cost_usd") == expected_cost,
            f"rc={r.returncode} cap={cap} out={out} err={r.stderr!r}",
        )

        # Verify telemetry JSONL has 5 entries (3 agy ro + 1 agy impl + 1 fireworks)
        entries = [json.loads(line) for line in open(log_path, encoding="utf-8") if line.strip()]
        check("telemetry log records all 5 calls", len(entries) == 5, f"got {len(entries)}")

        # 5. eval-delta --consult-log
        run_json = os.path.join(tmp, "run.json")
        with open(run_json, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "cases": [
                        {
                            "name": "sample-case",
                            "arms": {
                                "with": [{"score": 1.0, "costUsd": 0.5}],
                                "without": [{"score": 0.5, "costUsd": 0.4}],
                            },
                        }
                    ]
                },
                fh,
            )

        r_plain = run([EVAL_DELTA, run_json])
        check("eval-delta without --consult-log stays clean", r_plain.returncode == 0 and "external consult:" not in r_plain.stdout, r_plain.stdout + r_plain.stderr)

        r_log = run([EVAL_DELTA, run_json, "--consult-log", log_path])
        check(
            "eval-delta --consult-log prints summary",
            r_log.returncode == 0 and "external consult: 5 call(s) (agy=4, fireworks=1)" in r_log.stdout,
            r_log.stdout + r_log.stderr,
        )

    print(f"\n{passes} passed, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
