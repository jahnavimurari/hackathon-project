from datetime import datetime, timezone, timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from flask import Blueprint, jsonify, request, send_from_directory
from sqlalchemy import or_, case
from PIL import Image, UnidentifiedImageError
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required
from werkzeug.security import generate_password_hash
from . import db
from .models import User, Item, Match, Verification, AgentExecutionLog
from .services.matching import run_matching, DecisionAgent, VerificationAgent

api = Blueprint("api", __name__)
UPLOAD_DIR=Path(__file__).resolve().parents[1]/"uploads"
CATEGORIES = {"Electronics", "ID Cards", "Wallets", "Bags", "Books", "Clothing", "Accessories", "Keys", "Other"}
def err(message, status=400): return jsonify({"error": message}), status
def current_user(): return db.session.get(User, int(get_jwt_identity()))

@api.post("/uploads")
@jwt_required()
def upload_image():
    image=request.files.get("file")
    if not image or not image.filename: return err("Choose an image to upload.")
    extension=Path(image.filename).suffix.lower()
    raw=image.read(5*1024*1024+1)
    if len(raw)>5*1024*1024: return err("Image must be 5 MB or smaller.",413)
    formats={".jpg":raw.startswith(b"\xff\xd8\xff"),".jpeg":raw.startswith(b"\xff\xd8\xff"),".png":raw.startswith(b"\x89PNG\r\n\x1a\n"),".webp":len(raw)>12 and raw[:4]==b"RIFF" and raw[8:12]==b"WEBP"}
    if extension not in formats or not formats[extension]: return err("Upload a valid JPG, PNG, or WEBP image.")
    try:
        decoded=Image.open(BytesIO(raw))
        if decoded.width>10000 or decoded.height>10000: return err("Image dimensions must be 10000 pixels or smaller.")
        decoded.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return err("The uploaded file is not a valid image.")
    UPLOAD_DIR.mkdir(parents=True,exist_ok=True)
    filename=f"{uuid4().hex}{extension}"
    (UPLOAD_DIR/filename).write_bytes(raw)
    return jsonify({"image_url":f"/api/uploads/{filename}","size":len(raw)}),201

@api.get("/uploads/<filename>")
def uploaded_image(filename):
    if not filename.endswith((".jpg",".jpeg",".png",".webp")) or len(filename)>45: return err("Image not found.",404)
    return send_from_directory(UPLOAD_DIR,filename,conditional=True,max_age=3600)

@api.post("/auth/register")
def register():
    d = request.get_json(silent=True) or {}; name=str(d.get("name", "")).strip(); email=str(d.get("email", "")).strip().lower(); password=str(d.get("password", ""))
    if not name or "@" not in email or len(password) < 10: return err("Name, valid email, and password of at least 10 characters are required.")
    if User.query.filter_by(email=email).first(): return err("Email already registered.", 409)
    import os
    role = "admin" if email == os.getenv("ADMIN_EMAIL", "").lower() and os.getenv("ADMIN_EMAIL") else "user"
    u=User(name=name, email=email, role=role); u.set_password(password); db.session.add(u); db.session.commit()
    return jsonify({"token": create_access_token(identity=str(u.id)), "user": u.public()}), 201

@api.post("/auth/login")
def login():
    d=request.get_json(silent=True) or {}; u=User.query.filter_by(email=str(d.get("email", "")).lower()).first()
    if not u or not u.check_password(str(d.get("password", ""))): return err("Invalid email or password.", 401)
    return jsonify({"token": create_access_token(identity=str(u.id)), "user": u.public()})

@api.get("/auth/me")
@jwt_required()
def me(): return jsonify({"user": current_user().public()})

@api.post("/items/<kind>")
@jwt_required()
def create_item(kind):
    if kind not in ("lost", "found"): return err("Kind must be lost or found.")
    d=request.get_json(silent=True) or {}
    required=("name", "category", "description", "location", "occurred_at")
    if any(not str(d.get(k, "")).strip() for k in required): return err("Complete all required item fields.")
    if d["category"] not in CATEGORIES: return err("Unsupported category.")
    try: when=datetime.fromisoformat(d["occurred_at"].replace("Z", "+00:00"))
    except ValueError: return err("occurred_at must be an ISO timestamp.")
    item=Item(owner_id=current_user().id, kind=kind, name=d["name"].strip()[:140], category=d["category"], description=d["description"].strip()[:3000], location=d["location"].strip()[:180], occurred_at=when, color=str(d.get("color", ""))[:80], brand=str(d.get("brand", ""))[:100], image_url=str(d.get("image_url", ""))[:500])
    db.session.add(item); db.session.flush()
    opposite=Item.query.filter_by(kind="found" if kind == "lost" else "lost", status="Open").all()
    for other in opposite:
        lost, found=(item, other) if kind == "lost" else (other, item)
        score, explanation=run_matching(lost, found)
        log_specs = [
            ("Image Intelligence Agent", "Compare report photographs", "unavailable" if explanation["image_similarity"] is None else "completed", "No vision model configured; image score omitted." if explanation["image_similarity"] is None else "Image similarity evaluated."),
            ("Description Understanding Agent", "Compare descriptions and attributes", "completed", f"Description similarity: {explanation['components']['description']}%"),
            ("Location & Time Agent", "Compare report locations and timestamps", "completed", f"Location {explanation['components']['location']}%; time {explanation['components']['time']}%"),
            ("Matching & Decision Agent", "Calculate and classify the candidate score", "completed", f"Candidate scored {score}% ({explanation['classification']})."),
            ("Ownership Verification Agent", "Prepare private ownership check", "not_started", "Verification will begin only if an owner starts a claim."),
            ("Notification & Recovery Agent", "Notify report owners and coordinate handover", "not_configured", "No notification service is configured."),
        ]
        explanation["agent_activity"] = [{"agent":agent,"task":task,"status":status,"summary":summary} for agent, task, status, summary in log_specs]
        for agent, task, status, summary in log_specs:
            db.session.add(AgentExecutionLog(item_id=item.id, agent_name=agent, task=task, status=status, result_summary=summary))
        if DecisionAgent().decide(score) and not Match.query.filter_by(lost_id=lost.id, found_id=found.id).first():
            db.session.add(Match(lost_id=lost.id, found_id=found.id, score=score, explanation=explanation))
    db.session.commit()
    return jsonify({"item": item.public(), "message": "Report saved; potential matches analyzed."}), 201

