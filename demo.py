"""Three conversations, days apart, with the program "restarted" in between.

Watch the assistant remember facts, use them later, and update a fact that changed.

    python demo.py          # offline
    python demo.py --live   # Claude decides what to remember
"""
import argparse
import os

from memagent.agent import MemoryAgent
from memagent.store import DAY, MemoryStore

p = argparse.ArgumentParser()
p.add_argument("--live", action="store_true")
args = p.parse_args()

DB = "demo.db"
if os.path.exists(DB):
    os.remove(DB)


class Clock:  # pretend time, so "45 days later" takes no time
    t = 1_765_000_000.0

    def __call__(self):
        return self.t


clock = Clock()

SESSIONS = [
    (0, ["Hi, my name is Alex and I'm a platform engineer at a fintech startup.",
         "We run on AWS with EKS.",
         "I prefer Terraform over Pulumi.",
         "Remember that the payments service must never restart during business hours."]),
    (3, ["What's my name?",
         "Which cloud do we run on?",
         "Can I restart the payments service now?",
         "What is our on-call rota?"]),
    (45, ["We migrated to GCP last month.",
          "Which cloud do we run on?",
          "What do I prefer for infrastructure as code?"]),
]

for day, turns in SESSIONS:
    clock.t = 1_765_000_000.0 + day * DAY
    store = MemoryStore(DB, clock=clock)          # a fresh process would do exactly this
    agent = MemoryAgent(store, live=args.live)
    print(f"\n========== Day {day}: new session ({len(store.active())} memories on disk) ==========")
    for msg in turns:
        reply, saved, recalled = agent.chat(msg)
        print(f"\nUser: {msg}")
        for m in recalled:
            print(f"   recalled  {m.score:.2f}  (rel {m.relevance:.2f}, recency {m.recency:.2f})  {m.text}")
        for key, text in saved:
            print(f"   saved     [{key}] {text}")
        print(f"{agent.label}: {reply}")
    store.close()

store = MemoryStore(DB, clock=clock)
print("\n========== What's on disk ==========")
for m in store.active():
    print(f"  [{m.key}] {m.text}  (importance {m.importance})")
print("\nHistory of user.cloud (old values are kept, not deleted):")
for t in store.history("user.cloud"):
    print(f"  - {t}")
