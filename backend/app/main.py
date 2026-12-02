from datetime import datetime, timezone, timedelta

from decimal import Decimal
from collections import defaultdict, deque, Counter
from threading import Lock
import time

import os

import uuid

import csv

import io

import json

import hashlib

import secrets
import logging
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode

from reportlab.lib import colors

from reportlab.lib.pagesizes import A4, landscape

from reportlab.lib.styles import getSampleStyleSheet

from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

from fastapi import FastAPI, Depends, HTTPException, Header, Query, Request, Response

from fastapi.middleware.cors import CORSMiddleware

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from sqlalchemy import create_engine, String, Boolean, DateTime, ForeignKey, Numeric, Text, select, func, case, UniqueConstraint, text, JSON as JsonType

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session, sessionmaker

import jwt

from argon2 import PasswordHasher, exceptions as argon_exc

from app.database_url import normalize_database_url



DB_URL=normalize_database_url(os.getenv("DATABASE_URL", "sqlite:///./expense_tracker.db"))

engine=create_engine(DB_URL, connect_args={"check_same_thread":False} if DB_URL.startswith("sqlite") else {})

SessionLocal=sessionmaker(engine, expire_on_commit=False)

JWT_SECRET=os.getenv("JWT_SECRET", "dev-only-change-this-secret")
if os.getenv("APP_ENV", "development").lower()=="production" and len(JWT_SECRET.encode())<32:raise RuntimeError("JWT_SECRET must contain at least 32 bytes in production")

password_hash=PasswordHasher()
logger=logging.getLogger(__name__)

def password_matches(stored_hash:str,provided:str)->bool:
    try:return password_hash.verify(stored_hash,provided)
    except argon_exc.VerificationError:return False

class Base(DeclarativeBase): pass

class User(Base):

    __tablename__="users"

    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))

    email:Mapped[str]=mapped_column(String,unique=True,index=True)

    password:Mapped[str]=mapped_column(String)

    is_admin:Mapped[bool]=mapped_column(Boolean,default=False)

    active:Mapped[bool]=mapped_column(Boolean,default=True)

    role:Mapped[str]=mapped_column(String,default="user")

    last_login_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

    created_at:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))

class Refresh(Base):

    __tablename__="refresh_tokens"

    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))

    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)

    token_hash:Mapped[str]=mapped_column(String,unique=True)

    revoked:Mapped[bool]=mapped_column(Boolean,default=False)

class UserSettings(Base):
    __tablename__="user_settings"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))
    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),unique=True,index=True)
    currency:Mapped[str]=mapped_column(String,default="INR")
    financial_year_start_month:Mapped[int]=mapped_column(default=4)
    date_format:Mapped[str]=mapped_column(String,default="dd/MM/yyyy")
    theme:Mapped[str]=mapped_column(String,default="system")
    notifications:Mapped[bool]=mapped_column(Boolean,default=True)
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

    opening_balance:Mapped[Decimal]=mapped_column(Numeric(14,2),default=Decimal("0.00"))

class Transaction(Base):

    __tablename__="transactions"

    __table_args__=(UniqueConstraint("user_id","client_id",name="uq_transaction_user_client"),)

    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))

    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)

    kind:Mapped[str]=mapped_column(String)

    amount:Mapped[Decimal]=mapped_column(Numeric(14,2))

    currency:Mapped[str]=mapped_column(String,default="INR")

    occurred_at:Mapped[datetime]=mapped_column(DateTime,index=True)

    category_id:Mapped[str|None]=mapped_column(ForeignKey("categories.id"),nullable=True)

    account_id:Mapped[str|None]=mapped_column(ForeignKey("accounts.id"),nullable=True)

    to_account_id:Mapped[str|None]=mapped_column(ForeignKey("accounts.id"),nullable=True)

    client_id:Mapped[str|None]=mapped_column(String,nullable=True)

    notes:Mapped[str]=mapped_column(Text,default="")

    version:Mapped[int]=mapped_column(default=1)

    deleted_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

    updated_at:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc),onupdate=lambda:datetime.now(timezone.utc))

class PersonalToken(Base):

    __tablename__="personal_tokens"

    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))

    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)

    name:Mapped[str]=mapped_column(String)

    secret_hash:Mapped[str]=mapped_column(String,unique=True)

    scopes:Mapped[str]=mapped_column(String,default="read")

    expires_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

    created_at:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))

    last_used_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

    revoked:Mapped[bool]=mapped_column(Boolean,default=False)

class PasswordReset(Base):
    __tablename__="password_resets"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))
    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    token_hash:Mapped[str]=mapped_column(String,unique=True)
    expires_at:Mapped[datetime]=mapped_column(DateTime)
    used:Mapped[bool]=mapped_column(Boolean,default=False)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))

class Audit(Base):

    __tablename__="audit_logs"

    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda:str(uuid.uuid4()))

    admin_id:Mapped[str]=mapped_column(String,index=True)

    action:Mapped[str]=mapped_column(String)

    target_user:Mapped[str|None]=mapped_column(String,nullable=True)

    details:Mapped[dict]=mapped_column(JsonType,default=dict)

    at:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))

class RegisterIn(BaseModel): email:str; password:str=Field(min_length=10)

class LoginIn(BaseModel): email:str; password:str
class RefreshIn(BaseModel): refresh_token:str

class TxIn(BaseModel):

    kind:str=Field(pattern="^(income|expense|transfer)$")

    amount:Decimal=Field(gt=0, max_digits=14, decimal_places=2)

    currency:str=Field(default="INR",min_length=3,max_length=3)

    occurred_at:datetime

    category_id:str|None=None

    account_id:str|None=None

    to_account_id:str|None=None

    client_id:str|None=None

    notes:str=""

    @field_validator("currency")
    @classmethod
    def currency_code(cls,value:str)->str:return value.upper()

class CategoryIn(BaseModel): name:str; kind:str=Field(pattern="^(income|expense)$"); color:str="#64748b"

class AccountIn(BaseModel):
    name:str
    kind:str=Field(pattern="^(cash|bank|upi|credit_card|custom)$")
    currency:str=Field(default="INR",min_length=3,max_length=3)
    opening_balance:Decimal=Field(default=Decimal("0.00"),max_digits=14,decimal_places=2)

    @field_validator("currency")
    @classmethod
    def currency_code(cls,value:str)->str:return value.upper()

class Out(BaseModel): model_config=ConfigDict(from_attributes=True)

class TxOut(Out):

    id:str; kind:str; amount:Decimal; currency:str; occurred_at:datetime; category_id:str|None; account_id:str|None; to_account_id:str|None; client_id:str|None; notes:str; version:int

    @field_serializer("amount")

    def amount_as_text(self,value:Decimal)->str:return format(value,"f")

