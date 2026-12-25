#!/usr/bin/env python3
"""dhikr-hooks: gentle dhikr and break reminders for AI coding agents.

Runs as a hook after each agent reply (Claude Code, Codex, Hermes). The
reminders are shown to you only, as a terminal notice or a desktop
notification. Nothing is added to the model's context, so the agent's answers
are never affected. The hook never goes online: it reads content that
`dhikr_setup.py` downloaded beforehand.

  - A reminder every N replies or every N minutes: short adhkar, adhkar and
    duas from the Sunnah, Quran verses or hadiths, mixed as you choose.
  - After long nonstop work (default 60 min): a break reminder.

Usage:
  dhikr_hooks.py setup         choose content, language and timing (runs dhikr_setup.py)
  dhikr_hooks.py test          show a reminder and a break reminder now
  dhikr_hooks.py config        print the active settings and the config file path
  dhikr_hooks.py hook stop     called by the agent after a reply (JSON on stdin/stdout)
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

__version__ = "0.3.1"

_XDG = lambda var, default: Path(os.environ.get(var, Path.home() / default))  # noqa: E731
DATA_DIR = Path(os.environ.get("DHIKR_HOOKS_HOME", _XDG("XDG_STATE_HOME", ".local/state") / "dhikr-hooks"))
CONFIG_FILE = Path(os.environ.get("DHIKR_HOOKS_CONFIG", _XDG("XDG_CONFIG_HOME", ".config") / "dhikr-hooks/config.json"))
CONTENT_FILE = Path(os.environ.get("DHIKR_HOOKS_CONTENT", _XDG("XDG_DATA_HOME", ".local/share") / "dhikr-hooks/content.json"))
SETUP_SCRIPT = Path(__file__).resolve().with_name("dhikr_setup.py")
SETUP_COMMAND = f'python3 "{SETUP_SCRIPT}" setup'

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

# Content kinds: (title in Arabic, title in English)
KINDS = {
    "adhkar": ("🤍 اذكر الله", "Remember Allah"),
    "sunnah_adhkar": ("🤍 ذكر من السنة", "Dhikr from the Sunnah"),
    "duas": ("🤲 دعاء من السنة", "Dua from the Sunnah"),
    "quran": ("📖 القرآن الكريم", "The Quran"),
    "hadith": ("📜 حديث شريف", "Hadith"),
}

DISPLAY_MODES = ("all", "both", "translation", "arabic")
LEGACY_DISPLAY = {"english": "translation", "arabic+english": "both"}

DEFAULT_CONFIG = {
    "content": ["adhkar"],         # any of KINDS; reminders take turns between them
    "language": "en",              # translation language of downloaded content
    "display": "all",              # all = Arabic + translation (+ transliteration); both; translation; arabic
    "trigger": "replies",          # "replies" or "minutes"
    "remind_every_replies": 10,    # trigger=replies: one reminder every N agent replies (0 = off)
    "remind_every_minutes": 30,    # trigger=minutes: one reminder with the first reply after N minutes
    "adhkar": None,                # None = built-in short adhkar; or a list of {arabic, transliteration, meaning}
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


# ---------------------------------------------------------------- config, content & state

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
    cfg["display"] = LEGACY_DISPLAY.get(cfg["display"], cfg["display"])
    if cfg["display"] not in DISPLAY_MODES:
        cfg["display"] = "all"
    if cfg["trigger"] not in ("replies", "minutes"):
        cfg["trigger"] = "replies"
    content = cfg["content"] if isinstance(cfg["content"], list) else []
    cfg["content"] = [k for k in content if k in KINDS] or ["adhkar"]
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


def load_content() -> list[dict]:
    with contextlib.suppress(OSError, ValueError):
        data = json.loads(CONTENT_FILE.read_text())
        items = data.get("items") if isinstance(data, dict) else None
        if isinstance(items, list):
            return [i for i in items if isinstance(i, dict) and i.get("type") in KINDS]
    return []


def pools(cfg: dict) -> dict[str, list[dict]]:
    """The items of each chosen kind that are actually available."""
    by_kind: dict[str, list[dict]] = {}
    downloaded = load_content() if any(k != "adhkar" for k in cfg["content"]) else []
    for kind in cfg["content"]:
        if kind == "adhkar":
            items = [dict(d, type="adhkar") for d in cfg["adhkar"]]
        else:
            items = [i for i in downloaded if i["type"] == kind]
        if items:
            by_kind[kind] = items
    return by_kind or {"adhkar": [dict(d, type="adhkar") for d in cfg["adhkar"]]}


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


def item_lines(item: dict, cfg: dict) -> list[str]:
    """The lines of one item for the display mode, falling back to whatever text the item has."""
    display = cfg["display"]
    if item.get("type") == "adhkar":
        ar, tr = item.get("arabic", ""), item.get("transliteration", "")
        # the built-in meanings are English, so show them only when English or no translation language applies
        mean = item.get("meaning", "") if cfg["language"] in ("en", "ar") or not ar else ""
        quoted = f"“{mean}”" if mean else ""
        if display == "arabic":
            lines = [ar or tr or mean]
        elif display == "translation":
            lines = [mean or tr or ar] if mean else [ar, tr]
        elif display == "both":
            lines = [ar or tr, quoted] if mean else [ar, tr]
        else:
            lines = [ar, tr, quoted]
    else:
        ar, text = item.get("arabic", ""), item.get("text") or ""
        if display == "arabic":
            lines = [ar or text]
        elif display == "translation":
            lines = [text or ar]
        else:
            lines = [ar, text]
        if item.get("source"):
            lines.append(f"— {item['source']}")
    seen, out = set(), []
    for line in lines:
        if line and line not in seen:
            seen.add(line)
            out.append(line)
    return out


def item_reminder(item: dict, cfg: dict) -> tuple[str, str]:
    ar_title, en_title = KINDS.get(item.get("type"), KINDS["adhkar"])
    if cfg["display"] == "arabic" or cfg["language"] == "ar":
        title = ar_title
    elif cfg["display"] == "translation":
        title = ar_title.split(" ")[0] + " " + en_title
    else:
        title = f"{ar_title} · {en_title}"
    return title, "\n".join(item_lines(item, cfg))


def next_reminder(st: dict, cfg: dict) -> tuple[str, str]:
    """Take turns between the chosen kinds; within a kind, go through a shuffled order without repeats."""
    by_kind = pools(cfg)
    kinds = [k for k in cfg["content"] if k in by_kind] or list(by_kind)
    turn = st.get("turn", 0)
    kind = kinds[turn % len(kinds)]
    st["turn"] = turn + 1
    items = by_kind[kind]
    seed = st.setdefault("seed", random.randrange(1 << 30))
    order = list(range(len(items)))
    random.Random(f"{seed}:{kind}:{len(items)}").shuffle(order)
    pos = st.setdefault("pos", {})
    i = pos.get(kind, 0)
    pos[kind] = (i + 1) % len(items)
    return item_reminder(items[order[i % len(items)]], cfg)


def preview_reminder(cfg: dict) -> tuple[str, str] | None:
    by_kind = pools(cfg)
    kind = random.choice([k for k in cfg["content"] if k in by_kind] or list(by_kind))
    return item_reminder(random.choice(by_kind[kind]), cfg)


def break_reminder(worked: float) -> tuple[str, str]:
    return (f"☕ Time for a break · {fmt_duration(worked)} nonstop",
            "Stand up, rest your eyes, and drink some water.")


def setup_hint() -> tuple[str, str]:
    return ("👋 dhikr-hooks is on",
            "Choose Quran verses, hadiths, duas or adhkar, your language, and the timing. "
            f"Run this in a terminal:\n{SETUP_COMMAND}")


def _reminder_due(st: dict, cfg: dict, now: float) -> bool:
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

        if _reminder_due(st, cfg, now):
            due.append(next_reminder(st, cfg))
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
        return subprocess.call([sys.executable, str(SETUP_SCRIPT), "setup"])
    cfg = load_config()
    if argv[:1] == ["test"]:
        reminders = [preview_reminder(cfg), break_reminder(65 * 60)]
        print(as_text(reminders))
        if "--notify" in argv:
            for title, body in reminders:
                desktop_notify(title, body, cfg)
        return 0
    if argv[:1] == ["config"]:
        print(f"config file: {CONFIG_FILE} ({'found' if CONFIG_FILE.exists() else 'not found, using defaults'})")
        print(f"content file: {CONTENT_FILE} ({len(load_content())} items)")
        shown = dict(cfg, adhkar=f"{len(cfg['adhkar'])} short adhkar")
        print(json.dumps(shown, indent=2, ensure_ascii=False))
        return 0
    print(__doc__)
    return 0 if argv[:1] in ([], ["-h"], ["--help"], ["help"]) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
