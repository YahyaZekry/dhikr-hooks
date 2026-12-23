# dhikr-hooks

Gentle reminders to remember Allah, and to take a break, while you work with
AI coding agents.

Every few replies from your agent, you get one dhikr: a different one each
time. After an hour of nonstop work, you get a reminder to stand up and rest.

```
🤍 اذكر الله · Remember Allah
سبحان الله وبحمده، سبحان الله العظيم
Subhan Allahi wa bihamdihi, Subhan Allahil-Azim
“Glory be to Allah and praise be to Him; glory be to Allah, the Most Great”
```

## It never touches your agent's answers

dhikr-hooks is a hook, not a prompt or a skill. It runs after the agent
replies and shows its message to you only. Nothing is added to the model's
context, so the agent's answers, token usage and behavior stay exactly the
same.

| Agent | Where the reminder shows |
| --- | --- |
| Claude Code | A notice under the reply |
| Codex CLI and the ChatGPT desktop app | A hook notice under the reply |
| Hermes Agent | A desktop notification |
| Any of them, optionally | A desktop notification with a sound |

It needs Python 3.9+ and runs on Linux and macOS.

## Install

Claude Code:

```
claude plugin marketplace add YahyaZekry/dhikr-hooks
claude plugin install dhikr-hooks@dhikr-hooks
```

Codex:

```
codex plugin marketplace add YahyaZekry/dhikr-hooks
codex plugin add dhikr-hooks@dhikr-hooks
```

Then approve the hook once: run `/hooks` in the Codex CLI, or open
Settings > Hooks in the ChatGPT desktop app. Codex does not run a hook until
you have reviewed it.

Hermes Agent:

```
hermes plugins install YahyaZekry/dhikr-hooks --enable
```

Restart Hermes after installing.

Other agents: if your agent supports a Claude-Code-style `Stop` hook, point it
at the script:

```
python3 /path/to/dhikr-hooks/dhikr_hooks.py hook stop
```

The script prints `{"systemMessage": "..."}` when a reminder is due, and `{}`
otherwise.

## Check that it works

```
python3 dhikr_hooks.py test            # print both reminders
python3 dhikr_hooks.py test --notify   # also send them as desktop notifications
```

## Settings

All settings are optional. Create `~/.config/dhikr-hooks/config.json`:

```json
{
  "remind_every_replies": 10,
  "break_after_minutes": 60,
  "break_repeat_minutes": 20,
  "idle_reset_minutes": 15,
  "show_transliteration": true,
  "show_meaning": true,
  "desktop_notify": false,
  "sound": "auto"
}
```

| Setting | Meaning |
| --- | --- |
| `remind_every_replies` | One dhikr every N agent replies. `0` turns it off. |
| `break_after_minutes` | Minutes of nonstop work before a break reminder. `0` turns it off. |
| `break_repeat_minutes` | How often to repeat the break reminder if you keep working. |
| `idle_reset_minutes` | A pause this long counts as a break and restarts the timer. |
| `show_transliteration`, `show_meaning` | Show the Latin transliteration and the English meaning under the Arabic. |
| `desktop_notify` | Claude Code and Codex: also send a desktop notification. Hermes always does. |
| `sound` | Sound for desktop notifications: `"auto"`, a path to a sound file, or `""` for silence. |

`python3 dhikr_hooks.py config` prints the settings in use.

Desktop notifications use `notify-send` on Linux and `osascript` on macOS.
On Linux they stay on screen until you close them, so you don't miss them.

## The adhkar

The reminders rotate through these:

- سبحان الله وبحمده، سبحان الله العظيم
- أستغفر الله وأتوب إليه
- لا إله إلا الله وحده لا شريك له، له الملك وله الحمد، وهو على كل شيء قدير
- اللهم صلِّ وسلم على نبينا محمد
- لا حول ولا قوة إلا بالله
- سبحان الله، والحمد لله، ولا إله إلا الله، والله أكبر
- حسبي الله لا إله إلا هو، عليه توكلت
- رب اغفر لي وتب عليّ، إنك أنت التواب الرحيم

## Privacy

dhikr-hooks does not read your prompts or the agent's replies, and it makes
no network requests. It stores only a small state file (reply count and
timestamps) in `~/.local/state/dhikr-hooks/state.json`.

## Uninstall

```
claude plugin uninstall dhikr-hooks@dhikr-hooks
codex plugin remove dhikr-hooks@dhikr-hooks
hermes plugins remove dhikr-hooks
```

## For AI agents

`skill/dhikr-hooks/SKILL.md` explains how to install, configure and
troubleshoot dhikr-hooks. Point your agent at it if you want it to set things
up for you. It is kept out of the plugin itself, so it is never loaded into
your sessions.

## License

MIT