class CatOut(Out): id:str; name:str; kind:str; color:str

class AccountOut(Out):

    id:str; name:str; kind:str; currency:str; opening_balance:Decimal

    @field_serializer("opening_balance")

    def balance_as_text(self,value:Decimal)->str:return format(value,"f")

if DB_URL.startswith("sqlite") and os.getenv("AUTO_CREATE_SCHEMA","true").lower()=="true":Base.metadata.create_all(engine)

app=FastAPI(title="Expense Tracker API",version="1.0.0",openapi_url="/api/v1/openapi.json")

app.add_middleware(CORSMiddleware,allow_origins=os.getenv("CORS_ORIGINS","http://localhost:3000").split(","),allow_methods=["*"],allow_headers=["*"])
_auth_attempts=defaultdict(deque);_rate_lock=Lock();_api_request_counts=Counter()
@app.middleware("http")
async def auth_rate_limit(request,call_next):
    if request.url.path in ("/api/v1/auth/register","/api/v1/auth/login","/api/v1/auth/refresh","/api/v1/auth/password-reset/request","/api/v1/auth/password-reset/confirm"):
        host=request.client.host if request.client else "unknown";key=f"{host}:{request.url.path}";now=time.monotonic()
        with _rate_lock:
            attempts=_auth_attempts[key]
            while attempts and attempts[0]<now-60:attempts.popleft()
            if len(attempts)>=15:return Response(content='{"detail":"Too many authentication attempts"}',status_code=429,media_type="application/json")
            attempts.append(now)
    if request.url.path.startswith("/api/v1/"):_api_request_counts[request.url.path]+=1
    response=await call_next(request)
    if request.url.path.startswith("/api/v1/"):
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
    return response

def db():

    with SessionLocal() as s: yield s

def token(user:User,typ="access"):

    exp=datetime.now(timezone.utc).timestamp()+(900 if typ=="access" else 2592000)

    return jwt.encode({"sub":user.id,"admin":user.is_admin,"typ":typ,"exp":exp,"jti":str(uuid.uuid4())},JWT_SECRET,algorithm="HS256")

def remember_refresh(s:Session,user:User,value:str):

    s.add(Refresh(user_id=user.id,token_hash=str(uuid.uuid5(uuid.NAMESPACE_OID,value))))

def current(request:Request,authorization:str|None=Header(None),s:Session=Depends(db)):

    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(401,"Authentication required")

    raw=authorization[7:]

    if raw.startswith("et_"):

        digest=hashlib.sha256(raw.encode()).hexdigest()

        api=s.scalar(select(PersonalToken).where(PersonalToken.secret_hash==digest,PersonalToken.revoked.is_(False)))

        now=datetime.now(timezone.utc)

        if not api or (api.expires_at and api.expires_at.replace(tzinfo=timezone.utc)<=now): raise HTTPException(401,"API token expired or revoked")

        if request.method not in ("GET","HEAD","OPTIONS") and "write" not in api.scopes.split(","): raise HTTPException(403,"API token is read-only")

        u=s.get(User,api.user_id)

        if not u or not u.active: raise HTTPException(401,"Session unavailable")

        api.last_used_at=now; s.commit()

        return u

    try: p=jwt.decode(raw,JWT_SECRET,algorithms=["HS256"])

    except jwt.PyJWTError: raise HTTPException(401,"Invalid or expired token")

    u=s.get(User,p.get("sub"))

    if not u or not u.active or p.get("typ")!="access": raise HTTPException(401,"Session unavailable")

    return u

def admin(request:Request,u:User=Depends(current)):

    if not u.is_admin: raise HTTPException(403,"Admin permission required")

    if u.role=="read_only_admin" and request.method not in ("GET","HEAD"): raise HTTPException(403,"Read-only admin role")

    return u

@app.get("/health")

def health(): return {"status":"ok"}

@app.post("/api/v1/auth/register")

def register(x:RegisterIn,s:Session=Depends(db)):

    email=x.email.strip().lower()

    if s.scalar(select(User).where(User.email==email)): raise HTTPException(409,"Email already registered")

    u=User(email=email,password=password_hash.hash(x.password)); s.add(u); s.flush();

    for name,kind,color in [("Salary","income","#4d8b6c"),("Other income","income","#739d82"),("Food & dining","expense","#c97956"),("Transport","expense","#607d9b"),("Housing","expense","#8a7bba"),("Health","expense","#568c91"),("Shopping","expense","#b9804a"),("Other expense","expense","#788292")]:s.add(Category(user_id=u.id,name=name,kind=kind,color=color))

    s.add(Account(user_id=u.id,name="Cash",kind="cash",currency="INR",opening_balance=Decimal("0.00")))

    rt=token(u,"refresh"); remember_refresh(s,u,rt); s.commit(); s.refresh(u)

    return {"access_token":token(u),"refresh_token":rt,"token_type":"bearer","user_id":u.id,"role":u.role}

@app.post("/api/v1/auth/login")

def login(x:LoginIn,s:Session=Depends(db)):

    u=s.scalar(select(User).where(User.email==x.email.strip().lower()))

    if not u or not u.active or not password_matches(u.password,x.password): raise HTTPException(401,"Invalid credentials")

    u.last_login_at=datetime.now(timezone.utc); rt=token(u,"refresh"); remember_refresh(s,u,rt); s.commit()

    return {"access_token":token(u),"refresh_token":rt,"token_type":"bearer","user_id":u.id,"role":u.role}

@app.post("/api/v1/auth/refresh")

def refresh(x:RefreshIn,s:Session=Depends(db)):

    refresh_token=x.refresh_token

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

def transactions(s:Session=Depends(db),u:User=Depends(current),kind:str|None=None,start:datetime|None=None,end:datetime|None=None,category_id:str|None=None,account_id:str|None=None,currency:str|None=None,search:str|None=None,min_amount:Decimal|None=None,max_amount:Decimal|None=None,sort:str="newest",limit:int=Query(100,ge=1,le=500),offset:int=Query(0,ge=0)):

    q=select(Transaction).where(Transaction.user_id==u.id,Transaction.deleted_at.is_(None))

    if kind:q=q.where(Transaction.kind==kind)

    if start:q=q.where(Transaction.occurred_at>=start)

    if end:q=q.where(Transaction.occurred_at<end)

    if category_id:q=q.where(Transaction.category_id==category_id)

    if account_id:q=q.where((Transaction.account_id==account_id)|(Transaction.to_account_id==account_id))

    if currency:q=q.where(Transaction.currency==currency.upper())

    if search:q=q.where(Transaction.notes.ilike(f"%{search.strip()}%"))

    if min_amount is not None:q=q.where(Transaction.amount>=min_amount)

    if max_amount is not None:q=q.where(Transaction.amount<=max_amount)

    if sort not in ("newest","oldest","amount_high","amount_low"):raise HTTPException(422,"Unsupported sort order")

    order={"newest":Transaction.occurred_at.desc(),"oldest":Transaction.occurred_at.asc(),"amount_high":Transaction.amount.desc(),"amount_low":Transaction.amount.asc()}[sort]

    return list(s.scalars(q.order_by(order).limit(limit).offset(offset)))

