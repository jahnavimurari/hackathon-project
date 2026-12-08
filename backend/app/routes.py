from datetime import datetime, timezone, timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import os
from flask import Blueprint, abort, jsonify, request, send_from_directory
from sqlalchemy import or_, case, func
from PIL import Image, UnidentifiedImageError
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required
from werkzeug.security import generate_password_hash
from sqlalchemy.exc import IntegrityError
from . import db
from .models import User, Item, Match, Verification, AgentExecutionLog, Notification, RecoveryRecord
from .services.matching import run_matching, DecisionAgent, VerificationAgent, NotificationAgent

api = Blueprint("api", __name__)
UPLOAD_DIR = Path("/tmp/uploads") if os.getenv("VERCEL") == "1" else Path(__file__).resolve().parents[1] / "uploads"
CATEGORIES = {"Electronics", "ID Cards", "Wallets", "Bags", "Books", "Clothing", "Accessories", "Keys", "Other"}
ALLOWED_STATUSES = {"Open", "Matching", "Verification Pending", "Under Admin Review", "Approved", "Recovered", "Closed"}


def err(message, status=400):
    return jsonify({"error": message}), status


def current_user():
    user = db.session.get(User, int(get_jwt_identity()))
    if user is None:
        abort(401, description="Account no longer exists. Please sign in again.")
    return user


def _notify(user_id, title, message, kind="info", link="/matches"):
    if not user_id:
        return
    db.session.add(Notification(user_id=user_id, title=title[:140], message=message[:400], kind=kind[:40], link=link[:120]))


def _valid_image_url(value):
    val = str(value or "").strip()[:500]
    if not val:
        return ""
    if val.startswith("/api/uploads/") or val.startswith("http://") or val.startswith("https://"):
        return val
    return None


def _serialize_item_for_browse(item):
    if item.kind == "lost":
        return item.public()
    return dict(item.public(), description="Details shared after ownership verification.", color="", brand="")


@api.post("/uploads")
@jwt_required()
def upload_image():
    image = request.files.get("file")
    if not image or not image.filename:
        return err("Choose an image to upload.")
    extension = Path(image.filename).suffix.lower()
    raw = image.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        return err("Image must be 5 MB or smaller.", 413)
    formats = {
        ".jpg": raw.startswith(b"\xff\xd8\xff"),
        ".jpeg": raw.startswith(b"\xff\xd8\xff"),
        ".png": raw.startswith(b"\x89PNG\r\n\x1a\n"),
        ".webp": len(raw) > 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP",
    }
    if extension not in formats or not formats[extension]:
        return err("Upload a valid JPG, PNG, or WEBP image.")
    try:
        decoded = Image.open(BytesIO(raw))
        if decoded.width > 10000 or decoded.height > 10000 or decoded.width * decoded.height > 25_000_000:
            return err("Image dimensions must be at most 10000 pixels per side and 25 megapixels total.")
        decoded.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return err("The uploaded file is not a valid image.")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}{extension}"
    (UPLOAD_DIR / filename).write_bytes(raw)
    return jsonify({"image_url": f"/api/uploads/{filename}", "size": len(raw)}), 201


@api.get("/uploads/<filename>")
def uploaded_image(filename):
    if not filename.endswith((".jpg", ".jpeg", ".png", ".webp")) or len(filename) > 45:
        return err("Image not found.", 404)
    return send_from_directory(UPLOAD_DIR, filename, conditional=True, max_age=3600)


@api.post("/auth/register")
def register():
    d = request.get_json(silent=True) or {}
    name = str(d.get("name", "")).strip()
    email = str(d.get("email", "")).strip().lower()
    password = str(d.get("password", ""))
    if not name or "@" not in email or len(password) < 10:
        return err("Name, valid email, and password of at least 10 characters are required.")
    if User.query.filter_by(email=email).first():
        return err("Email already registered.", 409)
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    role = "admin" if admin_email and email == admin_email else "user"
    u = User(name=name, email=email, role=role)
    u.set_password(password)
    db.session.add(u)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return err("Email already registered.", 409)
    return jsonify({"token": create_access_token(identity=str(u.id)), "user": u.public()}), 201