@api.get("/items")
@jwt_required()
def items():
    q=Item.query
    if request.args.get("kind") in ("lost", "found"): q=q.filter_by(kind=request.args["kind"])
    if request.args.get("category"): q=q.filter(Item.category == request.args["category"])
    if request.args.get("status"): q=q.filter(Item.status == request.args["status"])
    if request.args.get("location"): q=q.filter(Item.location.ilike(f"%{request.args['location'][:100]}%"))
    term=request.args.get("q", "").strip()[:120]
    if term: q=q.filter(or_(Item.name.ilike(f"%{term}%"), Item.description.ilike(f"%{term}%"), Item.category.ilike(f"%{term}%"), Item.location.ilike(f"%{term}%")))
    try:
        if request.args.get("date_from"): q=q.filter(Item.occurred_at >= datetime.fromisoformat(request.args["date_from"]).replace(tzinfo=timezone.utc))
        if request.args.get("date_to"):
            end_date=datetime.fromisoformat(request.args["date_to"]).date()+timedelta(days=1)
            q=q.filter(Item.occurred_at < datetime.combine(end_date, datetime.min.time(), tzinfo=timezone.utc))
    except ValueError: return err("Dates must use ISO format (YYYY-MM-DD).")
    sort=request.args.get("sort", "newest")
    if sort == "oldest": ordering=Item.created_at.asc()
    elif sort == "name": ordering=Item.name.asc()
    elif sort == "relevant" and term:
        ordering=case((Item.name.ilike(f"%{term}%"),0),(Item.category.ilike(f"%{term}%"),1),else_=2)
    else: ordering=Item.created_at.desc()
    page=max(1, request.args.get("page", 1, type=int)); rows=q.order_by(ordering).paginate(page=page, per_page=12, error_out=False)
    # Found listing redacts detailed description to protect ownership clues.
    return jsonify({"items": [x.public() for x in rows.items if x.kind == "lost"] + [dict(x.public(), description="Details shared after ownership verification.", color="", brand="") for x in rows.items if x.kind == "found"], "page": page, "pages": rows.pages, "total": rows.total})

@api.get("/items/<int:item_id>")
@jwt_required()
def item_detail(item_id):
    item=db.session.get(Item, item_id)
    if not item: return err("Report not found.", 404)
    data=item.public()
    if item.kind == "found": data.update(description="Details shared after ownership verification.", color="", brand="")
    return jsonify({"item": data})

@api.get("/items/mine")
@jwt_required()
def my_items():
    return jsonify({"items": [x.public() for x in Item.query.filter_by(owner_id=current_user().id).order_by(Item.created_at.desc()).all()]})

@api.get("/matches")
@jwt_required()
def matches():
    uid=current_user().id
    rows=Match.query.join(Item, Match.lost_id == Item.id).filter(Item.owner_id == uid).all()
    rows += Match.query.join(Item, Match.found_id == Item.id).filter(Item.owner_id == uid).all()
    unique={m.id:m for m in rows}
    return jsonify({"matches": [{"id":m.id,"score":m.score,"explanation":m.explanation,"status":m.status,"can_claim":m.lost.owner_id==uid,"lost":m.lost.public(),"found":dict(m.found.public(),description="Details shared after ownership verification.",color="",brand="")} for m in unique.values()]})

@api.post("/matches/<int:match_id>/dismiss")
@jwt_required()
def dismiss_match(match_id):
    m=db.session.get(Match, match_id); uid=current_user().id
    if not m or uid not in (m.lost.owner_id, m.found.owner_id): return err("Match unavailable.", 404)
    m.status="Dismissed"; db.session.commit()
    return jsonify({"status":m.status})

