import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app, db

def test_register_report_and_match_flow():
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite:///:memory:","JWT_SECRET_KEY":"test-secret"})
    with app.app_context(): db.drop_all(); db.create_all()
    c=app.test_client()
    def register(email): return c.post('/api/auth/register',json={"name":"Taylor","email":email,"password":"long-password-123"})
    a=register('taylor@example.com'); b=register('sam@example.com')
    assert a.status_code==201 and b.status_code==201
    c.environ_base['HTTP_AUTHORIZATION']='Bearer '+a.json['token']
    headers={'Authorization':'Bearer '+a.json['token']}
    lost={"name":"Blue backpack","category":"Bags","description":"blue canvas backpack with green patch","location":"Main Library","occurred_at":"2026-01-01T10:00:00Z","color":"blue"}
    assert c.post('/api/items/lost',json=lost,headers=headers).status_code==201
    found={**lost,"description":"blue canvas bag with green patch","location":"Main Library entrance"}
    headers_b={'Authorization':'Bearer '+b.json['token']}
    assert c.post('/api/items/found',json=found,headers=headers_b).status_code==201
    matches=c.get('/api/matches',headers=headers).json['matches']
    assert len(matches)==1 and matches[0]['score']>=65

def test_password_policy():
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite:///:memory:","JWT_SECRET_KEY":"test-secret"})
    with app.app_context(): db.drop_all(); db.create_all()
    assert app.test_client().post('/api/auth/register',json={"name":"A","email":"a@b.com","password":"short"}).status_code==400
