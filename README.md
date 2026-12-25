<p align="center">
  <img src="assets/logo.svg" width="120" alt="dhikr-hooks logo">
</p>

<h1 align="center">dhikr-hooks</h1>

<p align="center">
  <b>A gentle reminder to remember Allah, and to rest, while you code with AI agents.</b><br>
  <sub>Adhkar · Duas · Quran · Hadith, in 77 languages. Claude Code · Codex · Hermes Agent. Shown to you only, never sent to the model.</sub>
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

## Install

One command. It finds the AI agents on your computer, installs dhikr-hooks
into the ones you pick, and then helps you set it up:

```bash
curl -fsSL https://raw.githubusercontent.com/YahyaZekry/dhikr-hooks/main/install.sh | bash
```

<p align="center">
  <img src="assets/installer.gif" width="780" alt="The installer: it finds Claude Code, Codex and Hermes, installs into them, then asks what to be reminded with, the language, the timing and breaks, downloads the content and shows a preview">
</p>

Needs Python 3.9+ on Linux or macOS. Nothing else.

Afterwards:

- **Codex:** approve the hook once: `/hooks` in the CLI, or **Settings → Hooks**
  in the ChatGPT desktop app. Codex doesn't run hooks you haven't reviewed.
- **Claude Code and Hermes:** restart them.

To change your choices later, run the installer with `setup`:

```bash
curl -fsSL https://raw.githubusercontent.com/YahyaZekry/dhikr-hooks/main/install.sh | bash -s -- setup
```

<details>
<summary><b>Install by hand instead</b></summary>

```bash
# Claude Code
claude plugin marketplace add YahyaZekry/dhikr-hooks
claude plugin install dhikr-hooks@dhikr-hooks

# Codex (CLI and ChatGPT desktop app), then approve the hook in /hooks
codex plugin marketplace add YahyaZekry/dhikr-hooks
codex plugin add dhikr-hooks@dhikr-hooks

# Hermes Agent
hermes plugins install YahyaZekry/dhikr-hooks --enable
```

Then run setup from the installed copy, for example:

```bash
python3 ~/.hermes/plugins/dhikr-hooks/dhikr_setup.py setup
```

The copies live in `~/.claude/plugins/cache/dhikr-hooks/dhikr-hooks/<version>/`,
`~/.codex/plugins/cache/dhikr-hooks/dhikr-hooks/<version>/` and
`~/.hermes/plugins/dhikr-hooks/`. All of them read the same settings, so
setting up once covers every agent.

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

## What you can be reminded with

Pick one, or mix several. Reminders take turns between the kinds you chose.

