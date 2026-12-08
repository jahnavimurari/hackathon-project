from datetime import datetime, timezone
from types import SimpleNamespace
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.matching import score_pair

def item(name, description, location="Library", category="Bags", color="blue", brand=""):
    return SimpleNamespace(name=name, description=description, location=location, category=category,
        color=color, brand=brand, occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc))

def test_score_is_bounded_and_explains_fallback():
    score, detail=score_pair(item("Blue backpack", "canvas blue bag"), item("Blue backpack", "canvas blue bag"))
    assert 0 <= score <= 100
    assert detail["method"] == "rule_based_fallback"
    assert detail["image_similarity"] is None
    assert detail["classification"] == "high"

def test_dissimilar_category_reduces_score():
    a=item("Blue backpack", "canvas blue bag")
    b=item("Phone", "black phone", category="Electronics", color="black")
    score,_=score_pair(a,b)
    assert score < 65
