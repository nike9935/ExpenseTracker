from datetime import datetime, timezone
from decimal import Decimal
import os
import uuid
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import create_engine, String, Boolean, DateTime, ForeignKey, Numeric, Text, select, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session, sessionmaker
import jwt
from argon2 import PasswordHasher, exceptions as argon_exc

DB_URL=os.getenv("DATABASE_URL", "sqlite:///./expense_tracker.db")
engine=create_engine(DB_URL, connect_args={"check_same_thread":False} if DB_URL.startswith("sqlite") else {})
SessionLocal=sessionmaker(engine, expire_on_commit=False)
JWT_SECRET=os.getenv("JWT_SECRET", "dev-only-change-this-secret")
password_hash=PasswordHasher()
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__="users"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))
    email:Mapped[str]=mapped_column(String,unique=True,index=True)
    password:Mapped[str]=mapped_column(String)
    is_admin:Mapped[bool]=mapped_column(Boolean,default=False)
    active:Mapped[bool]=mapped_column(Boolean,default=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))
class Refresh(Base):
    __tablename__="refresh_tokens"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))
    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    token_hash:Mapped[str]=mapped_column(String,unique=True)
    revoked:Mapped[bool]=mapped_column(Boolean,default=False)
class Category(Base):
    __tablename__="categories"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))
    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    name:Mapped[str]=mapped_column(String)
    kind:Mapped[str]=mapped_column(String)
    color:Mapped[str]=mapped_column(String,default="#64748b")
    archived:Mapped[bool]=mapped_column(Boolean,default=False)
class Account(Base):
    __tablename__="accounts"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))
    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    name:Mapped[str]=mapped_column(String)
    kind:Mapped[str]=mapped_column(String,default="cash")
    currency:Mapped[str]=mapped_column(String,default="INR")
    archived:Mapped[bool]=mapped_column(Boolean,default=False)
class Transaction(Base):
    __tablename__="transactions"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))
    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    kind:Mapped[str]=mapped_column(String)
    amount:Mapped[Decimal]=mapped_column(Numeric(14,2))
    currency:Mapped[str]=mapped_column(String,default="INR")
    occurred_at:Mapped[datetime]=mapped_column(DateTime,index=True)
    category_id:Mapped[str|None]=mapped_column(ForeignKey("categories.id"),nullable=True)
    account_id:Mapped[str|None]=mapped_column(ForeignKey("accounts.id"),nullable=True)
    notes:Mapped[str]=mapped_column(Text,default="")
    version:Mapped[int]=mapped_column(default=1)
    deleted_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc))
class Audit(Base):
    __tablename__="audit_logs"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))
    admin_id:Mapped[str]=mapped_column(String,index=True)
    action:Mapped[str]=mapped_column(String)
    target_user:Mapped[str|None]=mapped_column(String,nullable=True)
    at:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))
class RegisterIn(BaseModel): email:str; password:str=Field(min_length=10)
class LoginIn(BaseModel): email:str; password:str
class TxIn(BaseModel):
    kind:str=Field(pattern="^(income|expense|transfer)$"); amount:Decimal=Field(gt=0, max_digits=14, decimal_places=2); currency:str="INR"; occurred_at:datetime; category_id:str|None=None; account_id:str|None=None; notes:str=""
class CategoryIn(BaseModel): name:str; kind:str=Field(pattern="^(income|expense)$"); color:str="#64748b"
class AccountIn(BaseModel): name:str; kind:str="cash"; currency:str="INR"
class Out(BaseModel): model_config=ConfigDict(from_attributes=True)
class TxOut(Out): id:str; kind:str; amount:Decimal; currency:str; occurred_at:datetime; category_id:str|None; account_id:str|None; notes:str; version:int
class CatOut(Out): id:str; name:str; kind:str; color:str
class AccountOut(Out): id:str; name:str; kind:str; currency:str
Base.metadata.create_all(engine)
app=FastAPI(title="Expense Tracker API",version="1.0.0",openapi_url="/api/v1/openapi.json")
app.add_middleware(CORSMiddleware,allow_origins=os.getenv("CORS_ORIGINS","http://localhost:3000").split(","),allow_methods=["*"],allow_headers=["*"])
def db():
    with SessionLocal() as s: yield s