@api.post("/auth/login")
def login():
    d = request.get_json(silent=True) or {}
    u = User.query.filter_by(email=str(d.get("email", "")).strip().lower()).first()
    if not u or not u.check_password(str(d.get("password", ""))):
        return err("Invalid email or password.", 401)
    return jsonify({"token": create_access_token(identity=str(u.id)), "user": u.public()})


@api.get("/auth/me")
@jwt_required()
def me():
    return jsonify({"user": current_user().public()})


@api.post("/items/<kind>")
@jwt_required()
def create_item(kind):
    if kind not in ("lost", "found"):
        return err("Kind must be lost or found.")
    d = request.get_json(silent=True) or {}
    required = ("name", "category", "description", "location", "occurred_at")
    if any(not str(d.get(k, "")).strip() for k in required):
        return err("Complete all required item fields.")
    if d["category"] not in CATEGORIES:
        return err("Unsupported category.")
    try:
        when = datetime.fromisoformat(str(d["occurred_at"]).replace("Z", "+00:00"))
    except ValueError:
        return err("occurred_at must be an ISO timestamp.")
    image_url = _valid_image_url(d.get("image_url", ""))
    if image_url is None:
        return err("Image URL must be an uploaded image path or an http(s) URL.")
    user = current_user()
    item = Item(
        owner_id=user.id,
        kind=kind,
        name=d["name"].strip()[:140],
        category=d["category"],
        description=d["description"].strip()[:3000],
        location=d["location"].strip()[:180],
        occurred_at=when,
        color=str(d.get("color", "")).strip()[:80],
        brand=str(d.get("brand", "")).strip()[:100],
        image_url=image_url,
    )
    db.session.add(item)
    db.session.flush()
    opposite = Item.query.filter_by(kind="found" if kind == "lost" else "lost", status="Open").all()
    matches_found = 0
    for other in opposite:
        lost, found = (item, other) if kind == "lost" else (other, item)
        score, explanation = run_matching(lost, found)
        is_match = DecisionAgent().decide(score)
        log_specs = [
            (
                "Image Intelligence Agent",
                "Compare report photographs",
                "unavailable" if explanation["image_similarity"] is None else "completed",
                "No vision model configured; image score omitted." if explanation["image_similarity"] is None else "Image similarity evaluated.",
            ),
            (
                "Description Understanding Agent",
                "Compare descriptions and attributes",
                "completed",
                f"Description similarity: {explanation['components']['description']}%",
            ),
            (
                "Location & Time Agent",
                "Compare report locations and timestamps",
                "completed",
                f"Location {explanation['components']['location']}%; time {explanation['components']['time']}%",
            ),
            (
                "Matching & Decision Agent",
                "Calculate and classify the candidate score",
                "completed",
                f"Candidate scored {score}% ({explanation['classification']}).",
            ),
            (
                "Ownership Verification Agent",
                "Prepare private ownership check",
                "not_started",
                "Verification will begin only if an owner starts a claim.",
            ),
            (
                "Notification & Recovery Agent",
                "Notify report owners and coordinate handover",
                "completed" if is_match else "not_started",
                "In-app match notification created." if is_match else "Score below notification threshold.",
            ),
        ]
        explanation["agent_activity"] = [
            {"agent": agent, "task": task, "status": status, "summary": summary}
            for agent, task, status, summary in log_specs
        ]
        for agent, task, status, summary in log_specs:
            db.session.add(AgentExecutionLog(item_id=item.id, agent_name=agent, task=task, status=status, result_summary=summary))
        if is_match and not Match.query.filter_by(lost_id=lost.id, found_id=found.id).first():
            m = Match(lost_id=lost.id, found_id=found.id, score=score, explanation=explanation, notified=True)
            db.session.add(m)
            db.session.flush()
            payload = NotificationAgent().notification(m)
            _notify(lost.owner_id, payload["title"], payload["message"], payload["type"], "/matches")
            if found.owner_id != lost.owner_id:
                _notify(found.owner_id, "Potential match for found item", f"A {score}% match was found for your '{found.name}' report.", payload["type"], "/matches")
            matches_found += 1
    db.session.commit()
    return jsonify({
        "item": item.public(),
        "matches_found": matches_found,
        "message": f"Report saved; {matches_found} potential match{'es' if matches_found != 1 else ''} identified." if matches_found else "Report saved; potential matches analyzed.",
    }), 201


