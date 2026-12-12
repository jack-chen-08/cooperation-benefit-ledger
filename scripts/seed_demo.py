"""演示数据灌库（全部虚构）。用法：先起服务，再 python3 scripts/seed_demo.py [base_url]"""
import sys
import httpx

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8062"
c = httpx.Client(base_url=B, timeout=20)


def post(path, body):
    r = c.post(path, json=body)
    assert r.status_code < 300, (path, r.status_code, r.text)
    return r.json()


def main():
    ev1 = post("/api/events", {"name": "冬季多品牌工作坊"})["id"]
    ev2 = post("/api/events", {"name": "开发者黑客松"})["id"]
    ev3 = post("/api/events", {"name": "春季品牌联展"})["id"]
    org_a = post("/api/orgs", {"name": "甲文化（合作方甲）"})["id"]
    org_b = post("/api/orgs", {"name": "乙科技（合作方乙）"})["id"]
    org_c = post("/api/orgs", {"name": "丙资本（年度协议）"})["id"]

    coop_a = post(f"/api/events/{ev1}/cooperations", {
        "org_id": org_a, "owner": "商务-王", "stage": "communicated",
        "next_step": "等对方确认 Workshop 主题", "next_date": "2026-12-16"})["id"]
    post(f"/api/cooperations/{coop_a}/planned", {"kind": "Workshop 一场", "qty": 1, "unit": "场"})
    post(f"/api/cooperations/{coop_a}/planned", {"kind": "圆桌嘉宾一位", "qty": 1, "unit": "位"})

    coop_a2 = post(f"/api/events/{ev1}/cooperations", {
        "org_id": org_a, "owner": "商务-王", "stage": "confirmed",
        "basis_link": "https://feishu.cn/minutes/evt02-a2",
        "next_step": "催第二次 Logo 露出", "next_date": "2026-12-13"})["id"]
    b1 = post(f"/api/cooperations/{coop_a2}/benefits", {
        "provider": "甲文化", "receiver": "我方", "btype": "Logo 露出", "qty": 2, "unit": "次",
        "due_date": "2026-12-14", "executor": "活动-李", "direction": "receivable"})["id"]
    post(f"/api/benefits/{b1}/deliveries", {"qty": 1, "voucher_url": "https://img.example.com/logo-v1.png",
                                           "created_by": "活动-李"})

    coop_b = post(f"/api/events/{ev1}/cooperations", {
        "org_id": org_b, "owner": "商务-赵", "stage": "confirmed",
        "basis_link": "https://feishu.cn/docs/evt02-b",
        "next_step": "确认展位尺寸", "next_date": "2026-12-11"})["id"]
    b2 = post(f"/api/cooperations/{coop_b}/benefits", {
        "provider": "我方", "receiver": "乙科技", "btype": "展位", "qty": 1, "unit": "个",
        "due_date": "2026-12-10", "executor": "现场-周", "direction": "payable"})["id"]
    post(f"/api/benefits/{b2}/deliveries", {"qty": 1, "asset_version_id": "asset_v3"})
    post(f"/api/benefits/{b2}/accept", {"accepted_by": "验收-陈"})
    post(f"/api/cooperations/{coop_b}/benefits", {
        "provider": "乙科技", "receiver": "我方", "btype": "资源引荐", "qty": 3, "unit": "家",
        "due_date": "2026-12-17", "executor": "商务-赵", "direction": "receivable"})
    post(f"/api/cooperations/{coop_b}/benefits", {
        "provider": "我方", "receiver": "乙科技", "btype": "传播", "qty": 2, "unit": "条",
        "due_date": "2026-12-18", "executor": "宣发-吴", "direction": "payable"})

    coop_c = post(f"/api/events/{ev2}/cooperations", {
        "org_id": org_b, "owner": "商务-赵", "stage": "advancing",
        "next_step": "首次洽谈纪要", "next_date": "2026-12-24"})["id"]
    post(f"/api/cooperations/{coop_c}/planned", {"kind": "Workshop 一场", "qty": 1, "unit": "场"})

    agr = post("/api/agreements", {"org_id": org_c, "total_qty": 10, "currency": "CNY"})["id"]
    post(f"/api/agreements/{agr}/allocations", {"event_id": ev1, "qty": 4})
    post(f"/api/agreements/{agr}/allocations", {"event_id": ev2, "qty": 3})
    rcv = post(f"/api/agreements/{agr}/receivables", {
        "stage_no": 1, "due_amount": 500000, "due_date": "2026-12-15",
        "currency": "CNY", "evidence": "合同扫描件#12"})["id"]
    post(f"/api/receivables/{rcv}/payments", {"amount": 200000, "paid_date": "2026-12-09", "evidence": "回单#7"})
    post(f"/api/agreements/{agr}/receivables", {
        "stage_no": 2, "due_amount": 300000, "due_date": "2027-01-20", "currency": "CNY"})
    post(f"/api/expenses", {"event_id": ev1, "item": "场地", "budget_amount": 800000,
                            "actual_amount": 760000, "currency": "CNY"})
    post(f"/api/expenses", {"event_id": ev1, "item": "物料", "budget_amount": 120000,
                            "actual_amount": 118500, "currency": "CNY"})
    print("seeded:", {"events": [ev1, ev2, ev3], "cooperations": 4, "agreement": agr})


if __name__ == "__main__":
    main()
