#!/usr/bin/env python3
"""Seeds one defect per page and asks `kit screens --probe` for it, next to clean twins
that must stay silent. Needs node 22 and a Chrome or Chromium; without them it says SKIP.

    python3 tests/test-screen-probe.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCREENS = os.path.join(ROOT, "scripts", "screen-routes")
PORT = 41873
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  " + str(detail)[:600]))


BASE = ("<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        "<style>body{margin:0;padding:24px;font:16px/1.5 system-ui;color:#1a1a1a;background:#fff}"
        "button{min-height:40px;padding:8px 16px;font-size:14px;color:#fff;background:#1f4fa3;border:0}%s</style></head>"
        "<body><h1>Measurements</h1>%s<button>Delete measurement</button></body></html>")

# page: (css, body, the one rule it must raise, or None for silence)
PAGES = {
    "contrast-token": (".m{color:#a3a3a3}", "<p class=m>Updated yesterday</p>", "low-contrast"),
    "contrast-inherited": (".c{background:#1f2937;padding:16px}.m{color:#4b5563}", "<div class=c><p class=m>Total</p></div>", "low-contrast"),
    "contrast-oklch": (".m{color:oklch(0.78 0 0)}", "<p class=m>Updated yesterday</p>", "low-contrast"),
    "contrast-opacity": (".m{opacity:.4}", "<p class=m>Updated yesterday</p>", "low-contrast"),
    "tiny-rem": (".m{font-size:.625rem}", "<p class=m>Updated yesterday</p>", "tiny-text"),
    "tiny-nested": (".a{font-size:.8em}.a .b{font-size:.8em}", "<div class=a><span class=b>Updated yesterday</span></div>", "tiny-text"),
    "wide-box": (".w{width:720px;background:#eee}", "<div class=w>Wide table</div>", "past-the-edge"),
    "wide-line": (".w{white-space:nowrap}", "<p class=w>Concrete for block B, standard floor, lot 14, main supplier of the site</p>", "sideways-scroll"),
    "wide-at-320": (".w{width:330px;background:#eee}", "<div class=w>Import file</div>", "past-the-edge"),
    "cut": (".w{width:120px;overflow:hidden;white-space:nowrap}", "<div class=w>Concrete block B lot 14 main supplier</div>", "cut-text"),
    "small-target": (".x{min-height:0;width:16px;height:16px;padding:0}", "<button class=x aria-label=Close>x</button><button class=x aria-label=Open>o</button>", "small-target"),
    "broken-image": ("", "<img src=/missing.png alt=Site width=80 height=80>", "broken-image"),
    "skipped-heading": ("", "<h4>Summary</h4><p>Two items</p>", "skipped-heading"),
    "no-label": ("", "<input id=q style='height:32px'>", "no-name"),
    "icon-button": ("", "<button id=del><svg width=16 height=16></svg></button>", "no-name"),
    "no-focus-ring": ("a:focus{outline:none}", "<p><a href=/>Back to the list</a></p>", "focus-not-visible"),
    "throws": ("", "<script>null.x</script>", "page-error"),
    "clean-plain": (".m{color:#595959}", "<p class=m>Updated yesterday</p>", None),
    "clean-table": (".s{overflow-x:auto}table{width:900px}", "<div class=s><table><tr><td>Item</td><td>Value</td></tr></table></div>", None),
    "clean-dark": ("body{background:#111827;color:#f3f4f6}", "<p>Updated yesterday</p>", None),
    "clean-oklch": (".c{background:oklch(0.25 0.02 260);padding:16px;color:#f3f4f6}", "<div class=c><p>Total</p></div>", None),
    "clean-ellipsis": (".w{width:120px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}", "<div class=w>Concrete block B lot 14 main supplier</div>", None),
    "clean-disabled": (".d{opacity:.4}", "<button class=d disabled>Save</button>", None),
    "clean-custom-ring": ("a:focus-visible{outline:none;box-shadow:0 0 0 3px #1f4fa3}", "<p><a href=/>Back to the list</a></p>", None),
    "clean-form": ("input{height:32px}", "<label>Name <input></label><label><input type=checkbox> Active</label>", None),
}
REVEAL = "<script>new IntersectionObserver((es,o)=>es.forEach(e=>e.isIntersecting&&e.target.classList.add('in'))).observe(document.querySelector('.r'))</script>"
STACK = ".s{position:relative;height:60px;width:260px}.s>*{position:absolute;inset:0;margin:0;background:#fff}"
PAGES.update({
    "invisible-stuck": (".r{opacity:0}", "<p class=r>Total of the month</p>", "invisible-text"),
    "invisible-parent": (".r{opacity:0}", "<section class=r><h2>Results</h2><p>Total of the month</p></section>", "invisible-text"),
    "invisible-below-the-fold": (".g{height:2000px}.r{opacity:0}", "<div class=g></div><p class=r>Total of the month</p>", "invisible-text"),
    "invisible-same-colour": (".r{color:#fff}", "<p class=r>Total of the month</p>", "low-contrast"),
    "covered-by-a-box": (".b{height:60px;margin-top:-50px;position:relative;background:#eee}", "<p>Total of the month</p><div class=b></div>", "covered-text"),
    "covered-by-an-image": (".b{display:block;margin-top:-50px;position:relative}", "<p>Total of the month</p><canvas class=b width=300 height=60></canvas>", "covered-text"),
    "covered-half": (".w{position:relative;width:300px}.b{position:absolute;right:0;top:0;width:260px;height:30px;background:#ddd}", "<div class=w><p>Total of the month to pay</p><div class=b></div></div>", "covered-text"),
    "clean-sr-only": (".sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap}", "<p><span class=sr>Opens in a new tab</span>Report</p>", None),
    "clean-off-screen": (".sk{position:absolute;left:-9999px}", "<p><span class=sk>Skip to content</span>Report</p>", None),
    "clean-closed-menu": (".n{opacity:0;pointer-events:none;position:absolute}", "<nav class=n><p>Settings</p></nav><p>Report</p>", None),
    "clean-closed-dialog": ("", "<dialog><p>Delete it?</p></dialog><p>Report</p>", None),
    "clean-tooltip": (".t{opacity:0}", "<p>Report</p><div class=t role=tooltip>Since Monday</div>", None),
    "clean-hover": (".t{opacity:0}.row:hover .t{opacity:1}", "<div class=row><p>Report</p><p class=t>Edited by Ana</p></div>", None),
    "clean-reveal-on-scroll": (".g{height:2000px}.r{opacity:0;transition:opacity .3s}.in{opacity:1}", "<div class=g></div><p class=r>Total of the month</p>" + REVEAL, None),
    "clean-fade-carousel": (STACK + ".off{opacity:0}", "<div class=s><p>First slide</p><p class=off>Second slide</p></div>", None),
    "clean-stacked-carousel": (STACK, "<div class=s><p>First slide</p><p>Second slide</p></div>", None),
    "clean-track-carousel": (".v{overflow:hidden;width:140px;position:relative}.k{display:flex;width:280px}.k p{width:140px;flex:none}", "<div class=v><div class=k><p>First slide</p><p>Second slide</p></div></div>", None),
    "clean-sticky-header": (".h{position:sticky;top:0;background:#fff;height:60px}.g{height:1500px}", "<div class=h>Site</div><p>First</p><div class=g></div><p>Last</p>", None),
    "clean-fixed-bar": (".h{position:fixed;bottom:0;left:0;right:0;background:#fff;height:60px}.g{height:1500px}", "<p>First</p><div class=g></div><p>Last</p><div class=h>Menu</div>", None),
    "clean-accordion": (".a{height:0;overflow:hidden}", "<p>Question</p><div class=a><p>The answer</p></div><p>Next question</p>", None),
    "clean-floating-label": (".f{position:relative}.f span{position:absolute;left:8px;top:6px;pointer-events:none}.f input{height:36px;background:#fff}", "<label class=f><input><span>Name</span></label>", None),
    "clean-card-link": (".c{position:relative;padding:16px;background:#f5f5f5}.c a::after{content:'';position:absolute;inset:0}", "<div class=c><p>Total of the month</p><a href=/>Open</a></div>", None),
    "clean-scrim": (".c{position:relative}.o{position:absolute;inset:0;background:rgba(0,0,0,.05)}", "<div class=c><p>Total of the month</p><div class=o></div></div>", None),
})
LIST = "<main id=out>Loading</main><script>const out=document.getElementById('out');fetch('/api/items')%s</script>"
PAGES["states-good"] = ("", LIST % (
    ".then(r=>{if(!r.ok)throw 0;return r.json()}).then(d=>{out.textContent=d.items.length?d.items.join(', '):'No items yet'})"
    ".catch(()=>{out.textContent='Could not load. Try again'})"), None)
PAGES["states-swallowed"] = ("", LIST % (
    ".then(r=>r.ok?r.json():{items:[]}).then(d=>{out.textContent=d.items.length?d.items.join(', '):'No items yet'})"), "state-error-missing")
PAGES["states-stuck"] = ("", LIST % (
    ".then(r=>{if(!r.ok)throw 0;return r.json()}).then(d=>{out.textContent=d.items.length?d.items.join(', '):'No items yet'}).catch(()=>{})"), "state-error-missing")
PAGES["states-crash"] = ("", LIST % ".then(r=>r.json()).then(d=>{out.textContent=d.items.join(', ')||'No items yet'})", "state-crash")

SERVER = textwrap.dedent('''
    import http.server, json, os
    pages = json.load(open("pages.json"))
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def say(self, code, kind, body):
            self.send_response(code); self.send_header("content-type", kind); self.end_headers(); self.wfile.write(body.encode())
        def do_POST(self):
            self.rfile.read(int(self.headers.get("content-length", 0)))
            self.send_response(303); self.send_header("set-cookie", "in=1; Path=/"); self.send_header("location", "/private"); self.end_headers()
        def do_GET(self):
            path = self.path.strip("/")
            if path == "private" and "in=1" not in (self.headers.get("cookie") or ""):
                self.send_response(302); self.send_header("location", "/login"); self.end_headers(); return
            if path == "api/items": return self.say(200, "application/json", json.dumps({"items": ["Concrete", "Steel"]}))
            if path in pages: return self.say(200, "text/html", pages[path])
            self.say(200 if path in ("", "private") else 404, "text/html", "<title>x</title><p>Hello</p>")
    http.server.ThreadingHTTPServer(("127.0.0.1", int(os.environ["PORT"])), H).serve_forever()
''')
LOGIN = "<form method=post action=/login><label>User <input type=email name=email></label><label>Pass <input type=password name=p></label><button>Enter</button></form>"


def browser_missing():
    node = subprocess.run(["node", "-e", "process.exit(typeof WebSocket === 'undefined' ? 1 : 0)"], capture_output=True)
    return node.returncode != 0


def probe(repo, *args, env=None):
    return subprocess.run([sys.executable, SCREENS, "--probe", *args], cwd=repo, capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


def main():
    if not shutil.which("node") or browser_missing():
        print("SKIP  node 22 or newer is not here")
        return 0
    with tempfile.TemporaryDirectory() as repo:
        git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
        git("init", "-q", "-b", "main")
        os.makedirs(os.path.join(repo, ".claude"))
        served = {k: BASE % v[:2] for k, v in PAGES.items()}
        served["login"] = BASE % ("", LOGIN)
        with open(os.path.join(repo, "pages.json"), "w") as fh:
            json.dump(served, fh)
        with open(os.path.join(repo, "server.py"), "w") as fh:
            fh.write(SERVER)
        config = {"base": "main", "browser": {
            "enabled": True, "baseUrl": "http://127.0.0.1:%d" % PORT, "readyPath": "/", "readyTimeout": 20,
            "start": "PORT=%d %s server.py" % (PORT, sys.executable),
            "auth": {"loginPath": "/login", "userEnv": "LENS_USER", "passEnv": "LENS_PASS"}}}
        with open(os.path.join(repo, ".claude", "funnel.config.json"), "w") as fh:
            json.dump(config, fh)
        routes = [x for name in [*PAGES, "private", "absent"] for x in ("--route", "/" + name)]
        got = probe(repo, "--json", *routes, env={"LENS_USER": "lens@example.com", "LENS_PASS": "not-printed"})
        if "no Chrome or Chromium" in got.stdout:
            print("SKIP  no Chrome or Chromium here")
            return 0
        if got.returncode:
            check("the probe ran", False, got.stdout + got.stderr)
            return 1
        report = json.loads(got.stdout)
        by = {r["route"].strip("/"): r for r in report["routes"]}
        for name, (_, _, rule) in PAGES.items():
            rules = {f["rule"] for f in by[name]["findings"]}
            blocked = by[name].get("blocked")
            if rule is None:
                check("%s stays silent" % name, not rules and not blocked, by[name])
            else:
                check("%s raises %s" % (name, rule), rule in rules, by[name])
        check("a route behind the login is opened with the test login", not by["private"].get("blocked"), by["private"])
        check("a route that answers 404 is blocked, not clean", "404" in by["absent"].get("blocked", ""), by["absent"])
        check("the password is never printed", "not-printed" not in got.stdout + got.stderr)
        shots = [s for r in report["routes"] for s in r["shots"]]
        check("every screenshot is on disk", shots and all(os.path.getsize(s) > 1000 for s in shots))
        check("the app it started is down again", subprocess.run(
            [sys.executable, "-c", "import socket; socket.create_connection(('127.0.0.1', %d), 1)" % PORT], capture_output=True).returncode != 0)
        blind = probe(repo, "--route", "/private")
        check("with no login value it says so", "no value" in blind.stdout and "redirects to /login" in blind.stdout, blind.stdout)
        config["browser"]["start"] = "exit 7"
        with open(os.path.join(repo, ".claude", "funnel.config.json"), "w") as fh:
            json.dump(config, fh)
        dead = probe(repo, "--route", "/private")
        check("an app that will not start is a blocker", dead.returncode == 3 and "exited with 7" in dead.stdout, dead.stdout)
    print("\n%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
