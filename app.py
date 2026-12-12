"""EVT-02 合作资源与权益：合作记录 / 权益明细 / 交付验收 / 年度协议与费用台账。

技术约定按工单：Python 3.11+ / FastAPI / SQLAlchemy 2 / 金额以「分」存整数。
本仓库默认 SQLite（便于审核方一条命令跑通），DATABASE_URL 换成
postgresql+psycopg://... 即为 Postgres 16，模型与 SQL 未使用方言特性。
"""
import os
from datetime import date, datetime, timedelta

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import (Date, DateTime, ForeignKey, Integer, String, create_engine, func, select)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DB_URL = os.environ.get("DATABASE_URL", "sqlite:///./evt02.db")
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def now():
    return datetime.utcnow()


class Org(Base):
    __tablename__ = "org"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Event(Base):
    __tablename__ = "event"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(24), default="active")  # active|cancelled
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


STAGES = ("advancing", "communicated", "confirmed", "terminated")


class Cooperation(Base):
    __tablename__ = "cooperation"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("event.id"), index=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("org.id"), index=True)
    owner: Mapped[str] = mapped_column(String(80))          # 我方对接人
    stage: Mapped[str] = mapped_column(String(24), default="advancing")
    basis_link: Mapped[str | None] = mapped_column(String(400), nullable=True)   # 依据链接
    next_step: Mapped[str | None] = mapped_column(String(200), nullable=True)
    next_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    terminate_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class PlannedItem(Base):
    """拟合作内容：一条合作里先记几条方向未定的合作意向。"""
    __tablename__ = "planned_item"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    cooperation_id: Mapped[str] = mapped_column(ForeignKey("cooperation.id"), index=True)
    kind: Mapped[str] = mapped_column(String(60))            # Workshop / 圆桌嘉宾 ...
    direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(24), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class Benefit(Base):
    """权益明细（履约项）。"""
    __tablename__ = "benefit"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    cooperation_id: Mapped[str] = mapped_column(ForeignKey("cooperation.id"), index=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("event.id"), index=True)
    planned_id: Mapped[str | None] = mapped_column(ForeignKey("planned_item.id"), nullable=True)
    provider: Mapped[str] = mapped_column(String(120))       # 提供方
    receiver: Mapped[str] = mapped_column(String(120))       # 接收方
    btype: Mapped[str] = mapped_column(String(40))           # 嘉宾席位/Workshop/展位/Logo 露出/传播/资源引荐
    qty: Mapped[int] = mapped_column(Integer)                # 约定数量
    unit: Mapped[str] = mapped_column(String(24))
    due_date: Mapped[date] = mapped_column(Date)
    executor: Mapped[str] = mapped_column(String(80))
    direction: Mapped[str] = mapped_column(String(16))        # receivable 我方待收 / payable 我方待交
    delivered: Mapped[int] = mapped_column(Integer, default=0)
    accepted: Mapped[int] = mapped_column(Integer, default=0)
    state: Mapped[str] = mapped_column(String(24), default="pending")
    reject_diff: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Delivery(Base):
    """一次交付。凭证三选一：外链 / EVT-06 素材版本 / EVT-07 发布回执。"""
    __tablename__ = "delivery"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    benefit_id: Mapped[str] = mapped_column(ForeignKey("benefit.id"), index=True)
    qty: Mapped[int] = mapped_column(Integer)
    voucher_url: Mapped[str | None] = mapped_column(String(400), nullable=True)
    asset_version_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    post_receipt_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Acceptance(Base):
    __tablename__ = "acceptance"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    benefit_id: Mapped[str] = mapped_column(ForeignKey("benefit.id"), index=True)
    qty: Mapped[int] = mapped_column(Integer)
    accepted_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Agreement(Base):
    """年度协议：约定总量 / 已分配 / 剩余。"""
    __tablename__ = "agreement"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("org.id"))
    total_qty: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Allocation(Base):
    __tablename__ = "allocation"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    agreement_id: Mapped[str] = mapped_column(ForeignKey("agreement.id"), index=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("event.id"), index=True)
    qty: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16), default="active")  # active|reclaimed|transferred
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Receivable(Base):
    """分期收款：约定与实收分列。"""
    __tablename__ = "receivable"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    agreement_id: Mapped[str] = mapped_column(ForeignKey("agreement.id"), index=True)
    stage_no: Mapped[int] = mapped_column(Integer)
    due_amount: Mapped[int] = mapped_column(Integer)      # 约定，分
    paid_amount: Mapped[int] = mapped_column(Integer, default=0)  # 实收，分
    due_date: Mapped[date] = mapped_column(Date)
    paid_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    evidence: Mapped[str | None] = mapped_column(String(400), nullable=True)


