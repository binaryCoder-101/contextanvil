"""A support bot with a long conversation, a help center and a large tool catalog.

30-message chat history (with a tool call), 12 help articles and 40 tools, assembled for a
refund question under three different budgets. Runs offline (no LLM calls):

    uv run python examples/02_support_bot.py
"""

from __future__ import annotations

from typing import Any

from contextanvil import Assembler, Budget, SectionLimit

ARTICLES = {
    "refunds": "How refunds work. You can request a refund within 30 days of delivery. If your "
    "order never arrived, we refund the full amount including shipping, or send a free "
    "replacement. Refunds are issued to the original payment method and appear within 5 "
    "business days. Orders over 500 USD need a manager to approve the refund.",
    "lost-packages": "Lost packages. If tracking has not updated for 7 days, the package is "
    "considered lost. We open a claim with the carrier and you can choose a refund or a "
    "replacement right away; you do not need to wait for the claim to finish.",
    "shipping-times": "Shipping times. Standard shipping takes 3 to 7 business days and express "
    "takes 1 to 2. Orders placed before 2 pm ship the same day.",
    "tracking": "Tracking your order. A tracking link is emailed when your order ships. Tracking "
    "can take 24 hours to show the first scan.",
    "returns": "Returns. Unused items can be returned within 30 days. Print a free return label "
    "from your account page and drop the parcel at any post office.",
    "exchanges": "Exchanges. To swap a size or colour, start a return and place a new order; we "
    "refund the original once it arrives back at our warehouse.",
    "payment-methods": "Payment methods. We accept cards, PayPal and bank transfer. Bank "
    "transfers take up to 3 days to clear before the order ships.",
    "gift-cards": "Gift cards. Gift cards never expire, can be combined with discount codes and "
    "cannot be exchanged for cash.",
    "account": "Your account. Change your password, address and email preferences on the account "
    "page. We never ask for your password by email.",
    "warranty": "Warranty. Electronics have a 2-year warranty. Contact support with your order "
    "number and a photo of the problem.",
    "privacy": "Privacy. We never sell your personal data. You can download or delete your data "
    "from the account page at any time.",
    "loyalty": "Loyalty points. Earn 1 point per dollar and redeem 100 points for 5 dollars off.",
}

TOOL_SPECS = [
    ("lookup_order", "Look up an order by id. Returns status, carrier and ETA.", ["order_id"]),
    ("issue_refund", "Refund an order, fully or partially.", ["order_id", "amount", "reason"]),
    ("send_replacement", "Ship a free replacement for a lost or broken order.", ["order_id"]),
    ("open_carrier_claim", "Open a lost-package claim with the carrier.", ["order_id"]),
    ("escalate_to_manager", "Ask a manager to approve a large refund.", ["order_id", "note"]),
    ("track_package", "Get the latest tracking events for a shipment.", ["tracking_id"]),
    ("update_address", "Change the delivery address of an order.", ["order_id", "address"]),
    ("create_return_label", "Create a prepaid return label.", ["order_id"]),
    ("apply_discount", "Apply a discount code to a cart.", ["cart_id", "code"]),
    ("check_gift_card", "Check a gift card balance.", ["card_number"]),
    ("reset_password", "Send a password reset email.", ["email"]),
    ("update_email_preferences", "Change marketing email settings.", ["customer_id"]),
    ("list_loyalty_points", "Show a customer's loyalty points.", ["customer_id"]),
    ("redeem_points", "Redeem loyalty points for a voucher.", ["customer_id", "points"]),
    ("download_invoice", "Get a PDF invoice for an order.", ["order_id"]),
    ("search_products", "Search the product catalog.", ["query", "category"]),
    ("check_stock", "Check stock for a product in a store.", ["product_id", "store_id"]),
    ("book_repair", "Book a warranty repair.", ["order_id", "issue"]),
    ("schedule_callback", "Schedule a phone call with support.", ["customer_id", "time"]),
    ("translate_text", "Translate a message to another language.", ["text", "language"]),
]
FILLER_TOOLS = [
    "weather_forecast",
    "play_music",
    "set_timer",
    "convert_currency",
    "calculate_tax",
    "find_store",
    "store_hours",
    "newsletter_signup",
    "rate_conversation",
    "submit_feedback",
    "list_categories",
    "compare_products",
    "wishlist_add",
    "wishlist_remove",
    "size_guide",
    "care_instructions",
    "bulk_order_quote",
    "affiliate_signup",
    "job_openings",
    "press_contact",
]


def tool_schema(name: str, description: str, params: list[str]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description + " Returns a JSON object; errors include a message.",
            "parameters": {
                "type": "object",
                "properties": {
                    p: {"type": "string", "description": f"The {p.replace('_', ' ')}."}
                    for p in params
                },
                "required": params[:1],
            },
        },
    }


def build_history() -> list[dict[str, Any]]:
    history: list[dict[str, Any]] = []
    small_talk = [
        ("Do you sell blue sofas?", "Yes, we have three blue sofas in stock."),
        ("What sizes do they come in?", "Two-seat and three-seat."),
        ("Can I pay with PayPal?", "Yes, PayPal is accepted at checkout."),
        ("Do you have a loyalty program?", "Yes, you earn 1 point per dollar spent."),
        ("How do I change my email?", "On the account page, under preferences."),
    ]
    for turn in range(12):
        question, answer = small_talk[turn % len(small_talk)]
        history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
    history += [
        {"role": "user", "content": "I ordered the lamp, order 7781, two weeks ago."},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "lookup_order", "arguments": '{"order_id": "7781"}'},
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_1",
            "content": '{"status": "in transit", "last_scan": "9 days ago", "total_usd": 89}',
        },
        {"role": "assistant", "content": "Order 7781 is in transit; the last scan was 9 days ago."},
        {"role": "user", "content": "That seems really long."},
        {"role": "assistant", "content": "I agree, that is longer than usual."},
    ]
    return history


def main() -> None:
    docs = [{"id": key, "text": text} for key, text in ARTICLES.items()]
    tools = [tool_schema(*spec) for spec in TOOL_SPECS]
    tools += [
        tool_schema(name, f"{name.replace('_', ' ').capitalize()}.", []) for name in FILLER_TOOLS
    ]
    history = build_history()
    query = "My order 7781 still hasn't arrived. Can I get a refund?"
    system = "You are a friendly support agent for an online home-goods shop. Be concise."

    for total in (4000, 1800, 900):
        budget = Budget(
            total=total,
            reserve_output=300,
            # Minimums guarantee some room for docs and tools even when the budget is tight;
            # without the tools minimum, many short history messages would outbid them.
            sections={
                "tools": SectionLimit(min=60, max=total // 3),
                "docs": SectionLimit(min=100),
            },
        )
        result = Assembler(model="gpt-4o-mini", budget=budget).build(
            query=query, system=system, history=history, docs=docs, tools=tools
        )
        report = result.report
        counts = report.counts()
        print(f"=== Budget {total} tokens ===")
        print(
            f"{report.tokens_before:,} -> {report.tokens_after:,} tokens; "
            f"{counts['kept']} kept, {counts['compressed']} compressed, "
            f"{counts['dropped']} dropped"
        )
        print("tools:", ", ".join(t["function"]["name"] for t in result.tools))
        kept_docs = [
            d.item_id
            for d in report.decisions
            if d.section.value == "docs" and d.decision.value != "dropped"
        ]
        print("docs: ", ", ".join(kept_docs))
        print()

    print(result.report.summary(max_rows=None))


if __name__ == "__main__":
    main()