@api.get("/items")
@jwt_required()
def items():
    q = Item.query
    if request.args.get("kind") in ("lost", "found"):
        q = q.filter_by(kind=request.args["kind"])
    if request.args.get("category"):
        q = q.filter(Item.category == request.args["category"])
    if request.args.get("status"):
        q = q.filter(Item.status == request.args["status"])
    if request.args.get("location"):
        q = q.filter(Item.location.ilike(f"%{request.args['location'][:100]}%"))
    term = request.args.get("q", "").strip()[:120]
    if term:
        q = q.filter(or_(Item.name.ilike(f"%{term}%"), Item.description.ilike(f"%{term}%"), Item.category.ilike(f"%{term}%"), Item.location.ilike(f"%{term}%")))
    try:
        if request.args.get("date_from"):
            q = q.filter(Item.occurred_at >= datetime.fromisoformat(request.args["date_from"]).replace(tzinfo=timezone.utc))
        if request.args.get("date_to"):
            end_date = datetime.fromisoformat(request.args["date_to"]).date() + timedelta(days=1)
            q = q.filter(Item.occurred_at < datetime.combine(end_date, datetime.min.time(), tzinfo=timezone.utc))
    except ValueError:
        return err("Dates must use ISO format (YYYY-MM-DD).")
    sort = request.args.get("sort", "newest")
    if sort == "oldest":
        ordering = Item.created_at.asc()
    elif sort == "name":
        ordering = Item.name.asc()
    elif sort == "relevant" and term:
        ordering = case((Item.name.ilike(f"%{term}%"), 0), (Item.category.ilike(f"%{term}%"), 1), else_=2)
    else:
        ordering = Item.created_at.desc()
    page = max(1, request.args.get("page", 1, type=int))
    rows = q.order_by(ordering).paginate(page=page, per_page=12, error_out=False)
    # Preserve exact sorted order while redacting found-item ownership clues.
    return jsonify({
        "items": [_serialize_item_for_browse(x) for x in rows.items],
        "page": page,
        "pages": rows.pages,
        "total": rows.total,
    })


@api.get("/items/<int:item_id>")
@jwt_required()
def item_detail(item_id):
    item = db.session.get(Item, item_id)
    if not item:
        return err("Report not found.", 404)
    uid = current_user().id
    data = item.public()
    if item.kind == "found" and item.owner_id != uid and current_user().role != "admin":
        data.update(description="Details shared after ownership verification.", color="", brand="")
    return jsonify({"item": data})


@api.put("/items/<int:item_id>")
@jwt_required()
def update_item(item_id):
    item = db.session.get(Item, item_id)
    user = current_user()
    if not item or (item.owner_id != user.id and user.role != "admin"):
        return err("Report unavailable.", 404)
    d = request.get_json(silent=True) or {}
    if "name" in d and str(d["name"]).strip():
        item.name = str(d["name"]).strip()[:140]
    if "category" in d:
        if d["category"] not in CATEGORIES:
            return err("Unsupported category.")
        item.category = d["category"]
    if "description" in d and str(d["description"]).strip():
        item.description = str(d["description"]).strip()[:3000]
    if "location" in d and str(d["location"]).strip():
        item.location = str(d["location"]).strip()[:180]
    if "color" in d:
        item.color = str(d["color"]).strip()[:80]
    if "brand" in d:
        item.brand = str(d["brand"]).strip()[:100]
    if "status" in d:
        if d["status"] not in ALLOWED_STATUSES:
            return err("Unsupported status.")
        prev_status = item.status
        item.status = d["status"]
        if d["status"] == "Recovered" and prev_status != "Recovered":
            db.session.add(RecoveryRecord(
                lost_item_id=item.id if item.kind == "lost" else None,
                found_item_id=item.id if item.kind == "found" else None,
                owner_id=item.owner_id,
                handover_note=str(d.get("handover_note", "Marked as recovered by report owner."))[:400],
            ))
    db.session.commit()
    return jsonify({"item": item.public()})


@api.delete("/items/<int:item_id>")
@jwt_required()
def delete_item(item_id):
    item = db.session.get(Item, item_id)
    user = current_user()
    if not item or (item.owner_id != user.id and user.role != "admin"):
        return err("Report unavailable.", 404)
    related_matches = Match.query.filter(or_(Match.lost_id == item.id, Match.found_id == item.id)).all()
    for m in related_matches:
        Verification.query.filter_by(match_id=m.id).delete()
        AgentExecutionLog.query.filter_by(match_id=m.id).delete()
        RecoveryRecord.query.filter_by(match_id=m.id).delete()
        db.session.delete(m)
    AgentExecutionLog.query.filter_by(item_id=item.id).delete()
    RecoveryRecord.query.filter(or_(RecoveryRecord.lost_item_id == item.id, RecoveryRecord.found_item_id == item.id)).delete()
    db.session.delete(item)
    db.session.commit()
    return jsonify({"deleted": True})


