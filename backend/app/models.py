from datetime import datetime, timezone
from werkzeug.security import generate_password_hash, check_password_hash
from . import db

def now(): return datetime.now(timezone.utc)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), default="user", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False)
    def set_password(self, value): self.password_hash = generate_password_hash(value)
    def check_password(self, value): return check_password_hash(self.password_hash, value)
    def public(self): return {"id": self.id, "name": self.name, "email": self.email, "role": self.role}

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    kind = db.Column(db.String(8), nullable=False, index=True)  # lost/found
    name = db.Column(db.String(140), nullable=False)
    category = db.Column(db.String(40), nullable=False, index=True)
    description = db.Column(db.Text, nullable=False)
    location = db.Column(db.String(180), nullable=False)
    occurred_at = db.Column(db.DateTime(timezone=True), nullable=False)
    color = db.Column(db.String(80), default="")
    brand = db.Column(db.String(100), default="")
    image_url = db.Column(db.String(500), default="")
    status = db.Column(db.String(30), default="Open", nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False)
    owner = db.relationship("User")
    def public(self, private=False):
        result = {"id": self.id, "kind": self.kind, "name": self.name, "category": self.category,
          "description": self.description, "location": self.location, "occurred_at": self.occurred_at.isoformat(),
          "color": self.color, "brand": self.brand, "image_url": self.image_url, "status": self.status,
          "created_at": self.created_at.isoformat()}
        if private: result["owner"] = self.owner.public()
        return result

class Match(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    lost_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=False, index=True)
    found_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=False, index=True)
    score = db.Column(db.Integer, nullable=False)
    explanation = db.Column(db.JSON, nullable=False)
    status = db.Column(db.String(30), default="Potential", nullable=False)
    notified = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False)
    lost = db.relationship("Item", foreign_keys=[lost_id])
    found = db.relationship("Item", foreign_keys=[found_id])
    __table_args__ = (db.UniqueConstraint("lost_id", "found_id", name="uq_match_pair"),)

class Verification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    question = db.Column(db.String(300), nullable=False)
    answer_hash = db.Column(db.String(256), nullable=False)
    status = db.Column(db.String(24), default="Pending", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False)
    match = db.relationship("Match")

class AgentExecutionLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=True, index=True)
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), nullable=True, index=True)
    agent_name = db.Column(db.String(80), nullable=False)
    task = db.Column(db.String(200), nullable=False)
    status = db.Column(db.String(24), nullable=False)
    result_summary = db.Column(db.String(300), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False, index=True)

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    title = db.Column(db.String(140), nullable=False)
    message = db.Column(db.String(400), nullable=False)
    kind = db.Column(db.String(40), default="info", nullable=False)
    link = db.Column(db.String(120), default="/matches", nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False, index=True)
    def public(self):
        return {
            "id": self.id,
            "title": self.title,
            "message": self.message,
            "kind": self.kind,
            "link": self.link,
            "is_read": self.is_read,
            "created_at": self.created_at.isoformat(),
        }

class RecoveryRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), nullable=True, index=True)
    lost_item_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=True, index=True)
    found_item_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    finder_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    handover_note = db.Column(db.String(400), default="", nullable=False)
    recovered_at = db.Column(db.DateTime(timezone=True), default=now, nullable=False, index=True)
    lost_item = db.relationship("Item", foreign_keys=[lost_item_id])
    found_item = db.relationship("Item", foreign_keys=[found_item_id])
    def public(self):
        return {
            "id": self.id,
            "match_id": self.match_id,
            "lost_item": self.lost_item.public() if self.lost_item else None,
            "found_item": dict(self.found_item.public(), description="Verified recovery.", color="", brand="") if self.found_item else None,
            "handover_note": self.handover_note,
            "recovered_at": self.recovered_at.isoformat(),
        }
