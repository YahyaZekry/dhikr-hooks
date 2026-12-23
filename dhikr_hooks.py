#!/usr/bin/env python3
"""dhikr-hooks: gentle dhikr and break reminders for AI coding agents.

Runs as a hook after each agent reply (Claude Code, Codex, Hermes). The
reminders are shown to you only, as a terminal notice or a desktop
notification. Nothing is added to the model's context, so the agent's answers
are never affected.

  - Every N replies (default 10): one dhikr, a different one each time.
  - After long nonstop work (default 60 min): a break reminder.

Usage:
  dhikr_hooks.py hook stop     called by the agent after a reply (JSON on stdin/stdout)
  dhikr_hooks.py test          show both reminders now, to check how they look
  dhikr_hooks.py config        print the active settings and the config file path
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

__version__ = "0.1.0"

DATA_DIR = Path(os.environ.get("DHIKR_HOOKS_HOME",
                               Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "dhikr-hooks"))
CONFIG_FILE = Path(os.environ.get("DHIKR_HOOKS_CONFIG",
                                  Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "dhikr-hooks/config.json"))

# Each entry: Arabic, transliteration, meaning.
ADHKAR = [
    ("سبحان الله وبحمده، سبحان الله العظيم", "Subhan Allahi wa bihamdihi, Subhan Allahil-Azim",
     "Glory be to Allah and praise be to Him; glory be to Allah, the Most Great"),
    ("أستغفر الله وأتوب إليه", "Astaghfirullaha wa atubu ilayh", "I seek Allah's forgiveness and turn to Him in repentance"),
    ("لا إله إلا الله وحده لا شريك له، له الملك وله الحمد، وهو على كل شيء قدير",
     "La ilaha illallahu wahdahu la sharika lah, lahul-mulku wa lahul-hamd, wa huwa ala kulli shay'in qadir",
     "There is no god but Allah alone, without partner. His is the dominion and His is the praise, "
     "and He has power over all things"),
    ("اللهم صلِّ وسلم على نبينا محمد", "Allahumma salli wa sallim ala nabiyyina Muhammad",
     "O Allah, send prayers and peace upon our Prophet Muhammad"),
    ("لا حول ولا قوة إلا بالله", "La hawla wa la quwwata illa billah", "There is no power and no strength except with Allah"),
    ("سبحان الله، والحمد لله، ولا إله إلا الله، والله أكبر",
     "Subhan Allah, walhamdulillah, wa la ilaha illallah, wallahu akbar",
     "Glory be to Allah, praise be to Allah, there is no god but Allah, and Allah is the Most Great"),
    ("حسبي الله لا إله إلا هو، عليه توكلت", "Hasbiyallahu la ilaha illa huwa, alayhi tawakkalt",
     "Allah is sufficient for me; there is no god but Him; in Him I put my trust"),
    ("رب اغفر لي وتب عليّ، إنك أنت التواب الرحيم", "Rabbighfir li wa tub alayya, innaka antat-Tawwabur-Rahim",
     "My Lord, forgive me and accept my repentance; You are the Accepting of repentance, the Most Merciful"),
]

DEFAULT_CONFIG = {
    "remind_every_replies": 10,    # one dhikr every N agent replies (0 = off)
    "break_after_minutes": 60,     # nonstop work before a break reminder (0 = off)
    "break_repeat_minutes": 20,    # repeat the break reminder this often if you keep going
    "idle_reset_minutes": 15,      # a gap this long counts as a break
    "show_transliteration": True,
    "show_meaning": True,
    "desktop_notify": False,       # Claude Code / Codex: also send a desktop notification
    "sound": "auto",               # sound with desktop notifications: "auto", a file path, or "" for silent
}

SOUND_CANDIDATES = [
    "/usr/share/sounds/ocean/stereo/message-new-instant.oga",
    "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga",
    "/usr/share/sounds/freedesktop/stereo/message.oga",
    "/System/Library/Sounds/Glass.aiff",
]


# ---------------------------------------------------------------- config & state

def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    with contextlib.suppress(OSError, ValueError):
        user = json.loads(CONFIG_FILE.read_text())
        if isinstance(user, dict):
            cfg.update({k: v for k, v in user.items() if k in DEFAULT_CONFIG})
    return cfg


@contextlib.contextmanager
def locked_state():
    """State under an exclusive lock (several agents can run at once); saved on exit."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    state_file = DATA_DIR / "state.json"
    with open(DATA_DIR / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            state = json.loads(state_file.read_text())
            if not isinstance(state, dict):
                state = {}
        except (OSError, ValueError):
            state = {}
        yield state
        tmp = state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
        tmp.replace(state_file)


# ---------------------------------------------------------------- reminders

def fmt_duration(seconds: float) -> str:
    h, m = divmod(int(seconds // 60), 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def dhikr_reminder(index: int, cfg: dict) -> tuple[str, str]:
    """(title, body) for the dhikr at position `index` in the rotation."""
    arabic, translit, meaning = ADHKAR[index % len(ADHKAR)]
    lines = [arabic]
    if cfg["show_transliteration"]:
        lines.append(translit)
    if cfg["show_meaning"]:
        lines.append(f"“{meaning}”")
    return "🤍 اذكر الله · Remember Allah", "\n".join(lines)


def break_reminder(worked: float) -> tuple[str, str]:
    return (f"☕ Time for a break · {fmt_duration(worked)} nonstop",
            "Stand up, rest your eyes, and drink some water.")


def on_reply(cfg: dict, now: float | None = None) -> list[tuple[str, str]]:
    """Record one agent reply and return the reminders that are due, as (title, body)."""
    now = time.time() if now is None else now
    due = []
    with locked_state() as st:
        last = st.get("last_activity")
        if not last or now - last > cfg["idle_reset_minutes"] * 60:
            st["work_start"], st["last_break_reminder"] = now, 0
        st["last_activity"] = now
        st["replies"] = st.get("replies", 0) + 1

        every = int(cfg["remind_every_replies"])
        if every > 0 and st["replies"] % every == 0:
            due.append(dhikr_reminder(st.get("next_dhikr", 0), cfg))
            st["next_dhikr"] = (st.get("next_dhikr", 0) + 1) % len(ADHKAR)

        worked = now - st["work_start"]
        after = cfg["break_after_minutes"] * 60
        if after > 0 and worked >= after and now - st.get("last_break_reminder", 0) >= cfg["break_repeat_minutes"] * 60:
            st["last_break_reminder"] = now
            due.append(break_reminder(worked))
    return due


def as_text(reminders: list[tuple[str, str]]) -> str:
    return "\n\n".join(f"{title}\n{body}" for title, body in reminders)


# ---------------------------------------------------------------- desktop notification

def _sound_file(cfg: dict) -> str | None:
    sound = cfg.get("sound")
    if sound == "auto":
        return next((s for s in SOUND_CANDIDATES if Path(s).exists()), None)
    return sound if sound and Path(sound).exists() else None


def _spawn(cmd: list[str]) -> None:
    with contextlib.suppress(OSError):
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def desktop_notify(title: str, body: str, cfg: dict) -> None:
    sound = _sound_file(cfg)
    if sys.platform == "darwin":
        script = f"display notification {json.dumps(body)} with title {json.dumps(title)}"
        if sound:
            script += ' sound name "Glass"'
        _spawn(["osascript", "-e", script])
        return
    if sound:
        for player in ("pw-play", "paplay", "canberra-gtk-play"):
            if shutil.which(player):
                _spawn([player, "-f", sound] if player == "canberra-gtk-play" else [player, sound])
                break
    if shutil.which("notify-send"):
        # critical urgency keeps the popup on screen until closed; normal popups vanish in ~5 s
        _spawn(["notify-send", "-u", "critical", "-a", "dhikr-hooks", "-i", "dialog-information", title, body])


# ---------------------------------------------------------------- entry points

def run_stop_hook() -> int:
    """Claude Code / Codex Stop hook. `systemMessage` is shown to the user, not sent to the model."""
    with contextlib.suppress(Exception):
        sys.stdin.read()
    out = {}
    try:
        cfg = load_config()
        due = on_reply(cfg)
        if due:
            out = {"systemMessage": as_text(due)}
            if cfg["desktop_notify"]:
                for title, body in due:
                    desktop_notify(title, body, cfg)
    except Exception as exc:  # a reminder must never break the agent
        print(f"dhikr-hooks: {exc}", file=sys.stderr)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def main(argv: list[str]) -> int:
    if argv[:2] == ["hook", "stop"]:
        return run_stop_hook()
    cfg = load_config()
    if argv[:1] == ["test"]:
        reminders = [dhikr_reminder(int(time.time()) % len(ADHKAR), cfg), break_reminder(65 * 60)]
        print(as_text(reminders))
        if "--notify" in argv:
            for title, body in reminders:
                desktop_notify(title, body, cfg)
        return 0
    if argv[:1] == ["config"]:
        print(f"config file: {CONFIG_FILE} ({'found' if CONFIG_FILE.exists() else 'not found, using defaults'})")
        print(json.dumps(cfg, indent=2))
        return 0
    print(__doc__)
    return 0 if argv[:1] in ([], ["-h"], ["--help"], ["help"]) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
