#!/usr/bin/env python3
"""dhikr-hooks installer and setup.

  python3 dhikr_setup.py install   find your agents, install dhikr-hooks into them, then run setup
  python3 dhikr_setup.py setup     choose content, language, timing and breaks; download content

Stdlib only. Network is used here (to install and to download content), never in the hook.
Content: QuranEnc.com (Quran translations) and HadeethEnc.com (hadiths), free with attribution.
"""

from __future__ import annotations

import atexit
import concurrent.futures as futures
import importlib.util
import io
import json
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("dhikr_hooks_engine", HERE / "dhikr_hooks.py")
engine = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(engine)

REPO = os.environ.get("DHIKR_HOOKS_SOURCE", "YahyaZekry/dhikr-hooks")
USER_AGENT = f"dhikr-hooks/{engine.__version__} (+https://github.com/YahyaZekry/dhikr-hooks)"
QURANENC = "https://quranenc.com/api/v1"
HADEETHENC = "https://hadeethenc.com/api/v1"

# Verses chosen as reminders. Only references live here: the text always comes from QuranEnc.
QURAN_REFS = [
    (1, 5), (2, 45), (2, 152), (2, 153), (2, 156), (2, 186), (2, 201), (3, 8), (3, 133), (3, 134), (3, 135),
    (3, 139), (3, 173), (3, 190), (4, 28), (4, 110), (5, 9), (6, 54), (6, 162), (7, 23), (7, 56), (7, 205),
    (8, 2), (9, 51), (10, 62), (11, 115), (12, 87), (13, 28), (14, 7), (14, 41), (15, 49), (15, 99), (16, 97),
    (16, 128), (17, 24), (18, 24), (20, 14), (20, 25), (20, 26), (20, 46), (20, 114), (21, 87), (23, 118),
    (25, 74), (26, 80), (28, 24), (29, 45), (29, 69), (30, 60), (33, 41), (33, 42), (37, 180), (37, 181),
    (37, 182), (39, 10), (39, 53), (40, 44), (40, 60), (41, 30), (42, 36), (47, 7), (49, 10), (50, 16),
    (51, 56), (52, 48), (53, 39), (55, 13), (59, 18), (62, 10), (63, 9), (64, 11), (64, 16), (65, 3), (67, 2),
    (71, 10), (73, 9), (87, 14), (89, 27), (89, 28), (93, 3), (93, 5), (94, 5), (94, 6), (99, 7), (99, 8),
    (110, 3), (112, 1), (112, 2),
]
# HadeethEnc topics (ids are the same in every language)
HADITH_TOPICS = {
    # timeless dhikr, morning/evening, hard times, guidance on dhikr, merits and benefits of dhikr
    "sunnah_adhkar": [302, 301, 307, 299, 278, 300],
    "duas": [313, 279],  # reported supplications, merits of supplication
    # praiseworthy morals, acts and merits of the heart, piety, righteous believers, repentance,
    # purification of souls, merits of good deeds, parents, kinship, speech, knowledge, monotheism
    "hadith": [282, 314, 280, 316, 317, 321, 322, 277, 273, 274, 287, 270, 271],
}
MAX_CHARS = 420  # longer texts are left out, never cut: the text is shown as published

CONTENT_TYPES = [
    ("adhkar", "Short adhkar", "built-in list you can edit · Arabic, transliteration, English"),
    ("sunnah_adhkar", "Adhkar from the Sunnah", "hadiths about dhikr · HadeethEnc.com"),
    ("duas", "Duas from the Sunnah", "supplications of the Prophet ﷺ · HadeethEnc.com"),
    ("quran", "Quran verses", "chosen verses with translation · QuranEnc.com"),
    ("hadith", "Hadiths on character and the heart", "short hadiths · HadeethEnc.com"),
]


# ═══════════════════════════════════════════════════════════════ terminal styling

class Term:
    def __init__(self) -> None:
        self.tty = sys.stdin.isatty() and sys.stdout.isatty()
        self.color = self.tty and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"
        self.truecolor = os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")

    def width(self) -> int:
        return shutil.get_terminal_size((80, 24)).columns

    def rgb(self, r: int, g: int, b: int) -> str:
        if not self.color:
            return ""
        if self.truecolor:
            return f"\033[38;2;{r};{g};{b}m"
        return f"\033[38;5;{16 + 36 * round(r / 255 * 5) + 6 * round(g / 255 * 5) + round(b / 255 * 5)}m"

    def sgr(self, code: str) -> str:
        return f"\033[{code}m" if self.color else ""