@api.get("/items/mine")
@jwt_required()
def my_items():
    return jsonify({"items": [x.public() for x in Item.query.filter_by(owner_id=current_user().id).order_by(Item.created_at.desc()).all()]})


@api.get("/matches")
@jwt_required()
def matches():
    uid = current_user().id
    rows = Match.query.join(Item, Match.lost_id == Item.id).filter(Item.owner_id == uid).all()
    rows += Match.query.join(Item, Match.found_id == Item.id).filter(Item.owner_id == uid).all()
    unique = {m.id: m for m in rows}
    ordered = sorted(unique.values(), key=lambda m: (-m.score, -m.id))
    result = []
    for m in ordered:
        reveal_found = m.status in ("Approved", "Recovered") or m.found.owner_id == uid
        found_payload = m.found.public() if reveal_found else dict(m.found.public(), description="Details shared after ownership verification.", color="", brand="")
        latest_verification = Verification.query.filter_by(match_id=m.id).order_by(Verification.created_at.desc()).first()
        result.append({
            "id": m.id,
            "score": m.score,
            "explanation": m.explanation,
            "status": m.status,
            "can_claim": m.lost.owner_id == uid and m.status in ("Potential", "Matching"),
            "can_confirm_recovery": m.lost.owner_id == uid and m.status == "Approved",
            "verification_status": latest_verification.status if latest_verification else None,
            "lost": m.lost.public(),
            "found": found_payload,
        })
    return jsonify({"matches": result})


@api.post("/matches/<int:match_id>/dismiss")
@jwt_required()
def dismiss_match(match_id):
    m = db.session.get(Match, match_id)
    uid = current_user().id
    if not m or uid not in (m.lost.owner_id, m.found.owner_id):
        return err("Match unavailable.", 404)
    m.status = "Dismissed"
    db.session.commit()
    return jsonify({"status": m.status})


@api.post("/items/<int:item_id>/claim")
@jwt_required()
def claim_found_item(item_id):
    found = db.session.get(Item, item_id)
    uid = current_user().id
    if not found or found.kind != "found":
        return err("Found report unavailable.", 404)
    lost_id = (request.get_json(silent=True) or {}).get("lost_item_id")
    lost = db.session.get(Item, lost_id) if lost_id else None
    if not lost or lost.kind != "lost" or lost.owner_id != uid:
        return err("Select one of your lost reports to start a claim.")
    m = Match.query.filter_by(lost_id=lost.id, found_id=found.id).first()
    if not m:
        score, explanation = run_matching(lost, found)
        m = Match(lost_id=lost.id, found_id=found.id, score=score, explanation=explanation, status="Potential")
        db.session.add(m)
        db.session.flush()
    existing_pending = Verification.query.filter_by(match_id=m.id, user_id=uid, status="Pending").first()
    if existing_pending:
        return jsonify({"match_id": m.id, "verification_id": existing_pending.id, "question": existing_pending.question, "status": existing_pending.status}), 200
    attempts = Verification.query.filter_by(match_id=m.id, user_id=uid).count()
    if attempts >= 3:
        return err("Maximum verification attempts reached for this match. Please contact an administrator.", 429)
    question = VerificationAgent().question(found)
    v = Verification(match_id=m.id, user_id=uid, question=question, answer_hash="")
    db.session.add(v)
    m.status = "Verification Pending"
    _notify(uid, "Ownership verification started", f"Answer the private verification prompt for '{found.name}'.", "verification_requested", "/matches")
    db.session.commit()
    return jsonify({"match_id": m.id, "verification_id": v.id, "question": question, "status": v.status}), 201


