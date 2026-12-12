"""EVT-02 逐条 AC 自动化用例（AC9=页面截图，见 docs/screenshots/）。"""
import os
import sys

os.environ["DATABASE_URL"] = "sqlite:///./test_evt02.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

import app as A

client = TestClient(A.app)


@pytest.fixture(autouse=True)
def fresh_db():
    A.Base.metadata.drop_all(A.engine)
    A.Base.metadata.create_all(A.engine)
    yield


def mk_event(name="冬季黑客松"):
    return client.post("/api/events", json={"name": name}).json()["id"]


def mk_org(name="甲机构"):
    return client.post("/api/orgs", json={"name": name}).json()["id"]


def mk_coop(eid, oid, stage="advancing", basis=None, next_step="发权益清单", next_date=None):
    return client.post(f"/api/events/{eid}/cooperations", json={
        "org_id": oid, "owner": "商务-王", "stage": stage, "basis_link": basis,
        "next_step": next_step, "next_date": next_date}).json()


def mk_benefit(cid, qty=2, direction="receivable", btype="嘉宾席位", due="2026-12-20"):
    return client.post(f"/api/cooperations/{cid}/benefits", json={
        "provider": "甲机构", "receiver": "我方", "btype": btype, "qty": qty, "unit": "位",
        "due_date": due, "executor": "活动-李", "direction": direction})


def test_ac1_stage_change_creates_no_benefit():
    eid, oid = mk_event(), mk_org()
    c = mk_coop(eid, oid)
    client.post(f"/api/cooperations/{c['id']}/planned", json={"kind": "Workshop", "qty": 1, "unit": "场"})
    client.post(f"/api/cooperations/{c['id']}/planned", json={"kind": "圆桌嘉宾", "qty": 1, "unit": "位"})
    r = client.patch(f"/api/cooperations/{c['id']}/stage", json={"stage": "communicated"}).json()
    assert r["cooperation"]["stage"] == "communicated"
    assert r["benefits_before"] == 0 and r["benefits_after"] == 0
    assert client.get(f"/api/benefits?coop_id={c['id']}").json() == []
    # 其余字段不动
    assert r["cooperation"]["owner"] == "商务-王" and r["cooperation"]["event_id"] == eid


def test_ac2_benefit_requires_confirmed_and_complete_fields():
    eid, oid = mk_event(), mk_org()
    c = mk_coop(eid, oid, stage="communicated")
    assert mk_benefit(c["id"]).status_code == 422          # 未到已确认
    assert client.patch(f"/api/cooperations/{c['id']}/stage", json={"stage": "confirmed"}).status_code == 422  # 无依据链接
    ok = client.patch(f"/api/cooperations/{c['id']}/stage",
                      json={"stage": "confirmed", "basis_link": "https://feishu.cn/minutes/abc"}).json()
    assert ok["cooperation"]["stage"] == "confirmed"
    cid = c["id"]
    r = client.post(f"/api/cooperations/{cid}/benefits", json={
        "provider": "甲", "receiver": "我方", "btype": "Workshop", "qty": 1, "unit": "场",
        "due_date": "2026-12-20", "executor": "李"})                     # 缺方向
    assert r.status_code == 422 and "direction" in r.json()["detail"]
    assert mk_benefit(cid).status_code == 201