@app.post("/api/v1/transactions",response_model=TxOut)

def create_tx(x:TxIn,s:Session=Depends(db),u:User=Depends(current)):

    if x.client_id:

        prior=s.scalar(select(Transaction).where(Transaction.user_id==u.id,Transaction.client_id==x.client_id))

        if prior:return prior

    if x.kind=="transfer" and (not x.account_id or not x.to_account_id or x.account_id==x.to_account_id): raise HTTPException(422,"Transfers require two different accounts")

    if x.kind!="transfer" and x.to_account_id: raise HTTPException(422,"Destination account is only valid for transfers")

    if x.category_id: owned(s,Category,x.category_id,u.id)

    if x.account_id: owned(s,Account,x.account_id,u.id)

    if x.to_account_id: owned(s,Account,x.to_account_id,u.id)

    o=Transaction(**x.model_dump(),user_id=u.id); s.add(o); s.commit(); s.refresh(o); return o

@app.put("/api/v1/transactions/{obj_id}",response_model=TxOut)

def update_tx(obj_id:str,x:TxIn,s:Session=Depends(db),u:User=Depends(current)):

    o=owned(s,Transaction,obj_id,u.id)

    if x.kind=="transfer" and (not x.account_id or not x.to_account_id or x.account_id==x.to_account_id): raise HTTPException(422,"Transfers require two different accounts")

    if x.kind!="transfer" and x.to_account_id: raise HTTPException(422,"Destination account is only valid for transfers")

    if x.category_id: owned(s,Category,x.category_id,u.id)

    if x.account_id: owned(s,Account,x.account_id,u.id)

    if x.to_account_id: owned(s,Account,x.to_account_id,u.id)

    for k,v in x.model_dump().items(): setattr(o,k,v)

    o.version+=1; s.commit(); s.refresh(o); return o

@app.delete("/api/v1/transactions/{obj_id}")

def delete_tx(obj_id:str,s:Session=Depends(db),u:User=Depends(current)):

    o=owned(s,Transaction,obj_id,u.id); o.deleted_at=datetime.now(timezone.utc); s.commit(); return {"ok":True}

class SettingsIn(BaseModel):
    currency:str=Field(default="INR",min_length=3,max_length=3)
    financial_year_start_month:int=Field(default=4,ge=1,le=12)
    date_format:str=Field(default="dd/MM/yyyy",max_length=24)
    theme:str=Field(default="system",pattern="^(system|light|dark)$")
    notifications:bool=True
@app.get("/api/v1/settings")
def get_settings(s:Session=Depends(db),u:User=Depends(current)):
    row=s.scalar(select(UserSettings).where(UserSettings.user_id==u.id))
    if not row:row=UserSettings(user_id=u.id);s.add(row);s.commit();s.refresh(row)
    return {"currency":row.currency,"financial_year_start_month":row.financial_year_start_month,"date_format":row.date_format,"theme":row.theme,"notifications":row.notifications}
@app.put("/api/v1/settings")
def update_settings(x:SettingsIn,s:Session=Depends(db),u:User=Depends(current)):
    row=s.scalar(select(UserSettings).where(UserSettings.user_id==u.id))
    if not row:row=UserSettings(user_id=u.id);s.add(row)
    for k,v in x.model_dump().items():setattr(row,k,v)
    row.currency=row.currency.upper();s.commit();return {"currency":row.currency,"financial_year_start_month":row.financial_year_start_month,"date_format":row.date_format,"theme":row.theme,"notifications":row.notifications}
@app.get("/api/v1/reports/financial-year")
def financial_year_report(year:int|None=None,currency:str="INR",s:Session=Depends(db),u:User=Depends(current)):
    settings=s.scalar(select(UserSettings).where(UserSettings.user_id==u.id));month=settings.financial_year_start_month if settings else 4
    today=datetime.now(timezone.utc);fy_end_year=year or (today.year+1 if today.month>=month else today.year)
    start=datetime(fy_end_year-1,month,1,tzinfo=timezone.utc);end=datetime(fy_end_year,month,1,tzinfo=timezone.utc)
    q=select(Transaction.kind,func.sum(Transaction.amount)).where(Transaction.user_id==u.id,Transaction.deleted_at.is_(None),Transaction.occurred_at>=start,Transaction.occurred_at<end,Transaction.currency==currency.upper())
    totals={kind:Decimal(amount or 0) for kind,amount in s.execute(q.group_by(Transaction.kind))}
    income=totals.get("income",Decimal(0));expense=totals.get("expense",Decimal(0))
    return {"financial_year":f"{fy_end_year-1}-{fy_end_year}","start":start,"end":end,"income":format(income,"f"),"expenses":format(expense,"f"),"savings":format(income-expense,"f")}
@app.get("/api/v1/reports/trends")
def trends(period:str="month",start:datetime|None=None,end:datetime|None=None,currency:str="INR",s:Session=Depends(db),u:User=Depends(current)):
    if period not in ("day","week","month"):raise HTTPException(422,"period must be day, week, or month")
    q=select(Transaction).where(Transaction.user_id==u.id,Transaction.kind.in_(["income","expense"]),Transaction.deleted_at.is_(None),Transaction.currency==currency.upper())
    if start:q=q.where(Transaction.occurred_at>=start)
    if end:q=q.where(Transaction.occurred_at<end)
    totals=defaultdict(lambda:{"income":Decimal(0),"expense":Decimal(0)})
    for tx in s.scalars(q):
        date=tx.occurred_at
        if period=="day":key=date.strftime("%Y-%m-%d")
        elif period=="week":key=(date-timedelta(days=date.weekday())).strftime("%Y-%m-%d")
        else:key=date.strftime("%Y-%m")
        totals[key][tx.kind]+=Decimal(tx.amount)
    return [{"period":key,"income":format(values["income"],"f"),"expenses":format(values["expense"],"f"),"savings":format(values["income"]-values["expense"],"f")} for key,values in sorted(totals.items())]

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

@app.put("/api/v1/categories/{obj_id}",response_model=CatOut)

def update_category(obj_id:str,x:CategoryIn,s:Session=Depends(db),u:User=Depends(current)):

    o=owned(s,Category,obj_id,u.id)

    o.name=x.name; o.kind=x.kind; o.color=x.color; s.commit(); s.refresh(o); return o