@api.post("/matches/<int:match_id>/claim")
@jwt_required()
def claim(match_id):
    m = db.session.get(Match, match_id)
    u = current_user()
    if not m or u.id != m.lost.owner_id:
        return err("Match unavailable.", 404)
    existing_pending = Verification.query.filter_by(match_id=m.id, user_id=u.id, status="Pending").first()
    if existing_pending:
        return jsonify({"verification_id": existing_pending.id, "question": existing_pending.question, "status": existing_pending.status}), 200
    attempts = Verification.query.filter_by(match_id=m.id, user_id=u.id).count()
    if attempts >= 3:
        return err("Maximum verification attempts reached for this match.", 429)
    question = VerificationAgent().question(m.found)
    v = Verification(match_id=m.id, user_id=u.id, question=question, answer_hash="")
    db.session.add(v)
    m.status = "Verification Pending"
    _notify(u.id, "Ownership verification started", f"Verification prompt ready for '{m.lost.name}'.", "verification_requested", "/matches")
    db.session.commit()
    return jsonify({"verification_id": v.id, "question": question, "status": v.status}), 201


@api.post("/verification/<int:verification_id>/submit")
@jwt_required()
def verify(verification_id):
    v = db.session.get(Verification, verification_id)
    if not v or v.user_id != current_user().id:
        return err("Verification unavailable.", 404)
    answer = str((request.get_json(silent=True) or {}).get("answer", "")).strip()
    if len(answer) < 12:
        return err("Please provide a more detailed response.")
    # Human/admin review is required; responses are never automatically treated as ownership proof.
    v.answer_hash = generate_password_hash(answer)
    v.status = "Under Admin Review"
    v.match.status = v.status
    _notify(v.user_id, "Verification submitted", "Your ownership verification response is under administrator review.", "admin_review", "/matches")
    for admin in User.query.filter_by(role="admin").all():
        _notify(admin.id, "Claim awaiting review", f"A verification claim for '{v.match.lost.name}' ({v.match.score}% match) needs review.", "admin_review", "/admin")
    db.session.commit()
    return jsonify({"status": v.status, "message": "Response submitted for administrator review."})


@api.get("/notifications")
@jwt_required()
def notifications():
    uid = current_user().id
    rows = Notification.query.filter_by(user_id=uid).order_by(Notification.created_at.desc()).limit(50).all()
    unread = Notification.query.filter_by(user_id=uid, is_read=False).count()
    return jsonify({"notifications": [n.public() for n in rows], "unread_count": unread})


@api.put("/notifications/<int:notif_id>/read")
@jwt_required()
def mark_notification_read(notif_id):
    n = db.session.get(Notification, notif_id)
    if not n or n.user_id != current_user().id:
        return err("Notification unavailable.", 404)
    n.is_read = True
    db.session.commit()
    return jsonify({"notification": n.public()})


@api.put("/notifications/read-all")
@jwt_required()
def mark_all_notifications_read():
    Notification.query.filter_by(user_id=current_user().id, is_read=False).update({"is_read": True})
    db.session.commit()
    return jsonify({"ok": True})


@api.post("/recovery/<int:match_id>/confirm")
@jwt_required()
def confirm_recovery(match_id):
    m = db.session.get(Match, match_id)
    user = current_user()
    if not m or (m.lost.owner_id != user.id and user.role != "admin"):
        return err("Match unavailable.", 404)
    if m.status != "Approved":
        return err("Ownership must be approved before confirming recovery.")
    note = str((request.get_json(silent=True) or {}).get("handover_note", "Item returned and confirmed by owner.")).strip()[:400]
    m.status = "Recovered"
    m.lost.status = "Recovered"
    m.found.status = "Recovered"
    rec = RecoveryRecord(
        match_id=m.id,
        lost_item_id=m.lost.id,
        found_item_id=m.found.id,
        owner_id=m.lost.owner_id,
        finder_id=m.found.owner_id,
        handover_note=note or "Item returned and confirmed by owner.",
    )
    db.session.add(rec)
    _notify(m.lost.owner_id, "Item recovered", f"'{m.lost.name}' has been marked as recovered.", "recovered", "/recovery")
    if m.found.owner_id != m.lost.owner_id:
        _notify(m.found.owner_id, "Handover completed", f"The owner confirmed recovery of '{m.found.name}'. Thank you!", "recovered", "/recovery")
    db.session.commit()
    return jsonify({"recovery": rec.public(), "status": m.status})


