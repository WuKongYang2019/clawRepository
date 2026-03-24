---
name: upgrade-tracker
description: 技能升级追踪器。记录升级前后快照、证据指标、对比分析，并生成带结论的升级报告。
version: 1.1.0
emoji: 📈
author: 凛
---

# Upgrade Tracker - 技能升级追踪器

升级后，这个技能支持的不只是属性分数，还支持把**任务级证据**一起写进快照和报告。

## 新能力
- before / after 快照都可携带 `evidence`
- 报告会显示任务数、延迟、Token、成本、质量分等证据
- 会给出最终结论：推荐保留 / 条件保留 / 不建议保留

## 快照数据格式

```json
{
  "attributes": {
    "performance": 8,
    "functionality": 9,
    "usability": 8,
    "cost": 8,
    "compatibility": 8,
    "reliability": 9,
    "maturity": 7
  },
  "metadata": {
    "notes": "升级后快照"
  },
  "evidence": {
    "task_count": 8,
    "avg_latency_ms": 3020,
    "total_tokens": 18640,
    "total_cost": 0.146,
    "quality_score": 8.7,
    "context_continuity": 8.9
  }
}
```

## 用法

### 记录升级前快照
```bash
python3 scripts/upgrade-tracker.py snapshot \
  --skill openviking-memory \
  --version before-upgrade \
  --attributes templates/snapshot-before.json \
  --type before
```

### 记录升级后快照
```bash
python3 scripts/upgrade-tracker.py snapshot \
  --skill openviking-memory \
  --version after-upgrade \
  --attributes templates/snapshot-after.json \
  --type after
```

### 生成升级报告
```bash
python3 scripts/upgrade-tracker.py report \
  --skill openviking-memory \
  --before-version before-upgrade \
  --after-version after-upgrade \
  --output openviking-upgrade-summary.md
```

## 与 evaluator 的配合
推荐先用 evaluator 跑同任务基线和升级后测试，再把关键结论摘要写入 snapshot evidence。
这样 upgrade-tracker 输出的是**升级事件报告**，evaluator 输出的是**详细评估报告**。
