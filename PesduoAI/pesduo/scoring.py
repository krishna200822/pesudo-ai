import re

from .warehouse import CLASSES, PALETTE

VERSION = "exact-alias-2"
NUMBER_WORDS = dict(
    zip(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen".split(),
        map(str, range(14)),
        strict=True,
    )
)


def normalized(text, program):
    text = " ".join(text.strip().lower().strip(" .!?\n\t`*_\"'").split())
    if re.fullmatch(
        r"(?:i (?:cannot|can't) (?:answer|determine|tell).*)|(?:unable to answer.*)", text
    ):
        return None, "refused"
    category = program["category"]
    if category in {"counting", "containment"}:
        if re.fullmatch(r"[0-9]{1,3}", text):
            return str(int(text)), None
        return (NUMBER_WORDS[text], None) if text in NUMBER_WORDS else (None, "unparseable")
    if category == "attributes":
        options = {key: key for key in PALETTE} | {"grey": "gray"}
    elif category in {"spatial", "occupancy", "alignment"}:
        options = {"yes": "yes", "true": "yes", "no": "no", "false": "no"}
    elif category == "neighbor":
        options = {value: value for value in ("circle", "square", "triangle", "empty")}
    elif category == "comparison":
        options = {"equal": "equal", "same": "equal", "tie": "equal"}
        for kind in program["kinds"]:
            singular, plural = CLASSES[kind]
            options.update({singular: plural, plural: plural})
        if "carton" in program["kinds"]:
            options.update(
                {"cardboard box": "cardboard cartons", "cardboard boxes": "cardboard cartons"}
            )
    else:
        options = {name: name for name, _ in CLASSES.values()}
        options.update(
            {
                "cardboard box": "cardboard carton",
                "carton": "cardboard carton",
                "crate": "braced crate",
                "cone": "safety cone",
            }
        )
    return (options[text], None) if text in options else (None, "unparseable")


def score(response, question):
    if response.refusal:
        return None, "refused"
    value, rejected = normalized(response.text, question["program"])
    if rejected:
        return value, rejected
    return value, "correct" if value == question["expected"] else "incorrect"