@api.get("/recovery/history")
@jwt_required()
def recovery_history():
    uid = current_user().id
    rows = RecoveryRecord.query.filter(or_(RecoveryRecord.owner_id == uid, RecoveryRecord.finder_id == uid)).order_by(RecoveryRecord.recovered_at.desc()).all()
    records = [r.public() for r in rows]
    recorded_item_ids = {r.lost_item_id for r in rows}
    manual_recovered = Item.query.filter(Item.owner_id == uid, Item.status == "Recovered", ~Item.id.in_(recorded_item_ids or [-1])).order_by(Item.created_at.desc()).all()
    for item in manual_recovered:
        records.append({
            "id": f"item-{item.id}",
            "match_id": None,
            "lost_item": item.public() if item.kind == "lost" else None,
            "found_item": item.public() if item.kind == "found" else None,
            "handover_note": "Marked as recovered.",
            "recovered_at": item.created_at.isoformat(),
        })
    return jsonify({"recoveries": records})


@api.get("/dashboard")
@jwt_required()
def dashboard():
    user = current_user()
    mine = Item.query.filter_by(owner_id=user.id)
    lost_ids = [x.id for x in mine.filter_by(kind="lost").all()]
    found_ids = [x.id for x in mine.filter_by(kind="found").all()]
    report_ids = lost_ids + found_ids
    user_matches_count = 0
    matched_ids = set()
    if report_ids:
        active_matches = Match.query.filter(
            or_(Match.lost_id.in_(report_ids), Match.found_id.in_(report_ids)),
            Match.status != "Dismissed",
        ).all()
        user_matches_count = len(active_matches)
        for m in active_matches:
            matched_ids.update((m.lost_id, m.found_id))
    recent = mine.order_by(Item.created_at.desc()).limit(5).all()
    logs = AgentExecutionLog.query.join(Item, AgentExecutionLog.item_id == Item.id).filter(Item.owner_id == user.id).order_by(AgentExecutionLog.created_at.desc()).limit(12).all()
    now = datetime.now(timezone.utc)
    monthly = []
    month_keys = []
    for offset in reversed(range(6)):
        month = now.month - offset
        year = now.year
        while month <= 0:
            month += 12
            year -= 1
        start = datetime(year, month, 1, tzinfo=timezone.utc)
        month_keys.append((year, month))
        monthly.append({"month": start.strftime("%b"), "lost": 0, "found": 0})
    first_month = datetime(*month_keys[0], 1, tzinfo=timezone.utc)
    last_year, last_month = month_keys[-1]
    after_last = datetime(last_year + 1, 1, 1, tzinfo=timezone.utc) if last_month == 12 else datetime(last_year, last_month + 1, 1, tzinfo=timezone.utc)
    grouped = db.session.query(
        func.extract("year", Item.created_at),
        func.extract("month", Item.created_at),
        Item.kind,
        func.count(Item.id),
    ).filter(
        Item.owner_id == user.id,
        Item.created_at >= first_month,
        Item.created_at < after_last,
    ).group_by(
        func.extract("year", Item.created_at),
        func.extract("month", Item.created_at),
        Item.kind,
    ).all()
    counts = {(int(year), int(month), kind): count for year, month, kind, count in grouped}
    for index, (year, month) in enumerate(month_keys):
        monthly[index]["lost"] = counts.get((year, month, "lost"), 0)
        monthly[index]["found"] = counts.get((year, month, "found"), 0)
    pending = Verification.query.join(Match, Verification.match_id == Match.id).filter(
        or_(Match.lost_id.in_(lost_ids or [-1]), Match.found_id.in_(found_ids or [-1])),
        Verification.status.in_(["Pending", "Under Admin Review"]),
    ).count()
    unmatched = max(0, len(report_ids) - len([rid for rid in report_ids if rid in matched_ids]))
    unread_notifications = Notification.query.filter_by(user_id=user.id, is_read=False).count()
    return jsonify({
        "name": user.name,
        "lost": len(lost_ids),
        "found": len(found_ids),
        "matches": user_matches_count,
        "recovered": mine.filter_by(status="Recovered").count(),
        "pending_verification": pending,
        "unmatched": unmatched,
        "unread_notifications": unread_notifications,
        "monthly": monthly,
        "recent": [x.public() for x in recent],
        "agent_activity": [
            {"agent": x.agent_name, "task": x.task, "status": x.status, "summary": x.result_summary, "created_at": x.created_at.isoformat()}
            for x in logs
        ],
    })


