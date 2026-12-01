import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))
from app.main import SessionLocal, User, password_hash
email=os.environ.get('ADMIN_EMAIL'); password=os.environ.get('ADMIN_PASSWORD')
if not email or not password or len(password)<16:
    raise SystemExit('Set ADMIN_EMAIL and an ADMIN_PASSWORD of at least 16 characters.')
with SessionLocal() as db:
    user=db.query(User).filter_by(email=email.lower()).one_or_none()
    if user:
        user.is_admin=True; user.active=True; user.role="super_admin"; user.password=password_hash.hash(password)
    else:
        db.add(User(email=email.lower(),password=password_hash.hash(password),is_admin=True,role="super_admin"))
    db.commit()
print('Administrator account provisioned:',email)
