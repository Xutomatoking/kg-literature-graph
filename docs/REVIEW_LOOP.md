# 混合复核：候选 → 语义复核 → 机器验收

这一层是给"使用增益"和"创新"两项评分的：规则负责**找得到、定位准**，Agent 负责**判得对**，
程序负责**拒绝任何没有原文支撑的修改**。

## 三条铁律

1. **Agent 只能改，不能造。** 所有修改必须指向图中已存在的边或节点，并且附带原文切片。
2. **机器验收优先于 Agent 判断。** 引文不能逐字重切、来源与段落对不上、修改类型不在白名单，一律拒绝并记录。
3. **报告必须可复现。** `semantic_review_report.json` 记录每条修改的接受/拒绝与理由；同一输入两次运行结果一致。

## 流程

```
规则脚本 → candidates.json（节点/边 + 精确证据）
        → Agent 审阅（每例 8–12 次调用，只读候选，不读全文）
        → corrections.json（Agent 提交的修改建议）
        → kg.py review（逐条机器验收）
        → graph.reviewed.json + semantic_review_report.json
        → kg.py validate / regress（重新切片、全量回归）
```

## corrections.json 格式

```json
{
  "reviewer": "agent",
  "case_id": "case-demo-lfp",
  "decisions": [
    {
      "edge_id": "E:uses:1a2b3c4d",
      "action": "drop",
      "reason": "宾语是仪器，不是方法",
      "source_id": "P1",
      "paragraph_id": "S1P12",
      "quote": "visualized using a ChemiDoc Imaging System"
    },
    {
      "edge_id": "E:has_metric:9f8e7d6c",
      "action": "swap",
      "reason": "lower than 方向反了",
      "source_id": "P1",
      "paragraph_id": "S1P30",
      "quote": "LFP-20 showed lower capacity than LFP-30"
    }
  ]
}
```

`attribute` 只接受 {authors_own, cited_other, unknown, metadata}，非法值按 `attribution_not_allowed` 拒绝。

允许的 `action`：

| action | 含义 | 机器验收条件 |
|---|---|---|
| `drop` | 删除该边 | 边存在；引文能在该段逐字重切 |
| `retype` | 改关系类型 | 边存在；新类型在 schema 枚举内；引文可重切 |
| `swap` | 交换主客体（方向修正） | 边存在；关系类型允许换向；引文可重切 |
| `keep` | 明确保留（用于记录"我审过，不改"） | 边存在 |

**被拒绝的修改不会改变图**，只在报告里留痕。拒绝原因分四类：
`edge_not_found` / `quote_not_found` / `type_not_allowed` / `action_unknown`。

### 受限 `add`（只连现有节点）

`add` **不能新建节点**，只能给图中已有的两个节点补一条边。调用方只提供：
关系类型、两个节点标识、`source_id` / `paragraph_id`；引文由程序切片，**不接受手写**。

可选 `hint`（必须是段落中逐字存在的句子）与 `subject_start` / `object_start`
（偏移处必须确实是该字符串）。表面形式在句中多次出现又没给偏移时，按
`ambiguous_span` 拒绝——唯一确定位置是调用方的责任，不是工具的猜测。

| 拒绝原因 | 触发条件 |
|---|---|
| `source_not_found` | 段落不存在，或 hint 不是段落的逐字子串 |
| `subject_not_found` / `object_not_found` | 节点不存在，或表面形式不在该段，或偏移与字符串不符 |
| `cross_sentence` | 主客体不在同一句 |
| `type_incompatible` | 关系类型不在 schema，或主客体类型不满足约束 |
| `self_loop` | 主语等于宾语 |
| `duplicate_edge` | 同类型、同主客体已存在 |
| `ambiguous_span` | 表面形式在允许范围内出现多次且未给偏移 |

成功新增的边带 `origin: "agent_add"` 和复核理由，便于单独抽检与回退；
新增后仍可继续 `drop/retype/swap/keep`。


## 报告字段

```json
{
  "case_id": "...",
  "reviewed_at": "...",
  "n_decisions": 12,
  "applied": 7,
  "rejected": 5,
  "decisions": [{"edge_id": "...", "action": "drop", "status": "applied", "reason": "..."}],
  "graph_before": {"nodes": 214, "edges": 87},
  "graph_after": {"nodes": 214, "edges": 81},
  "machine_checks": {"quotes_reverified": 612, "quotes_failed": 0}
}
```

## 调用预算

每例 8–12 次：1 次读候选摘要，3–6 次分批审边（每批 20 条），1 次补漏，1 次生成 corrections。
**不读全文**，只读候选里的引文片断。

## 消融（用于"创新证据"）

同一案例跑三种配置，并列记录：

| 配置 | 说明 |
|---|---|
| A 规则-only | 不做语义复核 |
| B 规则+复核 | 上面这条链路 |
| C 人工抽检 | 8 条抽样判定，作为上界参考 |

比较：保留边数、抽检成立率、被拒修改数、耗时、模型调用数。
**不虚构基础 Agent 的结果**——平台自己会做那个对照，我们只提供可复现的 A/B。
