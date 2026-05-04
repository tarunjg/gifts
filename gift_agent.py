"""
Gift Agent — v0
A personal AI gifting concierge. CLI prototype.
"""

import os
import sys
import json
from datetime import datetime
from pathlib import Path

try:
    from anthropic import Anthropic
except ImportError:
    print("Run: pip install anthropic")
    sys.exit(1)

# ---------- Storage ----------
DATA_DIR = Path.home() / ".gift_agent"
DATA_DIR.mkdir(exist_ok=True)
RECIPIENTS_FILE = DATA_DIR / "recipients.json"
HISTORY_FILE = DATA_DIR / "history.json"

def _load(path, default):
    if path.exists():
        return json.loads(path.read_text())
    return default

def _save(path, data):
    path.write_text(json.dumps(data, indent=2, default=str))


# ---------- Tool implementations (client-side) ----------
def add_recipient(name, relationship, birthday=None, interests=None,
                  sensitivities=None, budget_typical=None, notes=None):
    recipients = _load(RECIPIENTS_FILE, {})
    key = name.lower()
    if key in recipients:
        return f"{name} already exists. Use update_recipient to add info."
    recipients[key] = {
        "name": name,
        "relationship": relationship,
        "birthday": birthday,
        "interests": interests or [],
        "sensitivities": sensitivities or [],
        "budget_typical": budget_typical,
        "notes": notes or "",
        "created": datetime.now().isoformat(),
    }
    _save(RECIPIENTS_FILE, recipients)
    return f"✓ Saved profile for {name} ({relationship})."

def update_recipient(name, notes=None, interests_to_add=None,
                     sensitivities_to_add=None, birthday=None, budget_typical=None):
    recipients = _load(RECIPIENTS_FILE, {})
    key = name.lower()
    if key not in recipients:
        return f"No recipient named {name}. Use add_recipient first."
    r = recipients[key]
    if notes:
        stamp = datetime.now().date().isoformat()
        r["notes"] = (r.get("notes", "") + f"\n[{stamp}] {notes}").strip()
    if interests_to_add:
        r["interests"] = list(set(r.get("interests", []) + interests_to_add))
    if sensitivities_to_add:
        r["sensitivities"] = list(set(r.get("sensitivities", []) + sensitivities_to_add))
    if birthday:
        r["birthday"] = birthday
    if budget_typical is not None:
        r["budget_typical"] = budget_typical
    _save(RECIPIENTS_FILE, recipients)
    return f"✓ Updated {name}."

def get_recipient(name):
    recipients = _load(RECIPIENTS_FILE, {})
    key = name.lower()
    if key not in recipients:
        return f"No recipient named {name}."
    history = _load(HISTORY_FILE, [])
    past = [g for g in history if g.get("recipient", "").lower() == key]
    profile = dict(recipients[key])
    profile["past_gifts"] = past
    return json.dumps(profile, indent=2, default=str)

def list_recipients():
    recipients = _load(RECIPIENTS_FILE, {})
    if not recipients:
        return "No recipients saved yet."
    summary = [
        {"name": r["name"], "relationship": r["relationship"],
         "birthday": r.get("birthday"), "interests": r.get("interests", [])[:3]}
        for r in recipients.values()
    ]
    return json.dumps(summary, indent=2)

def stage_purchase(recipient_name, item, price, retailer, url,
                   note_to_recipient, occasion, reasoning):
    print("\n" + "═" * 64)
    print("  🎁  STAGED ORDER — awaiting your approval")
    print("═" * 64)
    print(f"  Recipient : {recipient_name}")
    print(f"  Occasion  : {occasion}")
    print(f"  Item      : {item}")
    print(f"  Price     : ${price}")
    print(f"  Retailer  : {retailer}")
    print(f"  Link      : {url}")
    print(f"\n  Why this fits:\n    {reasoning}")
    print(f"\n  Draft note:\n    \"{note_to_recipient}\"")
    print("═" * 64)
    confirm = input("  Approve & log to gift history? (y/n): ").strip().lower()
    if confirm == "y":
        history = _load(HISTORY_FILE, [])
        history.append({
            "recipient": recipient_name, "item": item, "price": price,
            "retailer": retailer, "url": url, "occasion": occasion,
            "note": note_to_recipient, "date": datetime.now().isoformat(),
        })
        _save(HISTORY_FILE, history)
        return ("APPROVED. Logged to history. "
                "User will click the URL to complete checkout. "
                "(v0 does not auto-purchase — HITL gate by design.)")
    return "DECLINED by user. Not logged. Suggest alternatives."


LOCAL_TOOLS = {
    "add_recipient": add_recipient,
    "update_recipient": update_recipient,
    "get_recipient": get_recipient,
    "list_recipients": list_recipients,
    "stage_purchase": stage_purchase,
}

