---
name: dhikr-hooks
description: Use when installing, configuring or debugging dhikr-hooks. Covers all agents.
---

# dhikr-hooks

dhikr-hooks shows Islamic reminders (short adhkar, adhkar and duas from the
Sunnah, Quran verses, hadiths) and break reminders to the user while they work
with an AI coding agent. It is a hook, so the model never sees the reminders.
Keep it that way: never move reminder text into prompts, context, skills or
system messages that the model reads.

Repo: https://github.com/YahyaZekry/dhikr-hooks

## Files

| File | Role |
| --- | --- |
| `dhikr_hooks.py` | The engine and the hook. Stdlib only, never goes online, reads local content. |
| `dhikr_setup.py` | The installer and setup TUI. Finds agents, installs, asks the questions, downloads content. Stdlib only. |
| `install.sh` | One-line bootstrap: downloads the two scripts to a temp dir and runs `dhikr_setup.py install` (or `setup`) with `/dev/tty` as input. |
| `.claude-plugin/`, `hooks/hooks.json` | Claude Code plugin; Codex reads the same files. |
| `plugin.yaml`, `__init__.py` | Hermes native plugin (`post_llm_call` hook, returns None, sends desktop notifications). |

## How it works

- Every agent reply calls `on_reply()`. It counts replies and tracks how long
  the user has worked without a pause, using a state file under a file lock.
- When a reminder is due (`trigger` = `replies` or `minutes`), `next_reminder()`
  takes the next kind in turn from `content`, then the next item of that kind
  in a shuffled order without repeats.
- Short adhkar come from the config's `adhkar` or `DEFAULT_ADHKAR`. Every other
  kind comes from `~/.local/share/dhikr-hooks/content.json`, which only
  `dhikr_setup.py` writes. If that file is missing, the hook falls back to the
  short adhkar.
- After `break_after_minutes` of nonstop work it returns a break reminder,
  repeated every `break_repeat_minutes`. A pause longer than
  `idle_reset_minutes` restarts the work timer.
- On the very first reply, if there is no config file, it shows a one-time
  tip with the exact `setup` command for that install.

## Content sources and rules

