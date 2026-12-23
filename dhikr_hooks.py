#!/usr/bin/env python3
"""dhikr-hooks: gentle dhikr and break reminders for AI coding agents.

Runs as a hook after each agent reply (Claude Code, Codex, Hermes). The
reminders are shown to you only, as a terminal notice or a desktop
notification. Nothing is added to the model's context, so the agent's answers
are never affected.

  - A dhikr every N replies or every N minutes, a different one each time.
  - After long nonstop work (default 60 min): a break reminder.

Usage:
  dhikr_hooks.py setup         choose timing, language and adhkar (interactive)
  dhikr_hooks.py test          show both reminders now, to check how they look
  dhikr_hooks.py config        print the active settings and the config file path
  dhikr_hooks.py hook stop     called by the agent after a reply (JSON on stdin/stdout)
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

__version__ = "0.2.0"

DATA_DIR = Path(os.environ.get("DHIKR_HOOKS_HOME",
                               Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "dhikr-hooks"))
CONFIG_FILE = Path(os.environ.get("DHIKR_HOOKS_CONFIG",
                                  Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "dhikr-hooks/config.json"))

DEFAULT_ADHKAR = [
    {"arabic": "سبحان الله وبحمده، سبحان الله العظيم",
     "transliteration": "Subhan Allahi wa bihamdihi, Subhan Allahil-Azim",
     "meaning": "Glory be to Allah and praise be to Him; glory be to Allah, the Most Great"},
    {"arabic": "أستغفر الله وأتوب إليه",
     "transliteration": "Astaghfirullaha wa atubu ilayh",
     "meaning": "I seek Allah's forgiveness and turn to Him in repentance"},
    {"arabic": "لا إله إلا الله وحده لا شريك له، له الملك وله الحمد، وهو على كل شيء قدير",
     "transliteration": "La ilaha illallahu wahdahu la sharika lah, lahul-mulku wa lahul-hamd, "
                        "wa huwa ala kulli shay'in qadir",
     "meaning": "There is no god but Allah alone, without partner. His is the dominion and His is the praise, "
                "and He has power over all things"},
    {"arabic": "اللهم صلِّ وسلم على نبينا محمد",
     "transliteration": "Allahumma salli wa sallim ala nabiyyina Muhammad",
     "meaning": "O Allah, send prayers and peace upon our Prophet Muhammad"},
    {"arabic": "لا حول ولا قوة إلا بالله",
     "transliteration": "La hawla wa la quwwata illa billah",
     "meaning": "There is no power and no strength except with Allah"},
    {"arabic": "سبحان الله، والحمد لله، ولا إله إلا الله، والله أكبر",
     "transliteration": "Subhan Allah, walhamdulillah, wa la ilaha illallah, wallahu akbar",
     "meaning": "Glory be to Allah, praise be to Allah, there is no god but Allah, and Allah is the Most Great"},
    {"arabic": "حسبي الله لا إله إلا هو، عليه توكلت",
     "transliteration": "Hasbiyallahu la ilaha illa huwa, alayhi tawakkalt",
     "meaning": "Allah is sufficient for me; there is no god but Him; in Him I put my trust"},
    {"arabic": "رب اغفر لي وتب عليّ، إنك أنت التواب الرحيم",
     "transliteration": "Rabbighfir li wa tub alayya, innaka antat-Tawwabur-Rahim",
     "meaning": "My Lord, forgive me and accept my repentance; You are the Accepting of repentance, the Most Merciful"},
]

DISPLAY_MODES = {
    "arabic": "Arabic only",
    "english": "English meaning only",
    "arabic+english": "Arabic + English meaning",
    "all": "Arabic + transliteration + English meaning",
}

DEFAULT_CONFIG = {
    "trigger": "replies",          # "replies" or "minutes"
    "remind_every_replies": 10,    # trigger=replies: one dhikr every N agent replies (0 = off)
    "remind_every_minutes": 30,    # trigger=minutes: one dhikr with the first reply after N minutes
    "display": "all",              # see DISPLAY_MODES
    "adhkar": None,                # None = built-in list; or a list of {arabic, transliteration, meaning}
    "break_after_minutes": 60,     # nonstop work before a break reminder (0 = off)
    "break_repeat_minutes": 20,    # repeat the break reminder this often if you keep going
    "idle_reset_minutes": 15,      # a gap this long counts as a break
    "desktop_notify": False,       # Claude Code / Codex: also send a desktop notification
    "sound": "auto",               # sound with desktop notifications: "auto", a file path, or "" for silent
}

SOUND_CANDIDATES = [
    "/usr/share/sounds/ocean/stereo/message-new-instant.oga",
    "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga",
    "/usr/share/sounds/freedesktop/stereo/message.oga",
    "/System/Library/Sounds/Glass.aiff",
]

SETUP_COMMAND = f'python3 "{Path(__file__).resolve()}" setup'


# ---------------------------------------------------------------- config & state

def _clean_adhkar(raw) -> list[dict] | None:
    if not isinstance(raw, list):
        return None
    out = []
    for item in raw:
        if isinstance(item, dict):
            entry = {k: str(item.get(k) or "").strip() for k in ("arabic", "transliteration", "meaning")}
            if any(entry.values()):
                out.append(entry)
    return out or None


def read_user_config() -> dict:
    with contextlib.suppress(OSError, ValueError):
        user = json.loads(CONFIG_FILE.read_text())
        if isinstance(user, dict):
            return user
    return {}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    cfg.update({k: v for k, v in read_user_config().items() if k in DEFAULT_CONFIG})
    if cfg["display"] not in DISPLAY_MODES:
        cfg["display"] = "all"
    if cfg["trigger"] not in ("replies", "minutes"):
        cfg["trigger"] = "replies"
    cfg["adhkar"] = _clean_adhkar(cfg["adhkar"]) or DEFAULT_ADHKAR
    return cfg


def save_config(cfg: dict) -> None:
    out = {k: cfg[k] for k in DEFAULT_CONFIG}
    if out["adhkar"] == DEFAULT_ADHKAR:
        out["adhkar"] = None  # keep following the built-in list (and its future fixes)
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(CONFIG_FILE)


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


def dhikr_lines(d: dict, display: str) -> list[str]:
    """The lines of one dhikr for a display mode, falling back to whatever text the entry has."""
    ar, tr, mean = d.get("arabic", ""), d.get("transliteration", ""), d.get("meaning", "")
    quoted = f"“{mean}”" if mean else ""
    if display == "arabic":
        lines = [ar or tr or mean]
    elif display == "english":
        lines = [mean or tr or ar]
    elif display == "arabic+english":
        lines = [ar, quoted] if ar else [tr, quoted]
    else:
        lines = [ar, tr, quoted]
    return [line for line in lines if line]


def dhikr_reminder(index: int, cfg: dict) -> tuple[str, str]:
    """(title, body) for the dhikr at position `index` in the rotation."""
    adhkar = cfg["adhkar"]
    title = {"arabic": "🤍 اذكر الله", "english": "🤍 Remember Allah"}.get(cfg["display"], "🤍 اذكر الله · Remember Allah")
    return title, "\n".join(dhikr_lines(adhkar[index % len(adhkar)], cfg["display"]))


def break_reminder(worked: float) -> tuple[str, str]:
    return (f"☕ Time for a break · {fmt_duration(worked)} nonstop",
            "Stand up, rest your eyes, and drink some water.")


def setup_hint() -> tuple[str, str]:
    return ("👋 dhikr-hooks is on",
            "Reminders use the default settings. To choose replies or minutes, the language, "
            f"and your adhkar, run this in a terminal:\n{SETUP_COMMAND}")


def _dhikr_due(st: dict, cfg: dict, now: float) -> bool:
    if cfg["trigger"] == "minutes":
        every = float(cfg["remind_every_minutes"]) * 60
        if every <= 0:
            return False
        st.setdefault("last_dhikr", now)  # the first one comes N minutes after you start
        return now - st["last_dhikr"] >= every
    every = int(cfg["remind_every_replies"])
    return every > 0 and st["replies"] % every == 0


def on_reply(cfg: dict, now: float | None = None) -> list[tuple[str, str]]:
    """Record one agent reply and return the reminders that are due, as (title, body)."""
    now = time.time() if now is None else now
    due = []
    with locked_state() as st:
        if not st.get("setup_hint_shown"):
            st["setup_hint_shown"] = True
            if not CONFIG_FILE.exists():
                due.append(setup_hint())

        last = st.get("last_activity")
        if not last or now - last > cfg["idle_reset_minutes"] * 60:
            st["work_start"], st["last_break_reminder"] = now, 0
        st["last_activity"] = now
        st["replies"] = st.get("replies", 0) + 1

        if _dhikr_due(st, cfg, now):
            due.append(dhikr_reminder(st.get("next_dhikr", 0), cfg))
            st["next_dhikr"] = (st.get("next_dhikr", 0) + 1) % len(cfg["adhkar"])
            st["last_dhikr"] = now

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


# ---------------------------------------------------------------- setup wizard

class _Abort(Exception):
    pass


def _ask(prompt: str, default: str = "") -> str:
    try:
        answer = input(f"{prompt} [{default}]: " if default else f"{prompt}: ").strip()
    except EOFError:
        raise _Abort from None
    return answer or default


def _choose(prompt: str, options: list[str], default: int) -> int:
    print(prompt)
    for i, label in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        answer = _ask("Choose a number", str(default))
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return int(answer)
        print(f"  Please type a number from 1 to {len(options)}.")


def _number(prompt: str, default: int, minimum: int = 0) -> int:
    while True:
        answer = _ask(prompt, str(default))
        if answer.isdigit() and int(answer) >= minimum:
            return int(answer)
        print(f"  Please type a whole number, {minimum} or more.")


def _print_adhkar(adhkar: list[dict], display: str) -> None:
    for i, d in enumerate(adhkar, 1):
        lines = dhikr_lines(d, display)
        print(f"  {i:>2}. {lines[0] if lines else ''}")
        for extra in lines[1:]:
            print(f"      {extra}")


def _edit_adhkar(adhkar: list[dict], display: str) -> list[dict]:
    adhkar = [dict(d) for d in adhkar]
    help_text = ("  Enter      keep this list and continue\n"
                 "  a          add a new dhikr\n"
                 "  e 3        edit number 3\n"
                 "  r 2 5      remove numbers 2 and 5\n"
                 "  reset      go back to the built-in list")
    while True:
        print()
        _print_adhkar(adhkar, display)
        print(help_text)
        cmd = _ask("What would you like to do").split()
        if not cmd:
            return adhkar
        op, args = cmd[0].lower(), cmd[1:]
        if op == "a":
            print("  Add a dhikr. Fill in what you have; press Enter to skip a field.")
            new = {"arabic": _ask("  Arabic"), "transliteration": _ask("  Transliteration"),
                   "meaning": _ask("  English meaning")}
            if any(new.values()):
                adhkar.append(new)
            else:
                print("  Nothing entered, so nothing was added.")
        elif op == "e" and len(args) == 1 and args[0].isdigit() and 1 <= int(args[0]) <= len(adhkar):
            d = adhkar[int(args[0]) - 1]
            print("  Press Enter to keep a field as it is.")
            for key, label in (("arabic", "Arabic"), ("transliteration", "Transliteration"), ("meaning", "English meaning")):
                d[key] = _ask(f"  {label}", d.get(key, ""))
        elif op == "r" and args and all(a.isdigit() and 1 <= int(a) <= len(adhkar) for a in args):
            drop = {int(a) - 1 for a in args}
            if len(drop) >= len(adhkar):
                print("  At least one dhikr has to stay.")
            else:
                adhkar = [d for i, d in enumerate(adhkar) if i not in drop]
        elif op == "reset":
            adhkar = [dict(d) for d in DEFAULT_ADHKAR]
        else:
            print("  I didn't understand that. Use one of the options below the list.")


def run_setup() -> int:
    cfg = load_config()
    print("dhikr-hooks setup. Press Enter to keep the value in [brackets].\n")
    try:
        # 1. timing
        trigger = _choose("1) When should a dhikr appear?",
                          ["Every few agent replies",
                           "Every few minutes (it appears with your next agent reply after that time)"],
                          1 if cfg["trigger"] == "replies" else 2)
        if trigger == 1:
            cfg["trigger"] = "replies"
            cfg["remind_every_replies"] = _number("   Every how many replies?", int(cfg["remind_every_replies"]) or 10, 1)
        else:
            cfg["trigger"] = "minutes"
            cfg["remind_every_minutes"] = _number("   Every how many minutes?", int(cfg["remind_every_minutes"]) or 30, 1)

        # 2. language
        modes = list(DISPLAY_MODES)
        print()
        cfg["display"] = modes[_choose("2) How should each dhikr be shown?", list(DISPLAY_MODES.values()),
                                       modes.index(cfg["display"]) + 1) - 1]

        # 3. adhkar
        print("\n3) These are the adhkar that will rotate:")
        cfg["adhkar"] = _edit_adhkar(cfg["adhkar"], cfg["display"])

        # 4. breaks
        print()
        cfg["break_after_minutes"] = _number(
            "4) Remind you to take a break after how many minutes of nonstop work? (0 = never)",
            int(cfg["break_after_minutes"]))
    except (_Abort, KeyboardInterrupt):
        print("\nSetup cancelled. Nothing was changed.")
        return 1

    save_config(cfg)
    print(f"\nSaved to {CONFIG_FILE}\n\nThis is how a reminder will look:\n")
    print(as_text([dhikr_reminder(0, cfg)]))
    return 0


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
    if argv[:1] == ["setup"]:
        return run_setup()
    cfg = load_config()
    if argv[:1] == ["test"]:
        reminders = [dhikr_reminder(int(time.time()) % len(cfg["adhkar"]), cfg), break_reminder(65 * 60)]
        print(as_text(reminders))
        if "--notify" in argv:
            for title, body in reminders:
                desktop_notify(title, body, cfg)
        return 0
    if argv[:1] == ["config"]:
        print(f"config file: {CONFIG_FILE} ({'found' if CONFIG_FILE.exists() else 'not found, using defaults'})")
        print(json.dumps(cfg, indent=2, ensure_ascii=False))
        return 0
    print(__doc__)
    return 0 if argv[:1] in ([], ["-h"], ["--help"], ["help"]) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
