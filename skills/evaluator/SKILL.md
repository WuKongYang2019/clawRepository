---
name: evaluator
description: 装备评估与方案对比技能。支持基线测试、任务级指标、token/成本估算、自动生成带证据结论的升级报告。
version: 1.2.0
emoji: 📊
author: 凛
---

# Evaluator - 装备评估与方案对比

现在除了对比与报告，还支持一个新的补件：

## Token / Cost Collector

适用场景：
- 你只有 prompt + response
- 想快速得到 token / 成本估算
- 想直接生成 evaluator 可用 JSON

### 输入
- 固定任务集 JSON
- 响应采集 JSON
- 模型名

### 输出
- evaluator 可直接使用的 `task_runs` 数据
- 自动补全：
  - input_tokens
  - output_tokens
  - total_tokens
  - estimated cost
  - memory_precision
  - memory_recall
  - success

### 命令
```bash
python3 scripts/token_cost_collector.py \
  --suite templates/openviking-baseline-v1-5tasks.json \
  --responses templates/openviking-baseline-responses.sample.json \
  --model glm-4 \
  --name "Current Memory System Baseline" \
  --baseline \
  --output data/baseline-current.generated.json
```

### 说明
- 如果响应文件里提供了真实 `input_tokens / output_tokens / total_tokens / cost`，优先使用真实值。
- 如果没提供，就按本地估算规则生成近似值。
- 这不是 provider 账单级精确统计，但足够支持升级前后的统一口径对比。

## 推荐流程
1. 用 5 任务基线集跑当前系统
2. 把 prompt / response 填进响应采集文件
3. 用 `token_cost_collector.py` 生成 baseline JSON
4. 升级 OpenViking 后重复同一流程
5. 用 `evaluator.py compare` 输出正式报告