T = Term()
EMERALD, TEAL, MINT, GOLD, AMBER, CREAM = (16, 122, 104), (20, 184, 166), (153, 246, 228), (251, 191, 36), (217, 119, 6), (254, 243, 199)
GREY, RED, GREEN = (139, 148, 158), (248, 81, 73), (63, 185, 80)
R = T.sgr("0")
B = T.sgr("1")
DIM = T.sgr("2")


def c(rgb, text: str, bold: bool = False) -> str:
    return f"{B if bold else ''}{T.rgb(*rgb)}{text}{R}"


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient(text: str, a, b) -> str:
    if not T.color:
        return text
    n = max(1, len(text) - 1)
    return "".join(f"{T.rgb(*lerp(a, b, i / n))}{ch}" for i, ch in enumerate(text)) + R


def out(s: str = "", end: str = "\n") -> None:
    sys.stdout.write(s + end)
    sys.stdout.flush()


def hide_cursor() -> None:
    if T.tty:
        out("\033[?25l", end="")


def show_cursor() -> None:
    if T.tty:
        out("\033[?25h", end="")


atexit.register(show_cursor)

BANNER = [
    "██████╗ ██╗  ██╗██╗██╗  ██╗██████╗       ██╗  ██╗ ██████╗  ██████╗ ██╗  ██╗███████╗",
    "██╔══██╗██║  ██║██║██║ ██╔╝██╔══██╗      ██║  ██║██╔═══██╗██╔═══██╗██║ ██╔╝██╔════╝",
    "██║  ██║███████║██║█████╔╝ ██████╔╝█████╗███████║██║   ██║██║   ██║█████╔╝ ███████╗",
    "██║  ██║██╔══██║██║██╔═██╗ ██╔══██╗╚════╝██╔══██║██║   ██║██║   ██║██╔═██╗ ╚════██║",
    "██████╔╝██║  ██║██║██║  ██╗██║  ██║      ██║  ██║╚██████╔╝╚██████╔╝██║  ██╗███████║",
    "╚═════╝ ╚═╝  ╚═╝╚═╝╚═╝  ╚═╝╚═╝  ╚═╝      ╚═╝  ╚═╝ ╚═════╝  ╚═════╝ ╚═╝  ╚═╝╚══════╝",
]


def banner(subtitle: str) -> None:
    out()
    if T.width() >= len(BANNER[0]) + 4:
        for i, line in enumerate(BANNER):
            t = i / (len(BANNER) - 1)
            out("  " + gradient(line, lerp(TEAL, EMERALD, t), lerp(GOLD, AMBER, t)))
            if T.tty:
                time.sleep(0.045)
    else:
        out("  " + gradient("◉ dhikr-hooks", TEAL, GOLD) + R)
    out()
    beads(subtitle)
    out()


def beads(text: str) -> None:
    """A tasbih of 33 beads filling up, then the subtitle typed out."""
    n = 33
    if T.tty:
        hide_cursor()
        for k in range(n + 1):
            row = "".join(c(GOLD, "●") if i < k else c(GREY, "∙") for i in range(n))
            out("\r  " + row, end="")
            time.sleep(0.012)
        out("\r\033[K", end="")
        for i in range(len(text) + 1):
            out("\r  " + c(MINT, text[:i]), end="")
            time.sleep(0.008)
        out()
        show_cursor()
    else:
        out("  " + text)


def section(n: int, total: int, title: str) -> None:
    out()
    out(f"  {c(GOLD, f'{n}/{total}', True)}  {c(CREAM, title, True)}")
    out("  " + c(EMERALD, "─" * min(60, T.width() - 4)))


def ok(text: str) -> None:
    out(f"  {c(GREEN, '✓', True)} {text}")


def warn(text: str) -> None:
    out(f"  {c(GOLD, '!', True)} {text}")


def fail(text: str) -> None:
    out(f"  {c(RED, '✗', True)} {text}")


def note(text: str) -> None:
    out(f"    {c(GREY, text)}")


class Spinner:
    FRAMES = ["◜", "◠", "◝", "◞", "◡", "◟"]

    def __init__(self, text: str) -> None:
        self.text, self._stop, self._t = text, threading.Event(), None

    def __enter__(self):
        if T.tty:
            hide_cursor()
            self._t = threading.Thread(target=self._run, daemon=True)
            self._t.start()
        return self

    def _run(self) -> None:
        i = 0
        while not self._stop.is_set():
            out(f"\r  {c(TEAL, self.FRAMES[i % len(self.FRAMES)], True)} {self.text}\033[K", end="")
            i += 1
            time.sleep(0.09)

    def update(self, text: str) -> None:
        self.text = text

    def __exit__(self, *exc):
        self._stop.set()
        if self._t:
            self._t.join()
            out("\r\033[K", end="")
            show_cursor()
        return False


