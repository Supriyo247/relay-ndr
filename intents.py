"""Nearest-neighbour classifier for messages without explicit transaction details.
Use a small, inspectable set of examples. A prediction can only select a question.
"""

import math
import re
from collections import Counter

SEEDS = {
    "date": [
        "bring my parcel another day",
        "try delivering again",
        "come back later",
        "can we move the delivery",
        "send it some other time",
        "reschedule my delivery",
        "dobara bhej dena",
        "baad mein aana",
        "phir se delivery karna",
        "दोबारा भेज दीजिए",
        "बाद में आना",
        "மீண்டும் அனுப்புங்கள்",
        "பிறகு வாருங்கள்",
    ],
    "ADDRESS_ISSUE": [
        "courier went to the wrong building",
        "my house number changed",
        "i moved house",
        "the driver could not find my flat",
        "update my location",
        "wrong street",
        "ghar ka number galat",
        "pata badalna hai",
        "mera ghar shift ho gaya",
        "मकान नंबर बदल गया",
        "गलत जगह गए",
        "வீடு மாறிவிட்டேன்",
        "தவறான தெரு",
    ],
    "COD_NOT_READY": [
        "i have no cash",
        "can i use my card",
        "i need a digital payment option",
        "can i pay in advance",
        "cash nahi hai",
        "paise nahi hain",
        "paisa nahi tha",
        "मेरे पास पैसे नहीं हैं",
        "नकदी नहीं है",
        "கையில் பணம் இல்லை",
        "பணம் செலுத்த வேண்டும்",
    ],
    "CUSTOMER_REFUSED": [
        "someone else placed this order",
        "this package is not mine",
        "i changed my mind",
        "i no longer need the parcel",
        "i already received one",
        "i never bought this",
        "ye mera parcel nahi hai",
        "maine kuch nahi mangaya",
        "मेरा सामान नहीं है",
        "यह मेरा पार्सल नहीं है",
        "இது என்னுடையது அல்ல",
        "நான் வாங்கவில்லை",
    ],
}


def features(text):
    cleaned = " ".join(re.sub(r"[0-9]+", " ", text.casefold()).split())
    padded = " " + cleaned + " "
    return Counter(padded[i : i + 3] for i in range(len(padded) - 2))


def norm(vector):
    return math.sqrt(sum(n * n for n in vector.values())) or 1


def index():
    for label, examples in SEEDS.items():
        for example in examples:
            vec = features(example)
            yield label, vec, norm(vec)


INDEX = tuple(index())


def classify(text):
    query = features(text)
    length = norm(query)
    scores = Counter()
    for label, vec, size in INDEX:
        score = sum(query[token] * n for token, n in vec.items()) / (length * size)
        scores[label] = max(scores[label], score)
    (label, best), (_, second) = scores.most_common(2)
    if best >= 0.48 and best - second >= 0.12:
        return label
    return None
