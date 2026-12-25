# Contributing

Thank you for helping. Ideas, bug reports and pull requests are all welcome.

## Ways to help

- **Suggest a dhikr.** Open a [dhikr suggestion](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=dhikr.yml)
  with the Arabic text, a transliteration, the meaning, and a source.
- **Share an idea.** A new feature, a new agent, a better default: open an
  [idea](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=idea.yml)
  or start a [discussion](https://github.com/YahyaZekry/dhikr-hooks/discussions).
- **Report a bug.** Open a [bug report](https://github.com/YahyaZekry/dhikr-hooks/issues/new?template=bug.yml).
- **Send a pull request.** For anything bigger than a small fix, open an
  issue first so we can agree on the approach.

## Ground rules

These keep dhikr-hooks what it is:

1. **The model never sees a reminder.** Reminders go to the user only: a
   hook notice or a desktop notification. Never add reminder text to prompts,
   model context, skills or system messages that the model reads.
2. **The hook never breaks the agent.** Catch every error, print `{}`, and
   exit 0.
3. **No dependencies.** `dhikr_hooks.py` (the hook) and `dhikr_setup.py`
   (installer and setup) use only the Python standard library (3.9+). The
   hook never goes online; only setup downloads content.
4. **Quran and hadith text comes from the source, always.** It's downloaded
   from QuranEnc.com and HadeethEnc.com and shown exactly as published, with
   its source line. Never type it by hand, never shorten it. To add a Quran
   verse, add its reference to `QURAN_REFS`.
5. **Accurate short adhkar only.** Every new one needs its correct Arabic
   text, transliteration and meaning, and a source.

## Content from IslamHouse

The Quran translations (QuranEnc.com) and hadiths (HadeethEnc.com) are used
with the IslamHouse.com team's permission, on their conditions:

- The text is shown exactly as published, without any change.
- The source is shown where the content appears: "Source: HadeethEnc.com"
  with a link to the hadith, and "Source: QuranEnc.com" with the translation's
  title and version. Hisn al-Muslim, when added, needs: "Hisn al-Muslim, Said
  ibn Ali ibn Wahf Al-Qahtani. Source: IslamHouse.com" with the book's link.
- The content stays free for every user.
- Setup always downloads their latest version. If you find an error in their
  text, report it to them at admin@islamhouse.com (and open an issue here).

## Testing your change

Use a temporary state directory and config, so your real state is never
touched:

```bash
export DHIKR_HOOKS_HOME=$(mktemp -d)
export DHIKR_HOOKS_CONFIG=$DHIKR_HOOKS_HOME/config.json
export DHIKR_HOOKS_CONTENT=$DHIKR_HOOKS_HOME/content.json
python3 dhikr_setup.py setup                   # pick content, language, timing

python3 dhikr_hooks.py hook stop < /dev/null   # prints a systemMessage
python3 dhikr_hooks.py test --notify           # shows both reminders
```

Set `"remind_every_replies": 1` in that config to get a reminder on every
call. If you change the hero demo, re-render it with `assets/demo/render.sh`
(needs `chromium` and `ffmpeg`).

## Adding a new kind of reminder

Kinds are listed in `KINDS` (`dhikr_hooks.py`) and `CONTENT_TYPES`
(`dhikr_setup.py`). A HadeethEnc-based kind only needs its topic ids in
`HADITH_TOPICS`. Topic ids are the same in every language.

## Adding support for another agent

If the agent supports Claude-Code-style `Stop` hooks, it may already work:
point the hook at `python3 dhikr_hooks.py hook stop`. If it needs its own
plugin format, add the wiring next to the existing ones and keep all logic in
`dhikr_hooks.py`. Then add the agent to the README tables.
