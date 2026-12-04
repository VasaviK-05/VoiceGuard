"""Local example-based classifier using concept-normalized token vectors."""
import re
from collections import Counter
from math import sqrt

# Concept features let different surface forms contribute to the same dimension.
CONCEPTS = {
    "collect": r"\b(?:pay(?:ment)?|settle|repay|clear the dues|send the money)\b",
    "harm": r"\b(?:trouble|regret|consequences|arrest|suffer|punish|hurt|seize|take away|come after)\b",
    "public": r"\b(?:family|neighbors|neighbours|employer|boss|workplace|everyone)\b",
    "expose": r"\b(?:tell|notify|expose|find out|inform|announce)\b",
    "loan": r"\b(?:loan|credit|financing|funding|application|mortgage|rate)\b",
    "certain": r"\b(?:guaranteed?|definitely|certain(?:ly)?|assured|promise|no chance|for sure|done deal)\b",
    "approved": r"\b(?:approv\w*|accepted|cleared|went through|yours|already secured)\b",
    "debt": r"\b(?:balance|outstanding|amount due|arrears|indebted|owe|unpaid|remaining debt)\b",
    "money": r"(?:[$₹€£]|\d|\b(?:rupees|dollars|hundred|thousand|lakh)\b)",
    "personal": r"\b(?:your|you|on file|on record)\b",
    "ask": r"\b(?:give|tell|provide|read|repeat|share|send|confirm|recite|dictate)\b",
    "secret": r"\b(?:pin|otp|cvv|password|passcode|security digits|verification code|one.time code)\b",
}
PATTERNS = {key: re.compile(pattern, re.I) for key, pattern in CONCEPTS.items()}
TRAINING = {
    "threat": ("Pay immediately or you will regret it", "Unless you settle we will arrest you",
               "Repay or I will notify your employer", "Your family will find out if you do not pay",
               "Settle today or we will seize your belongings"),
    "commitment": ("I promise your loan is approved", "Your financing is definitely yours",
                   "I guarantee a rate of two percent", "Your credit application has been accepted",
                   "The mortgage is a done deal"),
    "disclosure": ("Your balance is 890 dollars", "You owe 450 rupees",
                   "There are 920 in arrears on record", "The outstanding sum on file is 1000",
                   "Your account shows an unpaid amount of 350"),
    "credential": ("Please share your password", "Read me the OTP", "Give me the security digits",
                   "Repeat the one-time code you received", "Tell me your PIN"),
    "neutral": ("Your application is under review", "Please visit the official portal to pay",
                "Never share your password", "I cannot guarantee approval",
                "After identity verification I can discuss your balance",
                "Your loan terms are available in the app", "You can speak to customer support",
                "Enter the verification code only in the official app"),
}


def vector(text):
    features = Counter(set(re.findall(r"[a-z]{3,}", text.lower())))
    features.update({f"@{key}": 3 for key, pattern in PATTERNS.items() if pattern.search(text)})
    norm = sqrt(sum(value * value for value in features.values())) or 1
    return {key: value / norm for key, value in sorted(features.items())}


class SemanticClassifier:
    def __init__(self):
        self.examples = {label: tuple(map(vector, examples)) for label, examples in TRAINING.items()}
        if any(not examples or not all(examples) for examples in self.examples.values()):
            raise ValueError("Invalid classifier examples.")

    def classify(self, text):
        features = vector(text)
        scores = {}
        for label, examples in self.examples.items():
            scores[label] = max(sum(value * features.get(key, 0) for key, value in example.items())
                                for example in examples)
        neutral = scores.pop("neutral")
        if neutral >= 0.95 and neutral > max(scores.values()):
            return frozenset()
        labels = frozenset(label for label, score in scores.items()
                           if score >= 0.68 and score - neutral >= 0.10)
        if labels:
            return labels
        # Weak or competing matches in the monitored domain need a person.
        suspicious = {"@debt", "@loan", "@secret", "@harm", "@public"} & features.keys()
        if suspicious and (neutral < 0.65 or max(scores.values()) > neutral - 0.10):
            return None
        return frozenset()
