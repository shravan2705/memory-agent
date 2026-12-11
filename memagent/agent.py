"""An assistant that remembers across sessions.

Every turn:  1) recall memories relevant to the message
             2) save anything new worth remembering
             3) reply, using what it recalled

Offline: rules decide what to save, replies quote the recalled memory.
Live:    Claude sees the recalled memories and calls save_memory itself.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Tuple

from .extract import extract
from .store import Memory, MemoryStore

MODEL = "claude-opus-5-5"
QUESTION = re.compile(r"^(what|which|who|how|when|where|why|do|does|did|can|could|should|is|are)\b|\?\s*$", re.I)

SAVE_TOOL = {
    "name": "save_memory",
    "description": ("Save a durable fact about the user or their environment for future conversations. "
                    "Use a stable key like 'user.name' or 'user.cloud' so a new value replaces the old one. "
                    "Don't save small talk or one-off details."),
    "input_schema": {
        "type": "object",
        "properties": {
            "key": {"type": "string", "description": "Stable slot, e.g. user.cloud"},
            "text": {"type": "string", "description": "The fact, as a full sentence"},
            "importance": {"type": "number", "minimum": 0, "maximum": 1},
        },
        "required": ["key", "text", "importance"],
        "additionalProperties": False,
    },
}


class MemoryAgent:
    def __init__(self, store: MemoryStore, live: bool = False, client=None):
        self.store, self.live = store, live
        self.label = "Claude" if live else "Assistant (offline)"
        self.client = client
        if live and client is None:
            import anthropic
            self.client = anthropic.Anthropic()   # ANTHROPIC_API_KEY or `ant auth login`

    def chat(self, message: str) -> Tuple[str, List[Tuple[str, str]], List[Memory]]:
        recalled = self.store.recall(message, k=3, min_relevance=0.15)
        if self.live:
            reply, saved = self._live(message, recalled)
        else:
            saved = [(k, t) for k, t, imp in extract(message) if self.store.remember(k, t, imp)]
            reply = self._offline_reply(message, recalled, saved)
        return reply, saved, recalled

    @staticmethod
    def _offline_reply(message: str, recalled: List[Memory], saved) -> str:
        if QUESTION.search(message.strip()):
            if not recalled:
                return "I don't have anything about that in memory yet."
            return "From what you've told me: " + " ".join(m.text for m in recalled[:2])
        if saved:
            return "Got it. I'll remember: " + " ".join(t for _, t in saved)
        return "Okay."

    def _live(self, message: str, recalled: List[Memory]):
        mem_text = "\n".join(f"- [{m.key}] {m.text}" for m in recalled) or "(nothing relevant)"
        system = ("You are a helpful assistant for a platform engineer. You have long-term memory.\n"
                  f"Memories relevant to this message:\n{mem_text}\n\n"
                  "Use them when they help. When the user tells you a durable fact, call save_memory. "
                  "Answer in at most three sentences.")
        messages: List[Dict[str, Any]] = [{"role": "user", "content": message}]
        saved: List[Tuple[str, str]] = []
        for _ in range(4):
            resp = self.client.beta.messages.create(
                model=MODEL, max_tokens=16000, system=system, messages=messages, tools=[SAVE_TOOL],
                thinking={"type": "adaptive"}, output_config={"effort": "low"},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default")
            if resp.stop_reason == "refusal":
                return "[the model declined this request]", saved
            messages.append({"role": "assistant",
                             "content": [b.model_dump(by_alias=True, exclude_none=True) for b in resp.content]})
            calls = [b for b in resp.content if b.type == "tool_use"]
            if resp.stop_reason != "tool_use" or not calls:
                return "".join(b.text for b in resp.content if b.type == "text").strip(), saved
            results = []
            for c in calls:
                args = c.input if isinstance(c.input, dict) else json.loads(c.input)
                if not isinstance(args.get("key"), str) or not isinstance(args.get("text"), str):
                    results.append({"type": "tool_result", "tool_use_id": c.id,
                                    "content": "key and text must be strings", "is_error": True})
                    continue
                self.store.remember(args["key"], args["text"], args.get("importance", 0.5))
                saved.append((args["key"], args["text"]))
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": "saved"})
            messages.append({"role": "user", "content": results})
        return "[stopped after 4 steps]", saved