def token(user:User,typ="access"):
    exp=datetime.now(timezone.utc).timestamp()+(900 if typ=="access" else 2592000)
    return jwt.encode({"sub":user.id,"admin":user.is_admin,"typ":typ,"exp":exp,"jti":str(uuid.uuid4())},JWT_SECRET,algorithm="HS256")
def remember_refresh(s:Session,user:User,value:str):
    s.add(Refresh(user_id=user.id,token_hash=str(uuid.uuid5(uuid.NAMESPACE_OID,value))))
def current(authorization:str|None=Header(None),s:Session=Depends(db)):
    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(401,"Authentication required")
    try: p=jwt.decode(authorization[7:],JWT_SECRET,algorithms=["HS256"])
    except jwt.PyJWTError: raise HTTPException(401,"Invalid or expired token")
    u=s.get(User,p.get("sub"))
    if not u or not u.active or p.get("typ")!="access": raise HTTPException(401,"Session unavailable")
    return u
def admin(u:User=Depends(current)):
    if not u.is_admin: raise HTTPException(403,"Admin permission required")
    return u
@app.get("/health")
def health(): return {"status":"ok"}
@app.post("/api/v1/auth/register")
def register(x:RegisterIn,s:Session=Depends(db)):
    email=x.email.strip().lower()
    if s.scalar(select(User).where(User.email==email)): raise HTTPException(409,"Email already registered")
    u=User(email=email,password=password_hash.hash(x.password)); s.add(u); s.flush(); rt=token(u,"refresh"); remember_refresh(s,u,rt); s.commit(); s.refresh(u)
    return {"access_token":token(u),"refresh_token":rt,"token_type":"bearer","user_id":u.id}
@app.post("/api/v1/auth/login")
def login(x:LoginIn,s:Session=Depends(db)):
    u=s.scalar(select(User).where(User.email==x.email.strip().lower()))
    if not u or not u.active or not password_hash.verify(u.password,x.password): raise HTTPException(401,"Invalid credentials")
    rt=token(u,"refresh"); remember_refresh(s,u,rt); s.commit()
    return {"access_token":token(u),"refresh_token":rt,"token_type":"bearer","user_id":u.id}
@app.post("/api/v1/auth/refresh")
def refresh(refresh_token:str,s:Session=Depends(db)):
    try: p=jwt.decode(refresh_token,JWT_SECRET,algorithms=["HS256"])
    except jwt.PyJWTError: raise HTTPException(401,"Invalid refresh token")
    if p.get("typ")!="refresh": raise HTTPException(401,"Invalid refresh token")
    digest=str(uuid.uuid5(uuid.NAMESPACE_OID,refresh_token)); old=s.scalar(select(Refresh).where(Refresh.token_hash==digest))
    if not old or old.revoked: raise HTTPException(401,"Refresh token revoked or already rotated")
    u=s.get(User,p.get("sub"))
    if not u or not u.active: raise HTTPException(401,"Session unavailable")
    old.revoked=True
    new=token(u,"refresh"); remember_refresh(s,u,new); s.commit()
    return {"access_token":token(u),"refresh_token":new,"token_type":"bearer"}
@app.post("/api/v1/auth/logout")
def logout(u:User=Depends(current),s:Session=Depends(db)): s.query(Refresh).filter_by(user_id=u.id).update({"revoked":True}); s.commit(); return {"ok":True}
def owned(s,model,obj_id,user_id):
    obj=s.scalar(select(model).where(model.id==obj_id,model.user_id==user_id))
    if not obj: raise HTTPException(404,"Not found")
    return obj
@app.get("/api/v1/transactions",response_model=list[TxOut])
def transactions(s:Session=Depends(db),u:User=Depends(current),kind:str|None=None,start:datetime|None=None,end:datetime|None=None,category_id:str|None=None,limit:int=Query(100,le=500),offset:int=0):
    q=select(Transaction).where(Transaction.user_id==u.id,Transaction.deleted_at.is_(None))
    if kind:q=q.where(Transaction.kind==kind)
    if start:q=q.where(Transaction.occurred_at>=start)
    if end:q=q.where(Transaction.occurred_at<end)
    if category_id:q=q.where(Transaction.category_id==category_id)
    return list(s.scalars(q.order_by(Transaction.occurred_at.desc()).limit(limit).offset(offset)))