@api.get("/admin/dashboard")
@jwt_required()
def admin_dashboard():
    if current_user().role != "admin":
        return err("Administrator access required.", 403)
    return jsonify({
        "users": User.query.count(),
        "reports": Item.query.count(),
        "matches": Match.query.filter(Match.status != "Dismissed").count(),
        "pending_claims": Verification.query.filter_by(status="Under Admin Review").count(),
        "recoveries": Item.query.filter_by(status="Recovered").count(),
    })


@api.get("/admin/reports")
@jwt_required()
def admin_reports():
    if current_user().role != "admin":
        return err("Administrator access required.", 403)
    q = Item.query
    if request.args.get("kind") in ("lost", "found"):
        q = q.filter_by(kind=request.args["kind"])
    if request.args.get("status"):
        q = q.filter_by(status=request.args["status"])
    term = request.args.get("q", "").strip()[:120]
    if term:
        q = q.filter(or_(Item.name.ilike(f"%{term}%"), Item.location.ilike(f"%{term}%"), Item.category.ilike(f"%{term}%")))
    rows = q.order_by(Item.created_at.desc()).limit(100).all()
    return jsonify({"reports": [x.public(private=True) for x in rows]})


@api.get("/admin/claims")
@jwt_required()
def admin_claims():
    if current_user().role != "admin":
        return err("Administrator access required.", 403)
    rows = Verification.query.order_by(Verification.created_at.desc()).limit(100).all()
    claims = []
    for v in rows:
        claimant = db.session.get(User, v.user_id)
        claims.append({
            "id": v.id,
            "match_id": v.match_id,
            "status": v.status,
            "question": v.question,
            "created_at": v.created_at.isoformat(),
            "claimant": claimant.public() if claimant else None,
            "score": v.match.score,
            "explanation": v.match.explanation,
            "lost": v.match.lost.public(),
            "found": v.match.found.public(),
        })
    return jsonify({"claims": claims})


@api.put("/admin/claims/<int:verification_id>/review")
@jwt_required()
def admin_review_claim(verification_id):
    if current_user().role != "admin":
        return err("Administrator access required.", 403)
    v = db.session.get(Verification, verification_id)
    if not v:
        return err("Verification claim not found.", 404)
    decision = str((request.get_json(silent=True) or {}).get("decision", "")).lower()
    if decision not in ("approve", "reject"):
        return err("Decision must be approve or reject.")
    if decision == "approve":
        v.status = "Approved"
        v.match.status = "Approved"
        _notify(v.user_id, "Ownership claim approved", f"Your ownership claim for '{v.match.lost.name}' was approved. Confirm recovery once handed over.", "approved", "/matches")
        if v.match.found.owner_id != v.user_id:
            _notify(v.match.found.owner_id, "Claim approved for handover", f"Ownership of '{v.match.found.name}' was verified by an administrator.", "approved", "/matches")
    else:
        v.status = "Rejected"
        v.match.status = "Potential"
        _notify(v.user_id, "Ownership claim not approved", f"Your claim for '{v.match.lost.name}' could not be verified.", "rejected", "/matches")
    db.session.commit()
    return jsonify({"status": v.status, "match_status": v.match.status})


@api.get("/admin/users")
@jwt_required()
def admin_users():
    if current_user().role != "admin":
        return err("Administrator access required.", 403)
    rows = User.query.order_by(User.created_at.desc()).limit(100).all()
    return jsonify({"users": [dict(u.public(), created_at=u.created_at.isoformat()) for u in rows]})


@api.get("/admin/analytics")
@jwt_required()
def admin_analytics():
    if current_user().role != "admin":
        return err("Administrator access required.", 403)
    cat_rows = db.session.query(Item.category, Item.kind, func.count(Item.id)).group_by(Item.category, Item.kind).all()
    categories_map = {}
    for cat, kind, cnt in cat_rows:
        entry = categories_map.setdefault(cat, {"category": cat, "lost": 0, "found": 0})
        entry[kind] = cnt
    logs = AgentExecutionLog.query.order_by(AgentExecutionLog.created_at.desc()).limit(30).all()
    return jsonify({
        "categories": list(categories_map.values()),
        "logs": [{"id": l.id, "agent": l.agent_name, "task": l.task, "status": l.status, "summary": l.result_summary, "created_at": l.created_at.isoformat()} for l in logs],
    })
