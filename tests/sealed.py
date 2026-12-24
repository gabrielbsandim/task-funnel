"""Seals an agent under test: it sees its own workspace, never Docker, the results or the other runs.

`command_prefix()` hides those paths with bubblewrap. `Containers` runs the commands the agent asks
for through `task-env`, from outside the seal, always in the one image the run was given.
"""
import json
import os
import select
import shutil
import socketserver
import struct
import subprocess
import tempfile
import threading
import time
import uuid

LIMIT_SECONDS = 600
UNPACK = ('cd /project && tar -x --no-same-owner && printf "%s\\n" "$GONE" | while IFS= read -r f; do '
          '[ -z "$f" ] || rm -f "$f"; done; exec sh -c "$CMD" < /dev/null')
CLIENT = '''#!/usr/bin/env python3
"""Runs one command in the project's container, on a copy of the working tree."""
import json, os, shlex, socket, struct, subprocess, sys


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


if len(sys.argv) < 2:
    sys.exit("usage: task-env <command>")
os.chdir(git("rev-parse", "--show-toplevel").strip())
root = git("rev-list", "--max-parents=0", "HEAD").split()[-1]
present = {f for f in git("ls-files", "-coz", "--exclude-standard").split("\\0") if f and os.path.lexists(f)}
gone = [f for f in git("ls-tree", "-rz", "--name-only", root).split("\\0") if f and f not in present]
tree = subprocess.run(["tar", "-c", "--no-recursion", "--exclude=.claude", "--null", "-T", "-"], check=True,
                      input="\\0".join(sorted(present)).encode(), stdout=subprocess.PIPE).stdout
command = sys.argv[1] if len(sys.argv) == 2 else shlex.join(sys.argv[1:])
line = socket.socket(socket.AF_UNIX)
line.connect("SOCKET")
line.sendall(json.dumps({"command": command, "gone": gone, "size": len(tree)}).encode() + b"\\n" + tree)
answer = line.makefile("rb")
while True:
    head = answer.read(5)
    if len(head) < 5:
        sys.exit("task-env: the container service went away")
    kind, size = struct.unpack(">cI", head)
    data = answer.read(size)
    if kind == b"x":
        sys.exit(int(data))
    stream = sys.stdout if kind == b"o" else sys.stderr
    stream.buffer.write(data)
    stream.flush()
'''


def command_prefix(base, shared, home=None):
    """bubblewrap arguments: everything stays as it is, except what would tell the agent about the exercise."""
    home = home or os.path.expanduser("~")
    prefix = ["bwrap", "--dev-bind", "/", "/", "--unshare-pid", "--proc", "/proc", "--die-with-parent"]
    # /mnt/wslg/distro is the root filesystem again under WSL.
    for folder in ("/tmp", "/mnt/wslg/distro", f"{home}/work", f"{home}/brain", f"{home}/.claude/projects",
                   f"{home}/.local/state/wip"):
        if os.path.isdir(folder):
            prefix += ["--tmpfs", folder]
    for path in filter(None, (shutil.which("docker"), os.path.realpath("/var/run/docker.sock"))):
        if os.path.exists(path):
            prefix += ["--ro-bind", "/dev/null", path]
    return [*prefix, "--ro-bind", shared, shared, "--tmpfs", os.path.dirname(base), "--bind", base, base]


class Handler(socketserver.StreamRequestHandler):
    def send(self, kind, data):
        with self.lock:
            self.wfile.write(struct.pack(">cI", kind, len(data)) + data)

    def pump(self, kind, stream):
        try:
            while data := stream.read1(65536):
                self.send(kind, data)
        except OSError:
            stream.close()

    def finished(self, proc):
        deadline = time.monotonic() + LIMIT_SECONDS
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                return True
            if select.select([self.connection], [], [], 0.2)[0]:
                return False
        self.send(b"e", f"task-env: stopped after {LIMIT_SECONDS} s\n".encode())
        return False

    def handle(self):
        self.lock = threading.Lock()
        ask = json.loads(self.rfile.readline())
        name = f"task-env-{uuid.uuid4().hex[:12]}"
        with tempfile.TemporaryFile() as tree:
            tree.write(self.rfile.read(ask["size"]))
            tree.seek(0)
            proc = subprocess.Popen(
                ["docker", "run", "-i", "--init", "--rm", "--name", name, "--network", "none", "--memory", "4g",
                 "--cpus", "4", "-e", "GONE=" + "\n".join(ask["gone"]), "-e", "CMD=" + ask["command"],
                 "--entrypoint", "sh", self.server.image, "-c", UNPACK],
                stdin=tree, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        pumps = [threading.Thread(target=self.pump, args=pair, daemon=True)
                 for pair in ((b"o", proc.stdout), (b"e", proc.stderr))]
        for pump in pumps:
            pump.start()
        done = self.finished(proc)
        if not done:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=60)
            proc.kill()
        for pump in pumps:
            pump.join(10)
        self.send(b"x", str(proc.wait() if done else 124).encode())


class Quiet(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        """The agent hanging up on its own command is not an error of the bench."""


class Containers:
    """`with Containers(tools, image):` answers the `task-env` it writes in the tools folder."""

    def __init__(self, tools, image):
        self.path = os.path.join(tools, "task-env.sock")
        client = os.path.join(tools, "task-env")
        with open(client, "w", encoding="utf-8") as fh:
            fh.write(CLIENT.replace("SOCKET", self.path))
        os.chmod(client, 0o755)
        self.image = image

    def __enter__(self):
        self.server = Quiet(self.path, Handler)
        self.server.image = self.image
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()
        os.unlink(self.path)