def progress(label: str, done: int, total: int) -> None:
    if not T.tty:
        return
    width = 28
    filled = round(width * done / max(1, total))
    bar = "".join(T.rgb(*lerp(TEAL, GOLD, i / width)) + "━" for i in range(filled)) + R + c(GREY, "━" * (width - filled))
    out(f"\r  {bar} {c(CREAM, f'{done}/{total}')} {c(GREY, label)}\033[K", end="")


def dwidth(s: str) -> int:
    """Columns a string takes in a terminal: combining marks take none, wide characters two."""
    w = 0
    for ch in s:
        if unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Me", "Cf"):
            continue
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


def wrap(text: str, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split(" "):
        candidate = f"{cur} {word}" if cur else word
        if dwidth(candidate) <= width or not cur:
            cur = candidate
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines


def card(title: str, body: str) -> None:
    """The reminder with a gold bar on its left. No right border: Arabic text has no reliable width."""
    inner = min(76, T.width() - 6)
    out("  " + c(GOLD, "┃") + " " + c(CREAM, title, True))
    out("  " + c(GOLD, "┃"))
    for raw in body.split("\n"):
        for line in wrap(raw, inner):
            style = GREY if raw.startswith("— ") else None
            out("  " + c(GOLD, "┃") + " " + (c(style, line) if style else line))


# ═══════════════════════════════════════════════════════════════ input

class Cancelled(Exception):
    pass


def _getkey() -> str:
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = os.read(fd, 1).decode(errors="ignore")
        if ch == "\x1b":
            seq = os.read(fd, 2).decode(errors="ignore")
            return {"[A": "up", "[B": "down", "[C": "right", "[D": "left"}.get(seq, "esc")
        return {"\r": "enter", "\n": "enter", " ": "space", "\x03": "ctrl-c", "\x7f": "backspace", "\x04": "ctrl-c"}.get(ch, ch)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _plain_input(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        raise Cancelled from None


def ask_text(prompt: str, default: str = "") -> str:
    shown = f"  {c(TEAL, '›', True)} {prompt}" + (f" {c(GREY, f'[{default}]')}" if default else "") + " "
    answer = _plain_input(shown).strip()
    return answer or default


def ask_number(prompt: str, default: int, minimum: int = 0) -> int:
    while True:
        answer = ask_text(prompt, str(default))
        if answer.isdigit() and int(answer) >= minimum:
            return int(answer)
        warn(f"Please type a whole number, {minimum} or more.")


def select(prompt: str, options: list[tuple[str, str]], default=0, multi: bool = False,
           preselected: set | None = None, searchable: bool = False):
    """Arrow-key menu. options: (label, hint). Returns an index, or a list of indexes when multi."""
    chosen = set(preselected or ())
    if not T.tty:
        return _select_plain(prompt, options, default, multi, chosen)

    cursor, query, top = default, "", 0
    rows = min(len(options), 12)
    hint = ("↑↓ move · space select · enter confirm" if multi else "↑↓ move · enter choose") + \
           (" · type to search" if searchable else "")
    out(f"  {c(TEAL, '?', True)} {c(CREAM, prompt, True)}  {c(GREY, hint)}")
    hide_cursor()
    drawn = 0
    try:
        while True:
            visible = [i for i, (label, h) in enumerate(options)
                       if not query or query.lower() in (label + " " + h).lower()]
            if cursor not in visible:
                cursor = visible[0] if visible else -1
            pos = visible.index(cursor) if cursor in visible else 0
            top = min(max(top, pos - rows + 1), pos) if visible else 0
            top = max(0, min(top, max(0, len(visible) - rows)))
            lines = []
            if searchable:
                lines.append(f"    {c(GREY, 'search:')} {c(CREAM, query)}{c(TEAL, '▏')}")
            for i in visible[top:top + rows]:
                label, h = options[i]
                here = i == cursor
                mark = (c(GOLD, "◉") if i in chosen else c(GREY, "○")) if multi else (c(GOLD, "●") if here else c(GREY, "○"))
                pointer = c(TEAL, "❯", True) if here else " "
                text = c(CREAM, label, True) if here else label
                lines.append(f"  {pointer} {mark} {text}  {c(GREY, h)}" if h else f"  {pointer} {mark} {text}")
            if not visible:
                lines.append(f"    {c(GREY, 'no match')}")
            more = len(visible) - (top + rows)
            lines.append(f"    {c(GREY, f'… {more} more')}" if more > 0 else "")
            if drawn:
                out(f"\033[{drawn}F", end="")
            for line in lines:
                out("\033[K" + line)
            out("\033[J", end="")
            drawn = len(lines)

            key = _getkey()
            if key == "ctrl-c":
                raise Cancelled
            if key in ("up", "k") and not (searchable and key == "k") and visible:
                cursor = visible[(pos - 1) % len(visible)]
            elif key in ("down", "j") and not (searchable and key == "j") and visible:
                cursor = visible[(pos + 1) % len(visible)]
            elif key == "space" and multi and cursor >= 0:
                chosen ^= {cursor}
            elif key == "enter" and cursor >= 0:
                if multi and not chosen:
                    chosen = {cursor}
                break
            elif searchable and key == "backspace":
                query = query[:-1]
            elif searchable and len(key) == 1 and key.isprintable():
                query += key
    finally:
        show_cursor()
    out(f"\033[{drawn}F\033[J", end="")
    picked = sorted(chosen) if multi else cursor
    summary = ", ".join(options[i][0] for i in picked) if multi else options[picked][0]
    out(f"    {c(GREEN, '✓')} {c(MINT, summary)}")
    return picked


def _select_plain(prompt, options, default, multi, chosen):
    out(f"  {prompt}")
    for i, (label, h) in enumerate(options, 1):
        mark = ("[x] " if (i - 1) in chosen else "[ ] ") if multi else ""
        out(f"    {i:>2}. {mark}{label}" + (f"  ({h})" if h else ""))
    while True:
        if multi:
            ans = _plain_input(f"  Numbers separated by spaces [{' '.join(str(i + 1) for i in sorted(chosen)) or default + 1}]: ").strip()
            if not ans:
                return sorted(chosen) or [default]
            parts = ans.replace(",", " ").split()
            if all(p.isdigit() and 1 <= int(p) <= len(options) for p in parts):
                return sorted({int(p) - 1 for p in parts})
        else:
            ans = _plain_input(f"  Choose a number [{default + 1}]: ").strip()
            if not ans:
                return default
            if ans.isdigit() and 1 <= int(ans) <= len(options):
                return int(ans) - 1
        out(f"  Please type a number from 1 to {len(options)}.")


def confirm(prompt: str, default: bool = True) -> bool:
    return select(prompt, [("Yes", ""), ("No", "")], 0 if default else 1) == 0


# ═══════════════════════════════════════════════════════════════ network

def http_get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"could not download {url}: {last}")


def http_json(url: str):
    return json.loads(http_get(url).decode("utf-8"))


# English names for languages that have hadiths but no Quran translation (QuranEnc titles give the rest)
EN_NAMES = {"ru": "Russian", "it": "Italian", "ms": "Malay", "my": "Burmese", "ne": "Nepali", "prs": "Dari",
            "hu": "Hungarian", "cs": "Czech", "mg": "Malagasy", "wo": "Wolof", "bg": "Bulgarian", "el": "Greek",
            "uk": "Ukrainian", "bm": "Bambara", "mr": "Marathi", "da": "Danish", "yao": "Yao", "kmr": "Kurmanji",
            "ceb": "Cebuano", "mdh": "Maguindanao", "ar": "Arabic", "en": "English", "ur": "Urdu", "fa": "Persian", "tr": "Turkish", "id": "Indonesian",
            "fr": "French", "es": "Spanish", "de": "German", "pt": "Portuguese", "zh": "Chinese", "bn": "Bengali",
            "hi": "Hindi", "ja": "Japanese", "sw": "Swahili", "ha": "Hausa", "so": "Somali", "ps": "Pashto"}


def available_languages() -> list[dict]:
    """Languages with their native names, and whether Quran and hadith content exist in them."""
    hadith = {l["code"]: l.get("native") or l["code"] for l in http_json(f"{HADEETHENC}/languages")}
    translations = http_json(f"{QURANENC}/translations/list")["translations"]
    quran: dict[str, list] = {}
    for t in translations:
        quran.setdefault(t["language_iso_code"], []).append(t)
    langs = []
    for code in sorted(set(hadith) | set(quran) | {"ar"}):
        english = EN_NAMES.get(code) or _quran_language_name(quran.get(code, [{}])[0]) or code
        name = hadith.get(code) or english
        langs.append({"code": code, "name": name, "english": english, "hadith": code in hadith,
                      "quran": code == "ar" or code in quran, "translations": quran.get(code, [])})
    order = {"ar": 0, "en": 1}
    langs.sort(key=lambda l: (order.get(l["code"], 2), l["name"].lower()))
    return langs


def _quran_language_name(t: dict) -> str:
    title = t.get("title", "")
    return title.split(" Translation")[0].split(" - ")[0].strip() if title else ""


def pick_translation(translations: list[dict]) -> dict:
    preferred = ["english_saheeh"]
    for key in preferred:
        for t in translations:
            if t["key"] == key:
                return t
    return translations[0]


def build_quran(lang: dict, report) -> list[dict]:
    if lang["code"] == "ar":
        translation, key = None, "english_saheeh"
    else:
        translation = pick_translation(lang["translations"])
        key = translation["key"]
    names = {}
    for iso in (lang["code"], "en"):
        try:
            names = http_json(f"{QURANENC}/translations/sowar_names?iso_code={iso}")
            if names:
                break
        except Exception:
            continue

    def one(ref):
        s, a = ref
        r = http_json(f"{QURANENC}/translation/aya/{key}/{s}/{a}?without_footnotes_symbols=1")["result"]
        return s, a, r

    items, done = [], 0
    with futures.ThreadPoolExecutor(8) as pool:
        for s, a, r in pool.map(one, QURAN_REFS):
            done += 1
            report("Quran verses", done, len(QURAN_REFS))
            text = None if translation is None else (r.get("translation") or "").strip()
            if text is not None and (not text or len(text) > MAX_CHARS):
                continue
            ref = f"{names.get(str(s), '')} {s}:{a}".strip()
            source = f"{ref} · Source: QuranEnc.com" + (f", {translation['title']}, v{translation['version']}" if translation else "")
            items.append({"type": "quran", "arabic": r.get("arabic_text", "").strip(), "text": text, "source": source})
    return items


def _hadith_db(code: str, report) -> sqlite3.Connection:
    report("Hadiths (download)", 0, 1)
    data = http_get(f"https://hadeethenc.com/{code}/browse/download/{code}/sqlite", timeout=180)
    report("Hadiths (download)", 1, 1)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name = next(n for n in z.namelist() if n.endswith((".sqlite", ".db")))
        tmp = Path(tempfile.mkdtemp()) / "hadeeths.sqlite"
        tmp.write_bytes(z.read(name))
    return sqlite3.connect(tmp)


def build_hadiths(code: str, types: list[str], report) -> list[dict]:
    db = _hadith_db(code, report)
    children: dict[int, list[int]] = {}
    for cid, parent in db.execute("SELECT id, parent_id FROM categories"):
        children.setdefault(int(parent or 0), []).append(int(cid))

    def subtree(roots):
        seen, stack = set(), list(roots)
        while stack:
            cid = stack.pop()
            if cid not in seen:
                seen.add(cid)
                stack.extend(children.get(cid, []))
        return seen

    cols = {row[1] for row in db.execute("PRAGMA table_info(hadeeths)")}
    ar_col = "h.hadeeth_ar" if "hadeeth_ar" in cols else "NULL"  # the Arabic database has no separate column
    items, used = [], set()
    for kind in ["sunnah_adhkar", "duas", "hadith"]:
        if kind not in types:
            continue
        cats = subtree(HADITH_TOPICS[kind])
        marks = ",".join("?" * len(cats))
        rows = db.execute(
            f"SELECT DISTINCT h.id, h.hadeeth, {ar_col}, h.grade, h.attribution FROM hadeeths h "
            f"JOIN category_hadeeth ch ON ch.hadeeth_id = h.id WHERE ch.category_id IN ({marks})", sorted(cats))
        for hid, text, arabic, grade, attribution in rows:
            text, arabic = (text or "").strip(), (arabic or "").strip()
            if hid in used or not text or len(text) > MAX_CHARS or len(arabic) > MAX_CHARS:
                continue
            used.add(hid)
            # credit wording requested by the HadeethEnc team: "Source: HadeethEnc.com" + link to the hadith
            link = f"https://hadeethenc.com/{code}/browse/hadith/{hid}"
            source = " · ".join(p for p in [(grade or "").strip(), (attribution or "").strip(),
                                            "Source: HadeethEnc.com", link] if p)
            items.append({"type": kind, "arabic": arabic if code != "ar" else "", "text": text, "source": source})
    db.close()
    return items


def download_content(lang: dict, types: list[str]) -> dict:
    """Fetch the selected content in one language and save it where the hook reads it."""
    items: list[dict] = []
    state = {"label": "", "done": 0, "total": 1}

    def report(label, done, total):
        state.update(label=label, done=done, total=total)
        progress(label, done, total)

    if "quran" in types and lang["quran"]:
        items += build_quran(lang, report)
        if T.tty:
            out("\r\033[K", end="")
        ok(f"Quran verses: {sum(1 for i in items if i['type'] == 'quran')}")
    hadith_types = [t for t in ("sunnah_adhkar", "duas", "hadith") if t in types]
    if hadith_types and lang["hadith"]:
        got = build_hadiths(lang["code"], hadith_types, report)
        items += got
        if T.tty:
            out("\r\033[K", end="")
        for t in hadith_types:
            ok(f"{dict((k, l) for k, l, _ in CONTENT_TYPES)[t]}: {sum(1 for i in got if i['type'] == t)}")
    content = {"language": lang["code"], "fetched": int(time.time()), "items": items}
    engine.CONTENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = engine.CONTENT_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(content, ensure_ascii=False))
    tmp.replace(engine.CONTENT_FILE)
    return content