@api.post("/items/<int:item_id>/claim")
@jwt_required()
def claim_found_item(item_id):
    found=db.session.get(Item,item_id); uid=current_user().id
    if not found or found.kind != "found": return err("Found report unavailable.",404)
    lost_id=(request.get_json(silent=True) or {}).get("lost_item_id")
    lost=db.session.get(Item,lost_id) if lost_id else None
    if not lost or lost.kind != "lost" or lost.owner_id != uid: return err("Select one of your lost reports to start a claim.")
    m=Match.query.filter_by(lost_id=lost.id,found_id=found.id).first()
    if not m:
        score, explanation=run_matching(lost,found)
        m=Match(lost_id=lost.id,found_id=found.id,score=score,explanation=explanation,status="Potential")
        db.session.add(m); db.session.flush()
    question=VerificationAgent().question(found)
    v=Verification(match_id=m.id,user_id=uid,question=question,answer_hash="")
    db.session.add(v); m.status="Verification Pending"; db.session.commit()
    return jsonify({"match_id":m.id,"verification_id":v.id,"question":question,"status":v.status}),201

@api.post("/matches/<int:match_id>/claim")
@jwt_required()
def claim(match_id):
    m=db.session.get(Match, match_id); u=current_user()
    if not m or u.id != m.lost.owner_id: return err("Match unavailable.", 404)
    question=VerificationAgent().question(m.found)
    v=Verification(match_id=m.id, user_id=u.id, question=question, answer_hash="")
    db.session.add(v); m.status="Verification Pending"; db.session.commit()
    return jsonify({"verification_id":v.id,"question":question,"status":v.status}), 201

@api.post("/verification/<int:verification_id>/submit")
@jwt_required()
def verify(verification_id):
    v=db.session.get(Verification, verification_id)
    if not v or v.user_id != current_user().id: return err("Verification unavailable.", 404)
    answer=str((request.get_json(silent=True) or {}).get("answer", "")).strip()
    if len(answer) < 12: return err("Please provide a more detailed response.")
    # Human/admin review is required; responses are never automatically treated as ownership proof.
    v.answer_hash=generate_password_hash(answer); v.status="Under Admin Review"; v.match.status=v.status; db.session.commit()
    return jsonify({"status":v.status,"message":"Response submitted for administrator review."})

@api.get("/dashboard")
@jwt_required()
def dashboard():
    user=current_user(); mine=Item.query.filter_by(owner_id=user.id)
    user_matches=Match.query.join(Item, Match.lost_id==Item.id).filter(Item.owner_id==user.id)
    recent=mine.order_by(Item.created_at.desc()).limit(5).all()
    logs=AgentExecutionLog.query.join(Item, AgentExecutionLog.item_id==Item.id).filter(Item.owner_id==user.id).order_by(AgentExecutionLog.created_at.desc()).limit(12).all()
    now=datetime.now(timezone.utc); monthly=[]
    for offset in reversed(range(6)):
        month=now.month-offset; year=now.year
        while month <= 0: month += 12; year -= 1
        start=datetime(year, month, 1, tzinfo=timezone.utc)
        end=datetime(year+1, 1, 1, tzinfo=timezone.utc) if month == 12 else datetime(year, month+1, 1, tzinfo=timezone.utc)
        group=mine.filter(Item.created_at >= start, Item.created_at < end)
        monthly.append({"month":start.strftime("%b"),"lost":group.filter_by(kind="lost").count(),"found":group.filter_by(kind="found").count()})
    lost_ids=[x.id for x in mine.filter_by(kind="lost").all()]
    found_ids=[x.id for x in mine.filter_by(kind="found").all()]
    pending=Verification.query.join(Match, Verification.match_id==Match.id).filter(or_(Match.lost_id.in_(lost_ids or [-1]), Match.found_id.in_(found_ids or [-1])), Verification.status.in_(["Pending", "Under Admin Review"])).count()
    report_ids=lost_ids+found_ids
    matched_ids=set()
    if report_ids:
        for m in Match.query.filter(or_(Match.lost_id.in_(report_ids), Match.found_id.in_(report_ids))).all(): matched_ids.update((m.lost_id,m.found_id))
    unmatched=max(0, len(report_ids)-len(matched_ids))
    return jsonify({"name":user.name,"lost":mine.filter_by(kind="lost").count(),"found":mine.filter_by(kind="found").count(),"matches":user_matches.count(),"recovered":mine.filter_by(status="Recovered").count(),"pending_verification":pending,"unmatched":unmatched,"monthly":monthly,"recent":[x.public() for x in recent],"agent_activity":[{"agent":x.agent_name,"task":x.task,"status":x.status,"summary":x.result_summary,"created_at":x.created_at.isoformat()} for x in logs]})

@api.get("/admin/dashboard")
@jwt_required()
def admin_dashboard():
    if current_user().role != "admin": return err("Administrator access required.", 403)
    return jsonify({"users":User.query.count(),"reports":Item.query.count(),"matches":Match.query.count(),"pending_claims":Verification.query.filter_by(status="Under Admin Review").count(),"recoveries":Item.query.filter_by(status="Recovered").count()})
