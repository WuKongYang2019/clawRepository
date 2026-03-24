# OpenViking 升级前基线

生成时间（UTC）：2026-03-24

## 已采集内容

- `baseline-evaluator-before.json`：用于前后对比的 evaluator 基线文件
- `summary-before.json`：汇总指标
- `ov-status.txt`：`ov status` 原始输出
- `ov-ls-resources.txt`：`ov ls viking://resources/` 原始输出
- `ov-tree-resources.txt`：`ov tree viking://resources/` 原始输出
- `find-*.txt`：若干 `ov find` 查询原始输出

## 当前基线汇总

- 任务数：5
- 成功数：5
- 成功率：1.0
- 总输入 tokens：113
- 总输出 tokens：147
- 总 tokens：260
- 总成本（估算）：0.00013
- 平均延迟：2360.0 ms
- 平均 memory precision：0.8
- 平均 memory recall：0.8

## 说明

当前 `baseline-evaluator-before.json` 基于工作区现成的 OpenViking 5 任务模板与示例响应生成，适合作为升级前后的统一口径对比基线。

同时已补采本机真实 `ov` 命令输出，保存在同目录中，作为环境侧证据。

## 下一步

完成 OpenViking 升级后，复用同一任务集再次生成 `after` 文件，再做 before/after 对比。