# ═══════════════════════════════════════════════════════════════ short adhkar editor

def edit_adhkar(adhkar: list[dict]) -> list[dict]:
    adhkar = [dict(d) for d in adhkar]
    while True:
        out()
        for i, d in enumerate(adhkar, 1):
            out(f"    {c(GOLD, f'{i:>2}.')} {d.get('arabic') or d.get('transliteration') or d.get('meaning')}")
            if d.get("meaning"):
                note(f"    “{d['meaning']}”")
        out()
        note("Enter = keep this list · a = add · e 3 = edit number 3 · r 2 5 = remove 2 and 5 · reset = built-in list")
        cmd = ask_text("What would you like to do?").split()
        if not cmd:
            return adhkar
        op, args = cmd[0].lower(), cmd[1:]
        if op == "a":
            new = {"arabic": ask_text("Arabic"), "transliteration": ask_text("Transliteration"),
                   "meaning": ask_text("English meaning")}
            if any(new.values()):
                adhkar.append(new)
        elif op == "e" and len(args) == 1 and args[0].isdigit() and 1 <= int(args[0]) <= len(adhkar):
            d = adhkar[int(args[0]) - 1]
            for key, label in (("arabic", "Arabic"), ("transliteration", "Transliteration"), ("meaning", "English meaning")):
                d[key] = ask_text(label, d.get(key, ""))
        elif op == "r" and args and all(a.isdigit() and 1 <= int(a) <= len(adhkar) for a in args):
            drop = {int(a) - 1 for a in args}
            if len(drop) >= len(adhkar):
                warn("At least one dhikr has to stay.")
            else:
                adhkar = [d for i, d in enumerate(adhkar) if i not in drop]
        elif op == "reset":
            adhkar = [dict(d) for d in engine.DEFAULT_ADHKAR]
        else:
            warn("I didn't understand that.")


