"""Scripted pty smoke test for the review TUI, including quit-early + resume.

Drives `review.py review` end-to-end in a pseudo-terminal with scripted
keystrokes against a synthetic transcript + pre-baked detection cache, then
asserts the report JSON. Two sessions run: the first quits early (partial
report), the second resumes with --resume and completes. This validates the
interactive path without a human; it is a plumbing check, NOT a measurement —
real dismissal rates come only from a human session.

Usage: .venv/bin/python scripts/smoke_tui.py <scratch_dir>
"""
from __future__ import annotations

import fcntl
import glob
import json
import os
import pty
import struct
import subprocess
import sys
import termios
import threading
import time

# Session 1: k, d, u (undo the d), d again, q -> partial: keep, dismiss.
# Session 2 (--resume): k, d -> final verdicts keep, dismiss, keep, dismiss.
SESSION_1_KEYS = b"kdudq"
SESSION_2_KEYS = b"kd"

TRANSCRIPT = (
    "INTERVIEWER: Please state your name.\n"
    "NARRATOR: My name is Rosa Martinez. I was born on 03/04/1951 in Bexar County.\n"
    "You can reach my nephew at (210) 555-0143 if you need records.\n"
)


def _drive_session(repo: str, txt_path: str, scratch: str, keys: bytes, extra_args: list) -> int:
    """Run one review.py session in a pty, replaying keys; returns exit code."""
    env = dict(os.environ, TERM="xterm-256color", LINES="40", COLUMNS="100")
    leader, follower = pty.openpty()
    # A fresh pty reports a 0x0 window; give curses a real screen to draw into.
    fcntl.ioctl(follower, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 100, 0, 0))
    stderr_path = os.path.join(scratch, "smoke.stderr")
    proc = subprocess.Popen(
        [sys.executable, os.path.join(repo, "review.py"), "review", txt_path,
         "--output-dir", scratch, *extra_args],
        stdin=follower,
        stdout=follower,
        stderr=open(stderr_path, "a"),
        env=env,
        cwd=repo,
    )
    os.close(follower)

    # Drain the leader continuously: without a reader the kernel pty buffer
    # fills with curses repaints and the app deadlocks on write.
    def _drain():
        while True:
            try:
                if not os.read(leader, 4096):
                    return
            except OSError:
                return

    threading.Thread(target=_drain, daemon=True).start()

    time.sleep(1.5)  # let curses draw the first highlight
    for ch in keys:
        os.write(leader, bytes([ch]))
        time.sleep(0.15)

    try:
        rc = proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        sys.stderr.write(open(stderr_path).read())
        raise
    os.close(leader)
    return rc


def main(scratch: str) -> int:
    os.makedirs(scratch, exist_ok=True)
    txt_path = os.path.join(scratch, "smoke.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(TRANSCRIPT)

    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, repo)
    from instrument.detection import run_detection, save_run
    from instrument.ingest import load_transcript

    transcript = load_transcript(txt_path)

    class S:  # minimal fake span matching the pipeline Span fields
        def __init__(self, start, end, text, type_, source):
            self.start, self.end, self.text, self.type, self.source = start, end, text, type_, source

    def fake_detect(text):
        def find(needle, type_, source):
            i = text.index(needle)
            return S(i, i + len(needle), needle, type_, source)

        return [
            find("Rosa Martinez", "NAME", "spacy:PERSON"),
            find("03/04/1951", "DATE", "regex:DATE"),
            find("Bexar County", "LOCATION", "spacy:GPE"),
            find("(210) 555-0143", "PHONE", "regex:PHONE"),
        ]

    run = run_detection(
        transcript, detect_fn=fake_detect, detect_llm_fn=lambda t: [], chunk_fn=lambda t: [(0, t)]
    )
    save_run(run, transcript, output_dir=scratch)

    def reports():
        return sorted(glob.glob(os.path.join(scratch, f"{transcript.doc_id}.review-*.json")))

    # Session 1: quit early after two verdicts (with an undo in the middle).
    rc = _drive_session(repo, txt_path, scratch, SESSION_1_KEYS, [])
    assert rc == 0, f"session 1 exited {rc}"
    partial_paths = reports()
    assert partial_paths, "no partial report written"
    partial = json.load(open(partial_paths[-1]))
    assert partial["complete"] is False, partial
    assert partial["totals"] == {"highlights": 4, "keeps": 1, "dismisses": 1, "dismissal_rate": 0.5}

    time.sleep(1.1)  # report filenames are second-granular; avoid a stamp collision

    # Session 2: resume and finish the remaining two highlights.
    rc = _drive_session(repo, txt_path, scratch, SESSION_2_KEYS, ["--resume"])
    assert rc == 0, f"session 2 exited {rc}"
    final_paths = reports()
    assert len(final_paths) > len(partial_paths), "resume wrote no new report"
    report = json.load(open(final_paths[-1]))

    totals = report["totals"]
    assert totals == {"highlights": 4, "keeps": 2, "dismisses": 2, "dismissal_rate": 0.5}, totals
    assert report["complete"] is True
    assert all(d["seconds"] > 0 for d in report["decisions"])
    assert report["per_source"]["regex:PHONE"]["dismissed"] == 1
    # The resumed session must preserve session-1 verdicts verbatim.
    assert [d["verdict"] for d in report["decisions"]] == ["keep", "dismiss", "keep", "dismiss"]

    print("SMOKE_TUI_OK (quit-early + resume)", final_paths[-1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
