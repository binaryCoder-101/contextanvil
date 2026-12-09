"""Quickstart: fit a small prompt into a tight budget and print the report.

Runs offline (no LLM calls). Run with:  uv run python examples/01_quickstart.py
"""

from contextanvil import Assembler, Budget, SectionLimit

docs = [
    {
        "id": "refund-policy",
        "text": (
            "Refunds are available within 30 days of delivery. If an order never arrives, "
            "we refund it in full or send a replacement, whichever you prefer. Refunds go "
            "back to the original payment method within 5 business days."
        ),
    },
    {
        "id": "shipping",
        "text": (
            "Standard shipping takes 3 to 7 business days; express takes 1 to 2. You get a "
            "tracking number by email as soon as your order ships."
        ),
    },
    {"id": "gift-cards", "text": "Gift cards never expire and cannot be exchanged for cash."},
]

tools = [
    {
        "type": "function",
        "function": {
            "name": "issue_refund",
            "description": "Refund an order. Use only after confirming the order id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order to refund."},
                    "reason": {"type": "string", "description": "Why the customer wants it."},
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "play_music",
            "description": "Play a song on the store's speakers.",
            "parameters": {"type": "object", "properties": {"song": {"type": "string"}}},
        },
    },
]

assembler = Assembler(
    model="gpt-4o-mini",
    budget=Budget(total=400, reserve_output=100, sections={"tools": SectionLimit(max=120)}),
)

result = assembler.build(
    query="My order hasn't arrived. Can I get a refund?",
    system="You are a helpful support agent for an online shop.",
    history=[
        {"role": "user", "content": "Hi! I ordered a lamp two weeks ago."},
        {"role": "assistant", "content": "Thanks for reaching out. How can I help?"},
    ],
    docs=docs,
    tools=tools,
)

print(result.report.summary())
print()
print(
    f"Sending {len(result.messages)} messages and {len(result.tools)} tool(s), "
    f"{result.total_tokens} tokens in total."
)
for message in result.messages:
    preview = str(message["content"]).replace("\n", " ")[:70]
    print(f"  {message['role']:<9} {preview}")