@app.get("/api/v1/accounts/{obj_id}/balance")

def account_balance(obj_id:str,s:Session=Depends(db),u:User=Depends(current)):

    a=owned(s,Account,obj_id,u.id)

    incoming=s.scalar(select(func.coalesce(func.sum(Transaction.amount),0)).where(Transaction.user_id==u.id,Transaction.to_account_id==obj_id,Transaction.kind=="transfer",Transaction.deleted_at.is_(None)))

    outgoing=s.scalar(select(func.coalesce(func.sum(Transaction.amount),0)).where(Transaction.user_id==u.id,Transaction.account_id==obj_id,Transaction.kind=="transfer",Transaction.deleted_at.is_(None)))

    earned=s.scalar(select(func.coalesce(func.sum(Transaction.amount),0)).where(Transaction.user_id==u.id,Transaction.account_id==obj_id,Transaction.kind=="income",Transaction.deleted_at.is_(None)))

    spent=s.scalar(select(func.coalesce(func.sum(Transaction.amount),0)).where(Transaction.user_id==u.id,Transaction.account_id==obj_id,Transaction.kind=="expense",Transaction.deleted_at.is_(None)))

    balance=Decimal(a.opening_balance or 0)+Decimal(earned or 0)-Decimal(spent or 0)+Decimal(incoming or 0)-Decimal(outgoing or 0)

    return {"account_id":a.id,"currency":a.currency,"balance":format(balance,"f")}

@app.put("/api/v1/accounts/{obj_id}",response_model=AccountOut)

def update_account(obj_id:str,x:AccountIn,s:Session=Depends(db),u:User=Depends(current)):

    a=owned(s,Account,obj_id,u.id)

    for k,v in x.model_dump().items():setattr(a,k,v)

    s.commit();s.refresh(a);return a

@app.delete("/api/v1/accounts/{obj_id}")

def archive_account(obj_id:str,s:Session=Depends(db),u:User=Depends(current)):

    a=owned(s,Account,obj_id,u.id);a.archived=True;s.commit();return {"ok":True}

class TokenIn(BaseModel):

    name:str=Field(min_length=1,max_length=80)

    scopes:list[str]=Field(default_factory=lambda:["read"])

    expires_at:datetime|None=None

@app.post("/api/v1/tokens")

def create_api_token(x:TokenIn,s:Session=Depends(db),u:User=Depends(current)):

    scopes=set(x.scopes)

    if not scopes or not scopes.issubset({"read","write"}): raise HTTPException(422,"Allowed scopes: read, write")

    if x.expires_at and x.expires_at.replace(tzinfo=timezone.utc)<=datetime.now(timezone.utc):raise HTTPException(422,"Expiration must be in the future")

    raw="et_"+secrets.token_urlsafe(36); row=PersonalToken(user_id=u.id,name=x.name,secret_hash=hashlib.sha256(raw.encode()).hexdigest(),scopes=",".join(sorted(scopes)),expires_at=x.expires_at)

    s.add(row);s.commit();s.refresh(row)

    return {"id":row.id,"name":row.name,"scopes":row.scopes,"created_at":row.created_at,"expires_at":row.expires_at,"token":raw}

@app.get("/api/v1/tokens")

def list_api_tokens(s:Session=Depends(db),u:User=Depends(current)):

    rows=s.scalars(select(PersonalToken).where(PersonalToken.user_id==u.id).order_by(PersonalToken.created_at.desc()))

    return [{"id":r.id,"name":r.name,"scopes":r.scopes,"created_at":r.created_at,"expires_at":r.expires_at,"last_used_at":r.last_used_at,"revoked":r.revoked} for r in rows]

@app.delete("/api/v1/tokens/{token_id}")

def revoke_api_token(token_id:str,s:Session=Depends(db),u:User=Depends(current)):

    r=owned(s,PersonalToken,token_id,u.id);r.revoked=True;s.commit();return {"ok":True}

class PasswordChange(BaseModel): current_password:str; new_password:str=Field(min_length=10)
class AccountDelete(BaseModel):password:str
class PasswordResetRequest(BaseModel):email:str
class PasswordResetConfirm(BaseModel):token:str=Field(min_length=32,max_length=200);new_password:str=Field(min_length=10)

@app.post("/api/v1/auth/change-password")

def change_password(x:PasswordChange,s:Session=Depends(db),u:User=Depends(current)):

    if not password_matches(u.password,x.current_password):raise HTTPException(400,"Current password is incorrect")

    u.password=password_hash.hash(x.new_password);s.query(Refresh).filter_by(user_id=u.id).update({"revoked":True});s.query(PersonalToken).filter_by(user_id=u.id).update({"revoked":True});s.commit();return {"ok":True}

@app.delete("/api/v1/auth/account")
def delete_own_account(x:AccountDelete,s:Session=Depends(db),u:User=Depends(current)):
    if not password_matches(u.password,x.password):raise HTTPException(400,"Password is incorrect")
    s.query(Transaction).filter_by(user_id=u.id).delete(synchronize_session=False)
    s.query(Category).filter_by(user_id=u.id).delete(synchronize_session=False)
    s.query(Account).filter_by(user_id=u.id).delete(synchronize_session=False)
    s.query(UserSettings).filter_by(user_id=u.id).delete(synchronize_session=False)
    s.query(Refresh).filter_by(user_id=u.id).delete(synchronize_session=False)
    s.query(PersonalToken).filter_by(user_id=u.id).delete(synchronize_session=False)
    s.query(PasswordReset).filter_by(user_id=u.id).delete(synchronize_session=False)
    s.delete(u);s.commit();return {"ok":True}

def send_password_reset(email:str,link:str)->None:
    host=os.getenv("SMTP_HOST");sender=os.getenv("SMTP_FROM")
    if not host or not sender:raise RuntimeError("Password reset email is not configured")
    message=EmailMessage();message["Subject"]="Reset your Pocket Ledger password";message["From"]=sender;message["To"]=email
    message.set_content(f"Use this one-time link within 30 minutes to reset your Pocket Ledger password:\n\n{link}\n\nIf you did not request this change, ignore this email.")
    port=int(os.getenv("SMTP_PORT","587"));timeout=10
    with smtplib.SMTP(host,port,timeout=timeout) as smtp:
        smtp.ehlo()
        if os.getenv("SMTP_STARTTLS","true").lower()=="true":smtp.starttls();smtp.ehlo()
        username=os.getenv("SMTP_USERNAME");password=os.getenv("SMTP_PASSWORD")
        if username and password:smtp.login(username,password)
        smtp.send_message(message)