def test_ac3_partial_delivery_accept_and_reject_keeps_voucher():
    eid, oid = mk_event(), mk_org()
    c = mk_coop(eid, oid, stage="confirmed", basis="https://feishu.cn/minutes/abc")
    b = mk_benefit(c["id"], qty=2, btype="Logo 露出").json()
    r1 = client.post(f"/api/benefits/{b['id']}/deliveries",
                     json={"qty": 1, "voucher_url": "https://img.example.com/logo1.png"}).json()
    assert r1["state"] == "partial" and r1["label"] == "1/2，部分交付"
    assert client.post(f"/api/benefits/{b['id']}/deliveries",
                       json={"qty": 5, "voucher_url": "https://img.example.com/x.png"}).status_code == 422
    r2 = client.post(f"/api/benefits/{b['id']}/deliveries",
                     json={"qty": 1, "asset_version_id": "asset_v3"}).json()
    assert r2["state"] == "to_accept" and r2["label"] is None
    assert client.post(f"/api/benefits/{b['id']}/accept", json={}).status_code == 422   # 无验收人
    acc = client.post(f"/api/benefits/{b['id']}/accept", json={"accepted_by": "验收-赵"}).json()
    assert acc["state"] == "accepted" and acc["accepted"] == 2
    # 退回：必须填差异，原凭证仍可查看
    b2 = mk_benefit(c["id"], qty=1, btype="传播").json()
    client.post(f"/api/benefits/{b2['id']}/deliveries", json={"qty": 1, "voucher_url": "https://img.example.com/post.png"})
    assert client.post(f"/api/benefits/{b2['id']}/reject", json={"diff": ""}).status_code == 422
    rej = client.post(f"/api/benefits/{b2['id']}/reject", json={"diff": "露出时长不足 24h", "accepted_by": "验收-赵"}).json()
    assert rej["reject_diff"] == "露出时长不足 24h"
    assert rej["deliveries"][0]["voucher_url"] == "https://img.example.com/post.png"


def test_ac4_voucher_source_is_exactly_one_of_three():
    eid, oid = mk_event(), mk_org()
    c = mk_coop(eid, oid, stage="confirmed", basis="https://feishu.cn/minutes/abc")
    b = mk_benefit(c["id"], qty=3).json()
    assert client.post(f"/api/benefits/{b['id']}/deliveries",
                       json={"qty": 1, "voucher_url": "u", "asset_version_id": "a"}).status_code == 422
    assert client.post(f"/api/benefits/{b['id']}/deliveries", json={"qty": 1}).status_code == 422
    assert client.post(f"/api/benefits/{b['id']}/deliveries", json={"qty": 1, "asset_version_id": "asset_v3"}).status_code == 201
    assert client.post(f"/api/benefits/{b['id']}/deliveries", json={"qty": 1, "post_receipt_id": "post_88"}).status_code == 201


def test_ac5_direction_filters_summary_and_followups():
    eid, oid = mk_event(), mk_org("乙机构")
    c = mk_coop(eid, oid, stage="confirmed", basis="https://feishu.cn/minutes/x",
                next_step="催展位图", next_date="2026-12-01")
    mk_benefit(c["id"], qty=1, direction="receivable", btype="嘉宾席位", due="2026-12-05")
    mk_benefit(c["id"], qty=1, direction="payable", btype="展位", due="2026-12-16")
    rec = client.get("/api/benefits?direction=receivable").json()
    pay = client.get("/api/benefits?direction=payable").json()
    assert len(rec) == 1 and rec[0]["btype"] == "嘉宾席位"
    assert len(pay) == 1 and pay[0]["btype"] == "展位"
    s = client.get(f"/api/summary?event_id={eid}").json()
    assert s["receivable_count"] == 1 and s["payable_count"] == 1
    assert len(s["receivable"]) == 1 and len(s["payable"]) == 1
    f = client.get(f"/api/follow-ups?event_id={eid}&horizon_days=7").json()
    kinds = {x["kind"] for x in f["overdue"]}
    assert "cooperation_next_step" in kinds and "benefit_due" in kinds
    assert any(x["kind"] == "benefit_due" for x in f["upcoming"])


