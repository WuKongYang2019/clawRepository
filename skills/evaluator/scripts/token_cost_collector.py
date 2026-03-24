#!/usr/bin/env python3
"""
Token / Cost Collector
把 prompt + response 转成 evaluator 可用的 task_runs 数据。
说明：默认是估算 token，不是 provider 账单级精确值。
"""

import argparse
import json
import math
from pathlib import Path
from typing import Dict, Any, List

BASE_DIR = Path(__file__).parent.parent
CONFIG_DIR = BASE_DIR / "config"
TEMPLATES_DIR = BASE_DIR / "templates"

PRICING_FILE = CONFIG_DIR / "model-pricing.json"

DEFAULT_PRICING = {
    "gpt-4o": {"input_per_million": 5.0, "output_per_million": 15.0},
    "gpt-4.1": {"input_per_million": 2.0, "output_per_million": 8.0},
    "gpt-4.1-mini": {"input_per_million": 0.4, "output_per_million": 1.6},
    "claude-3-5-sonnet": {"input_per_million": 3.0, "output_per_million": 15.0},
    "claude-3-7-sonnet": {"input_per_million": 3.0, "output_per_million": 15.0},
    "glm-4": {"input_per_million": 0.5, "output_per_million": 0.5},
    "glm-4-air": {"input_per_million": 0.5, "output_per_million": 0.5},
    "glm-4-flash": {"input_per_million": 0.1, "output_per_million": 0.1},
    "glm-5": {"input_per_million": 1.0, "output_per_million": 1.0},
    "default": {"input_per_million": 1.0, "output_per_million": 1.0}
}


def load_pricing() -> Dict[str, Dict[str, float]]:
    if PRICING_FILE.exists():
        with open(PRICING_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return DEFAULT_PRICING


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    # 简单估算：英文约 4 chars/token，中文约 1.6 chars/token，取混合保守值 2.8 chars/token
    return max(1, math.ceil(len(text) / 2.8))


def calc_cost(input_tokens: int, output_tokens: int, model: str, pricing: Dict[str, Dict[str, float]]) -> float:
    plan = pricing.get(model, pricing.get("default", DEFAULT_PRICING["default"]))
    input_cost = (input_tokens / 1_000_000) * plan["input_per_million"]
    output_cost = (output_tokens / 1_000_000) * plan["output_per_million"]
    return round(input_cost + output_cost, 8)


def safe_div(a: float, b: float) -> float:
    return round(a / b, 4) if b else 0.0


def infer_success(task: Dict[str, Any]) -> bool:
    threshold = task.get("success_if_matched_at_least")
    if threshold is not None:
        return int(task.get("matched_memory_items", 0)) >= int(threshold)
    if task.get("task_type") == "cost_efficiency":
        return bool(task.get("response", "").strip())
    return bool(task.get("response", "").strip())


def build_task_run(task_spec: Dict[str, Any], response_entry: Dict[str, Any], model: str, pricing: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    prompt = response_entry.get("prompt", task_spec.get("prompt", ""))
    response = response_entry.get("response", "")
    expected_count = len(task_spec.get("expected_memory_items", []))
    matched = int(response_entry.get("matched_memory_items", 0))
    output_items = int(response_entry.get("output_items", matched or 0))

    input_tokens = int(response_entry.get("input_tokens") or estimate_tokens(prompt))
    output_tokens = int(response_entry.get("output_tokens") or estimate_tokens(response))
    total_tokens = int(response_entry.get("total_tokens") or (input_tokens + output_tokens))
    cost = float(response_entry.get("cost") if response_entry.get("cost") is not None else calc_cost(input_tokens, output_tokens, model, pricing))

    return {
        "task_id": task_spec["task_id"],
        "name": task_spec["name"],
        "task_type": task_spec["task_type"],
        "success": bool(response_entry.get("success", infer_success({**task_spec.get('scoring_rule', {}), **response_entry, 'task_type': task_spec['task_type']}))),
        "latency_ms": float(response_entry.get("latency_ms", 0) or 0),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "cost": cost,
        "memory_hits": matched,
        "expected_memory_items": expected_count,
        "matched_memory_items": matched,
        "memory_precision": float(response_entry.get("memory_precision") if response_entry.get("memory_precision") is not None else safe_div(matched, output_items)),
        "memory_recall": float(response_entry.get("memory_recall") if response_entry.get("memory_recall") is not None else safe_div(matched, expected_count)),
        "repeated_explanations": int(response_entry.get("repeated_explanations", 0) or 0),
        "corrections": int(response_entry.get("corrections", 0) or 0),
        "response_excerpt": response[:300]
    }


def main():
    parser = argparse.ArgumentParser(description="Token/Cost collector for evaluator")
    parser.add_argument("--suite", required=True, help="任务集 JSON 文件")
    parser.add_argument("--responses", required=True, help="响应采集 JSON 文件")
    parser.add_argument("--model", required=True, help="模型名")
    parser.add_argument("--name", required=True, help="评估名称")
    parser.add_argument("--category", default="skill", help="分类")
    parser.add_argument("--version", default="baseline", help="版本")
    parser.add_argument("--baseline", action="store_true", help="标记为基线")
    parser.add_argument("--output", required=True, help="输出 evaluator JSON 文件")
    args = parser.parse_args()

    pricing = load_pricing()

    with open(args.suite, 'r', encoding='utf-8') as f:
        suite = json.load(f)
    with open(args.responses, 'r', encoding='utf-8') as f:
        responses = json.load(f)

    response_map = {item["task_id"]: item for item in responses.get("responses", [])}
    task_runs: List[Dict[str, Any]] = []
    for task in suite.get("tasks", []):
        response_entry = response_map.get(task["task_id"], {"prompt": task.get("prompt", ""), "response": ""})
        task_runs.append(build_task_run(task, response_entry, args.model, pricing))

    result = {
        "name": args.name,
        "category": args.category,
        "version": args.version,
        "baseline": args.baseline,
        "environment": {
            "model": args.model,
            "token_source": "estimated_or_override",
            "cost_source": "estimated_or_override"
        },
        "test_suite": {
            "name": suite.get("suite_name", "unknown"),
            "description": suite.get("description", "")
        },
        "capabilities": {
            "added": [],
            "enhanced": [],
            "reduced": []
        },
        "task_runs": task_runs,
        "notes": "由 token_cost_collector 自动生成；若提供真实 token/cost 会优先使用，否则使用估算值"
    }

    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(args.output)


if __name__ == "__main__":
    main()
