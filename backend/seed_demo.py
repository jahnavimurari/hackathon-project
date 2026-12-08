"""Add a small, clearly labeled dataset to an existing Foundwise user account.

Run from the repository root: python backend/seed_demo.py [--email account@example.com]
The command is idempotent and never deletes or modifies real reports.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import create_app, db
from app.models import AgentExecutionLog, Item, Match, User
from app.services.matching import run_matching, DecisionAgent

DEMO_PREFIX = "Demo · "
AGENT_NAMES = [
    "Image Intelligence Agent",
    "Description Understanding Agent",
    "Location & Time Agent",
    "Matching & Decision Agent",
    "Ownership Verification Agent",
    "Notification & Recovery Agent",
]

def dt(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)

REPORTS = [
    # Intentionally similar pairs for a few real fallback-scored matches.
    dict(kind="lost", name="Navy canvas backpack", category="Bags", description="Navy blue canvas backpack with a small orange zipper pull on the front pocket.", location="East Library", occurred="2026-08-04T11:00:00", created="2026-08-04T12:00:00", color="Navy", brand=""),
    dict(kind="found", name="Blue canvas backpack", category="Bags", description="Found a navy canvas backpack near the East Library entrance. Orange zipper pull on the front pocket.", location="East Library entrance", occurred="2026-08-05T10:00:00", created="2026-08-05T10:30:00", color="Navy", brand=""),
    dict(kind="lost", name="Silver earbud case", category="Electronics", description="Matte silver wireless earbud case with a short scratch across the lid.", location="Student Center", occurred="2026-09-11T14:00:00", created="2026-09-11T15:00:00", color="Silver", brand=""),
    dict(kind="found", name="Silver wireless earbuds", category="Electronics", description="Silver wireless earbuds in a matte case, small scratch across the top. Found inside Student Center.", location="Student Center", occurred="2026-09-12T09:00:00", created="2026-09-12T09:30:00", color="Silver", brand=""),
    dict(kind="lost", name="Green steel water bottle", category="Other", description="Tall forest green reusable steel bottle with a black screw lid and a small white mountain sticker.", location="West Gym", occurred="2026-10-18T17:00:00", created="2026-10-18T18:00:00", color="Green", brand=""),
    dict(kind="found", name="Green reusable bottle", category="Other", description="Forest green steel water bottle with black lid and a tiny white mountain decal, found by West Gym.", location="West Gym lobby", occurred="2026-10-19T08:00:00", created="2026-10-19T08:30:00", color="Green", brand=""),
    # Unmatched examples make the browse and analytics views feel more varied.
    dict(kind="lost", name="Brass keyring with blue tag", category="Keys", description="Three keys on a brass ring with a small blue plastic tag.", location="North Lecture Hall", occurred="2026-11-03T10:00:00", created="2026-11-03T10:15:00", color="Brass", brand=""),
    dict(kind="lost", name="Red reading glasses", category="Accessories", description="Slim red reading glasses in a dark hard case.", location="Arts Building", occurred="2026-11-21T13:00:00", created="2026-11-21T13:20:00", color="Red", brand=""),
    dict(kind="found", name="Black umbrella", category="Accessories", description="Compact black folding umbrella with a curved wooden handle.", location="South Cafeteria", occurred="2026-11-08T12:00:00", created="2026-11-08T12:30:00", color="Black", brand=""),
    dict(kind="found", name="Intro to Biology notebook", category="Books", description="Blue spiral notebook with lecture notes inside. No personal details included.", location="Science Building", occurred="2026-11-25T16:00:00", created="2026-11-25T16:20:00", color="Blue", brand=""),
]

def main():
    parser=argparse.ArgumentParser(description="Seed clearly labeled Foundwise demo reports for one account.")
    parser.add_argument("--email", help="Target an account by email. If omitted, the database must have exactly one user.")
    args=parser.parse_args()
    app=create_app()
    with app.app_context():
        query=User.query
        user=query.filter_by(email=args.email.strip().lower()).first() if args.email else (query.first() if query.count()==1 else None)
        if not user:
            raise SystemExit("Choose an existing account with --email. No user account was changed.")
        existing=Item.query.filter(Item.owner_id==user.id,Item.name.like(f"{DEMO_PREFIX}%")).count()
        if existing:
            print(f"Demo data already exists ({existing} tagged reports); no changes made.")
            return
        # Tag every generated name so sample records are easy to recognize and remove.
        rows=[]
        for index,data in enumerate(REPORTS):
            status="Recovered" if index==7 else "Open"
            row=Item(owner_id=user.id,kind=data["kind"],name=DEMO_PREFIX+data["name"],category=data["category"],description="DEMO DATA — "+data["description"],location=data["location"],occurred_at=dt(data["occurred"]),created_at=dt(data["created"]),color=data["color"],brand=data["brand"],status=status)
            db.session.add(row); rows.append((row,data))
        db.session.flush()
        lost=[(row,data) for row,data in rows if data["kind"]=="lost"]
        found=[(row,data) for row,data in rows if data["kind"]=="found"]
        matched=0
        for lost_item,lost_data in lost:
            for found_item,found_data in found:
                score,explanation=run_matching(lost_item,found_item)
                if not DecisionAgent().decide(score):
                    continue
                activities=[
                    (AGENT_NAMES[0],"unavailable","No image model is configured; image score omitted."),
                    (AGENT_NAMES[1],"completed",f"Description similarity: {explanation['components']['description']}%."),
                    (AGENT_NAMES[2],"completed",f"Compared report locations and dates."),
                    (AGENT_NAMES[3],"completed",f"Calculated a rule-based score of {score}%."),
                    (AGENT_NAMES[4],"not_started","Ownership verification starts only after a claim."),
                    (AGENT_NAMES[5],"not_configured","Notification delivery is not configured."),
                ]
                explanation["agent_activity"]=[{"agent":name,"task":"Evaluate this candidate pair","status":status,"summary":summary} for name,status,summary in activities]
                db.session.add(Match(lost_id=lost_item.id,found_id=found_item.id,score=score,explanation=explanation,status="Potential",created_at=max(lost_item.created_at,found_item.created_at)))
                for name,status,summary in activities:
                    db.session.add(AgentExecutionLog(item_id=lost_item.id,agent_name=name,task="Evaluate demo candidate reports",status=status,result_summary=summary,created_at=max(lost_item.created_at,found_item.created_at)))
                matched+=1
        db.session.commit()
        print(f"Added {len(rows)} clearly tagged demo reports and {matched} matches to the selected account.")

if __name__=="__main__": main()
