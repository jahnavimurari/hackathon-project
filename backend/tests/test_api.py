import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app, db

def test_register_report_and_match_flow():
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite:///:memory:","JWT_SECRET_KEY":"test-secret-that-is-at-least-32-bytes"})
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
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite:///:memory:","JWT_SECRET_KEY":"test-secret-that-is-at-least-32-bytes"})
    with app.app_context(): db.drop_all(); db.create_all()
    assert app.test_client().post('/api/auth/register',json={"name":"A","email":"a@b.com","password":"short"}).status_code==400

def test_login_normalizes_email_and_deleted_accounts_reject_old_tokens():
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite:///:memory:","JWT_SECRET_KEY":"test-secret-that-is-at-least-32-bytes"})
    with app.app_context(): db.drop_all(); db.create_all()
    client=app.test_client()
    client.post('/api/auth/register',json={"name":"Alex","email":"alex@example.com","password":"long-password-123"})
    response=client.post('/api/auth/login',json={"email":"  ALEX@example.com ","password":"long-password-123"})
    assert response.status_code==200
    token=response.json['token']
    with app.app_context():
        from app.models import User
        db.session.delete(User.query.filter_by(email='alex@example.com').one())
        db.session.commit()
    assert client.get('/api/auth/me',headers={"Authorization":f"Bearer {token}"}).status_code==401

