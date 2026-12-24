---
name: dhikr-hooks
description: Use when installing, configuring or debugging dhikr-hooks. Covers all agents.
---

# dhikr-hooks

dhikr-hooks shows dhikr and break reminders to the user while they work with
an AI coding agent. It is a hook, so the model never sees the reminders.
Keep it that way: never move reminder text into prompts, context, skills or
system messages that the model reads.

Repo: https://github.com/YahyaZekry/dhikr-hooks

## How it works

- `dhikr_hooks.py` is the whole engine: stdlib only, no dependencies.
- Every agent reply calls `on_reply()`. It counts replies and tracks how long
  the user has worked without a pause, using a state file under a file lock.
- With `trigger: "replies"` it returns the next dhikr every
  `remind_every_replies` replies; with `trigger: "minutes"`, with the first
  reply after `remind_every_minutes`. The list is the config's `adhkar`, or
  `DEFAULT_ADHKAR` when unset. `display` picks the language.
- After `break_after_minutes` of nonstop work it returns a break reminder,
  repeated every `break_repeat_minutes`. A pause longer than
  `idle_reset_minutes` restarts the work timer.
- On the very first reply, if there is no config file, it shows a one-time
  tip with the exact `setup` command for that install.
- It never reads prompts or replies, and makes no network requests.

## How each agent shows the reminder

| Agent | Wiring | Shows as |
| --- | --- | --- |
| Claude Code | Plugin: `.claude-plugin/`, `hooks/hooks.json` (`Stop` hook) | `systemMessage`, shown to the user only |
| Codex CLI and ChatGPT desktop app | Same plugin. Codex reads `.claude-plugin/marketplace.json` and `hooks/hooks.json`, and sets `CLAUDE_PLUGIN_ROOT` | Hook notice in the UI |
| Hermes Agent | Native plugin: `plugin.yaml` and `__init__.py` at repo root (`post_llm_call` hook, returns None) | Desktop notification |

Hermes has no user-only notice inside the chat, which is why it uses desktop
notifications.

## Install

```
claude plugin marketplace add YahyaZekry/dhikr-hooks && claude plugin install dhikr-hooks@dhikr-hooks
codex plugin marketplace add YahyaZekry/dhikr-hooks && codex plugin add dhikr-hooks@dhikr-hooks
hermes plugins install YahyaZekry/dhikr-hooks --enable
```

After installing:

- Codex: the user must approve the hook once, with `/hooks` in the CLI or
  Settings > Hooks in the desktop app. Codex skips hooks it has not reviewed.
- Hermes: restart Hermes.
- Then the user runs `setup` (below). The script's path depends on the install:
  - Claude Code: `~/.claude/plugins/cache/dhikr-hooks/dhikr-hooks/<version>/dhikr_hooks.py`
  - Codex: `~/.codex/plugins/cache/dhikr-hooks/dhikr-hooks/<version>/dhikr_hooks.py`
  - Hermes: `~/.hermes/plugins/dhikr-hooks/dhikr_hooks.py`

  All three read the same `~/.config/dhikr-hooks/config.json`, so running
  `setup` once covers every agent.

## Update

```
claude plugin marketplace update dhikr-hooks && claude plugin update dhikr-hooks@dhikr-hooks
codex plugin marketplace upgrade dhikr-hooks && codex plugin add dhikr-hooks@dhikr-hooks
hermes plugins update dhikr-hooks
```

After an update, Codex asks the user to approve the hook again in `/hooks`,
and Claude Code and Hermes need a restart.

## Configure

The user's way: `python3 <path>/dhikr_hooks.py setup`, an interactive wizard
(timing, language, adhkar list, breaks). It needs a real terminal, so an agent
should not try to drive it. To configure on the user's behalf, ask them the
same questions and write `~/.config/dhikr-hooks/config.json` directly:

```json
{"trigger": "minutes", "remind_every_minutes": 30, "display": "arabic+english",
 "adhkar": [{"arabic": "الحمد لله", "transliteration": "Alhamdulillah", "meaning": "All praise is due to Allah"}]}
```

- `display`: `"arabic"`, `"english"`, `"arabic+english"` or `"all"`.
- Omit `adhkar` (or set it to null) to use the built-in list.
- Unknown keys are ignored. All keys and their defaults are in
  `DEFAULT_CONFIG` in `dhikr_hooks.py`.
- Reminders can only appear when the agent replies (that's when hooks run).
  With `"minutes"`, the dhikr comes with the first reply after the time has
  passed, never exactly on the clock.
- `python3 dhikr_hooks.py config` prints the settings in use.
- The environment variables `DHIKR_HOOKS_CONFIG` and `DHIKR_HOOKS_HOME`
  override the config path and the state directory. Use them in tests, so the
  user's real state is never touched.

## Troubleshooting

- "I see no reminder": it only appears every N replies (default 10), or
  every N minutes with the next reply, or after 60 minutes of work. Run `python3 dhikr_hooks.py test --notify` to see both
  at once.
- Codex shows nothing: the hook is probably not approved yet. See `/hooks`.
- A desktop notification flashes and disappears: check that the code still
  passes `-u critical` to `notify-send`.
- No notification on Linux at all: run `notify-send test`. If that shows
  nothing, the desktop's notification daemon or Do Not Disturb is the cause,
  not dhikr-hooks.
- An update did not take effect: the version in `.claude-plugin/plugin.json`
  and `plugin.yaml` was not bumped, so the agents kept the old copy.
- To test the hook by hand: `python3 dhikr_hooks.py hook stop < /dev/null`.
  With a temporary config that sets `"remind_every_replies": 1`, it prints a
  `systemMessage`.
- To test `setup` without a terminal, feed the answers on stdin from a file,
  with `DHIKR_HOOKS_CONFIG` pointing at a temporary path.

## Rules for changes

- Reminders must stay visible to the user only. Never add reminder text to
  model context.
- The hook must never break the agent. Catch errors, print `{}`, and exit 0.
- Keep the engine to the standard library and a single file.
- Add a new dhikr only together with its correct Arabic text,
  transliteration and meaning.
- Bump the version in `.claude-plugin/plugin.json`, `plugin.yaml` and
  `__version__` in `dhikr_hooks.py` together, on every release.
- Don't write a command that pipes echo output into an interpreter in any
  file, docs included. Hermes' install scanner flags it and blocks the
  install. Use `< /dev/null` or an input file instead.