@app.post("/api/v1/auth/password-reset/request",status_code=202)
def request_password_reset(x:PasswordResetRequest,s:Session=Depends(db)):
    if not os.getenv("SMTP_HOST") or not os.getenv("SMTP_FROM"):raise HTTPException(503,"Password reset email is not configured")
    user=s.scalar(select(User).where(User.email==x.email.strip().lower()))
    if not user:return {"ok":True,"message":"If the address is registered, a reset link will be sent."}
    raw=secrets.token_urlsafe(32);now=datetime.now(timezone.utc)
    s.query(PasswordReset).filter(PasswordReset.user_id==user.id,PasswordReset.used.is_(False)).update({"used":True})
    s.add(PasswordReset(user_id=user.id,token_hash=hashlib.sha256(raw.encode()).hexdigest(),expires_at=now+timedelta(minutes=30)));s.commit()
    public_url=os.getenv("PUBLIC_APP_URL","http://localhost:3000").rstrip("/")
    link=public_url+"/reset?"+urlencode({"token":raw})
    try:send_password_reset(user.email,link)
    except Exception:
        s.query(PasswordReset).filter(PasswordReset.token_hash==hashlib.sha256(raw.encode()).hexdigest()).update({"used":True});s.commit()
        logger.error("Password reset email delivery failed")
    return {"ok":True,"message":"If the address is registered, a reset link will be sent."}

@app.post("/api/v1/auth/password-reset/confirm")
def confirm_password_reset(x:PasswordResetConfirm,s:Session=Depends(db)):
    digest=hashlib.sha256(x.token.encode()).hexdigest();now=datetime.now(timezone.utc)
    row=s.scalar(select(PasswordReset).where(PasswordReset.token_hash==digest,PasswordReset.used.is_(False)))
    if not row or row.expires_at.replace(tzinfo=timezone.utc)<=now:raise HTTPException(400,"Reset link is invalid or expired")
    user=s.get(User,row.user_id)
    if not user or not user.active:raise HTTPException(400,"Reset link is invalid or expired")
    user.password=password_hash.hash(x.new_password);row.used=True
    s.query(PasswordReset).filter(PasswordReset.user_id==user.id).update({"used":True})
    s.query(Refresh).filter_by(user_id=user.id).update({"revoked":True})
    s.query(PersonalToken).filter_by(user_id=user.id).update({"revoked":True})
    s.commit();return {"ok":True,"message":"Password changed. Sign in with your new password."}

class SyncItem(BaseModel):

    transaction_id:str|None=None; client_id:str; base_version:int|None=None; operation:str=Field(pattern="^(upsert|delete)$"); transaction:TxIn|None=None

@app.post("/api/v1/sync/push")

def sync_push(items:list[SyncItem],s:Session=Depends(db),u:User=Depends(current)):

    results=[]

    for item in items:

        if item.operation=="upsert" and item.transaction is None:results.append({"client_id":item.client_id,"status":"invalid","detail":"transaction is required"});continue

        row=None

        if item.transaction_id: row=s.scalar(select(Transaction).where(Transaction.id==item.transaction_id,Transaction.user_id==u.id))

        if item.operation=="delete" and row and row.deleted_at is not None:
            results.append({"client_id":item.client_id,"status":"applied","transaction_id":row.id,"version":row.version});continue

        if row and item.base_version is not None and row.version!=item.base_version:

            results.append({"client_id":item.client_id,"status":"conflict","server":TxOut.model_validate(row).model_dump(mode="json")});continue

        if item.operation=="delete":

            if not row and item.transaction_id is None:
                row=s.scalar(select(Transaction).where(Transaction.user_id==u.id,Transaction.client_id==item.client_id))
                if row and item.base_version is not None and row.version!=item.base_version:
                    results.append({"client_id":item.client_id,"status":"conflict","server":TxOut.model_validate(row).model_dump(mode="json")});continue

            if row:row.deleted_at=datetime.now(timezone.utc);row.version+=1;row.updated_at=datetime.now(timezone.utc)

            results.append({"client_id":item.client_id,"status":"applied","transaction_id":row.id if row else item.transaction_id,"version":row.version if row else None});continue

        data=item.transaction

        assert data is not None

        if not row:
            row=s.scalar(select(Transaction).where(Transaction.user_id==u.id,Transaction.client_id==item.client_id))
            if row:
                def utc(value):
                    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
                same=(row.kind==data.kind and Decimal(row.amount)==data.amount and row.currency==data.currency.upper() and utc(row.occurred_at)==utc(data.occurred_at) and row.category_id==data.category_id and row.account_id==data.account_id and row.to_account_id==data.to_account_id and (row.notes or "")==data.notes and row.deleted_at is None)
                if same:
                    results.append({"client_id":item.client_id,"status":"applied","transaction_id":row.id,"version":row.version});continue
                results.append({"client_id":item.client_id,"status":"conflict","server":TxOut.model_validate(row).model_dump(mode="json")});continue

        if data.category_id:owned(s,Category,data.category_id,u.id)

        if data.account_id:owned(s,Account,data.account_id,u.id)

        if data.to_account_id:owned(s,Account,data.to_account_id,u.id)

        if row:

            for k,v in data.model_dump().items():setattr(row,k,v)

            row.version+=1;row.updated_at=datetime.now(timezone.utc)

        else:

            row=Transaction(**data.model_dump(exclude={"client_id"}),client_id=item.client_id,user_id=u.id);s.add(row)

        s.flush();results.append({"client_id":item.client_id,"status":"applied","transaction_id":row.id,"version":row.version})

    s.commit();return {"results":results}

@app.get("/api/v1/sync/pull")

def sync_pull(since:datetime|None=None,offset:int=Query(0,ge=0),limit:int=Query(500,ge=1,le=1000),s:Session=Depends(db),u:User=Depends(current)):

    q=select(Transaction).where(Transaction.user_id==u.id)

    if since:q=q.where(Transaction.updated_at>since)

    rows=list(s.scalars(q.order_by(Transaction.updated_at).limit(limit)))

    return {"transactions":[{"id":r.id,"kind":r.kind,"amount":r.amount,"currency":r.currency,"occurred_at":r.occurred_at,"category_id":r.category_id,"account_id":r.account_id,"to_account_id":r.to_account_id,"client_id":r.client_id,"notes":r.notes,"version":r.version,"deleted_at":r.deleted_at,"updated_at":r.updated_at} for r in rows],"next_since":max((r.updated_at for r in rows),default=since),"next_offset":offset+len(rows),"has_more":len(rows)==limit}

@app.get("/api/v1/reports/categories")