def test_production_requires_explicit_jwt_secret(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    import pytest
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        create_app()


def test_vercel_missing_secret_returns_diagnostic_json(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("FLASK_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    app = create_app()
    client = app.test_client()
    health = client.get('/api/health')
    assert health.status_code == 503
    assert "JWT_SECRET_KEY" in health.json["config_error"]

def test_dashboard_returns_six_months_with_aggregated_counts():
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite:///:memory:","JWT_SECRET_KEY":"test-secret-that-is-at-least-32-bytes"})
    with app.app_context(): db.drop_all(); db.create_all()
    client=app.test_client()
    login=client.post('/api/auth/register',json={"name":"Alex","email":"dash@example.com","password":"long-password-123"})
    headers={"Authorization":f"Bearer {login.json['token']}"}
    report={"name":"Blue backpack","category":"Bags","description":"Blue canvas bag","location":"Main Library","occurred_at":"2026-01-01T10:00:00Z"}
    assert client.post('/api/items/lost',json=report,headers=headers).status_code==201
    response=client.get('/api/dashboard',headers=headers)
    assert response.status_code==200
    assert len(response.json['monthly'])==6
    assert sum(row['lost'] for row in response.json['monthly'])==1

def test_authenticated_image_upload_and_validation(tmp_path, monkeypatch):
    from io import BytesIO
    from PIL import Image
    from app import routes
    monkeypatch.setattr(routes, "UPLOAD_DIR", tmp_path)
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite:///:memory:","JWT_SECRET_KEY":"test-secret-that-is-at-least-32-bytes"})
    with app.app_context(): db.drop_all(); db.create_all()
    client=app.test_client()
    token=client.post('/api/auth/register',json={"name":"Alex","email":"alex@example.com","password":"long-password-123"}).json['token']
    headers={"Authorization":f"Bearer {token}"}
    image=BytesIO(); Image.new('RGB',(8,8),(30,80,140)).save(image,format='PNG'); image.seek(0)
    uploaded=client.post('/api/uploads',headers=headers,data={"file":(image,"item.png")},content_type='multipart/form-data')
    assert uploaded.status_code==201
    assert client.get(uploaded.json['image_url']).status_code==200
    invalid=client.post('/api/uploads',headers=headers,data={"file":(BytesIO(b"not an image"),"item.png")},content_type='multipart/form-data')
    assert invalid.status_code==400


def test_browse_preserves_sort_order_and_item_crud():
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite:///:memory:","JWT_SECRET_KEY":"test-secret-that-is-at-least-32-bytes"})
    with app.app_context(): db.drop_all(); db.create_all()
    c=app.test_client()
    a=c.post('/api/auth/register',json={"name":"A","email":"a@example.com","password":"long-password-123"}).json['token']
    b=c.post('/api/auth/register',json={"name":"B","email":"b@example.com","password":"long-password-123"}).json['token']
    ha={'Authorization':f'Bearer {a}'}; hb={'Authorization':f'Bearer {b}'}
    c.post('/api/items/found',json={"name":"Zebra Bottle","category":"Other","description":"metal bottle","location":"Gym","occurred_at":"2026-01-01T10:00:00Z"},headers=ha)
    c.post('/api/items/lost',json={"name":"Alpha Key","category":"Keys","description":"brass key","location":"Library","occurred_at":"2026-01-02T10:00:00Z"},headers=ha)
    sorted_items=c.get('/api/items?sort=name',headers=ha).json['items']
    assert [x['name'] for x in sorted_items]==['Alpha Key','Zebra Bottle']
    newest_items=c.get('/api/items?sort=newest',headers=ha).json['items']
    assert [x['name'] for x in newest_items]==['Alpha Key','Zebra Bottle']
    item_id=sorted_items[0]['id']
    assert c.put(f'/api/items/{item_id}',json={"status":"Closed"},headers=hb).status_code==404
    assert c.put(f'/api/items/{item_id}',json={"status":"Closed"},headers=ha).json['item']['status']=='Closed'
    assert c.delete(f'/api/items/{item_id}',headers=ha).status_code==200


def test_verification_admin_review_notifications_and_recovery(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite:///:memory:","JWT_SECRET_KEY":"test-secret-that-is-at-least-32-bytes"})
    with app.app_context(): db.drop_all(); db.create_all()
    c=app.test_client()
    owner_t=c.post('/api/auth/register',json={"name":"Owner","email":"owner@example.com","password":"long-password-123"}).json['token']
    finder_t=c.post('/api/auth/register',json={"name":"Finder","email":"finder@example.com","password":"long-password-123"}).json['token']
    admin_t=c.post('/api/auth/register',json={"name":"Admin","email":"admin@example.com","password":"long-password-123"}).json['token']
    ho={'Authorization':f'Bearer {owner_t}'}; hf={'Authorization':f'Bearer {finder_t}'}; ha={'Authorization':f'Bearer {admin_t}'}
    c.post('/api/items/lost',json={"name":"Black earbuds","category":"Electronics","description":"matte black earbuds with scratch","location":"Library","occurred_at":"2026-01-05T10:00:00Z","color":"black"},headers=ho)
    c.post('/api/items/found',json={"name":"Black earbuds case","category":"Electronics","description":"matte black earbuds with scratch inside","location":"Library","occurred_at":"2026-01-05T12:00:00Z","color":"black"},headers=hf)
    notifs=c.get('/api/notifications',headers=ho).json
    assert notifs['unread_count']>=1
    matches=c.get('/api/matches',headers=ho).json['matches']
    assert len(matches)==1
    match_id=matches[0]['id']
    claim=c.post(f'/api/matches/{match_id}/claim',headers=ho)
    assert claim.status_code==201
    vid=claim.json['verification_id']
    assert c.post(f'/api/verification/{vid}/submit',json={"answer":"It has my initials scratched inside the lid and black silicone tips."},headers=ho).status_code==200
    assert c.get('/api/admin/dashboard',headers=ho).status_code==403
    assert c.get('/api/admin/claims',headers=ha).status_code==200
    assert c.put(f'/api/admin/claims/{vid}/review',json={"decision":"approve"},headers=ha).json['status']=='Approved'
    assert c.post(f'/api/recovery/{match_id}/confirm',json={"handover_note":"Picked up at library desk"},headers=ho).json['status']=='Recovered'
    history=c.get('/api/recovery/history',headers=ho).json['recoveries']
    assert len(history)==1
