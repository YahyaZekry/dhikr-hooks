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
3. **No dependencies.** The engine is one file, `dhikr_hooks.py`, and uses
   only the Python standard library (3.9+).
4. **Accurate adhkar only.** Every new dhikr needs its correct Arabic text,
   transliteration and meaning, and a source.

## Testing your change

Use a temporary state directory and config, so your real state is never
touched:

```bash
export DHIKR_HOOKS_HOME=$(mktemp -d)
export DHIKR_HOOKS_CONFIG=$DHIKR_HOOKS_HOME/config.json
echo '{"remind_every_replies": 1}' > $DHIKR_HOOKS_CONFIG

python3 dhikr_hooks.py hook stop < /dev/null   # prints a systemMessage
python3 dhikr_hooks.py test --notify           # shows both reminders
```

If you change the demo, re-render the GIF with `assets/demo/render.sh`
(needs `chromium` and `ffmpeg`).

## Adding support for another agent

If the agent supports Claude-Code-style `Stop` hooks, it may already work:
point the hook at `python3 dhikr_hooks.py hook stop`. If it needs its own
plugin format, add the wiring next to the existing ones and keep all logic in
`dhikr_hooks.py`. Then add the agent to the README tables.