def category_report(start:datetime|None=None,end:datetime|None=None,currency:str="INR",s:Session=Depends(db),u:User=Depends(current)):

    q=select(Transaction.category_id,Category.name,func.sum(Transaction.amount).label("total")).join(Category,Transaction.category_id==Category.id,isouter=True).where(Transaction.user_id==u.id,Transaction.kind=="expense",Transaction.deleted_at.is_(None),Transaction.currency==currency.upper())

    if start:q=q.where(Transaction.occurred_at>=start)

    if end:q=q.where(Transaction.occurred_at<end)

    return [{"category_id":cid,"category":name or "Uncategorized","total":format(Decimal(total or 0),"f")} for cid,name,total in s.execute(q.group_by(Transaction.category_id,Category.name).order_by(func.sum(Transaction.amount).desc()))]

@app.get("/api/v1/transactions/export.csv")

def export_csv(s:Session=Depends(db),u:User=Depends(current),start:datetime|None=None,end:datetime|None=None):

    q=select(Transaction).where(Transaction.user_id==u.id,Transaction.deleted_at.is_(None)).order_by(Transaction.occurred_at.desc())

    if start:q=q.where(Transaction.occurred_at>=start)

    if end:q=q.where(Transaction.occurred_at<end)

    out=io.StringIO();w=csv.writer(out);w.writerow(["id","type","amount","currency","date","category_id","account_id","destination_account_id","notes"])

    for r in s.scalars(q):w.writerow([r.id,r.kind,r.amount,r.currency,r.occurred_at.isoformat(),r.category_id or "",r.account_id or "",r.to_account_id or "",r.notes])

    return Response(out.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=transactions.csv"})



class RestoreIn(BaseModel):

    schema_version:int

    categories:list[dict]=Field(default_factory=list)

    accounts:list[dict]=Field(default_factory=list)

    transactions:list[dict]=Field(default_factory=list)
    settings:dict=Field(default_factory=dict)

@app.get("/api/v1/backup")

def backup_download(s:Session=Depends(db),u:User=Depends(current)):

    cats=list(s.scalars(select(Category).where(Category.user_id==u.id)))

    accts=list(s.scalars(select(Account).where(Account.user_id==u.id)))

    txs=list(s.scalars(select(Transaction).where(Transaction.user_id==u.id)))

    s.commit()

    return {"schema_version":1,"exported_at":datetime.now(timezone.utc).isoformat(),"settings":{"currency":"INR","financial_year_start_month":4},"categories":[{"id":r.id,"name":r.name,"kind":r.kind,"color":r.color,"archived":r.archived} for r in cats],"accounts":[{"id":r.id,"name":r.name,"kind":r.kind,"currency":r.currency,"opening_balance":format(r.opening_balance or 0,"f"),"archived":r.archived} for r in accts],"transactions":[{"id":r.id,"client_id":r.client_id,"kind":r.kind,"amount":format(r.amount,"f"),"currency":r.currency,"occurred_at":r.occurred_at.isoformat(),"category_id":r.category_id,"account_id":r.account_id,"to_account_id":r.to_account_id,"notes":r.notes,"version":r.version,"deleted_at":r.deleted_at.isoformat() if r.deleted_at else None} for r in txs]}

@app.post("/api/v1/backup/restore")

def restore_backup(payload:RestoreIn,s:Session=Depends(db),u:User=Depends(current)):

    if payload.schema_version!=1:raise HTTPException(422,"Unsupported backup schema version")

    category_map={};account_map={};counts={"categories":0,"accounts":0,"transactions":0}

    for item in payload.categories:

        old=str(item.get("id",""));data=CategoryIn.model_validate(item)

        existing=s.scalar(select(Category).where(Category.user_id==u.id,Category.name==data.name,Category.kind==data.kind))

        row=existing or Category(user_id=u.id,**data.model_dump());s.add(row);s.flush()

        if old:category_map[old]=row.id

        counts["categories"]+=0 if existing else 1

    for item in payload.accounts:

        old=str(item.get("id",""));name=str(item.get("name",""));kind=str(item.get("kind","custom"));currency=str(item.get("currency","INR"));opening=Decimal(str(item.get("opening_balance","0")))

        data=AccountIn(name=name,kind=kind,currency=currency,opening_balance=opening)

        existing=s.scalar(select(Account).where(Account.user_id==u.id,Account.name==data.name,Account.kind==data.kind))

        row=existing or Account(user_id=u.id,**data.model_dump());s.add(row);s.flush()

        if old:account_map[old]=row.id

        counts["accounts"]+=0 if existing else 1

    for item in payload.transactions:

        client_id=str(item.get("client_id") or item.get("id") or uuid.uuid4())

        if s.scalar(select(Transaction).where(Transaction.user_id==u.id,Transaction.client_id==client_id)):continue

        normalized={**item,"category_id":category_map.get(str(item.get("category_id")),None) if item.get("category_id") else None,"account_id":account_map.get(str(item.get("account_id")),None) if item.get("account_id") else None,"to_account_id":account_map.get(str(item.get("to_account_id")),None) if item.get("to_account_id") else None}

        data=TxIn.model_validate(normalized)

        row=Transaction(**data.model_dump(exclude={"client_id"}),client_id=client_id,user_id=u.id,version=1)

        if item.get("deleted_at"):row.deleted_at=datetime.fromisoformat(item["deleted_at"])

        s.add(row);counts["transactions"]+=1

    if payload.settings:
        prefs=s.scalar(select(UserSettings).where(UserSettings.user_id==u.id))
        update=SettingsIn.model_validate(payload.settings)
        if not prefs:prefs=UserSettings(user_id=u.id);s.add(prefs)
        for key,value in update.model_dump().items():setattr(prefs,key,value)
    s.commit();return {"status":"merged","restored":counts}

@app.get("/api/v1/transactions/export.pdf")

def export_pdf(s:Session=Depends(db),u:User=Depends(current),start:datetime|None=None,end:datetime|None=None):

    q=select(Transaction).where(Transaction.user_id==u.id,Transaction.deleted_at.is_(None)).order_by(Transaction.occurred_at.desc())

    if start:q=q.where(Transaction.occurred_at>=start)

    if end:q=q.where(Transaction.occurred_at<end)

    data=[["Date","Type","Amount","Currency","Notes"]]

    for r in s.scalars(q):data.append([r.occurred_at.strftime("%d %b %Y"),r.kind,format(r.amount,"f"),r.currency,r.notes[:80]])

    if len(data)==1:data.append(["-","No records","-","-","-"])

    stream=io.BytesIO();doc=SimpleDocTemplate(stream,pagesize=landscape(A4),title="Expense Tracker Export")

    styles=getSampleStyleSheet();story=[Paragraph("Expense Tracker · Transaction Export",styles["Title"]),Spacer(1,14)]

    table=Table(data,repeatRows=1,colWidths=[85,75,90,65,400]);table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#315c49")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#d7ded9")),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#f3f6f3")]),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),8),("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7)]));story.append(table);doc.build(story)

    return Response(stream.getvalue(),media_type="application/pdf",headers={"Content-Disposition":"attachment; filename=transactions.pdf"})



@app.get("/api/v1/reports/summary")

def summary(start:datetime|None=None,end:datetime|None=None,currency:str="INR",s:Session=Depends(db),u:User=Depends(current)):

    q=select(Transaction.kind,func.sum(Transaction.amount)).where(Transaction.user_id==u.id,Transaction.deleted_at.is_(None),Transaction.currency==currency.upper())

    if start:q=q.where(Transaction.occurred_at>=start)

    if end:q=q.where(Transaction.occurred_at<end)

    sums={k:Decimal(v or 0) for k,v in s.execute(q.group_by(Transaction.kind))}

    inc=sums.get("income",Decimal(0));exp=sums.get("expense",Decimal(0))

    return {"currency":currency.upper(),"income":format(inc,"f"),"expenses":format(exp,"f"),"savings":format(inc-exp,"f")}

@app.get("/api/v1/admin/users")

def admin_users(s:Session=Depends(db),a:User=Depends(admin),search:str|None=None,limit:int=Query(100,ge=1,le=500),offset:int=Query(0,ge=0)):

    q=select(User).order_by(User.created_at.desc())

    if search:q=q.where(User.email.ilike(f"%{search.strip()}%"))

    rows=s.scalars(q.limit(limit).offset(offset)).all()

    s.add(Audit(admin_id=a.id,action="list_users"));s.commit()

    return [{"id":u.id,"email":u.email,"active":u.active,"role":u.role,"created_at":u.created_at,"last_login_at":u.last_login_at} for u in rows]

@app.get("/api/v1/admin/users/{user_id}/transactions",response_model=list[TxOut])

def admin_transactions(user_id:str,start:datetime|None=None,end:datetime|None=None,currency:str|None=None,kind:str|None=None,category_id:str|None=None,account_id:str|None=None,limit:int=Query(500,ge=1,le=1000),offset:int=Query(0,ge=0),s:Session=Depends(db),a:User=Depends(admin)):

    if not s.get(User,user_id):raise HTTPException(404,"User not found")

    q=select(Transaction).where(Transaction.user_id==user_id,Transaction.deleted_at.is_(None))
    if start:q=q.where(Transaction.occurred_at>=start)
    if end:q=q.where(Transaction.occurred_at<end)
    if currency:q=q.where(Transaction.currency==currency.upper())
    if kind:q=q.where(Transaction.kind==kind)
    if category_id:q=q.where(Transaction.category_id==category_id)
    if account_id:q=q.where((Transaction.account_id==account_id)|(Transaction.to_account_id==account_id))
    rows=list(s.scalars(q.order_by(Transaction.occurred_at.desc()).limit(limit).offset(offset)))
    s.add(Audit(admin_id=a.id,action="view_financial_data",target_user=user_id,details={"start":start.isoformat() if start else None,"end":end.isoformat() if end else None,"currency":currency,"kind":kind,"category_id":category_id,"account_id":account_id,"count":len(rows)}));s.commit()

    return rows

@app.get("/api/v1/admin/overview")

def admin_overview(s:Session=Depends(db),a:User=Depends(admin)):

    count_users=s.scalar(select(func.count(User.id))) or 0

    active=s.scalar(select(func.count(User.id)).where(User.active.is_(True))) or 0

    total_tx=s.scalar(select(func.count(Transaction.id)).where(Transaction.deleted_at.is_(None))) or 0

    currency_totals=defaultdict(lambda:{"income":Decimal(0),"expense":Decimal(0)})
    for kind,currency,total in s.execute(select(Transaction.kind,Transaction.currency,func.sum(Transaction.amount)).where(Transaction.kind.in_(("income","expense")),Transaction.deleted_at.is_(None)).group_by(Transaction.kind,Transaction.currency)):
        currency_totals[currency][kind]=Decimal(total or 0)
    income_by_currency={currency:format(values["income"],"f") for currency,values in currency_totals.items() if values["income"]}
    expenses_by_currency={currency:format(values["expense"],"f") for currency,values in currency_totals.items() if values["expense"]}

    s.add(Audit(admin_id=a.id,action="view_platform_overview"));s.commit()

    try:
        if DB_URL.startswith("sqlite"):storage=os.path.getsize(DB_URL.replace("sqlite:///","")) if os.path.exists(DB_URL.replace("sqlite:///","")) else 0
        else:storage=s.scalar(select(func.pg_database_size(func.current_database()))) or 0
    except Exception:storage=0
    sync_pending=s.scalar(select(func.count(Transaction.id)).where(Transaction.version==1,Transaction.deleted_at.is_(None))) or 0
    return {"users":count_users,"active_users":active,"suspended_users":count_users-active,"transactions":total_tx,"income_by_currency":income_by_currency,"expenses_by_currency":expenses_by_currency,"storage_bytes":storage,"api_requests":sum(_api_request_counts.values()),"sync_transactions":total_tx,"platform_health":"healthy","sync_initial_versions":sync_pending}

@app.get("/api/v1/admin/users/{user_id}/summary")

def admin_user_summary(user_id:str,start:datetime|None=None,end:datetime|None=None,currency:str="INR",kind:str|None=None,category_id:str|None=None,account_id:str|None=None,s:Session=Depends(db),a:User=Depends(admin)):

    if not s.get(User,user_id):raise HTTPException(404,"User not found")

    q=select(Transaction.kind,func.sum(Transaction.amount)).where(Transaction.user_id==user_id,Transaction.deleted_at.is_(None),Transaction.currency==currency.upper())

    if start:q=q.where(Transaction.occurred_at>=start)

    if end:q=q.where(Transaction.occurred_at<end)
    if kind:q=q.where(Transaction.kind==kind)
    if category_id:q=q.where(Transaction.category_id==category_id)
    if account_id:q=q.where((Transaction.account_id==account_id)|(Transaction.to_account_id==account_id))

    sums={k:Decimal(v or 0) for k,v in s.execute(q.group_by(Transaction.kind))}

    income=sums.get("income",Decimal(0));expense=sums.get("expense",Decimal(0))

    s.add(Audit(admin_id=a.id,action="view_financial_summary",target_user=user_id,details={"start":start.isoformat() if start else None,"end":end.isoformat() if end else None,"currency":currency.upper(),"kind":kind,"category_id":category_id,"account_id":account_id}));s.commit()

    return {"currency":currency.upper(),"income":format(income,"f"),"expenses":format(expense,"f"),"savings":format(income-expense,"f")}

@app.get("/api/v1/admin/users/{user_id}/reports/categories")
def admin_user_category_report(user_id:str,start:datetime|None=None,end:datetime|None=None,currency:str="INR",kind:str="expense",s:Session=Depends(db),a:User=Depends(admin)):
    if not s.get(User,user_id):raise HTTPException(404,"User not found")
    q=select(Transaction.category_id,func.sum(Transaction.amount)).where(Transaction.user_id==user_id,Transaction.deleted_at.is_(None),Transaction.kind==kind,Transaction.currency==currency.upper())
    if start:q=q.where(Transaction.occurred_at>=start)
    if end:q=q.where(Transaction.occurred_at<end)
    sums={category_id:Decimal(amount or 0) for category_id,amount in s.execute(q.group_by(Transaction.category_id))}
    category_rows={row.id:row.name for row in s.scalars(select(Category).where(Category.user_id==user_id))}
    result=[{"category_id":category_id,"category":category_rows.get(category_id,"Uncategorized"),"amount":format(amount,"f")} for category_id,amount in sums.items()]
    result.sort(key=lambda row:Decimal(row["amount"]),reverse=True)
    s.add(Audit(admin_id=a.id,action="view_category_report",target_user=user_id,details={"start":start.isoformat() if start else None,"end":end.isoformat() if end else None,"currency":currency.upper(),"kind":kind}));s.commit()
    return {"currency":currency.upper(),"kind":kind,"categories":result}

@app.delete("/api/v1/admin/users/{user_id}")
def admin_delete_user(user_id:str,s:Session=Depends(db),a:User=Depends(admin)):
    if user_id==a.id:raise HTTPException(400,"Administrators cannot delete their own account here")
    target=s.get(User,user_id)
    if not target:raise HTTPException(404,"User not found")
    if target.is_admin and a.role!="super_admin":raise HTTPException(403,"Super admin role required to delete administrators")
    if target.role=="super_admin" and (s.scalar(select(func.count(User.id)).where(User.role=="super_admin")) or 0)<=1:raise HTTPException(409,"Promote another super admin before deleting the last one")
    s.add(Audit(admin_id=a.id,action="delete_user",target_user=user_id));s.flush()
    s.query(Transaction).filter_by(user_id=user_id).delete(synchronize_session=False)
    s.query(Category).filter_by(user_id=user_id).delete(synchronize_session=False)
    s.query(Account).filter_by(user_id=user_id).delete(synchronize_session=False)
    s.query(Refresh).filter_by(user_id=user_id).delete(synchronize_session=False)
    s.query(PersonalToken).filter_by(user_id=user_id).delete(synchronize_session=False)
    s.query(UserSettings).filter_by(user_id=user_id).delete(synchronize_session=False)
    s.query(PasswordReset).filter_by(user_id=user_id).delete(synchronize_session=False)
    s.delete(target);s.commit();return {"ok":True}

class UserStatusIn(BaseModel):active:bool

@app.patch("/api/v1/admin/users/{user_id}/status")

def admin_user_status(user_id:str,x:UserStatusIn,s:Session=Depends(db),a:User=Depends(admin)):

    target=s.get(User,user_id)

    if not target:raise HTTPException(404,"User not found")

    target.active=x.active

    if not x.active:s.query(Refresh).filter_by(user_id=user_id).update({"revoked":True});s.query(PersonalToken).filter_by(user_id=user_id).update({"revoked":True})

    s.add(Audit(admin_id=a.id,action="change_user_status",target_user=user_id));s.commit();return {"id":target.id,"active":target.active}

class RoleIn(BaseModel):role:str=Field(pattern="^(super_admin|admin|read_only_admin|user)$")

@app.patch("/api/v1/admin/users/{user_id}/role")

def admin_user_role(user_id:str,x:RoleIn,s:Session=Depends(db),a:User=Depends(admin)):

    if a.role!="super_admin":raise HTTPException(403,"Super admin role required")

    target=s.get(User,user_id)

    if not target:raise HTTPException(404,"User not found")

    if target.role=="super_admin" and x.role!="super_admin" and (s.scalar(select(func.count(User.id)).where(User.role=="super_admin")) or 0)<=1:raise HTTPException(409,"Promote another super admin before changing the last one")

    target.role=x.role;target.is_admin=x.role in ("super_admin","admin","read_only_admin")

    s.add(Audit(admin_id=a.id,action="change_user_role",target_user=user_id));s.commit();return {"id":target.id,"role":target.role}



@app.get("/api/v1/admin/users/{user_id}/categories")
def admin_user_categories(user_id:str,s:Session=Depends(db),a:User=Depends(admin)):
    if not s.get(User,user_id):raise HTTPException(404,"User not found")
    s.add(Audit(admin_id=a.id,action="view_user_categories",target_user=user_id));s.commit()
    return list(s.scalars(select(Category).where(Category.user_id==user_id)))
@app.get("/api/v1/admin/users/{user_id}/accounts")
def admin_user_accounts(user_id:str,s:Session=Depends(db),a:User=Depends(admin)):
    if not s.get(User,user_id):raise HTTPException(404,"User not found")
    rows=list(s.scalars(select(Account).where(Account.user_id==user_id)))
    result=[]
    for account in rows:
        amount=s.scalar(select(func.sum(case((Transaction.kind=="income",Transaction.amount),else_=0)-case((Transaction.kind=="expense",Transaction.amount),else_=0)+case((Transaction.to_account_id==account.id,Transaction.amount),else_=0)-case((Transaction.account_id==account.id,Transaction.amount),else_=0))).where(Transaction.user_id==user_id,Transaction.deleted_at.is_(None),((Transaction.account_id==account.id)|(Transaction.to_account_id==account.id)))) or Decimal(0)
        result.append({"id":account.id,"name":account.name,"kind":account.kind,"currency":account.currency,"balance":format(Decimal(account.opening_balance or 0)+Decimal(amount),"f")})
    s.add(Audit(admin_id=a.id,action="view_user_accounts",target_user=user_id));s.commit();return result

@app.get("/api/v1/admin/users/{user_id}/settings")
def admin_user_settings(user_id:str,s:Session=Depends(db),a:User=Depends(admin)):
    if not s.get(User,user_id):raise HTTPException(404,"User not found")
    row=s.scalar(select(UserSettings).where(UserSettings.user_id==user_id))
    result={"currency":row.currency,"financial_year_start_month":row.financial_year_start_month,"date_format":row.date_format,"theme":row.theme,"notifications":row.notifications} if row else {"currency":"INR","financial_year_start_month":4,"date_format":"dd/MM/yyyy","theme":"system","notifications":True}
    s.add(Audit(admin_id=a.id,action="view_user_settings",target_user=user_id));s.commit();return result

@app.get("/api/v1/admin/audit")

def audit(s:Session=Depends(db),a:User=Depends(admin)):

    return list(s.scalars(select(Audit).order_by(Audit.at.desc()).limit(500)))