| Kind | What it is | Source |
| --- | --- | --- |
| 🤍 **Short adhkar** | 8 well-known adhkar, with transliteration and meaning. You can edit the list or add your own. | Built in |
| 🤍 **Adhkar from the Sunnah** | Hadiths about dhikr: timeless dhikr, morning and evening, hard times, its merits | [HadeethEnc.com](https://hadeethenc.com) |
| 🤲 **Duas from the Sunnah** | Supplications of the Prophet ﷺ | [HadeethEnc.com](https://hadeethenc.com) |
| 📖 **Quran verses** | 88 verses chosen as reminders, with a translation | [QuranEnc.com](https://quranenc.com) |
| 📜 **Hadiths on character and the heart** | Short hadiths on good manners, the heart, repentance, good deeds | [HadeethEnc.com](https://hadeethenc.com) |

Each reminder shows its source: the surah and verse with the translation's
title and version, or the hadith's grade and who narrated it.

### Languages

Translations come in **77 languages**: 59 have the Quran, 72 have the
hadiths. Choose one during setup (type to search). You can show the Arabic
with the translation, the translation only, or the Arabic only.

Texts are shown exactly as published. A text that's too long for a reminder
is left out, never cut short.

## Settings

The installer asks about everything below. It saves your answers to
`~/.config/dhikr-hooks/config.json`, which you can also edit by hand:

| Setting | Default | Meaning |
| --- | --- | --- |
| `content` | `["adhkar"]` | Any of `adhkar`, `sunnah_adhkar`, `duas`, `quran`, `hadith`. |
| `language` | `"en"` | Translation language code, for example `"ur"`, `"id"`, `"fr"`. Run setup after changing it, so the content is downloaded. |
| `display` | `"all"` | `"all"` (Arabic + translation, with transliteration for short adhkar), `"both"`, `"translation"` or `"arabic"`. |
| `trigger` | `"replies"` | `"replies"` or `"minutes"`. |
| `remind_every_replies` | `10` | With `"replies"`: one reminder every N agent replies. `0` turns it off. |
| `remind_every_minutes` | `30` | With `"minutes"`: one reminder with your first agent reply after N minutes. |
| `adhkar` | built-in list | Your own short adhkar: `[{"arabic": "...", "transliteration": "...", "meaning": "..."}]`. |
| `break_after_minutes` | `60` | Minutes of nonstop work before a break reminder. `0` turns it off. |
| `break_repeat_minutes` | `20` | How often to repeat the break reminder if you keep working. |
| `idle_reset_minutes` | `15` | A pause this long counts as a break and restarts the timer. |
| `desktop_notify` | `false` | Claude Code and Codex: also send a desktop notification. Hermes always does. |
| `sound` | `"auto"` | Sound for desktop notifications: `"auto"`, a path to a sound file, or `""` for silence. |

Check what's in use, or see a reminder right now:

```bash
python3 dhikr_hooks.py config
python3 dhikr_hooks.py test --notify
```

Reminders appear when your agent replies, because that's when hooks run. With
`"minutes"`, a reminder appears with your first reply after the time has
passed. Desktop notifications use `notify-send` on Linux and `osascript` on
macOS; on Linux they stay on screen until you close them.

## Supported agents

| Agent | How the reminder shows |
| --- | --- |
| **Claude Code** | A notice under the reply |
| **Codex** (CLI and the ChatGPT desktop app) | A hook notice under the reply |
| **Hermes Agent** | A desktop notification |
| **Any agent with `Stop` hooks** | Whatever your agent does with `systemMessage` |

## How it works

```
agent replies ──▶ Stop hook (dhikr_hooks.py)
                    │
                    ├── every N replies ────▶ a reminder ──────────┐
                    ├── after 1h nonstop ───▶ a break reminder ────┴──▶ shown to you only
                    └── model context ──────▶ nothing added
```

dhikr-hooks is a hook, not a prompt or a skill. It runs after each reply,
takes the next reminder from the content saved on your computer, and shows it
to you. The model never sees it, so its answers and your token usage stay
exactly the same.

## Privacy

- The hook never goes online, and it doesn't read your prompts or the
  agent's replies.
- Only setup goes online: to quranenc.com and hadeethenc.com, to download the
  content you chose.
- Files on your computer: settings in `~/.config/dhikr-hooks/`, the content
  in `~/.local/share/dhikr-hooks/`, and a small state file (reply count and
  timestamps) in `~/.local/state/dhikr-hooks/`.

## Credits

The Quran translations and the hadiths come from the
[IslamHouse.com](https://islamhouse.com) team's free services, with thanks:

[![Quran translations: QuranEnc.com](https://islamhouse-api.github.io/multilingual-quran-hadith-islamic-content-database-api-hub/assets/badges/quranenc.svg)](https://quranenc.com)
[![Hadith: HadeethEnc.com](https://islamhouse-api.github.io/multilingual-quran-hadith-islamic-content-database-api-hub/assets/badges/hadeethenc.svg)](https://hadeethenc.com)

Every reminder shows its source next to the text, as the IslamHouse team
asked: "Source: HadeethEnc.com" with a link to the hadith, or "Source:
QuranEnc.com" with the translation's title and version. Found an error in a
text? Please report it to them at admin@islamhouse.com.

The badges say where the texts come from. They don't mean that the
IslamHouse team reviewed or endorses this project.

## Uninstall

```bash
claude plugin uninstall dhikr-hooks@dhikr-hooks
codex plugin remove dhikr-hooks@dhikr-hooks
hermes plugins remove dhikr-hooks
```

Then delete the folders `~/.config/dhikr-hooks`, `~/.local/share/dhikr-hooks`
and `~/.local/state/dhikr-hooks` if you want to remove your settings too.

## Suggestions welcome

This project is open to ideas. If you'd like a new kind of reminder, support
for another agent, or a feature, or if you find a bug:

- 💡 [Share an idea](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=idea.yml)
- 🤍 [Suggest a dhikr](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=dhikr.yml)
- 🐞 [Report a bug](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=bug.yml)
- 💬 [Start a discussion](https://github.com/YahyaZekry/dhikr-hooks/discussions)

Coming later: reminders by topic and mood, for example for sadness, anger
or worry.

Pull requests are welcome too. See [CONTRIBUTING.md](CONTRIBUTING.md).

### For AI agents

[`skill/dhikr-hooks/SKILL.md`](skill/dhikr-hooks/SKILL.md) explains how to
install, configure and troubleshoot dhikr-hooks. Point your agent at it if you
want it to do the setup for you. It's kept out of the plugin, so it's never
loaded into your sessions.

## License

[MIT](LICENSE). Use it, share it, build on it. The Quran translations and
hadiths keep the terms of their sources: free, with the source named.
