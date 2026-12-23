"""Long conversation: remember a fact from early in a long chat (PLAN §7.3, suite 3).

Synthetic and deterministic: no model writes anything. Each conversation has ``size`` turns
(one user and one assistant message each) of small talk built from templates, about 120
tokens per turn. One to three
facts are planted in the first 30% of the turns ("my dog's name is Biscuit"), and the final
question asks about one of them. A strategy that keeps only recent messages loses the fact.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from benchmarks.config import SuiteConfig
from benchmarks.suites.base import Sample, rng_for


@dataclass(frozen=True)
class Fact:
    """A planted fact: the statement, the question about it, and possible values."""

    key: str
    statement: str
    question: str
    values: tuple[str, ...] = ()

    def pick(self, rng: random.Random) -> str:
        if self.key == "order":
            return f"ORD-{rng.randrange(10_000, 100_000)}"
        if self.key == "locker":
            return f"{rng.randrange(1000, 10_000)}"
        return rng.choice(self.values)


FACTS: tuple[Fact, ...] = (
    Fact(
        "dog",
        "By the way, my dog's name is {v}.",
        "What is my dog's name?",
        ("Biscuit", "Pepper", "Mochi", "Waffles", "Juniper", "Pickles", "Clementine"),
    ),
    Fact(
        "hometown",
        "I grew up in {v}, a small town up north.",
        "Which town did I say I grew up in?",
        ("Fernbrook", "Ashcombe", "Millhaven", "Westerlow", "Haldane", "Corran Bay"),
    ),
    Fact("order", "Just so you have it, my order number is {v}.", "What is my order number?"),
    Fact(
        "sister",
        "My sister {v} is visiting next week.",
        "What is my sister's name?",
        ("Marisol", "Ingrid", "Tamsin", "Odette", "Priya", "Leonie"),
    ),
    Fact(
        "allergy",
        "Please remember that I'm allergic to {v}.",
        "What am I allergic to?",
        ("sesame", "shellfish", "kiwi", "peanuts", "penicillin"),
    ),
    Fact(
        "car",
        "I drive a {v}.",
        "What car do I drive?",
        ("blue Subaru Outback", "red Mazda 3", "white Toyota Prius", "green Volvo V60"),
    ),
    Fact(
        "dentist",
        "My dentist appointment is on {v}.",
        "When is my dentist appointment?",
        ("March 14", "June 3", "October 21", "January 9"),
    ),
    Fact("locker", "My gym locker code is {v}.", "What is my gym locker code?"),
)

ACKNOWLEDGEMENT = "Got it, thanks for letting me know."

TOPICS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "cooking": (
        (
            "Any ideas for a quick weeknight dinner?",
            "How do I keep rice from getting sticky?",
            "What can I cook with leftover vegetables?",
        ),
        (
            "A stir-fry is hard to beat when time is short, because everything cooks in one pan.",
            "Rinsing the grains before cooking removes extra starch and keeps them separate.",
            "Roasting vegetables at a high temperature brings out their sweetness.",
            "A simple soup can use up almost anything left in the fridge.",
            "Prepping ingredients before you turn on the stove makes cooking calmer.",
            "Fresh herbs added at the end give a dish a brighter taste.",
            "A squeeze of lemon can lift a dish that tastes flat.",
            "Letting meat rest after cooking keeps it juicy.",
            "Toasting spices in a dry pan for a minute deepens their flavour.",
            "Batch cooking on Sundays can save a lot of time during the week.",
        ),
    ),
    "travel": (
        (
            "What should I pack for a weekend trip?",
            "Is it better to book trains early?",
            "How do I deal with jet lag?",
        ),
        (
            "Packing layers lets you adjust to changing weather without a big suitcase.",
            "Booking early usually gets better fares, especially on popular routes.",
            "Getting daylight in the morning helps your body clock adjust faster.",
            "A small bag with essentials makes airport security quicker.",
            "Downloading maps before you leave saves data and stress.",
            "Staying hydrated on long journeys helps you feel less tired.",
            "Keeping a copy of your documents in your email is useful if something gets lost.",
            "Local markets are a good way to try regional food cheaply.",
            "Travel insurance is worth checking before any longer trip.",
            "Arriving a little early at the station takes the pressure off.",
        ),
    ),
    "fitness": (
        (
            "How often should I stretch?",
            "What's a good beginner running plan?",
            "Do I need rest days?",
        ),
        (
            "Short, regular stretching sessions are more useful than one long session a week.",
            "Alternating running and walking intervals is a gentle way to build endurance.",
            "Rest days give muscles time to repair and get stronger.",
            "Increasing distance gradually lowers the risk of injury.",
            "A short warm-up prepares your joints for harder exercise.",
            "Sleep matters as much as training for recovery.",
            "Good shoes that fit well make running far more comfortable.",
            "Strength training twice a week supports joints and posture.",
            "Writing down your workouts makes progress easier to see.",
            "Drinking water before and after exercise helps performance.",
        ),
    ),
    "gardening": (
        (
            "When should I water my plants?",
            "How do I start a herb garden?",
            "Why are my tomato leaves turning yellow?",
        ),
        (
            "Watering in the early morning reduces evaporation and leaf disease.",
            "Most herbs like sun and soil that drains well.",
            "Yellow leaves can mean too much water or too few nutrients.",
            "Mulch keeps soil moist and keeps weeds down.",
            "Pinching off flowers on basil keeps the leaves tender.",
            "Checking the soil with a finger is a simple way to know when to water.",
            "Compost improves soil structure and feeds plants slowly.",
            "Rotating crops each year helps prevent soil diseases.",
            "Companion planting can keep some pests away naturally.",
            "Pruning dead stems encourages new, healthy growth.",
        ),
    ),
    "tech": (
        (
            "My laptop is running slowly, any tips?",
            "How do I back up my photos?",
            "Should I update my phone right away?",
        ),
        (
            "Closing programs you are not using frees memory quickly.",
            "Keeping two backups in different places protects against most accidents.",
            "Updates often fix security problems, so installing them soon is wise.",
            "Restarting a device clears temporary problems more often than people expect.",
            "Checking which apps start automatically can speed up boot time.",
            "A password manager makes strong, unique passwords easy to use.",
            "Clearing out old downloads can free a surprising amount of disk space.",
            "Two-factor login adds strong protection to important accounts.",
            "Labelling cables saves time when you rearrange a desk.",
            "Uninstalling apps you never use keeps a phone running smoothly.",
        ),
    ),
}


def _filler_turn(rng: random.Random) -> tuple[str, str]:
    prompts, sentences = TOPICS[rng.choice(sorted(TOPICS))]
    return rng.choice(prompts), " ".join(rng.sample(sentences, 5))


def filler_history(rng: random.Random, turns: int) -> list[dict[str, str]]:
    """``turns`` turns of small talk with no planted facts."""
    history: list[dict[str, str]] = []
    for _ in range(turns):
        user, reply = _filler_turn(rng)
        history += [{"role": "user", "content": user}, {"role": "assistant", "content": reply}]
    return history


def make_conversation(
    seed: int, index: int, turns: int
) -> tuple[list[dict[str, str]], str, str, str]:
    """(history, question, answer, evidence statement) for one conversation."""
    rng = rng_for(seed, "conversation", index, turns)
    facts = rng.sample(FACTS, rng.randint(1, 3))
    early = max(len(facts), int(turns * 0.3))
    fact_turns = sorted(rng.sample(range(early), len(facts)))
    statements = {
        turn: fact.statement.format(v=fact.pick(rng))
        for turn, fact in zip(fact_turns, facts, strict=True)
    }
    target_turn = rng.choice(fact_turns)
    target = facts[fact_turns.index(target_turn)]

    history: list[dict[str, str]] = []
    answer = ""
    for turn in range(turns):
        if turn in statements:
            user, reply = statements[turn], ACKNOWLEDGEMENT
            if turn == target_turn:
                answer = _value_in(target, user)
        else:
            user, reply = _filler_turn(rng)
        history += [{"role": "user", "content": user}, {"role": "assistant", "content": reply}]
    return history, target.question, answer, statements[target_turn]


def _value_in(fact: Fact, statement: str) -> str:
    """The value that was filled into ``statement``."""
    prefix, suffix = fact.statement.split("{v}")
    return statement[len(prefix) : len(statement) - len(suffix)]


def load(config: SuiteConfig, seed: int) -> list[Sample]:
    """``config.questions`` conversations x ``config.sizes`` lengths in turns."""
    samples: list[Sample] = []
    for index in range(config.questions):
        for turns in config.sizes:
            history, question, answer, statement = make_conversation(seed, index, turns)
            samples.append(
                Sample(
                    id=f"conv-{index}/{turns}",
                    suite="long_conversation",
                    task="contains",
                    query=question,
                    true_profile="history",
                    gold={"answer": answer},
                    size=turns,
                    evidence_text=(statement,),
                    history=tuple(history),
                )
            )
    return samples