@app.post("/api/v1/transactions",response_model=TxOut)
def create_tx(x:TxIn,s:Session=Depends(db),u:User=Depends(current)):
    if x.category_id: owned(s,Category,x.category_id,u.id)
    if x.account_id: owned(s,Account,x.account_id,u.id)
    o=Transaction(**x.model_dump(),user_id=u.id); s.add(o); s.commit(); s.refresh(o); return o
@app.put("/api/v1/transactions/{obj_id}",response_model=TxOut)
def update_tx(obj_id:str,x:TxIn,s:Session=Depends(db),u:User=Depends(current)):
    o=owned(s,Transaction,obj_id,u.id)
    if x.category_id: owned(s,Category,x.category_id,u.id)
    if x.account_id: owned(s,Account,x.account_id,u.id)
    for k,v in x.model_dump().items(): setattr(o,k,v)
    o.version+=1; s.commit(); s.refresh(o); return o
@app.delete("/api/v1/transactions/{obj_id}")
def delete_tx(obj_id:str,s:Session=Depends(db),u:User=Depends(current)):
    o=owned(s,Transaction,obj_id,u.id); o.deleted_at=datetime.now(timezone.utc); s.commit(); return {"ok":True}
@app.get("/api/v1/categories",response_model=list[CatOut])
def categories(s:Session=Depends(db),u:User=Depends(current)):return list(s.scalars(select(Category).where(Category.user_id==u.id,Category.archived.is_(False))))
@app.post("/api/v1/categories",response_model=CatOut)
def add_category(x:CategoryIn,s:Session=Depends(db),u:User=Depends(current)):
    o=Category(**x.model_dump(),user_id=u.id);s.add(o);s.commit();s.refresh(o);return o
@app.delete("/api/v1/categories/{obj_id}")
def delete_category(obj_id:str,s:Session=Depends(db),u:User=Depends(current)):
    o=owned(s,Category,obj_id,u.id);o.archived=True;s.commit();return {"ok":True}
@app.get("/api/v1/accounts",response_model=list[AccountOut])
def accounts(s:Session=Depends(db),u:User=Depends(current)):return list(s.scalars(select(Account).where(Account.user_id==u.id,Account.archived.is_(False))))
@app.post("/api/v1/accounts",response_model=AccountOut)
def add_account(x:AccountIn,s:Session=Depends(db),u:User=Depends(current)):
    o=Account(**x.model_dump(),user_id=u.id);s.add(o);s.commit();s.refresh(o);return o
@app.get("/api/v1/reports/summary")
def summary(start:datetime|None=None,end:datetime|None=None,s:Session=Depends(db),u:User=Depends(current)):
    q=select(Transaction.kind,func.sum(Transaction.amount)).where(Transaction.user_id==u.id,Transaction.deleted_at.is_(None))
    if start:q=q.where(Transaction.occurred_at>=start)
    if end:q=q.where(Transaction.occurred_at<end)
    sums={k:Decimal(v or 0) for k,v in s.execute(q.group_by(Transaction.kind))}
    inc=sums.get("income",Decimal(0));exp=sums.get("expense",Decimal(0))
    return {"income":inc,"expenses":exp,"savings":inc-exp}
@app.get("/api/v1/admin/users")
def admin_users(s:Session=Depends(db),a:User=Depends(admin)):
    rows=s.scalars(select(User).order_by(User.created_at.desc())).all()
    s.add(Audit(admin_id=a.id,action="list_users"));s.commit()
    return [{"id":u.id,"email":u.email,"active":u.active,"created_at":u.created_at} for u in rows]
@app.get("/api/v1/admin/users/{user_id}/transactions")
def admin_transactions(user_id:str,s:Session=Depends(db),a:User=Depends(admin)):
    if not s.get(User,user_id):raise HTTPException(404,"User not found")
    s.add(Audit(admin_id=a.id,action="view_financial_data",target_user=user_id));s.commit()
    return list(s.scalars(select(Transaction).where(Transaction.user_id==user_id).order_by(Transaction.occurred_at.desc())))
@app.get("/api/v1/admin/audit")
def audit(s:Session=Depends(db),a:User=Depends(admin)):
    return list(s.scalars(select(Audit).order_by(Audit.at.desc()).limit(500)))