# ═══════════════════════════════════════════════════════════════ setup flow

def run_setup(step0: int = 0, total_extra: int = 0) -> int:
    cfg = engine.load_config()
    total = 5 + total_extra
    n = step0

    # 1. content mix
    n += 1
    section(n, total, "What would you like to be reminded with?")
    note("Pick one or mix several. Each reminder picks the next kind in turn.")
    pre = {i for i, (k, _, _) in enumerate(CONTENT_TYPES) if k in cfg["content"]}
    picked = select("Content", [(label, hint) for _, label, hint in CONTENT_TYPES], 0, multi=True, preselected=pre)
    types = [CONTENT_TYPES[i][0] for i in picked]

    # 2. language
    n += 1
    section(n, total, "Language")
    lang = None
    if any(t != "adhkar" for t in types):
        with Spinner("Loading the languages from QuranEnc and HadeethEnc…"):
            try:
                langs = available_languages()
            except Exception as exc:
                langs = None
                err = exc
        if langs is None:
            fail(f"Couldn't reach the content servers ({err}).")
            note("Continuing with the short adhkar only. Run setup again when you're online.")
            types = ["adhkar"]
        else:
            opts = []
            for l in langs:
                missing = [] if l["quran"] else ["no Quran"]
                missing += [] if l["hadith"] else ["no hadith"]
                english = "" if l["english"].lower() == l["name"].lower() else f"{l['english']} · "
                opts.append((l["name"], f"{english}{l['code']}" + (f" · {', '.join(missing)}" if missing else "")))
            current = next((i for i, l in enumerate(langs) if l["code"] == cfg["language"]), 1)
            lang = langs[select("Translation language", opts, current, searchable=True)]
            dropped = [t for t in types if (t == "quran" and not lang["quran"]) or
                       (t in ("sunnah_adhkar", "duas", "hadith") and not lang["hadith"])]
            if dropped:
                warn(f"{lang['name']} doesn't have: {', '.join(t for t in dropped)}. Those are skipped.")
                types = [t for t in types if t not in dropped] or ["adhkar"]
    else:
        note("The short adhkar come in Arabic, transliteration and English.")
    cfg["content"] = types
    cfg["language"] = lang["code"] if lang else cfg["language"]

    # 3. display
    n += 1
    section(n, total, "How should each reminder look?")
    tname = (lang["name"] if lang else "English") if (not lang or lang["code"] != "ar") else "Arabic"
    if lang and lang["code"] == "ar":
        cfg["display"] = "arabic"
        ok("Arabic")
    else:
        modes = [("all", f"Arabic + {tname}", "with transliteration for the short adhkar"),
                 ("both", f"Arabic + {tname}", ""),
                 ("translation", f"{tname} only", ""),
                 ("arabic", "Arabic only", "")]
        cur = next((i for i, m in enumerate(modes) if m[0] == cfg["display"]), 0)
        cfg["display"] = modes[select("Display", [(m[1], m[2]) for m in modes], cur)][0]

    if "adhkar" in types and confirm("Would you like to edit the short adhkar list?", default=False):
        cfg["adhkar"] = edit_adhkar(cfg["adhkar"])

    # 4. timing
    n += 1
    section(n, total, "When should a reminder appear?")
    when = select("Timing", [("Every few agent replies", ""),
                             ("Every few minutes", "it shows with your next reply after that time")],
                  0 if cfg["trigger"] == "replies" else 1)
    if when == 0:
        cfg["trigger"] = "replies"
        cfg["remind_every_replies"] = ask_number("Every how many replies?", int(cfg["remind_every_replies"]) or 10, 1)
    else:
        cfg["trigger"] = "minutes"
        cfg["remind_every_minutes"] = ask_number("Every how many minutes?", int(cfg["remind_every_minutes"]) or 30, 1)

    # 5. breaks
    n += 1
    section(n, total, "Breaks")
    cfg["break_after_minutes"] = ask_number("Remind you to rest after how many minutes of nonstop work? (0 = never)",
                                            int(cfg["break_after_minutes"]))

    # download + save
    if lang and any(t != "adhkar" for t in types):
        out()
        out(f"  {c(CREAM, 'Downloading content', True)} {c(GREY, '(only now; the hook itself never goes online)')}")
        try:
            content = download_content(lang, types)
            if not content["items"]:
                warn("Nothing could be downloaded. Using the short adhkar for now.")
        except Exception as exc:
            fail(f"Download failed: {exc}")
            note("Your other choices are saved. Run setup again to retry the download.")
    engine.save_config(cfg)

    out()
    ok(f"Saved to {engine.CONFIG_FILE}")
    out()
    cfg = engine.load_config()
    sample = engine.preview_reminder(cfg)
    if sample:
        out(f"  {c(GREY, 'A reminder will look like this:')}")
        card(*sample)
    return 0


