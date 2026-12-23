"""Hermes plugin entry point for dhikr-hooks.

Hermes has no user-only notice channel inside the chat, so reminders are sent as
desktop notifications. The hook returns None: nothing reaches the model.
"""

import importlib.util
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_spec = importlib.util.spec_from_file_location("dhikr_hooks_core", Path(__file__).with_name("dhikr_hooks.py"))
core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core)


def _on_post_llm_call(**kwargs):
    if kwargs.get("side_question_token"):
        return None
    try:
        cfg = core.load_config()
        for title, body in core.on_reply(cfg):
            core.desktop_notify(title, body, cfg)
    except Exception as exc:  # a reminder must never break the agent
        logger.debug("dhikr-hooks: %s", exc)
    return None


def register(ctx):
    ctx.register_hook("post_llm_call", _on_post_llm_call)
