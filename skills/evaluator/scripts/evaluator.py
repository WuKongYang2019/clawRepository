#!/usr/bin/env python3
"""
Evaluator - 装备评估与方案对比技能
增强版：支持基线/任务级指标/成本分析/自动结论/数据支撑报告
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).parent.parent
CONFIG_DIR = BASE_DIR / "config"
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"
TEMPLATES_DIR = BASE_DIR / "templates"

for d in [DATA_DIR, LOGS_DIR, TEMPLATES_DIR]:
    d.mkdir(parents=True, exist_ok=True)

DIMENSIONS_FILE = CONFIG_DIR / "dimensions.json"
WEIGHTS_FILE = CONFIG_DIR / "weights.json"
SCORING_RULES_FILE = CONFIG_DIR / "scoring-rules.json"
EVALUATIONS_FILE = DATA_DIR / "evaluations.json"
LOG_FILE = LOGS_DIR / "evaluations.log"


class Evaluator:
    def __init__(self):
        self.dimensions = self._load_json(DIMENSIONS_FILE)
        self.weights = self._load_json(WEIGHTS_FILE).get("weights", {})
        self.scoring_rules = self._load_json(SCORING_RULES_FILE)

    def _load_json(self, path: Path) -> Dict:
        if not path.exists():
            return {}
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)

    def _save_json(self, path: Path, data: Dict):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _append_log(self, text: str):
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(text + "\n")

    def _round(self, value: Any, digits: int = 4):
        if isinstance(value, (int, float)):
            return round(value, digits)
        return value

    def _safe_div(self, a: float, b: float) -> float:
        return a / b if b else 0.0

    def _normalize_metric(self, value: float, metric: str) -> int:
        if value is None:
            return 0

        if metric == "latency_ms":
            if value <= 1200:
                return 10
            if value <= 2000:
                return 9
            if value <= 3000:
                return 8
            if value <= 5000:
                return 7
            if value <= 8000:
                return 6
            if value <= 12000:
                return 5
            if value <= 20000:
                return 4
            if value <= 30000:
                return 3
            if value <= 60000:
                return 2
            return 1

        if metric in {"success_rate", "memory_precision", "memory_recall", "memory_hit_rate", "quality_score", "context_continuity", "reliability_rate"}:
            if value <= 1.0:
                return max(0, min(10, round(value * 10)))
            return max(0, min(10, round(value)))

        if metric == "avg_cost":
            if value <= 0.002:
                return 10
            if value <= 0.005:
                return 9
            if value <= 0.01:
                return 8
            if value <= 0.02:
                return 7
            if value <= 0.05:
                return 6
            if value <= 0.08:
                return 5
            if value <= 0.12:
                return 4
            if value <= 0.2:
                return 3
            if value <= 0.5:
                return 2
            return 1

        if metric == "avg_tokens":
            if value <= 1000:
                return 10
            if value <= 2000:
                return 9
            if value <= 4000:
                return 8
            if value <= 6000:
                return 7
            if value <= 8000:
                return 6
            if value <= 12000:
                return 5
            if value <= 16000:
                return 4
            if value <= 24000:
                return 3
            if value <= 32000:
                return 2
            return 1

        return max(0, min(10, round(value)))

    def _aggregate_task_metrics(self, task_runs: List[Dict]) -> Dict:
        if not task_runs:
            return {
                "task_count": 0,
                "success_count": 0,
                "success_rate": 0.0,
                "avg_latency_ms": 0.0,
                "p95_latency_ms": 0.0,
                "avg_input_tokens": 0.0,
                "avg_output_tokens": 0.0,
                "avg_total_tokens": 0.0,
                "total_tokens": 0,
                "avg_cost": 0.0,
                "total_cost": 0.0,
                "avg_memory_hits": 0.0,
                "avg_quality_score": 0.0,
                "avg_context_continuity": 0.0,
                "avg_memory_precision": 0.0,
                "avg_memory_recall": 0.0,
                "avg_repeated_explanations": 0.0,
                "avg_corrections": 0.0,
                "task_type_breakdown": {}
            }

        def avg(key: str) -> float:
            vals = [float(t.get(key, 0) or 0) for t in task_runs]
            return sum(vals) / len(vals) if vals else 0.0

        latencies = sorted([float(t.get("latency_ms", 0) or 0) for t in task_runs])
        idx95 = max(0, min(len(latencies) - 1, int(len(latencies) * 0.95) - 1)) if latencies else 0
        success_count = sum(1 for t in task_runs if t.get("success", True))

        breakdown: Dict[str, Dict[str, Any]] = {}
        for task in task_runs:
            ttype = task.get("task_type", "unknown")
            breakdown.setdefault(ttype, {"count": 0, "cost": 0.0, "tokens": 0, "latency_ms": 0.0})
            breakdown[ttype]["count"] += 1
            breakdown[ttype]["cost"] += float(task.get("cost", 0) or 0)
            breakdown[ttype]["tokens"] += int(task.get("total_tokens", 0) or 0)
            breakdown[ttype]["latency_ms"] += float(task.get("latency_ms", 0) or 0)

        for ttype, data in breakdown.items():
            count = data["count"] or 1
            data["avg_cost"] = self._round(data["cost"] / count, 6)
            data["avg_tokens"] = round(data["tokens"] / count, 2)
            data["avg_latency_ms"] = round(data["latency_ms"] / count, 2)
            data["cost"] = self._round(data["cost"], 6)

        return {
            "task_count": len(task_runs),
            "success_count": success_count,
            "success_rate": self._round(success_count / len(task_runs), 4),
            "avg_latency_ms": self._round(avg("latency_ms"), 2),
            "p95_latency_ms": self._round(latencies[idx95], 2) if latencies else 0.0,
            "avg_input_tokens": self._round(avg("input_tokens"), 2),
            "avg_output_tokens": self._round(avg("output_tokens"), 2),
            "avg_total_tokens": self._round(avg("total_tokens"), 2),
            "total_tokens": sum(int(t.get("total_tokens", 0) or 0) for t in task_runs),
            "avg_cost": self._round(avg("cost"), 6),
            "total_cost": self._round(sum(float(t.get("cost", 0) or 0) for t in task_runs), 6),
            "avg_memory_hits": self._round(avg("memory_hits"), 2),
            "avg_quality_score": self._round(avg("quality_score"), 2),
            "avg_context_continuity": self._round(avg("context_continuity"), 2),
            "avg_memory_precision": self._round(avg("memory_precision"), 2),
            "avg_memory_recall": self._round(avg("memory_recall"), 2),
            "avg_repeated_explanations": self._round(avg("repeated_explanations"), 2),
            "avg_corrections": self._round(avg("corrections"), 2),
            "task_type_breakdown": breakdown
        }

    def derive_scores_from_metrics(self, metrics: Dict, provided_scores: Optional[Dict] = None) -> Tuple[Dict, Dict]:
        provided_scores = provided_scores or {}
        perf = round((
            self._normalize_metric(metrics.get("avg_latency_ms", 0), "latency_ms") +
            self._normalize_metric(metrics.get("success_rate", 0), "success_rate")
        ) / 2)
        functionality = round((
            self._normalize_metric(metrics.get("avg_memory_recall", 0), "memory_recall") +
            self._normalize_metric(metrics.get("avg_memory_precision", 0), "memory_precision") +
            self._normalize_metric(metrics.get("success_rate", 0), "success_rate")
        ) / 3)
        usability = round((
            max(0, 10 - round(metrics.get("avg_corrections", 0))) +
            max(0, 10 - round(metrics.get("avg_repeated_explanations", 0)))
        ) / 2)
        cost = round((
            self._normalize_metric(metrics.get("avg_cost", 0), "avg_cost") +
            self._normalize_metric(metrics.get("avg_total_tokens", 0), "avg_tokens")
        ) / 2)
        compatibility = 8
        reliability = round((
            self._normalize_metric(metrics.get("success_rate", 0), "success_rate") +
            self._normalize_metric(metrics.get("avg_memory_precision", 0), "memory_precision")
        ) / 2)
        maturity = 7

        derived = {
            "performance": perf,
            "functionality": functionality,
            "usability": usability,
            "cost": cost,
            "compatibility": compatibility,
            "reliability": reliability,
            "maturity": maturity
        }

        evidence = {}
        for key, value in derived.items():
            if key in provided_scores:
                derived[key] = provided_scores[key]
                evidence[key] = {"source": "provided", "score": provided_scores[key]}
            else:
                evidence[key] = {"source": "derived", "score": value}
        return derived, evidence

    def calculate_score(self, scores: Dict[str, int], custom_weights: Optional[Dict] = None) -> Dict:
        weights = custom_weights if custom_weights else self.weights
        total_score = 0.0
        details = []
        for dim, score in scores.items():
            if dim in weights:
                weight = weights[dim]
                weighted_score = score * weight
                total_score += weighted_score
                details.append({
                    "dimension": dim,
                    "name": self.dimensions["dimensions"][dim]["name"],
                    "score": score,
                    "weight": weight,
                    "weighted_score": round(weighted_score, 4)
                })
        return {"total_score": round(total_score, 2), "details": details}

    def evaluate(self, evaluation_data: Dict) -> Dict:
        task_runs = evaluation_data.get("task_runs", [])
        aggregated_metrics = self._aggregate_task_metrics(task_runs)
        explicit_scores = evaluation_data.get("scores", {})
        scores, score_evidence = self.derive_scores_from_metrics(aggregated_metrics, explicit_scores)
        weights = evaluation_data.get("weights", self.weights)
        score_result = self.calculate_score(scores, weights)

        return {
            "id": f"eval_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "timestamp": datetime.now().isoformat(),
            "name": evaluation_data.get("name"),
            "category": evaluation_data.get("category"),
            "version": evaluation_data.get("version"),
            "scores": scores,
            "weights": weights,
            "total_score": score_result["total_score"],
            "score_details": score_result["details"],
            "score_evidence": score_evidence,
            "aggregated_metrics": aggregated_metrics,
            "task_runs": task_runs,
            "capabilities": evaluation_data.get("capabilities", {}),
            "notes": evaluation_data.get("notes", ""),
            "environment": evaluation_data.get("environment", {}),
            "pricing": evaluation_data.get("pricing", {}),
            "baseline": evaluation_data.get("baseline", False),
            "test_suite": evaluation_data.get("test_suite", {})
        }

    def _task_level_diff(self, new_eval: Dict, current_eval: Dict) -> List[Dict]:
        current_by_id = {t.get("task_id"): t for t in current_eval.get("task_runs", []) if t.get("task_id")}
        rows = []
        for task in new_eval.get("task_runs", []):
            tid = task.get("task_id")
            if not tid or tid not in current_by_id:
                continue
            cur = current_by_id[tid]
            rows.append({
                "task_id": tid,
                "name": task.get("name", tid),
                "task_type": task.get("task_type", "unknown"),
                "latency_diff_ms": self._round(float(task.get("latency_ms", 0) or 0) - float(cur.get("latency_ms", 0) or 0), 2),
                "token_diff": int(task.get("total_tokens", 0) or 0) - int(cur.get("total_tokens", 0) or 0),
                "cost_diff": self._round(float(task.get("cost", 0) or 0) - float(cur.get("cost", 0) or 0), 6),
                "quality_diff": self._round(float(task.get("quality_score", 0) or 0) - float(cur.get("quality_score", 0) or 0), 2),
                "memory_hit_diff": self._round(float(task.get("memory_hits", 0) or 0) - float(cur.get("memory_hits", 0) or 0), 2),
                "success_before": cur.get("success", True),
                "success_after": task.get("success", True)
            })
        return rows

    def _cost_analysis(self, new_eval: Dict, current_eval: Dict) -> Dict:
        new_m = new_eval.get("aggregated_metrics", {})
        cur_m = current_eval.get("aggregated_metrics", {})
        total_cost_delta = self._round(new_m.get("total_cost", 0) - cur_m.get("total_cost", 0), 6)
        avg_cost_delta = self._round(new_m.get("avg_cost", 0) - cur_m.get("avg_cost", 0), 6)
        total_tokens_delta = int(new_m.get("total_tokens", 0) - cur_m.get("total_tokens", 0))
        avg_tokens_delta = self._round(new_m.get("avg_total_tokens", 0) - cur_m.get("avg_total_tokens", 0), 2)
        quality_delta = self._round(new_m.get("avg_quality_score", 0) - cur_m.get("avg_quality_score", 0), 2)
        continuity_delta = self._round(new_m.get("avg_context_continuity", 0) - cur_m.get("avg_context_continuity", 0), 2)
        repeated_drop = self._round(cur_m.get("avg_repeated_explanations", 0) - new_m.get("avg_repeated_explanations", 0), 2)
        effective_hits_before = cur_m.get("avg_memory_hits", 0) * cur_m.get("task_count", 0)
        effective_hits_after = new_m.get("avg_memory_hits", 0) * new_m.get("task_count", 0)
        hit_delta = max(effective_hits_after - effective_hits_before, 0)
        return {
            "total_cost_before": cur_m.get("total_cost", 0),
            "total_cost_after": new_m.get("total_cost", 0),
            "total_cost_delta": total_cost_delta,
            "avg_cost_before": cur_m.get("avg_cost", 0),
            "avg_cost_after": new_m.get("avg_cost", 0),
            "avg_cost_delta": avg_cost_delta,
            "total_tokens_before": cur_m.get("total_tokens", 0),
            "total_tokens_after": new_m.get("total_tokens", 0),
            "total_tokens_delta": total_tokens_delta,
            "avg_tokens_before": cur_m.get("avg_total_tokens", 0),
            "avg_tokens_after": new_m.get("avg_total_tokens", 0),
            "avg_tokens_delta": avg_tokens_delta,
            "quality_delta": quality_delta,
            "context_continuity_delta": continuity_delta,
            "repeated_explanation_reduction": repeated_drop,
            "effective_hit_delta": self._round(hit_delta, 2),
            "cost_per_quality_point": self._round(self._safe_div(total_cost_delta, quality_delta), 6) if quality_delta > 0 else None,
            "cost_per_effective_new_hit": self._round(self._safe_div(total_cost_delta, hit_delta), 6) if hit_delta > 0 else None,
            "cost_per_reduced_repeat": self._round(self._safe_div(total_cost_delta, repeated_drop), 6) if repeated_drop > 0 else None
        }

    def _build_evidence_summary(self, new_eval: Dict, current_eval: Dict) -> Dict:
        new_m = new_eval.get("aggregated_metrics", {})
        cur_m = current_eval.get("aggregated_metrics", {})
        has_task_level = bool(new_eval.get("task_runs")) and bool(current_eval.get("task_runs"))
        same_task_count = new_m.get("task_count", 0) == cur_m.get("task_count", 0)
        confidence = "high" if has_task_level and same_task_count else "medium"
        return {
            "task_count_before": cur_m.get("task_count", 0),
            "task_count_after": new_m.get("task_count", 0),
            "same_task_count": same_task_count,
            "has_task_level_data": has_task_level,
            "cost_data_present": new_m.get("total_cost", 0) > 0 or cur_m.get("total_cost", 0) > 0,
            "token_data_present": new_m.get("total_tokens", 0) > 0 or cur_m.get("total_tokens", 0) > 0,
            "latency_data_present": new_m.get("avg_latency_ms", 0) > 0 or cur_m.get("avg_latency_ms", 0) > 0,
            "confidence": confidence
        }

    def _make_decision(self, new_eval: Dict, current_eval: Dict, score_diff: float) -> Dict:
        thresholds = self.scoring_rules["scoring_rules"]["thresholds"]
        critical_dims = self.scoring_rules["scoring_rules"]["critical_dimensions"]
        critical_dim_scores = {}
        for dim in critical_dims:
            new_dim = next((d for d in new_eval["score_details"] if d["dimension"] == dim), None)
            cur_dim = next((d for d in current_eval["score_details"] if d["dimension"] == dim), None)
            if new_dim and cur_dim:
                critical_dim_scores[dim] = {
                    "name": new_dim["name"],
                    "new_score": new_dim["score"],
                    "current_score": cur_dim["score"],
                    "diff": new_dim["score"] - cur_dim["score"]
                }

        has_critical_degradation = any(v["diff"] < -2 for v in critical_dim_scores.values())
        cost_analysis = self._cost_analysis(new_eval, current_eval)
        quality_delta = cost_analysis["quality_delta"]
        continuity_delta = cost_analysis["context_continuity_delta"]

        if score_diff >= thresholds["recommend"] and not has_critical_degradation and (quality_delta >= 0 or continuity_delta >= 0):
            decision_type = "recommend"
            action = "✅ 推荐升级"
        elif score_diff >= thresholds["conditional"] and not has_critical_degradation:
            decision_type = "conditional"
            action = "⚠️ 条件推荐"
        else:
            decision_type = "not_recommend"
            action = "❌ 不推荐"

        advantages: List[str] = []
        risks: List[str] = []
        evidence_points: List[str] = []

        if score_diff > 0:
            advantages.append(f"综合得分提升 {round(score_diff, 2)}")
        if quality_delta > 0:
            advantages.append(f"平均质量分提升 {quality_delta}")
            evidence_points.append(f"avg_quality_score: {current_eval.get('aggregated_metrics', {}).get('avg_quality_score', 0)} → {new_eval.get('aggregated_metrics', {}).get('avg_quality_score', 0)}")
        if continuity_delta > 0:
            advantages.append(f"上下文连续性提升 {continuity_delta}")
            evidence_points.append(f"avg_context_continuity: {current_eval.get('aggregated_metrics', {}).get('avg_context_continuity', 0)} → {new_eval.get('aggregated_metrics', {}).get('avg_context_continuity', 0)}")
        if cost_analysis["total_cost_delta"] < 0:
            advantages.append(f"总成本下降 {abs(cost_analysis['total_cost_delta'])}")
            evidence_points.append(f"total_cost: {cost_analysis['total_cost_before']} → {cost_analysis['total_cost_after']}")
        if cost_analysis["total_tokens_delta"] < 0:
            advantages.append(f"总 Token 下降 {abs(cost_analysis['total_tokens_delta'])}")
            evidence_points.append(f"total_tokens: {cost_analysis['total_tokens_before']} → {cost_analysis['total_tokens_after']}")

        for _, data in critical_dim_scores.items():
            if data["diff"] > 1:
                advantages.append(f"{data['name']}显著提升 (+{data['diff']})")
            elif data["diff"] < -1:
                risks.append(f"{data['name']}显著下降 ({data['diff']})")

        if cost_analysis["total_cost_delta"] > 0:
            risks.append(f"总成本增加 {cost_analysis['total_cost_delta']}")
        if cost_analysis["avg_tokens_delta"] > 0:
            risks.append(f"平均 Token 增加 {cost_analysis['avg_tokens_delta']}")
        if quality_delta < 0:
            risks.append(f"平均质量分下降 {abs(quality_delta)}")
        if continuity_delta < 0:
            risks.append(f"上下文连续性下降 {abs(continuity_delta)}")

        new_maturity = next((d for d in new_eval["score_details"] if d["dimension"] == "maturity"), None)
        if new_maturity and new_maturity["score"] < 6:
            risks.append("成熟度较低，可能存在未知问题")

        reduced_caps = new_eval.get("capabilities", {}).get("reduced", [])
        if reduced_caps:
            risks.append(f"{len(reduced_caps)} 个能力减弱，需要迁移成本")

        return {
            "type": decision_type,
            "action": action,
            "score_diff": score_diff,
            "critical_dimensions": critical_dim_scores,
            "advantages": advantages,
            "risks": risks,
            "evidence_points": evidence_points,
            "applicable_scenarios": self._generate_scenarios(decision_type, advantages, risks)
        }

    def _analyze_capabilities(self, new_eval: Dict, current_eval: Dict) -> Dict:
        new_caps = new_eval.get("capabilities", {})
        added = new_caps.get("added", []) or []
        enhanced = new_caps.get("enhanced", []) or []
        reduced = new_caps.get("reduced", []) or []
        return {
            "added": added,
            "enhanced": enhanced,
            "reduced": reduced,
            "replacement": {
                "can_replace": len(enhanced) > 0 or len(added) > 0,
                "note": "可以部分或完全替代当前方案" if len(enhanced) > 0 or len(added) > 0 else "无法替代"
            },
            "summary": {
                "added_count": len(added),
                "enhanced_count": len(enhanced),
                "reduced_count": len(reduced)
            }
        }

    def _generate_scenarios(self, decision_type: str, advantages: List[str], risks: List[str]) -> List[str]:
        scenarios = []
        if decision_type == "recommend":
            if any("性能" in adv or "功能" in adv for adv in advantages):
                scenarios.append("对性能和功能有高要求的场景")
            if not any("成本" in risk for risk in risks):
                scenarios.append("预算敏感但需要长期收益的项目")
            scenarios.append("需要长期稳定运行和记忆连续性的项目")
        elif decision_type == "conditional":
            scenarios.append("先灰度试点，再逐步替换")
            scenarios.append("预算有限但可接受一定额外成本的项目")
        else:
            scenarios.append("不适用，建议保持当前方案")
        return scenarios if scenarios else ["通用场景"]

    def compare(self, new_eval: Dict, current_eval: Dict) -> Dict:
        new_score = new_eval["total_score"]
        current_score = current_eval["total_score"]
        score_diff = new_score - current_score

        dimension_comparison = []
        for dim_detail in new_eval["score_details"]:
            dim = dim_detail["dimension"]
            current_detail = next((d for d in current_eval["score_details"] if d["dimension"] == dim), None)
            if current_detail:
                dimension_comparison.append({
                    "dimension": dim,
                    "name": dim_detail["name"],
                    "new_score": dim_detail["score"],
                    "current_score": current_detail["score"],
                    "diff": dim_detail["score"] - current_detail["score"],
                    "weight": dim_detail["weight"]
                })

        return {
            "id": f"comp_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "timestamp": datetime.now().isoformat(),
            "new": new_eval,
            "current": current_eval,
            "score_diff": round(score_diff, 2),
            "dimension_comparison": dimension_comparison,
            "capability_analysis": self._analyze_capabilities(new_eval, current_eval),
            "task_level_comparison": self._task_level_diff(new_eval, current_eval),
            "cost_analysis": self._cost_analysis(new_eval, current_eval),
            "evidence_summary": self._build_evidence_summary(new_eval, current_eval),
            "decision": self._make_decision(new_eval, current_eval, score_diff)
        }

    def save_evaluation(self, evaluation: Dict):
        evaluations = self._load_json(EVALUATIONS_FILE)
        evaluations.setdefault("evaluations", [])
        evaluations["evaluations"].append(evaluation)
        self._save_json(EVALUATIONS_FILE, evaluations)
        self._append_log(f"[{evaluation['timestamp']}] {evaluation['name']} - Score: {evaluation['total_score']}")

    def save_comparison(self, comparison: Dict):
        evaluations = self._load_json(EVALUATIONS_FILE)
        evaluations.setdefault("comparisons", [])
        evaluations["comparisons"].append(comparison)
        self._save_json(EVALUATIONS_FILE, evaluations)
        self._append_log(f"[{comparison['timestamp']}] Compare: {comparison['new']['name']} vs {comparison['current']['name']} - Diff: {comparison['score_diff']}")

    def list_evaluations(self, category: Optional[str] = None) -> List[Dict]:
        evaluations = self._load_json(EVALUATIONS_FILE)
        items = evaluations.get("evaluations", [])
        if category:
            items = [e for e in items if e.get("category") == category]
        return items

    def generate_report(self, comparison: Dict, format: str = "markdown") -> str:
        if format == "json":
            return json.dumps(comparison, ensure_ascii=False, indent=2)
        return self._generate_markdown_report(comparison)

    def _generate_markdown_report(self, comp: Dict) -> str:
        new_m = comp["new"].get("aggregated_metrics", {})
        cur_m = comp["current"].get("aggregated_metrics", {})
        cost = comp.get("cost_analysis", {})
        evidence = comp.get("evidence_summary", {})
        decision = comp.get("decision", {})
        cap = comp.get("capability_analysis", {})

        lines: List[str] = []
        lines.append("# 方案对比报告\n")
        lines.append("## 基本信息")
        lines.append(f"- 对比时间: {comp['timestamp']}")
        lines.append(f"- 新方案: {comp['new']['name']}")
        lines.append(f"- 当前方案: {comp['current']['name']}")
        lines.append(f"- 数据置信度: {evidence.get('confidence', 'unknown')}")
        lines.append(f"- 任务数（前/后）: {evidence.get('task_count_before', 0)} / {evidence.get('task_count_after', 0)}\n")

        lines.append("## 综合评分")
        lines.append("| 方案 | 综合得分 | 排名 |")
        lines.append("|------|----------|------|")
        if comp["score_diff"] > 0:
            lines.append(f"| 新方案 | {comp['new']['total_score']} | 1 |")
            lines.append(f"| 当前方案 | {comp['current']['total_score']} | 2 |\n")
        else:
            lines.append(f"| 当前方案 | {comp['current']['total_score']} | 1 |")
            lines.append(f"| 新方案 | {comp['new']['total_score']} | 2 |\n")

        lines.append("## 维度对比")
        lines.append("| 维度 | 新方案 | 当前方案 | 差值 | 权重 |")
        lines.append("|------|--------|----------|------|------|")
        for item in comp["dimension_comparison"]:
            diff_str = f"+{item['diff']}" if item['diff'] > 0 else str(item['diff'])
            lines.append(f"| {item['name']} | {item['new_score']} | {item['current_score']} | {diff_str} | {int(item['weight'] * 100)}% |")
        lines.append("")

        metric_rows = [
            ("任务成功率", cur_m.get("success_rate", 0), new_m.get("success_rate", 0), self._round(new_m.get("success_rate", 0) - cur_m.get("success_rate", 0), 4)),
            ("平均延迟(ms)", cur_m.get("avg_latency_ms", 0), new_m.get("avg_latency_ms", 0), self._round(new_m.get("avg_latency_ms", 0) - cur_m.get("avg_latency_ms", 0), 2)),
            ("P95 延迟(ms)", cur_m.get("p95_latency_ms", 0), new_m.get("p95_latency_ms", 0), self._round(new_m.get("p95_latency_ms", 0) - cur_m.get("p95_latency_ms", 0), 2)),
            ("平均总 Token", cur_m.get("avg_total_tokens", 0), new_m.get("avg_total_tokens", 0), self._round(new_m.get("avg_total_tokens", 0) - cur_m.get("avg_total_tokens", 0), 2)),
            ("总 Token", cur_m.get("total_tokens", 0), new_m.get("total_tokens", 0), int(new_m.get("total_tokens", 0) - cur_m.get("total_tokens", 0))),
            ("平均成本", cur_m.get("avg_cost", 0), new_m.get("avg_cost", 0), self._round(new_m.get("avg_cost", 0) - cur_m.get("avg_cost", 0), 6)),
            ("总成本", cur_m.get("total_cost", 0), new_m.get("total_cost", 0), self._round(new_m.get("total_cost", 0) - cur_m.get("total_cost", 0), 6)),
            ("平均记忆命中", cur_m.get("avg_memory_hits", 0), new_m.get("avg_memory_hits", 0), self._round(new_m.get("avg_memory_hits", 0) - cur_m.get("avg_memory_hits", 0), 2)),
            ("平均质量分", cur_m.get("avg_quality_score", 0), new_m.get("avg_quality_score", 0), self._round(new_m.get("avg_quality_score", 0) - cur_m.get("avg_quality_score", 0), 2)),
            ("上下文连续性", cur_m.get("avg_context_continuity", 0), new_m.get("avg_context_continuity", 0), self._round(new_m.get("avg_context_continuity", 0) - cur_m.get("avg_context_continuity", 0), 2)),
            ("记忆精确率", cur_m.get("avg_memory_precision", 0), new_m.get("avg_memory_precision", 0), self._round(new_m.get("avg_memory_precision", 0) - cur_m.get("avg_memory_precision", 0), 2)),
            ("记忆召回率", cur_m.get("avg_memory_recall", 0), new_m.get("avg_memory_recall", 0), self._round(new_m.get("avg_memory_recall", 0) - cur_m.get("avg_memory_recall", 0), 2)),
            ("重复解释次数", cur_m.get("avg_repeated_explanations", 0), new_m.get("avg_repeated_explanations", 0), self._round(new_m.get("avg_repeated_explanations", 0) - cur_m.get("avg_repeated_explanations", 0), 2)),
            ("纠正次数", cur_m.get("avg_corrections", 0), new_m.get("avg_corrections", 0), self._round(new_m.get("avg_corrections", 0) - cur_m.get("avg_corrections", 0), 2)),
        ]

        lines.append("## 数据支撑指标")
        lines.append("| 指标 | 当前方案 | 新方案 | 差异 |")
        lines.append("|------|----------|--------|------|")
        for name, before, after, diff in metric_rows:
            diff_str = f"+{diff}" if isinstance(diff, (int, float)) and diff > 0 else str(diff)
            lines.append(f"| {name} | {before} | {after} | {diff_str} |")
        lines.append("")

        lines.append("## 成本与 ROI 分析")
        lines.append(f"- 总成本: {cost.get('total_cost_before', 0)} → {cost.get('total_cost_after', 0)} ({'+' if cost.get('total_cost_delta', 0) > 0 else ''}{cost.get('total_cost_delta', 0)})")
        lines.append(f"- 平均单任务成本: {cost.get('avg_cost_before', 0)} → {cost.get('avg_cost_after', 0)} ({'+' if cost.get('avg_cost_delta', 0) > 0 else ''}{cost.get('avg_cost_delta', 0)})")
        lines.append(f"- 总 Token: {cost.get('total_tokens_before', 0)} → {cost.get('total_tokens_after', 0)} ({'+' if cost.get('total_tokens_delta', 0) > 0 else ''}{cost.get('total_tokens_delta', 0)})")
        lines.append(f"- 平均单任务 Token: {cost.get('avg_tokens_before', 0)} → {cost.get('avg_tokens_after', 0)} ({'+' if cost.get('avg_tokens_delta', 0) > 0 else ''}{cost.get('avg_tokens_delta', 0)})")
        lines.append(f"- 质量分变化: {cost.get('quality_delta', 0)}")
        lines.append(f"- 上下文连续性变化: {cost.get('context_continuity_delta', 0)}")
        lines.append(f"- 重复解释减少: {cost.get('repeated_explanation_reduction', 0)}")
        if cost.get('cost_per_quality_point') is not None:
            lines.append(f"- 每提升 1 点质量分成本: {cost.get('cost_per_quality_point')}")
        if cost.get('cost_per_effective_new_hit') is not None:
            lines.append(f"- 每新增 1 次有效记忆命中成本: {cost.get('cost_per_effective_new_hit')}")
        if cost.get('cost_per_reduced_repeat') is not None:
            lines.append(f"- 每减少 1 次重复解释成本: {cost.get('cost_per_reduced_repeat')}")
        lines.append("")

        if comp.get('task_level_comparison'):
            lines.append("## 任务级差异")
            lines.append("| 任务ID | 类型 | 延迟差(ms) | Token差 | 成本差 | 质量差 | 记忆命中差 |")
            lines.append("|--------|------|------------|---------|--------|--------|------------|")
            for row in comp['task_level_comparison']:
                lines.append(f"| {row['task_id']} | {row['task_type']} | {row['latency_diff_ms']} | {row['token_diff']} | {row['cost_diff']} | {row['quality_diff']} | {row['memory_hit_diff']} |")
            lines.append("")

        lines.append("## 能力变化分析")
        if cap.get('added'):
            lines.append("### 新增能力")
            for item in cap['added']:
                lines.append(f"- {item}")
        if cap.get('enhanced'):
            lines.append("### 增强能力")
            for item in cap['enhanced']:
                if isinstance(item, dict):
                    lines.append(f"- {item.get('name', 'unknown')}: {item.get('before', '')} → {item.get('after', '')}")
                else:
                    lines.append(f"- {item}")
        if cap.get('reduced'):
            lines.append("### 减弱能力")
            for item in cap['reduced']:
                if isinstance(item, dict):
                    lines.append(f"- {item.get('name', 'unknown')}: {item.get('before', '')} → {item.get('after', '')}")
                else:
                    lines.append(f"- {item}")
        lines.append("")

        lines.append("## 决策建议")
        lines.append(decision.get('action', '无结论'))
        lines.append("")
        if decision.get('advantages'):
            lines.append("### 优势")
            for item in decision['advantages']:
                lines.append(f"- {item}")
            lines.append("")
        if decision.get('risks'):
            lines.append("### 风险")
            for item in decision['risks']:
                lines.append(f"- {item}")
            lines.append("")
        if decision.get('evidence_points'):
            lines.append("### 关键证据")
            for item in decision['evidence_points']:
                lines.append(f"- {item}")
            lines.append("")
        if decision.get('applicable_scenarios'):
            lines.append("### 适用场景")
            for item in decision['applicable_scenarios']:
                lines.append(f"- {item}")
            lines.append("")

        if comp['new'].get('notes'):
            lines.append("## 备注")
            lines.append(comp['new']['notes'])
            lines.append("")

        return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description='Evaluator - 装备评估与方案对比')
    subparsers = parser.add_subparsers(dest='command', help='可用命令')

    eval_parser = subparsers.add_parser('evaluate', help='评估单个方案')
    eval_parser.add_argument('--name', required=True, help='方案名称')
    eval_parser.add_argument('--category', required=True, choices=['skill', 'tool', 'service', 'framework'], help='方案类型')
    eval_parser.add_argument('--version', help='版本号')
    eval_parser.add_argument('--input', required=True, help='评估数据 JSON 文件')
    eval_parser.add_argument('--save', action='store_true', help='保存评估记录')

    comp_parser = subparsers.add_parser('compare', help='对比两个方案')
    comp_parser.add_argument('--new', required=True, help='新方案评估数据 JSON 文件')
    comp_parser.add_argument('--current', required=True, help='当前方案评估数据 JSON 文件')
    comp_parser.add_argument('--output', help='对比报告输出路径')
    comp_parser.add_argument('--format', default='markdown', choices=['markdown', 'json'], help='报告格式')
    comp_parser.add_argument('--save', action='store_true', help='保存对比记录')

    list_parser = subparsers.add_parser('list', help='列出评估记录')
    list_parser.add_argument('--category', choices=['skill', 'tool', 'service', 'framework'], help='筛选类型')

    report_parser = subparsers.add_parser('report', help='生成报告')
    report_parser.add_argument('--id', required=True, help='评估或对比 ID')
    report_parser.add_argument('--format', default='markdown', choices=['markdown', 'json'], help='报告格式')
    report_parser.add_argument('--output', help='输出路径')

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    evaluator = Evaluator()

    if args.command == 'evaluate':
        with open(args.input, 'r', encoding='utf-8') as f:
            eval_data = json.load(f)
        eval_data['name'] = args.name
        eval_data['category'] = args.category
        if args.version:
            eval_data['version'] = args.version
        result = evaluator.evaluate(eval_data)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.save:
            evaluator.save_evaluation(result)
            print(f"\n评估记录已保存: {result['id']}")

    elif args.command == 'compare':
        with open(args.new, 'r', encoding='utf-8') as f:
            new_data = json.load(f)
        with open(args.current, 'r', encoding='utf-8') as f:
            current_data = json.load(f)
        comparison = evaluator.compare(evaluator.evaluate(new_data), evaluator.evaluate(current_data))
        report = evaluator.generate_report(comparison, args.format)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(report)
            print(f"对比报告已生成: {args.output}")
        else:
            print(report)
        if args.save:
            evaluator.save_comparison(comparison)
            print(f"\n对比记录已保存: {comparison['id']}")

    elif args.command == 'list':
        records = evaluator.list_evaluations(args.category)
        if not records:
            print("没有找到评估记录")
        else:
            print(f"找到 {len(records)} 条评估记录:\n")
            for item in records:
                print(f"ID: {item['id']}")
                print(f"名称: {item['name']}")
                print(f"类型: {item.get('category', 'N/A')}")
                print(f"得分: {item['total_score']}")
                print(f"时间: {item['timestamp']}")
                print("-" * 50)

    elif args.command == 'report':
        store = evaluator._load_json(EVALUATIONS_FILE)
        target = None
        for bucket in ["evaluations", "comparisons"]:
            for item in store.get(bucket, []):
                if item.get("id") == args.id:
                    target = item
                    break
            if target:
                break
        if not target:
            print(f"未找到 ID 为 {args.id} 的记录")
            sys.exit(1)
        report = evaluator.generate_report(target, args.format)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(report)
            print(f"报告已生成: {args.output}")
        else:
            print(report)


if __name__ == '__main__':
    main()