# ═══════════════════════════════════════════════════════════════ install flow

AGENTS = [
    # prepare: failures ignored (already added / nothing to refresh); install: if it says "already",
    # the update commands run instead.
    {"id": "claude", "name": "Claude Code", "bin": "claude",
     "prepare": [["claude", "plugin", "marketplace", "add", "{repo}"],
                 ["claude", "plugin", "marketplace", "update", "dhikr-hooks"]],
     "install": ["claude", "plugin", "install", "dhikr-hooks@dhikr-hooks"],
     "update": [["claude", "plugin", "update", "dhikr-hooks@dhikr-hooks"]],
     "copy": "~/.claude/plugins/cache/dhikr-hooks/dhikr-hooks/{version}/dhikr_hooks.py",
     "after": "Restart Claude Code."},
    {"id": "codex", "name": "Codex", "bin": "codex",
     "prepare": [["codex", "plugin", "marketplace", "add", "{repo}"],
                 ["codex", "plugin", "marketplace", "upgrade", "dhikr-hooks"]],
     "install": ["codex", "plugin", "add", "dhikr-hooks@dhikr-hooks"],
     "update": [["codex", "plugin", "add", "dhikr-hooks@dhikr-hooks"]],
     "copy": "~/.codex/plugins/cache/dhikr-hooks/dhikr-hooks/{version}/dhikr_hooks.py",
     "after": "Approve the hook once: /hooks in Codex, or Settings → Hooks in the ChatGPT app."},
    {"id": "hermes", "name": "Hermes Agent", "bin": "hermes",
     "prepare": [],
     "install": ["hermes", "plugins", "install", "{repo}", "--enable", "--yes-deps"],
     "update": [["hermes", "plugins", "update", "dhikr-hooks"], ["hermes", "plugins", "enable", "dhikr-hooks"]],
     "copy": "~/.hermes/plugins/dhikr-hooks/dhikr_hooks.py",
     "after": "Restart Hermes."},
]


