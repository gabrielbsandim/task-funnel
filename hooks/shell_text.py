#!/usr/bin/env python3
"""The part of a Bash command the shell will run, for guards that match on words.

A guard that scans the raw command string cannot tell a push that skips the hooks
from a commit whose message mentions the flag: both carry it. Found while porting
graphify's hook, which had the same bug as a nudge (its #3121); here it is a block,
and it fired on a real commit message that named the short flag of a dry run, refused
as a bypass. A config whose types gate runs `tsc` refused `git commit -m "make tsc
pass"` the same way.

`executed` returns the command with what the shell never runs taken out: a quoted
word that holds whitespace (a message, not a flag or a path), the body of a heredoc,
and a comment. The first word of each segment is always kept, quoted or not, so a
quoted program path still reads as the program. What a shell does run from inside a
string is put back as its own segment: `bash -c "..."`, `sudo bash -lc "..."`,
`eval "..."`, a heredoc fed to a shell, and `$(...)` or backticks inside double quotes.
Segments are joined by newlines, so a guard's `[^;&|\\n]*` still stops at the segment's end.

With `whole=True` a quoted word is never dropped, for a guard that counts words: a path keeps
its name and any other text becomes `_`, both without a space or a separator inside.
"""
import os
import re

SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
SEPARATORS = ";&|\n()"
KEYWORDS = {"if", "then", "elif", "else", "do", "while", "until", "!", "{", "time"}
# Programs that run the rest of their line, with the flags of theirs that take a value.
WRAPPERS = {"env": {"-C", "-u", "-S", "--chdir", "--unset"}, "timeout": {"-s", "-k", "--signal", "--kill-after"},
            "nice": {"-n"}, "nohup": set(), "command": set(), "exec": set(), "sudo": {"-u"}, "stdbuf": set()}
ASSIGNMENT = re.compile(r"^\w+=")
DURATION = re.compile(r"^[\d.]+[smhd]?$")
INLINE = re.compile(r"-[A-Za-z]*c[A-Za-z]*")
SPACED_PATH = re.compile(r"[^\n]*\s[^\n]*/[^\s/]+")


def program(segment: str) -> list:
    """The words of one segment from the program it runs, past keywords, assignments
    and wrappers. `command -v x` and `command -V x` run nothing."""
    words = segment.split()
    while words:
        name = os.path.basename(words[0])
        if words[0] in KEYWORDS or ASSIGNMENT.match(words[0]):
            words = words[1:]
            continue
        if name not in WRAPPERS:
            return words
        if name == "command" and words[1:2] and words[1] in ("-v", "-V"):
            return []
        valued, words = WRAPPERS[name], words[1:]
        while words and (words[0].startswith("-") or name == "timeout" and DURATION.match(words[0])):
            words = words[2:] if words[0] in valued else words[1:]
    return []


def executed(cmd: str, whole: bool = False) -> str:
    segments = []
    _parse(cmd or "", segments, whole)
    return "\n".join(" ".join(words) for words in segments if words)


def _kept(text: str) -> str:
    """One word standing for a quoted one. A flag glued to its value keeps the flag."""
    if SPACED_PATH.fullmatch(text):
        return re.sub(r"[\s;&|<>()`'\"]", "_", text)
    if any(ch.isspace() for ch in text):
        text = re.split(r"[\s;&|<>()`$]", text)[0] if text.startswith("-") else ""
    return re.sub(r"[;&|]", "_", text) or "_"


def _runs_shell(words: list) -> bool:
    ran = program(" ".join(words))
    return bool(ran) and os.path.basename(ran[0]) in SHELLS


def _takes_code(words: list) -> bool:
    """The next word is what a shell's own `-c` runs, and not an argument of its script."""
    if not words or not INLINE.fullmatch(words[-1]) or not _runs_shell(words):
        return False
    options = program(" ".join(words))[1:]
    return all(word[0] in "-+" or before.endswith(("o", "O", "file"))
               for before, word in zip([""] + options, options))


def _closing(cmd: str, start: int, nested: bool) -> int:
    """Where the quote opened before `start` ends. A `$(...)` inside double quotes has
    quotes of its own; one that never closes is read as plain text."""
    quote, depth, end = cmd[start - 1], 0, start
    while end < len(cmd):
        if quote == '"' and cmd[end] == "\\":
            end += 2
            continue
        if nested and cmd.startswith("$(", end):
            depth, end = depth + 1, end + 2
            continue
        if depth:
            depth += {"(": 1, ")": -1}.get(cmd[end], 0)
        elif cmd[end] == quote:
            return end
        end += 1
    return _closing(cmd, start, False) if nested else end


def _substitutions(text: str, segments: list, whole: bool) -> None:
    i = 0
    while i < len(text):
        if text.startswith("$(", i):
            depth, j = 1, i + 2
            while j < len(text) and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            _parse(text[i + 2:j - 1], segments, whole)
            i = j
            continue
        if text[i] == "`":
            end = text.find("`", i + 1)
            end = len(text) if end < 0 else end
            _parse(text[i + 1:end], segments, whole)
            i = end + 1
            continue
        i += 1


def _parse(cmd: str, segments: list, whole: bool) -> None:
    words, heredocs = [], []
    word, prose, started = [], False, False
    i, n = 0, len(cmd)

    def end_word() -> None:
        nonlocal word, prose, started
        text = "".join(word)
        if started and (_takes_code(words) or words[:1] == ["eval"]):
            _parse(text, segments, whole)
        elif started and whole:
            words.append(_kept(text) if words else text)
        elif started and (not prose or not words):
            words.append(text)
        word, prose, started = [], False, False

    def end_segment() -> None:
        nonlocal words
        end_word()
        segments.append(words)
        words = []

    while i < n:
        c = cmd[i]
        if c == "\\" and i + 1 < n:
            if cmd[i + 1] != "\n":
                word.append(cmd[i + 1])
                started = True
            i += 2
            continue
        if c in "'\"":
            end = _closing(cmd, i + 1, c == '"')
            body = cmd[i + 1:end]
            if c == '"':
                _substitutions(body, segments, whole)
            word.append(body)
            prose = prose or any(ch.isspace() for ch in body)
            started = True
            i = end + 1
            continue
        if c == "#" and not started:
            while i < n and cmd[i] != "\n":
                i += 1
            continue
        if cmd.startswith("<<", i) and not cmd.startswith("<<<", i):
            end_word()
            i += 2
            strip_tabs = i < n and cmd[i] == "-"
            i += 1 if strip_tabs else 0
            while i < n and cmd[i] in " \t":
                i += 1
            start = i
            while i < n and not cmd[i].isspace() and cmd[i] not in SEPARATORS:
                i += 1
            heredocs.append((cmd[start:i].strip("'\""), strip_tabs, _runs_shell(words)))
            continue
        if c == "\n" and heredocs:
            end_segment()
            i += 1
            for delimiter, strip_tabs, run in heredocs:
                body = []
                while i < n:
                    eol = cmd.find("\n", i)
                    eol = n if eol < 0 else eol
                    line = cmd[i:eol]
                    i = eol + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                        break
                    body.append(line)
                if run:
                    _parse("\n".join(body), segments, whole)
            heredocs = []
            continue
        if c in SEPARATORS:
            end_segment()
            i += 1
            continue
        if c.isspace():
            end_word()
            i += 1
            continue
        word.append(c)
        started = True
        i += 1
    end_segment()
