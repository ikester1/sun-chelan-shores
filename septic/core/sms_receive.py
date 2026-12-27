"""The router firmware's documented incoming-SMS transformation.

The Advantech receive hook passes only the first six words, uppercased and
split on spaces and equals signs. The native router applies this itself; the
simulator and the documentation tools apply it here, so every model of an
incoming text uses the same rule.
"""

import re

PROFILE = {
    "profile": "advantech_6_words",
    "word_limit": 6,
    "description": "First six words; uppercase; split on spaces and equals signs",
}


# Describe the single receive behavior documented by Advantech.
def receive_settings(config):
    return dict(PROFILE)


# Apply the documented firmware transformation to one incoming text.
def prepare(message, config):
    words = [word for word in re.split(r"[\s=]+", message.upper()) if word]
    return {
        **receive_settings(config),
        "message": " ".join(words[: PROFILE["word_limit"]]),
        "truncated": len(words) > PROFILE["word_limit"],
    }