def _version(binary: str) -> str:
    try:
        r = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=15,
                           stdin=subprocess.DEVNULL)  # some CLIs read stdin and would eat the user's keys
        first = (r.stdout or r.stderr).strip().splitlines()
        return re.sub(r"\s+", " ", first[0])[:40] if first else ""
    except Exception:
        return ""


def _run(cmd: list[str]) -> tuple[bool, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    except Exception as exc:
        return False, str(exc)
    text = (r.stdout + "\n" + r.stderr).strip()
    return r.returncode == 0, text


def _installed_version(agent: dict) -> str | None:
    """The engine version of the installed copy, or None when it can't be found."""
    version = engine.__version__
    path = Path(os.path.expanduser(agent["copy"].replace("{version}", version)))
    if not path.exists():
        return None
    m = re.search(r'__version__ = "([^"]+)"', path.read_text(errors="ignore"))
    return m.group(1) if m else None


def install_into(agent: dict) -> tuple[bool, str]:
    fill = lambda cmd: [part.replace("{repo}", REPO) for part in cmd]  # noqa: E731
    for cmd in agent["prepare"]:
        _run(fill(cmd))
    good, text = _run(fill(agent["install"]))
    verb = "installed"
    if not good and re.search(r"already|exists", text, re.I):
        verb = "updated"
        for cmd in agent["update"]:
            good, text = _run(fill(cmd))
            if not good and "enable" not in cmd:
                return False, text
        good = True
    if not good:
        return False, text
    if os.environ.get("DHIKR_HOOKS_SKIP_VERIFY"):  # demo recordings with stand-in agents
        return True, verb
    got = _installed_version(agent)
    if got != engine.__version__:
        return False, (f"the agent still has an older copy ({got or 'not found'}); "
                       f"expected {engine.__version__}. Try again in a few minutes.")
    return True, f"{verb} · v{got}"


def setup_command() -> str:
    """How to run setup later: from an installed copy if there is one, else the one-line installer."""
    home = Path.home()
    candidates = [home / ".hermes/plugins/dhikr-hooks/dhikr_setup.py"]
    for base in (home / ".claude/plugins/cache/dhikr-hooks/dhikr-hooks", home / ".codex/plugins/cache/dhikr-hooks/dhikr-hooks"):
        if base.is_dir():
            versions = sorted(base.iterdir(), key=lambda p: [int(x) if x.isdigit() else 0 for x in p.name.split(".")])
            candidates += [v / "dhikr_setup.py" for v in reversed(versions)]
    for path in candidates:
        if path.exists():
            return f'python3 "{path}" setup'
    return f"curl -fsSL https://raw.githubusercontent.com/{REPO}/main/install.sh | bash -s -- setup"


def run_install() -> int:
    banner("A gentle reminder to remember Allah, and to rest, while you code.")
    total = 6
    section(1, total, "Your AI agents")
    found = []
    with Spinner("Looking for agents on this computer…"):
        for a in AGENTS:
            path = shutil.which(a["bin"])
            if path:
                found.append(dict(a, version=_version(a["bin"])))
    for a in AGENTS:
        f = next((x for x in found if x["id"] == a["id"]), None)
        if f:
            ok(f"{a['name']}  {c(GREY, f['version'])}")
        else:
            out(f"  {c(GREY, '·')} {c(GREY, a['name'] + '  not found')}")
    if not found:
        warn("No supported agent found. You can still set up the reminders now and install the plugin later.")
        chosen = []
    else:
        idx = select("Install dhikr-hooks into", [(a["name"], a["version"]) for a in found], 0, multi=True,
                     preselected=set(range(len(found))))
        chosen = [found[i] for i in idx]

    results = []
    for a in chosen:
        with Spinner(f"Installing into {a['name']}…"):
            good, text = install_into(a)
        results.append((a, good))
        if good:
            ok(f"{a['name']}: {text}")
        else:
            fail(f"{a['name']}: failed")
            for line in text.strip().splitlines()[-4:]:
                note(line[:110])

    if T.tty:
        out()
        note("Now let's make it yours.")
    run_setup(step0=1, total_extra=1)

    out()
    out("  " + gradient("━" * min(60, T.width() - 4), TEAL, GOLD))
    out(f"  {c(CREAM, 'All done. May Allah accept it from you.', True)}")
    for a, good in results:
        if good:
            note(f"{a['name']}: {a['after']}")
    note("Change your choices any time:")
    out(f"      {c(MINT, setup_command())}")
    out()
    return 0


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "install"
    try:
        if cmd == "install":
            return run_install()
        if cmd == "setup":
            banner("Setup")
            return run_setup()
    except (Cancelled, KeyboardInterrupt):
        show_cursor()
        out()
        warn("Cancelled. Nothing more was changed.")
        return 1
    out(__doc__)
    return 0 if cmd in ("-h", "--help", "help") else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
