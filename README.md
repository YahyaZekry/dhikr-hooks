<p align="center">
  <img src="assets/logo.svg" width="120" alt="dhikr-hooks logo">
</p>

<h1 align="center">dhikr-hooks</h1>

<p align="center">
  <b>A gentle reminder to remember Allah, and to rest, while you code with AI agents.</b><br>
  <sub>Claude Code · Codex · Hermes Agent: shown to you only, never sent to the model.</sub>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0f766e?style=flat-square" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.9%2B-0f766e?style=flat-square" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-0f766e?style=flat-square" alt="Linux and macOS">
  <img src="https://img.shields.io/badge/dependencies-none-fbbf24?style=flat-square" alt="No dependencies">
  <a href="https://github.com/YahyaZekry/dhikr-hooks/issues"><img src="https://img.shields.io/badge/suggestions-welcome-fbbf24?style=flat-square" alt="Suggestions welcome"></a>
</p>

<p align="center">
  <i dir="rtl">أَلَا بِذِكْرِ اللَّهِ تَطْمَئِنُّ الْقُلُوبُ</i><br>
  <sub>“Verily, in the remembrance of Allah do hearts find rest.” (Ar-Ra'd 13:28)</sub>
</p>

<p align="center">
  <img src="assets/demo.gif" width="860" alt="dhikr-hooks demo: after an agent reply, a dhikr appears under it; after an hour of work, a break reminder and a desktop notification appear">
</p>

---

## Why

Long sessions with an AI agent pull you in. Hours pass, and you forget to
remember Allah, and forget to stand up. dhikr-hooks adds a small, quiet
pause to that loop:

- **A dhikr every few replies.** One at a time, a different one each time, in
  Arabic with transliteration and meaning.
- **A break reminder** after an hour of nonstop work. It repeats every 20
  minutes until you actually take a break.
- **Never in the agent's way.** It's a hook, not a prompt or a skill. The
  model never sees the reminders, so its answers and your token usage stay
  exactly the same.

## Supported agents

| Agent | How the reminder shows |
| --- | --- |
| **Claude Code** | A notice under the reply |
| **Codex** (CLI and the ChatGPT desktop app) | A hook notice under the reply |
| **Hermes Agent** | A desktop notification |
| **Any agent with `Stop` hooks** | Whatever your agent does with `systemMessage` |

You can also turn on desktop notifications, with a sound, for any of them.

## Install

<details open>
<summary><b>Claude Code</b></summary>

```bash
claude plugin marketplace add YahyaZekry/dhikr-hooks
claude plugin install dhikr-hooks@dhikr-hooks
```

</details>

<details open>
<summary><b>Codex</b> (CLI and ChatGPT desktop app)</summary>

```bash
codex plugin marketplace add YahyaZekry/dhikr-hooks
codex plugin add dhikr-hooks@dhikr-hooks
```

Then approve the hook once: run `/hooks` in the Codex CLI, or open
**Settings → Hooks** in the ChatGPT desktop app. Codex doesn't run a hook
until you have reviewed it.

</details>

<details open>
<summary><b>Hermes Agent</b></summary>

```bash
hermes plugins install YahyaZekry/dhikr-hooks --enable
```

Restart Hermes after installing.

</details>

<details>
<summary><b>Other agents</b></summary>

If your agent supports a Claude-Code-style `Stop` hook, point it at the
script:

```bash
git clone https://github.com/YahyaZekry/dhikr-hooks
python3 dhikr-hooks/dhikr_hooks.py hook stop
```

It prints `{"systemMessage": "..."}` when a reminder is due, and `{}`
otherwise.

</details>

Requirements: Python 3.9+, on Linux or macOS. No other dependencies.

### Check that it works

```bash
python3 dhikr_hooks.py test            # print both reminders now
python3 dhikr_hooks.py test --notify   # also send them as desktop notifications
```

## Settings

Everything works without a config file. To change something, create
`~/.config/dhikr-hooks/config.json`:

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

| Setting | Default | Meaning |
| --- | --- | --- |
| `remind_every_replies` | `10` | One dhikr every N agent replies. `0` turns it off. |
| `break_after_minutes` | `60` | Minutes of nonstop work before a break reminder. `0` turns it off. |
| `break_repeat_minutes` | `20` | How often to repeat the break reminder if you keep working. |
| `idle_reset_minutes` | `15` | A pause this long counts as a break and restarts the timer. |
| `show_transliteration` | `true` | Show the Latin transliteration under the Arabic. |
| `show_meaning` | `true` | Show the English meaning. |
| `desktop_notify` | `false` | Claude Code and Codex: also send a desktop notification. Hermes always does. |
| `sound` | `"auto"` | Sound for desktop notifications: `"auto"`, a path to a sound file, or `""` for silence. |

`python3 dhikr_hooks.py config` prints the settings in use.

Desktop notifications use `notify-send` on Linux and `osascript` on macOS.
On Linux they stay on screen until you close them, so you don't miss them.

## The adhkar

The reminders rotate through these:

| | Dhikr |
| --- | --- |
| 1 | سبحان الله وبحمده، سبحان الله العظيم |
| 2 | أستغفر الله وأتوب إليه |
| 3 | لا إله إلا الله وحده لا شريك له، له الملك وله الحمد، وهو على كل شيء قدير |
| 4 | اللهم صلِّ وسلم على نبينا محمد |
| 5 | لا حول ولا قوة إلا بالله |
| 6 | سبحان الله، والحمد لله، ولا إله إلا الله، والله أكبر |
| 7 | حسبي الله لا إله إلا هو، عليه توكلت |
| 8 | رب اغفر لي وتب عليّ، إنك أنت التواب الرحيم |

Want another one added? [Suggest a dhikr](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=dhikr.yml).

## How it works

```mermaid
flowchart LR
    A[You send a prompt] --> B[Agent replies]
    B --> C{{Stop hook:<br>dhikr_hooks.py}}
    C -->|every N replies| D[🤍 A dhikr]
    C -->|after 1h nonstop| E[☕ A break reminder]
    D --> F[Shown to you:<br>terminal notice or<br>desktop notification]
    E --> F
    C -. nothing .-> G[(Model context)]
```

The hook runs after each reply. It counts replies and keeps track of how long
you've been working, then prints a reminder for you when one is due. It
never adds anything to the model's context.

## Privacy

dhikr-hooks does not read your prompts or the agent's replies, and it makes
no network requests. It stores only a small state file (a reply count and
timestamps) in `~/.local/state/dhikr-hooks/state.json`.

## Uninstall

```bash
claude plugin uninstall dhikr-hooks@dhikr-hooks
codex plugin remove dhikr-hooks@dhikr-hooks
hermes plugins remove dhikr-hooks
```

## Suggestions welcome

This project is open to ideas. If you'd like a new dhikr, support for
another agent, or a feature, or if you find a bug:

- 💡 [Share an idea](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=idea.yml)
- 🤍 [Suggest a dhikr](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=dhikr.yml)
- 🐞 [Report a bug](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=bug.yml)
- 💬 [Start a discussion](https://github.com/YahyaZekry/dhikr-hooks/discussions)

Pull requests are welcome too. See [CONTRIBUTING.md](CONTRIBUTING.md).

### For AI agents

[`skill/dhikr-hooks/SKILL.md`](skill/dhikr-hooks/SKILL.md) explains how to
install, configure and troubleshoot dhikr-hooks. Point your agent at it if you
want it to do the setup for you. It's kept out of the plugin, so it's never
loaded into your sessions.

## License

[MIT](LICENSE). Use it, share it, build on it.