- Quran: QuranEnc.com API, per verse, with `without_footnotes_symbols=1`
  (that endpoint supports it, the surah endpoint doesn't). The verses are the
  references in `QURAN_REFS`. The text always comes from the API; never type
  a verse or a hadith from memory.
- Hadiths: the HadeethEnc.com SQLite download for the chosen language,
  filtered by the topic ids in `HADITH_TOPICS` (ids are the same in every
  language). The Arabic database has no `hadeeth_ar` column.
- Show texts exactly as published. Texts longer than `MAX_CHARS` are left out,
  never cut.
- Every item carries its source line, in the wording the IslamHouse team
  asked for: `<surah> <s:a> · Source: QuranEnc.com, <translation title>, v<version>`
  or `<grade> · <attribution> · Source: HadeethEnc.com · https://hadeethenc.com/<lang>/browse/hadith/<id>`.
  Keep it. Their conditions (exact text, source shown, free for users,
  latest version, report errors to admin@islamhouse.com) are in CONTRIBUTING.md.
- Hisn al-Muslim (adhkar book) is not used yet: it only exists as book files.
  Add it when its structured data appears on dev.islamiccontent.org, with the
  credit "Hisn al-Muslim, Said ibn Ali ibn Wahf Al-Qahtani. Source: IslamHouse.com"
  and the book's link. Showing only the dhikr words without the narrator is
  allowed, as long as the words are unchanged.
- Send a real User-Agent; Python's default is refused with 403.
- Languages: `available_languages()` merges HadeethEnc's 72 and QuranEnc's 58
  (77 in total). Kinds a language doesn't have are skipped during setup.

## Install

```
curl -fsSL https://raw.githubusercontent.com/YahyaZekry/dhikr-hooks/main/install.sh | bash
```

The installer needs a real terminal; an agent should not try to drive it. To
install for the user from an agent, use the plugin commands instead:

```
claude plugin marketplace add YahyaZekry/dhikr-hooks && claude plugin install dhikr-hooks@dhikr-hooks
codex plugin marketplace add YahyaZekry/dhikr-hooks && codex plugin add dhikr-hooks@dhikr-hooks
hermes plugins install YahyaZekry/dhikr-hooks --enable
```

After installing:

- Codex: the user must approve the hook once, with `/hooks` in the CLI or
  Settings > Hooks in the desktop app. Codex skips hooks it has not reviewed.
- Claude Code and Hermes: restart them.
- The installed copies live in
  `~/.claude/plugins/cache/dhikr-hooks/dhikr-hooks/<version>/`,
  `~/.codex/plugins/cache/dhikr-hooks/dhikr-hooks/<version>/` and
  `~/.hermes/plugins/dhikr-hooks/`. All read the same config and content, so
  setup once covers every agent.

## Update

```
claude plugin marketplace update dhikr-hooks && claude plugin update dhikr-hooks@dhikr-hooks
codex plugin marketplace upgrade dhikr-hooks && codex plugin add dhikr-hooks@dhikr-hooks
hermes plugins update dhikr-hooks
```

Running the installer again does the same: it updates where already
installed. After an update, Codex asks the user to approve the hook again in
`/hooks`, and Claude Code and Hermes need a restart.

## Configure

The user's way: `python3 <installed copy>/dhikr_setup.py setup`, or the
installer with `| bash -s -- setup`. To configure on the user's behalf, ask
them the same questions and write `~/.config/dhikr-hooks/config.json`:

```json
{"content": ["adhkar", "quran", "duas"], "language": "ur", "display": "both",
 "trigger": "minutes", "remind_every_minutes": 30}
```

- `content`: any of `adhkar`, `sunnah_adhkar`, `duas`, `quran`, `hadith`.
- `display`: `"all"`, `"both"`, `"translation"` or `"arabic"`.
- After changing `content` or `language`, the content must be downloaded
  again. Run setup, or call `download_content()` in `dhikr_setup.py`.
- Omit `adhkar` (or set it to null) to use the built-in short adhkar.
- Unknown keys are ignored. All keys and defaults are in `DEFAULT_CONFIG`.
- Reminders can only appear when the agent replies. With `"minutes"`, the
  reminder comes with the first reply after the time has passed.
- `python3 dhikr_hooks.py config` prints the settings and the content count.
- `DHIKR_HOOKS_CONFIG`, `DHIKR_HOOKS_CONTENT` and `DHIKR_HOOKS_HOME` override
  the config file, the content file and the state directory. Use them in
  tests. They do not reach the Hermes plugin, which runs in the gateway
  process: test Hermes with the real files and clean up afterwards.

## Troubleshooting

- "I see no reminder": it only appears every N replies (default 10), or
  every N minutes with the next reply, or after 60 minutes of work. Run
  `python3 dhikr_hooks.py test --notify` to see one at once.
- Only short adhkar appear although other kinds were chosen: the content file
  is missing or empty. `dhikr_hooks.py config` shows the item count. Run
  setup again while online.
- Codex shows nothing: the hook is probably not approved yet. See `/hooks`.
- A desktop notification flashes and disappears: check that the code still
  passes `-u critical` to `notify-send`.
- No notification on Linux at all: run `notify-send test`. If that shows
  nothing, the desktop's notification daemon or Do Not Disturb is the cause.
- An update did not take effect: the version in `.claude-plugin/plugin.json`
  and `plugin.yaml` was not bumped, so the agents kept the old copy.
- To test the hook by hand: `python3 dhikr_hooks.py hook stop < /dev/null`.
  With a temporary config that sets `"remind_every_replies": 1`, it prints a
  `systemMessage`.
- To test setup without a terminal, feed the answers on stdin from a file:
  without a TTY every menu becomes a numbered prompt.

## Rules for changes

- Reminders must stay visible to the user only. Never add reminder text to
  model context.
- The hook must never break the agent or go online. Catch errors, print
  `{}`, and exit 0.
- Both scripts use the standard library only. Keep the hook logic in
  `dhikr_hooks.py`; network and terminal UI belong in `dhikr_setup.py`.
- Never type Quran or hadith text yourself. Add Quran verses only as
  references in `QURAN_REFS`, and check the fetched text fits as a reminder.
- Add a short dhikr only together with its correct Arabic text,
  transliteration and meaning.
- Bump the version in `.claude-plugin/plugin.json`, `plugin.yaml` and
  `__version__` in `dhikr_hooks.py` together, on every release.
- Don't write a command that pipes echo output into an interpreter in any
  file, docs included. Hermes' install scanner flags it and blocks the
  install. Check with `hermes plugins validate .` before pushing.
- The installer's look (colors, menus, preview) is tested in a pseudo-terminal;
  draw no right border around Arabic text, its width isn't reliable.