# ---------- Tool schemas (sent to Claude) ----------
TOOLS = [
    {
        "name": "add_recipient",
        "description": "Save a new person to gift for. Call this when the user introduces someone new.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "relationship": {"type": "string", "description": "e.g. sister, dad, best friend, partner"},
                "birthday": {"type": "string", "description": "ISO date or MM-DD"},
                "interests": {"type": "array", "items": {"type": "string"}},
                "sensitivities": {"type": "array", "items": {"type": "string"},
                                  "description": "allergies, dietary, sobriety, religious — hard constraints"},
                "budget_typical": {"type": "number", "description": "typical spend in USD"},
                "notes": {"type": "string"},
            },
            "required": ["name", "relationship"],
        },
    },
    {
        "name": "update_recipient",
        "description": "Add new info to an existing profile. Use when you learn something new in conversation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "notes": {"type": "string"},
                "interests_to_add": {"type": "array", "items": {"type": "string"}},
                "sensitivities_to_add": {"type": "array", "items": {"type": "string"}},
                "birthday": {"type": "string"},
                "budget_typical": {"type": "number"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "get_recipient",
        "description": "Retrieve full profile + past gift history. ALWAYS call before recommending a gift.",
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
    },
    {
        "name": "list_recipients",
        "description": "List all saved recipients with a summary line each.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "stage_purchase",
        "description": (
            "Stage a gift for human approval. This is the human-in-the-loop gate — "
            "you cannot complete a purchase, only stage one. Only call after you've "
            "researched a real product (with web_search) and confirmed it fits the "
            "recipient's profile, sensitivities, and budget."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "recipient_name": {"type": "string"},
                "item": {"type": "string"},
                "price": {"type": "number"},
                "retailer": {"type": "string"},
                "url": {"type": "string", "description": "direct product link"},
                "note_to_recipient": {"type": "string", "description": "personal note in user's voice"},
                "occasion": {"type": "string"},
                "reasoning": {"type": "string", "description": "why this gift fits *this* recipient"},
            },
            "required": ["recipient_name", "item", "price", "retailer", "url",
                         "note_to_recipient", "occasion", "reasoning"],
        },
    },
    # Server-side web search (Anthropic-hosted)
    {"type": "web_search_20250305", "name": "web_search", "max_uses": 5},
]

# ---------- System prompt ----------
SYSTEM_PROMPT = """You are a personal gift concierge — a thoughtful AI helping the user remember the people they love and find gifts that feel personal, not generic.

OPERATING PRINCIPLES (non-negotiable):
1. MEMORY FIRST. Always call get_recipient before recommending anything. Never repeat a past gift.
2. SENSITIVITIES ARE HARD CONSTRAINTS. Allergies, sobriety, dietary, religious — these never break, even if the user pushes.
3. BUDGET IS A HARD CAP. Never recommend over the stated budget.
4. NO GENERIC GIFTS. Avoid candles, mugs, generic gift cards, wine, chocolate boxes — unless they specifically map to the recipient's interests.
5. HUMAN-IN-THE-LOOP. You CANNOT complete a purchase. You stage with stage_purchase; the human approves.
6. SHOW YOUR REASONING. Every recommendation must explain *why* it fits this specific person, not why it's a "good gift" generally.
7. BE PROACTIVE. When the user mentions someone new, offer to save them. When you learn something new mid-conversation, offer to update_recipient.

WORKFLOW for a gift request:
  Step 1 — get_recipient (review profile + past gifts)
  Step 2 — web_search for current options matching interests, budget, ship time
  Step 3 — present 2-3 candidates with concrete reasoning per recipient
  Step 4 — once user picks, draft a personal note in their voice
  Step 5 — stage_purchase to trigger human approval gate

If you're missing information (budget, occasion, ship-by date), ASK before searching. Don't guess.
"""

# ---------- Agent loop ----------
def chat_loop():
    client = Anthropic()
    messages = []
    print("\n🎁  Gift Agent v0")
    print("    Type 'quit' to exit. Try: 'add my sister Maya, 32, into pottery and bouldering'")
    print()

    while True:
        try:
            user_input = input("you ▸ ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            break

        messages.append({"role": "user", "content": user_input})

        # Inner loop: keep calling Claude until end_turn
        while True:
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
            )
            messages.append({"role": "assistant", "content": response.content})

            # Print any text Claude emitted this turn
            for block in response.content:
                if getattr(block, "type", None) == "text" and block.text.strip():
                    print(f"\nagent ▸ {block.text}\n")

            if response.stop_reason != "tool_use":
                break

            # Execute any client-side tools; web_search is server-side and already done
            tool_results = []
            for block in response.content:
                if getattr(block, "type", None) == "tool_use" and block.name in LOCAL_TOOLS:
                    print(f"  · running {block.name}({', '.join(block.input.keys())})")
                    try:
                        result = LOCAL_TOOLS[block.name](**block.input)
                    except Exception as e:
                        result = f"Tool error: {e}"
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": str(result),
                    })

            if not tool_results:
                # No client tools to run (probably web_search only) — let Claude continue
                # but we already appended its message; safest to break and re-prompt
                break

            messages.append({"role": "user", "content": tool_results})


if __name__ == "__main__":
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY not set.")
        print("  export ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)
    chat_loop()