def test_ac6_agreement_totals_reclaim_and_transfer():
    oid = mk_org("丙机构")
    e1, e2, e3 = mk_event("场一"), mk_event("场二"), mk_event("场三")
    a = client.post("/api/agreements", json={"org_id": oid, "total_qty": 10}).json()["id"]
    assert client.post(f"/api/agreements/{a}/allocations", json={"event_id": e1, "qty": 4}).status_code == 201
    r = client.post(f"/api/agreements/{a}/allocations", json={"event_id": e2, "qty": 3}).json()
    assert (r["total_qty"], r["allocated_qty"], r["remaining_qty"]) == (10, 7, 3)
    assert r["total_qty"] == r["allocated_qty"] + r["remaining_qty"]
    assert client.post(f"/api/agreements/{a}/allocations", json={"event_id": e3, "qty": 4}).status_code == 422
    # 取消场一（无商务确认 → 拒）
    assert client.post(f"/api/agreements/{a}/events/{e1}/cancel", json={"mode": "reclaim"}).status_code == 422
    r = client.post(f"/api/agreements/{a}/events/{e1}/cancel",
                    json={"mode": "reclaim", "confirmed_by": "商务-王"}).json()
    assert (r["allocated_qty"], r["remaining_qty"]) == (3, 7)
    assert r["total_qty"] == r["allocated_qty"] + r["remaining_qty"]
    # 转移
    a2 = client.post("/api/agreements", json={"org_id": oid, "total_qty": 10}).json()["id"]
    client.post(f"/api/agreements/{a2}/allocations", json={"event_id": e1, "qty": 5})
    client.post(f"/api/agreements/{a2}/allocations", json={"event_id": e2, "qty": 2})
    r = client.post(f"/api/agreements/{a2}/events/{e1}/cancel",
                    json={"mode": "transfer", "to_event_id": e3, "confirmed_by": "商务-王"}).json()
    assert (r["allocated_qty"], r["remaining_qty"]) == (7, 3)
    moved = [x for x in r["allocations"] if x["event_id"] == e3 and x["state"] == "active"]
    assert moved and moved[0]["qty"] == 5
    assert all(x["state"] == "transferred" for x in r["allocations"]
               if x["event_id"] == e1 and x["state"] != "transferred" or x["event_id"] == e1)


def test_ac7_receivable_installments_and_expense_ledger():
    oid, eid = mk_org("丁机构"), mk_event()
    a = client.post("/api/agreements", json={"org_id": oid, "total_qty": 4}).json()["id"]
    r = client.post(f"/api/agreements/{a}/receivables", json={
        "stage_no": 1, "due_amount": 500000, "due_date": "2026-12-15",
        "currency": "CNY", "evidence": "合同扫描件#12"}).json()
    p = client.post(f"/api/receivables/{r['id']}/payments",
                    json={"amount": 200000, "paid_date": "2026-12-10", "evidence": "回单#7"}).json()
    assert p["due_amount"] == 500000 and p["paid_amount"] == 200000 and p["remaining"] == 300000
    client.post("/api/expenses", json={"event_id": eid, "item": "场地", "budget_amount": 800000,
                                       "actual_amount": 760000, "currency": "CNY"})
    ex = client.get(f"/api/expenses?event_id={eid}").json()
    assert ex["budget_total"] == 800000 and ex["actual_total"] == 760000


def test_ac8_money_fields_gated_by_auth_stub():
    oid, eid = mk_org("戊机构"), mk_event()
    a = client.post("/api/agreements", json={"org_id": oid, "total_qty": 2}).json()["id"]
    client.post(f"/api/agreements/{a}/receivables", json={"stage_no": 1, "due_amount": 100000,
                                                         "due_date": "2026-12-15"})
    ok = client.get(f"/api/agreements/{a}").json()
    assert ok["amounts_visible"] is True and ok["due_total"] == 100000
    denied = client.get(f"/api/agreements/{a}", headers={"X-Field-Auth": "none"}).json()
    assert denied["amounts_visible"] is False
    assert denied["due_total"] is None and denied["paid_total"] is None
    assert "due_amount" not in denied["receivables"][0]
    client.post("/api/expenses", json={"event_id": eid, "item": "物料", "budget_amount": 12000,
                                       "actual_amount": 11800})
    denied_ex = client.get(f"/api/expenses", headers={"X-Field-Auth": "none"}).json()
    assert denied_ex["amounts_visible"] is False and denied_ex["budget_total"] is None


def test_ac9_screenshots_present():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    shot_dir = os.path.join(here, "docs", "screenshots")
    files = [f for f in os.listdir(shot_dir) if f.endswith(".png")] if os.path.isdir(shot_dir) else []
    assert len(files) >= 2, f"缺少关键页面截图：{files}"
    assert all(os.path.getsize(os.path.join(shot_dir, f)) > 8000 for f in files)
