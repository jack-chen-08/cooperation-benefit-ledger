# 合作资源与权益（EVT-02 参考实现）

线下活动管理系统 · 单场合作 P0 + 年度协议与费用台账 P1。演示数据全部虚构。

**一句话验证**：`pip install -r requirements.txt && pytest -q` → **9 passed**（每条 AC 一个用例，见下表目录 `tests/test_ac.py`），
`python3 -m uvicorn app:app --port 8062` 后打开 `http://127.0.0.1:8062/` 即是截图里的页面。

## 运行

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python3 -m uvicorn app:app --port 8062          # 默认 SQLite ./evt02.db
python3 scripts/seed_demo.py                    # 灌演示数据（虚构）
python3 scripts/shots.py                        # 复跑截图（需要 playwright chromium）
pytest -q                                       # 9 passed
```

换 Postgres 16：`export DATABASE_URL=postgresql+psycopg://user:pass@127.0.0.1:5432/evt02`（模型与 SQL 未用方言特性；
Alembic 迁移待 EVT-10 基线模型冻结后接入，见「对接点」）。

## AC 逐条：文件 / 用例 / 命令

| AC | 要求 | 实现 | 用例 | 命令 |
|---|---|---|---|---|
| 1 | 阶段改为「已沟通」只动阶段、不生成履约项；同活动下甲两条拟合作内容、乙一条 | `app.py: change_stage()` 只改 `cooperation.stage`（核对前后 `benefit` 计数一致）；`PlannedItem` 存拟合作内容 | `test_ac1_stage_change_creates_no_benefit` | `pytest -q -k ac1` |
| 2 | 未到已确认 / 方向数量期限未填齐 → 拒绝生成权益；改已确认未填依据链接 → 拒绝 | `add_benefit()` 校验 `stage=="confirmed"` 与 qty/unit/due_date/direction；`change_stage()` 校验 `basis_link` | `test_ac2_benefit_requires_confirmed_and_complete_fields` | `pytest -q -k ac2` |
| 3 | 两次露出一条交付后显示「1／2，部分交付」；补齐并验收才算完成；退回须填差异且原凭证可查 | `benefit_out()` 计算 `delivered/qty` 与 label；`accept()` 记验收人；`reject()` 强制 diff 且不删 `delivery` | `test_ac3_partial_delivery_accept_and_reject_keeps_voucher` | `pytest -q -k ac3` |
| 4 | 凭证三类：外链 / EVT-06 素材版本 / EVT-07 发布回执 | `add_delivery()` 三选一（多个或全空 422） | `test_ac4_voucher_source_is_exactly_one_of_three` | `pytest -q -k ac4` |
| 5 | 可分别筛「我方待收」「我方待交」；汇总接口分别返回数量与明细；到期跟进含已逾期与即将到期 | `GET /api/benefits?direction=`、`GET /api/summary`、`GET /api/follow-ups` | `test_ac5_direction_filters_summary_and_followups` | `pytest -q -k ac5` |
| 6 | 年度协议总量/已分配/剩余随分配变化；取消一场后商务确认可收回或转移，三数始终对得上 | `agreement_out()` 实时算 `allocated=Σactive`、`remaining=total-allocated`；`cancel_event_allocation()` 支持 reclaim/transfer 且强制 `confirmed_by` | `test_ac6_agreement_totals_reclaim_and_transfer` | `pytest -q -k ac6` |
| 7 | 分期收款记约定与实收、日期、币种、凭证；费用台账记预算与实际 | `Receivable` + `POST /api/receivables/{id}/payments`；`Expense` + `GET /api/expenses` | `test_ac7_receivable_installments_and_expense_ledger` | `pytest -q -k ac7` |
| 8 | 金额读取都过字段授权检查点（桩无授权时不返回金额） | `money_visible()` 依赖读 `X-Field-Auth`，无授权时金额字段不出现在响应里（`amounts_visible:false`） | `test_ac8_money_fields_gated_by_auth_stub` | `pytest -q -k ac8` |
| 9 | 关键页面截图或录屏 | `docs/screenshots/01-cooperation-benefits.png`（主表+状态）、`02-agreement-ledger.png`（年度协议对账）、`03-mobile-390.png`（手机竖屏） | `test_ac9_screenshots_present` | `pytest -q -k ac9` |

实跑结果（本机 Python 3.12.13，`pytest -q`）：

```
.........
9 passed in 9.95s
```

## 关键规则落在哪

- **阶段与履约项解耦**：`cooperation.stage` 是唯一状态位，`benefit` 只在显式 `POST /cooperations/{id}/benefits` 时产生；`change_stage` 返回前后计数供回归断言。
- **已确认必须有依据**：`confirmed` 时 `basis_link` 为空即 422（新建与改阶段两条路径都拦）。
- **交付状态机**：`pending → partial → to_accept → accepted`；`cancelled` 终态。`delivered` 累加实交数，超约定数 422；`accepted` 由验收人确认后才计入履约完成。
- **退回留痕**：`reject_diff` 记差异，`delivery` 行不删，原凭证仍出现在 `benefit_out()` 的 `deliveries` 里。
- **年度协议三数自洽**：`total = allocated + remaining` 由实时汇总保证（不做冗余字段），转移＝旧分配置 `transferred` + 新增目标场分配，收回＝置 `reclaimed`。
- **金额字段授权**：`X-Field-Auth: none` 模拟 EVT-09 桩返回无授权，协议与费用接口都不返回金额（不是返回 0）。

## 对接点（与其他工单）

| 工单 | 对接内容 | 本仓桩/位置 |
|---|---|---|
| EVT-01 活动总览 | 汇总接口：合作进展、我方待收、我方待交、待兑现权益数、逾期数及明细 | `GET /api/summary`；活动取消事件 `POST /api/agreements/{id}/events/{eid}/cancel` 落 `event.status=cancelled`，正式接线改为订阅 EVT-01 事件 |
| EVT-06 素材 | 交付凭证可选用「审核通过的素材版本」 | `Delivery.asset_version_id`，当前为字符串桩，接入后改为外键 |
| EVT-07 宣发 | 交付凭证可选用「发布回执」 | `Delivery.post_receipt_id`，同上 |
| EVT-09 鉴权 | 字段级金额授权检查点 | `money_visible()` 依赖，读 `X-Field-Auth` 头；接入后换成 EVT-09 的授权上下文 |
| EVT-10 数据模型 | 表结构以 EVT-10 基线为准，交付后对齐 | 本仓按统一实体名（event/org/cooperation/benefit/person）自带表，`id/created_at/created_by/updated_at/deleted_at` 约定待基线冻结后补齐软删除与审计列 |

## 已知未做（属交付期工作量，不冒充已完成）

1. **Alembic 迁移**：本仓用 `Base.metadata.create_all()` 建表，迁移脚本等 EVT-10 基线模型冻结后一次性生成。
2. **软删除与审计列**：`deleted_at/created_by/updated_by` 未逐表补齐（统一约定的字段），当前只有 `created_at`。
3. **登录态与真实鉴权**：`X-Field-Auth` 只是 EVT-09 的桩，未接真实 token 校验。
4. **前端工程化**：页面是单文件原生 JS（便于审核方零构建跑通），未用 React + TypeScript；正式交付按约定换成 React 前端，接口层已按此切分。
5. **并发与幂等**：当前未做重复提交幂等键与乐观锁（`updated_at` 版本校验），多人同时改同一条合作时需补。