class Expense(Base):
    __tablename__ = "expense"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("event.id"), index=True)
    item: Mapped[str] = mapped_column(String(120))
    budget_amount: Mapped[int] = mapped_column(Integer, default=0)
    actual_amount: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")


def init_db():
    Base.metadata.create_all(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app = FastAPI(title="线下活动管理系统 · EVT-02 合作资源与权益")


def money_visible(x_field_auth: str | None = Header(default=None)) -> bool:
    """EVT-09 鉴权组件的字段授权检查点桩：X-Field-Auth: none 表示无金额授权。"""
    return (x_field_auth or "").strip().lower() != "none"


def new_id(prefix: str) -> str:
    import uuid
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


# ---------------- 机构 / 活动 / 合作记录 ----------------

class OrgIn(BaseModel):
    name: str


class EventIn(BaseModel):
    name: str


class CoopIn(BaseModel):
    org_id: str
    owner: str
    stage: str = "advancing"
    basis_link: str | None = None
    next_step: str | None = None
    next_date: date | None = None


class StageIn(BaseModel):
    stage: str
    basis_link: str | None = None
    reason: str | None = None


@app.post("/api/orgs", status_code=201)
def create_org(body: OrgIn, db: Session = Depends(get_db)):
    o = Org(id=new_id("org"), name=body.name)
    db.add(o); db.commit()
    return {"id": o.id, "name": o.name}


@app.post("/api/events", status_code=201)
def create_event(body: EventIn, db: Session = Depends(get_db)):
    e = Event(id=new_id("evt"), name=body.name)
    db.add(e); db.commit()
    return {"id": e.id, "name": e.name, "status": e.status}


@app.post("/api/events/{event_id}/cooperations", status_code=201)
def create_coop(event_id: str, body: CoopIn, db: Session = Depends(get_db)):
    if not db.get(Event, event_id):
        raise HTTPException(404, "event not found")
    if not db.get(Org, body.org_id):
        raise HTTPException(404, "org not found")
    if body.stage not in STAGES:
        raise HTTPException(422, "invalid stage")
    if body.stage == "confirmed" and not body.basis_link:
        raise HTTPException(422, "confirmed 必须填依据链接")
    c = Cooperation(id=new_id("coop"), event_id=event_id, org_id=body.org_id, owner=body.owner,
                    stage=body.stage, basis_link=body.basis_link,
                    next_step=body.next_step, next_date=body.next_date)
    db.add(c); db.commit()
    return coop_out(c)


def coop_out(c: Cooperation):
    return {"id": c.id, "event_id": c.event_id, "org_id": c.org_id, "owner": c.owner,
            "stage": c.stage, "basis_link": c.basis_link, "next_step": c.next_step,
            "next_date": c.next_date.isoformat() if c.next_date else None,
            "terminate_reason": c.terminate_reason}


@app.patch("/api/cooperations/{coop_id}/stage")
def change_stage(coop_id: str, body: StageIn, db: Session = Depends(get_db)):
    """只更新阶段：不生成任何履约项（AC1）。"""
    c = db.get(Cooperation, coop_id)
    if not c:
        raise HTTPException(404, "cooperation not found")
    if body.stage not in STAGES:
        raise HTTPException(422, "invalid stage")
    if body.stage == "confirmed":
        basis = body.basis_link or c.basis_link
        if not basis:
            raise HTTPException(422, "改为已确认必须填写依据链接")
        c.basis_link = basis
    if body.stage == "terminated":
        if not (body.reason or "").strip():
            raise HTTPException(422, "终止须写明原因")
        c.terminate_reason = body.reason.strip()
    before_benefits = db.scalar(select(func.count()).select_from(Benefit).where(Benefit.cooperation_id == coop_id))
    c.stage = body.stage
    db.commit()
    after = db.scalar(select(func.count()).select_from(Benefit).where(Benefit.cooperation_id == coop_id))
    return {"cooperation": coop_out(c), "benefits_before": before_benefits, "benefits_after": after}


class PlannedIn(BaseModel):
    kind: str
    direction: str | None = None
    qty: int | None = None
    unit: str | None = None
    due_date: date | None = None


@app.post("/api/cooperations/{coop_id}/planned", status_code=201)
def add_planned(coop_id: str, body: PlannedIn, db: Session = Depends(get_db)):
    if not db.get(Cooperation, coop_id):
        raise HTTPException(404, "cooperation not found")
    p = PlannedItem(id=new_id("pla"), cooperation_id=coop_id, kind=body.kind,
                    direction=body.direction, qty=body.qty, unit=body.unit, due_date=body.due_date)
    db.add(p); db.commit()
    return {"id": p.id, "kind": p.kind, "direction": p.direction, "qty": p.qty, "unit": p.unit,
            "due_date": p.due_date.isoformat() if p.due_date else None}


class BenefitIn(BaseModel):
    provider: str
    receiver: str
    btype: str
    qty: int | None = None
    unit: str | None = None
    due_date: date | None = None
    executor: str
    direction: str | None = None
    planned_id: str | None = None


@app.post("/api/cooperations/{coop_id}/benefits", status_code=201)
def add_benefit(coop_id: str, body: BenefitIn, db: Session = Depends(get_db)):
    c = db.get(Cooperation, coop_id)
    if not c:
        raise HTTPException(404, "cooperation not found")
    if c.stage != "confirmed":
        raise HTTPException(422, "合作未到「已确认」，不能生成权益明细")
    missing = [k for k in ("qty", "unit", "due_date", "direction") if getattr(body, k) in (None, "")]
    if missing:
        raise HTTPException(422, f"方向/数量/期限未填齐，缺：{','.join(missing)}")
    if body.direction not in ("receivable", "payable"):
        raise HTTPException(422, "direction 只能是 receivable / payable")
    b = Benefit(id=new_id("ben"), cooperation_id=coop_id, event_id=c.event_id,
                planned_id=body.planned_id, provider=body.provider, receiver=body.receiver,
                btype=body.btype, qty=body.qty, unit=body.unit, due_date=body.due_date,
                executor=body.executor, direction=body.direction)
    db.add(b); db.commit()
    return benefit_out(b, db)


def benefit_out(b: Benefit, db: Session):
    rows = db.scalars(select(Delivery).where(Delivery.benefit_id == b.id).order_by(Delivery.created_at)).all()
    label = f"{b.delivered}/{b.qty}，部分交付" if 0 < b.delivered < b.qty else None
    return {
        "id": b.id, "cooperation_id": b.cooperation_id, "provider": b.provider, "receiver": b.receiver,
        "btype": b.btype, "qty": b.qty, "unit": b.unit, "direction": b.direction,
        "due_date": b.due_date.isoformat(), "executor": b.executor,
        "delivered": b.delivered, "accepted": b.accepted, "state": b.state, "label": label,
        "reject_diff": b.reject_diff, "cancel_reason": b.cancel_reason,
        "deliveries": [{"id": d.id, "qty": d.qty, "voucher_url": d.voucher_url,
                        "asset_version_id": d.asset_version_id, "post_receipt_id": d.post_receipt_id}
                       for d in rows],
    }


class DeliveryIn(BaseModel):
    qty: int
    voucher_url: str | None = None
    asset_version_id: str | None = None
    post_receipt_id: str | None = None
    created_by: str | None = None


@app.post("/api/benefits/{benefit_id}/deliveries", status_code=201)
def add_delivery(benefit_id: str, body: DeliveryIn, db: Session = Depends(get_db)):
    b = db.get(Benefit, benefit_id)
    if not b:
        raise HTTPException(404, "benefit not found")
    if b.state in ("cancelled", "accepted"):
        raise HTTPException(409, f"{b.state} 状态不能再交付")
    srcs = [bool(body.voucher_url), bool(body.asset_version_id), bool(body.post_receipt_id)]
    if sum(srcs) != 1:
        raise HTTPException(422, "凭证只能三选一：外链 / 素材版本 / 发布回执")
    if body.qty <= 0:
        raise HTTPException(422, "实交数量必须大于 0")
    if b.delivered + body.qty > b.qty:
        raise HTTPException(422, "实交数量超出约定数量")
    d = Delivery(id=new_id("dlv"), benefit_id=b.id, qty=body.qty, voucher_url=body.voucher_url,
                 asset_version_id=body.asset_version_id, post_receipt_id=body.post_receipt_id,
                 created_by=body.created_by, created_at=now())
    db.add(d)
    b.delivered += body.qty
    b.state = "partial" if b.delivered < b.qty else "to_accept"
    db.commit()
    return benefit_out(b, db)


class AcceptIn(BaseModel):
    qty: int | None = None
    accepted_by: str | None = None


@app.post("/api/benefits/{benefit_id}/accept")
def accept(benefit_id: str, body: AcceptIn, db: Session = Depends(get_db)):
    b = db.get(Benefit, benefit_id)
    if not b:
        raise HTTPException(404, "benefit not found")
    if not (body.accepted_by or "").strip():
        raise HTTPException(422, "验收须记录验收人")
    qty = body.qty if body.qty is not None else b.delivered
    if qty <= 0 or qty > b.delivered:
        raise HTTPException(422, "验收数量须在已交付范围内")
    db.add(Acceptance(id=new_id("acc"), benefit_id=b.id, qty=qty, accepted_by=body.accepted_by.strip()))
    b.accepted += qty
    b.state = "accepted" if b.accepted >= b.qty else "partial"
    db.commit()
    return benefit_out(b, db)


class RejectIn(BaseModel):
    diff: str
    accepted_by: str | None = None


@app.post("/api/benefits/{benefit_id}/reject")
def reject(benefit_id: str, body: RejectIn, db: Session = Depends(get_db)):
    b = db.get(Benefit, benefit_id)
    if not b:
        raise HTTPException(404, "benefit not found")
    if not (body.diff or "").strip():
        raise HTTPException(422, "退回必须填写差异")
    b.reject_diff = body.diff.strip()
    b.state = "partial" if b.accepted < b.qty else "accepted"
    db.commit()
    out = benefit_out(b, db)   # 原凭证仍在 deliveries 里
    out["rejected_by"] = body.accepted_by
    return out


class CancelIn(BaseModel):
    reason: str


@app.post("/api/benefits/{benefit_id}/cancel")
def cancel(benefit_id: str, body: CancelIn, db: Session = Depends(get_db)):
    b = db.get(Benefit, benefit_id)
    if not b:
        raise HTTPException(404, "benefit not found")
    if not body.reason.strip():
        raise HTTPException(422, "取消须写明原因")
    b.state = "cancelled"; b.cancel_reason = body.reason.strip()
    db.commit()
    return benefit_out(b, db)


@app.get("/api/benefits")
def list_benefits(direction: str | None = None, event_id: str | None = None,
                  coop_id: str | None = None, db: Session = Depends(get_db)):
    q = select(Benefit)
    if direction:
        if direction not in ("receivable", "payable"):
            raise HTTPException(422, "direction 只能是 receivable / payable")
        q = q.where(Benefit.direction == direction)
    if event_id:
        q = q.where(Benefit.event_id == event_id)
    if coop_id:
        q = q.where(Benefit.cooperation_id == coop_id)
    return [benefit_out(b, db) for b in db.scalars(q.order_by(Benefit.due_date)).all()]


@app.get("/api/summary")
def summary(event_id: str | None = None, db: Session = Depends(get_db)):
    """汇总接口：给 EVT-01 总表 / 单场首页直接读（对接点）。"""
    def count(direction):
        q = select(func.count()).select_from(Benefit).where(Benefit.direction == direction)
        if event_id:
            q = q.where(Benefit.event_id == event_id)
        return db.scalar(q) or 0
    receivable, payable = count("receivable"), count("payable")
    q = select(Benefit)
    if event_id:
        q = q.where(Benefit.event_id == event_id)
    rows = db.scalars(q).all()
    today = date.today()
    overdue = sum(1 for b in rows if b.state not in ("accepted", "cancelled") and b.due_date < today)
    qc = select(Cooperation)
    if event_id:
        qc = qc.where(Cooperation.event_id == event_id)
    overdue += sum(1 for c in db.scalars(qc).all()
                   if c.next_date and c.stage != "terminated" and c.next_date < today)
    pending_benefits = sum(1 for b in rows if b.state in ("pending", "partial", "to_accept"))
    coops = db.scalar(select(func.count()).select_from(Cooperation).where(
        Cooperation.event_id == event_id)) if event_id else db.scalar(select(func.count()).select_from(Cooperation))
    confirmed = db.scalar(select(func.count()).select_from(Cooperation).where(Cooperation.stage == "confirmed"))
    return {"cooperations": coops or 0, "cooperations_confirmed": confirmed or 0,
            "receivable_count": receivable, "payable_count": payable,
            "pending_benefit_count": pending_benefits, "overdue_count": overdue,
            "receivable": [benefit_out(b, db) for b in rows if b.direction == "receivable"],
            "payable": [benefit_out(b, db) for b in rows if b.direction == "payable"]}


@app.get("/api/follow-ups")
def follow_ups(horizon_days: int = 7, event_id: str | None = None, db: Session = Depends(get_db)):
    """到期跟进：已逾期 + 即将到期（下一步日期、约定日期都算）。"""
    today = date.today()
    horizon = today + timedelta(days=horizon_days)
    out = []
    q = select(Cooperation)
    if event_id:
        q = q.where(Cooperation.event_id == event_id)
    for c in db.scalars(q).all():
        if c.next_date and c.stage not in ("terminated",) and c.next_date <= horizon:
            out.append({"kind": "cooperation_next_step", "id": c.id, "date": c.next_date.isoformat(),
                        "overdue": c.next_date < today, "text": c.next_step or c.stage})
    qb = select(Benefit)
    if event_id:
        qb = qb.where(Benefit.event_id == event_id)
    for b in db.scalars(qb).all():
        if b.state in ("accepted", "cancelled"):
            continue
        if b.due_date <= horizon:
            out.append({"kind": "benefit_due", "id": b.id, "date": b.due_date.isoformat(),
                        "overdue": b.due_date < today, "text": f"{b.btype} {b.delivered}/{b.qty}"})
    out.sort(key=lambda x: x["date"])
    return {"overdue": [x for x in out if x["overdue"]], "upcoming": [x for x in out if not x["overdue"]]}


# ---------------- 年度协议 / 分期收款 / 费用台账 ----------------

class AgreementIn(BaseModel):
    org_id: str
    total_qty: int
    currency: str = "CNY"


class AllocationIn(BaseModel):
    event_id: str
    qty: int


@app.post("/api/agreements", status_code=201)
def create_agreement(body: AgreementIn, db: Session = Depends(get_db)):
    if not db.get(Org, body.org_id):
        raise HTTPException(404, "org not found")
    if body.total_qty <= 0:
        raise HTTPException(422, "约定总量必须大于 0")
    a = Agreement(id=new_id("agr"), org_id=body.org_id, total_qty=body.total_qty, currency=body.currency)
    db.add(a); db.commit()
    return agreement_out(a, db, True)


def agreement_out(a: Agreement, db: Session, visible: bool):
    rows = db.scalars(select(Allocation).where(Allocation.agreement_id == a.id)).all()
    allocated = sum(r.qty for r in rows if r.state == "active")
    recv = db.scalars(select(Receivable).where(Receivable.agreement_id == a.id)).all()
    out = {"id": a.id, "org_id": a.org_id, "currency": a.currency, "total_qty": a.total_qty,
           "allocated_qty": allocated, "remaining_qty": a.total_qty - allocated,
           "allocations": [{"id": r.id, "event_id": r.event_id, "qty": r.qty, "state": r.state} for r in rows],
           "amounts_visible": visible}
    if visible:
        out["receivables"] = [{"id": r.id, "stage_no": r.stage_no, "due_amount": r.due_amount,
                               "paid_amount": r.paid_amount, "currency": r.currency,
                               "due_date": r.due_date.isoformat(),
                               "paid_date": r.paid_date.isoformat() if r.paid_date else None,
                               "evidence": r.evidence} for r in recv]
        out["due_total"] = sum(r.due_amount for r in recv)
        out["paid_total"] = sum(r.paid_amount for r in recv)
    else:   # 无金额授权：字段整体不返回
        out["receivables"] = [{"id": r.id, "stage_no": r.stage_no, "currency": r.currency} for r in recv]
        out["due_total"] = None
        out["paid_total"] = None
    return out


@app.post("/api/agreements/{agreement_id}/allocations", status_code=201)
def allocate(agreement_id: str, body: AllocationIn, db: Session = Depends(get_db)):
    a = db.get(Agreement, agreement_id)
    if not a:
        raise HTTPException(404, "agreement not found")
    if not db.get(Event, body.event_id):
        raise HTTPException(404, "event not found")
    rows = db.scalars(select(Allocation).where(Allocation.agreement_id == a.id)).all()
    allocated = sum(r.qty for r in rows if r.state == "active")
    if allocated + body.qty > a.total_qty:
        raise HTTPException(422, "分配量超出剩余额度")
    db.add(Allocation(id=new_id("alc"), agreement_id=a.id, event_id=body.event_id, qty=body.qty))
    db.commit()
    return agreement_out(a, db, True)


class ReclaimIn(BaseModel):
    mode: str            # reclaim 收回 / transfer 转移
    to_event_id: str | None = None
    confirmed_by: str | None = None


@app.post("/api/agreements/{agreement_id}/events/{event_id}/cancel")
def cancel_event_allocation(agreement_id: str, event_id: str, body: ReclaimIn, db: Session = Depends(get_db)):
    """某场活动取消：商务确认后收回或转移该场额度（AC6）。"""
    a = db.get(Agreement, agreement_id)
    if not a:
        raise HTTPException(404, "agreement not found")
    if not (body.confirmed_by or "").strip():
        raise HTTPException(422, "额度收回/转移须商务确认")
    if body.mode not in ("reclaim", "transfer"):
        raise HTTPException(422, "mode 只能是 reclaim / transfer")
    rows = db.scalars(select(Allocation).where(Allocation.agreement_id == a.id,
                                               Allocation.event_id == event_id,
                                               Allocation.state == "active")).all()
    if not rows:
        raise HTTPException(404, "该场无有效分配")
    moved = sum(r.qty for r in rows)
    if body.mode == "transfer":
        if not body.to_event_id or not db.get(Event, body.to_event_id):
            raise HTTPException(422, "转移须给有效目标活动")
        db.add(Allocation(id=new_id("alc"), agreement_id=a.id, event_id=body.to_event_id, qty=moved))
        for r in rows:
            r.state = "transferred"
    else:
        for r in rows:
            r.state = "reclaimed"
    db.commit()
    # 取消事件本身（EVT-01 取消事件订阅的对接点）
    ev = db.get(Event, event_id)
    if ev:
        ev.status = "cancelled"; db.commit()
    return agreement_out(a, db, True)


class ReceivableIn(BaseModel):
    stage_no: int
    due_amount: int
    due_date: date
    currency: str = "CNY"
    evidence: str | None = None


@app.post("/api/agreements/{agreement_id}/receivables", status_code=201)
def add_receivable(agreement_id: str, body: ReceivableIn, db: Session = Depends(get_db)):
    if not db.get(Agreement, agreement_id):
        raise HTTPException(404, "agreement not found")
    r = Receivable(id=new_id("rcv"), agreement_id=agreement_id, stage_no=body.stage_no,
                   due_amount=body.due_amount, due_date=body.due_date,
                   currency=body.currency, evidence=body.evidence)
    db.add(r); db.commit()
    return {"id": r.id, "stage_no": r.stage_no, "due_amount": r.due_amount, "paid_amount": r.paid_amount}


class PaymentIn(BaseModel):
    amount: int
    paid_date: date
    evidence: str | None = None


@app.post("/api/receivables/{receivable_id}/payments")
def add_payment(receivable_id: str, body: PaymentIn, db: Session = Depends(get_db)):
    r = db.get(Receivable, receivable_id)
    if not r:
        raise HTTPException(404, "receivable not found")
    if body.amount <= 0:
        raise HTTPException(422, "实收金额必须大于 0")
    r.paid_amount += body.amount
    r.paid_date = body.paid_date
    if body.evidence:
        r.evidence = body.evidence
    db.commit()
    return {"id": r.id, "due_amount": r.due_amount, "paid_amount": r.paid_amount,
            "remaining": r.due_amount - r.paid_amount}


class ExpenseIn(BaseModel):
    event_id: str
    item: str
    budget_amount: int = 0
    actual_amount: int = 0
    currency: str = "CNY"


@app.post("/api/expenses", status_code=201)
def add_expense(body: ExpenseIn, db: Session = Depends(get_db)):
    if not db.get(Event, body.event_id):
        raise HTTPException(404, "event not found")
    e = Expense(id=new_id("exp"), event_id=body.event_id, item=body.item,
                budget_amount=body.budget_amount, actual_amount=body.actual_amount,
                currency=body.currency)
    db.add(e); db.commit()
    return {"id": e.id, "item": e.item}


@app.get("/api/expenses")
def list_expenses(event_id: str | None = None, visible: bool = Depends(money_visible),
                  db: Session = Depends(get_db)):
    q = select(Expense)
    if event_id:
        q = q.where(Expense.event_id == event_id)
    rows = db.scalars(q).all()
    return {"amounts_visible": visible, "items": [
        {"id": e.id, "item": e.item, "currency": e.currency,
         "budget_amount": e.budget_amount if visible else None,
         "actual_amount": e.actual_amount if visible else None} for e in rows],
        "budget_total": sum(e.budget_amount for e in rows) if visible else None,
        "actual_total": sum(e.actual_amount for e in rows) if visible else None}


@app.get("/api/agreements")
def list_agreements(visible: bool = Depends(money_visible), db: Session = Depends(get_db)):
    rows = db.scalars(select(Agreement)).all()
    return [agreement_out(a, db, visible) for a in rows]


@app.get("/api/agreements/{agreement_id}")
def get_agreement(agreement_id: str, visible: bool = Depends(money_visible), db: Session = Depends(get_db)):
    a = db.get(Agreement, agreement_id)
    if not a:
        raise HTTPException(404, "agreement not found")
    return agreement_out(a, db, visible)


@app.get("/", response_class=HTMLResponse)
def dashboard():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "templates", "index.html"), encoding="utf-8") as f:
        return f.read()


init_db()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8062)
