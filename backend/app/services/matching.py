from difflib import SequenceMatcher
from datetime import timezone

class ImageIntelligenceAgent:
    name = "image"
    def compare(self, lost, found):
        # No CV model is configured in the starter; never fabricate an image score.
        return None

class DescriptionAgent:
    name = "description"
    def compare(self, a, b):
        left = f"{a.name} {a.description} {a.color} {a.brand}".lower()
        right = f"{b.name} {b.description} {b.color} {b.brand}".lower()
        return round(SequenceMatcher(None, left, right).ratio() * 100)

class LocationTimeAgent:
    name = "location_time"
    def compare(self, a, b):
        loc = round(SequenceMatcher(None, a.location.lower(), b.location.lower()).ratio() * 100)
        at = a.occurred_at.replace(tzinfo=timezone.utc) if a.occurred_at.tzinfo is None else a.occurred_at
        bt = b.occurred_at.replace(tzinfo=timezone.utc) if b.occurred_at.tzinfo is None else b.occurred_at
        days = abs((at - bt).total_seconds()) / 86400
        time = max(0, round(100 * (1 - days / 30)))
        return loc, time

def score_pair(lost, found):
    image = ImageIntelligenceAgent().compare(lost, found)
    desc = DescriptionAgent().compare(lost, found)
    loc, time = LocationTimeAgent().compare(lost, found)
    category = 100 if lost.category.casefold() == found.category.casefold() else 0
    # In fallback mode, normalize the configured non-image weights (25/15/15/10).
    # Category is included in attribute similarity, rather than inventing an image score.
    observed = [100 if lost.category.casefold() == found.category.casefold() else 0]
    observed.extend(100 if x.casefold() == y.casefold() else 0 for x, y in ((lost.color, found.color), (lost.brand, found.brand)) if x and y)
    attrs = round(sum(observed) / len(observed))
    weights = {"description": 25/65, "location": 15/65, "time": 15/65, "attributes": 10/65}
    parts = {"description": desc, "location": loc, "time": time, "attributes": attrs, "category": category}
    score = round(sum(parts[k] * v for k, v in weights.items()))
    return score, {"method": "rule_based_fallback", "image_similarity": image, "components": parts,
                   "classification": "high" if score >= 85 else "medium" if score >= 65 else "low",
                   "note": "Similarity is not proof of ownership."}

class DecisionAgent:
    name = "decision"
    def decide(self, score): return score >= 65

class VerificationAgent:
    name = "verification"
    def question(self, item):
        prompts = []
        if getattr(item, "brand", None):
            prompts.append(f"What brand or manufacturer is your {item.category.lower()}?")
        if getattr(item, "color", None):
            prompts.append(f"What primary color or finish does this {item.category.lower()} have?")
        prompts.append(f"Describe one private identifying mark, accessory, or content inside your {item.category.lower()} that is not shown in the public listing.")
        return " ".join(prompts)

class NotificationAgent:
    name = "notification"
    def notification(self, match):
        return {
            "match_id": match.id,
            "score": match.score,
            "type": "high_confidence_match" if match.score >= 85 else "potential_match",
            "title": "High-confidence match found" if match.score >= 85 else "Potential match found",
            "message": f"A {match.score}% similarity match was identified for '{match.lost.name}'.",
        }

def run_matching(lost, found):
    # Six focused agents: image, description, location/time, decision, verification, notification.
    score, explanation = score_pair(lost, found)
    return score, explanation
