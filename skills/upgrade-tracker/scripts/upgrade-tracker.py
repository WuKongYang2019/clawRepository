#!/usr/bin/env python3
"""
Upgrade Tracker - 技能升级追踪器
增强版：支持 before/after 基线快照、原始指标、证据摘要、结论型升级报告
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).parent.parent
CONFIG_DIR = BASE_DIR / "config"
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

for d in [DATA_DIR, LOGS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

ATTRIBUTES_FILE = CONFIG_DIR / "attributes.json"
UPGRADES_FILE = DATA_DIR / "upgrades.json"
LOG_FILE = LOGS_DIR / "upgrades.log"


class UpgradeTracker:
    def __init__(self):
        self.attributes_config = self._load_json(ATTRIBUTES_FILE)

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

    def snapshot(self, skill: str, version: str, attributes: Dict, snapshot_type: str, metadata: Optional[Dict] = None, evidence: Optional[Dict] = None) -> Dict:
        attr_config = self.attributes_config.get("attributes", {})
        validated_attrs = {}
        for key, value in attributes.items():
            if key in attr_config:
                validated_attrs[key] = value

        total_score = sum(validated_attrs.values()) / len(validated_attrs) if validated_attrs else 0
        snap = {
            "id": f"snap_{skill}_{version}_{snapshot_type}_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "skill": skill,
            "version": version,
            "type": snapshot_type,
            "timestamp": datetime.now().isoformat(),
            "attributes": validated_attrs,
            "total_score": round(total_score, 2),
            "metadata": metadata or {},
            "evidence": evidence or {}
        }

        store = self._load_json(UPGRADES_FILE)
        store.setdefault("snapshots", [])
        store["snapshots"].append(snap)
        self._save_json(UPGRADES_FILE, store)
        self._append_log(f"[{snap['timestamp']}] {skill} v{version} {snapshot_type} - Score: {snap['total_score']}")
        return snap

    def compare(self, before_snapshot: Dict, after_snapshot: Dict) -> Dict:
        before_attrs = before_snapshot["attributes"]
        after_attrs = after_snapshot["attributes"]
        attr_config = self.attributes_config.get("attributes", {})
        direction_config = self.attributes_config.get("direction", {})

        diffs = {}
        for attr_name in set(list(before_attrs.keys()) + list(after_attrs.keys())):
            before_value = before_attrs.get(attr_name, 0)
            after_value = after_attrs.get(attr_name, 0)
            diff = after_value - before_value
            attr_dir = attr_config.get(attr_name, {}).get("direction", "higher_better")
            dir_conf = direction_config.get(attr_dir, direction_config.get("higher_better", {}))
            if diff > 0:
                trend = dir_conf.get("trend_up", "📈")
                change_type = "up"
            elif diff < 0:
                trend = dir_conf.get("trend_down", "📉")
                change_type = "down"
            else:
                trend = dir_conf.get("trend_flat", "➡️")
                change_type = "flat"
            diffs[attr_name] = {
                "name": attr_config.get(attr_name, {}).get("name", attr_name),
                "before": before_value,
                "after": after_value,
                "diff": diff,
                "trend": trend,
                "change_type": change_type,
                "direction": attr_dir
            }

        score_diff = round(after_snapshot["total_score"] - before_snapshot["total_score"], 2)
        up_count = sum(1 for d in diffs.values() if d["change_type"] == "up")
        down_count = sum(1 for d in diffs.values() if d["change_type"] == "down")
        flat_count = sum(1 for d in diffs.values() if d["change_type"] == "flat")

        significant_changes = []
        for _, data in diffs.items():
            if abs(data["diff"]) >= 2:
                significant_changes.append(data)

        before_evidence = before_snapshot.get("evidence", {})
        after_evidence = after_snapshot.get("evidence", {})
        evidence_summary = {
            "before_task_count": before_evidence.get("task_count"),
            "after_task_count": after_evidence.get("task_count"),
            "before_total_cost": before_evidence.get("total_cost"),
            "after_total_cost": after_evidence.get("total_cost"),
            "before_total_tokens": before_evidence.get("total_tokens"),
            "after_total_tokens": after_evidence.get("total_tokens"),
            "before_avg_latency_ms": before_evidence.get("avg_latency_ms"),
            "after_avg_latency_ms": after_evidence.get("avg_latency_ms"),
            "confidence": "high" if before_evidence and after_evidence else "medium"
        }

        return {
            "skill": before_snapshot["skill"],
            "before_version": before_snapshot["version"],
            "after_version": after_snapshot["version"],
            "before_timestamp": before_snapshot["timestamp"],
            "after_timestamp": after_snapshot["timestamp"],
            "diffs": diffs,
            "stats": {"up_count": up_count, "down_count": down_count, "flat_count": flat_count},
            "score_change": {"before": before_snapshot["total_score"], "after": after_snapshot["total_score"], "diff": score_diff},
            "significant_changes": significant_changes,
            "before_metadata": before_snapshot.get("metadata", {}),
            "after_metadata": after_snapshot.get("metadata", {}),
            "before_evidence": before_evidence,
            "after_evidence": after_evidence,
            "evidence_summary": evidence_summary
        }

    def _find_snapshot(self, skill: str, version: str, snap_type: str) -> Optional[Dict]:
        store = self._load_json(UPGRADES_FILE)
        snaps = store.get("snapshots", [])
        for snap in reversed(snaps):
            if snap.get("skill") == skill and snap.get("version") == version and snap.get("type") == snap_type:
                return snap
        return None

    def report(self, skill: str, before_version: str, after_version: str) -> str:
        before_snapshot = self._find_snapshot(skill, before_version, "before")
        after_snapshot = self._find_snapshot(skill, after_version, "after")
        if not before_snapshot:
            raise ValueError(f"未找到 {skill} v{before_version} 的升级前快照")
        if not after_snapshot:
            raise ValueError(f"未找到 {skill} v{after_version} 的升级后快照")

        comparison = self.compare(before_snapshot, after_snapshot)
        score_diff = comparison["score_change"]["diff"]
        before_e = comparison.get("before_evidence", {})
        after_e = comparison.get("after_evidence", {})

        if score_diff >= 0.5 and (after_e.get("quality_score", 0) or 0) >= (before_e.get("quality_score", 0) or 0):
            verdict = "✅ 推荐保留升级"
        elif score_diff >= 0.2:
            verdict = "⚠️ 条件保留升级"
        else:
            verdict = "❌ 不建议保留升级"

        lines: List[str] = []
        lines.append("# 技能升级报告\n")
        lines.append("## 基本信息")
        lines.append(f"- 技能名称: {skill}")
        lines.append(f"- 升级前版本: {before_version}")
        lines.append(f"- 升级后版本: {after_version}")
        lines.append(f"- 报告时间: {datetime.now().isoformat()}")
        lines.append(f"- 数据置信度: {comparison['evidence_summary'].get('confidence', 'unknown')}\n")

        lines.append("## 属性对比")
        lines.append("| 属性 | 升级前 | 升级后 | 变化 | 趋势 |")
        lines.append("|------|--------|--------|------|------|")
        for _, diff_data in comparison["diffs"].items():
            diff_str = f"+{diff_data['diff']}" if diff_data['diff'] > 0 else str(diff_data['diff'])
            lines.append(f"| {diff_data['name']} | {diff_data['before']} | {diff_data['after']} | {diff_str} | {diff_data['trend']} |")
        lines.append("")

        lines.append("## 总体变化")
        lines.append(f"- 上升属性: {comparison['stats']['up_count']} 个")
        lines.append(f"- 下降属性: {comparison['stats']['down_count']} 个")
        lines.append(f"- 无变化属性: {comparison['stats']['flat_count']} 个")
        lines.append(f"- 总体得分: {comparison['score_change']['before']} → {comparison['score_change']['after']} ({'+' if score_diff > 0 else ''}{score_diff})\n")

        lines.append("## 数据证据")
        if before_e or after_e:
            lines.append(f"- 任务数: {before_e.get('task_count', 'N/A')} → {after_e.get('task_count', 'N/A')}")
            lines.append(f"- 平均延迟(ms): {before_e.get('avg_latency_ms', 'N/A')} → {after_e.get('avg_latency_ms', 'N/A')}")
            lines.append(f"- 总 Token: {before_e.get('total_tokens', 'N/A')} → {after_e.get('total_tokens', 'N/A')}")
            lines.append(f"- 总成本: {before_e.get('total_cost', 'N/A')} → {after_e.get('total_cost', 'N/A')}")
            lines.append(f"- 平均质量分: {before_e.get('quality_score', 'N/A')} → {after_e.get('quality_score', 'N/A')}")
            lines.append(f"- 平均上下文连续性: {before_e.get('context_continuity', 'N/A')} → {after_e.get('context_continuity', 'N/A')}")
        else:
            lines.append("- 未提供任务级证据数据，报告主要基于属性评分")
        lines.append("")

        if comparison['significant_changes']:
            lines.append("## 关键变化")
            for change in comparison['significant_changes']:
                diff_str = f"+{change['diff']}" if change['diff'] > 0 else str(change['diff'])
                lines.append(f"- {change['name']}: {change['before']} → {change['after']} ({diff_str})")
            lines.append("")

        lines.append("## 升级结论")
        lines.append(verdict)
        lines.append("")

        lines.append("## 说明")
        lines.append("- 本报告优先采用 before/after 同任务集数据作为证据")
        lines.append("- 若要进一步提高准确度，应保持相同模型、相同参数、相同任务集重复测试")
        lines.append("")

        return "\n".join(lines)

    def history(self, skill: Optional[str] = None, limit: Optional[int] = None) -> List[Dict]:
        store = self._load_json(UPGRADES_FILE)
        snapshots = store.get("snapshots", [])
        if skill:
            snapshots = [s for s in snapshots if s.get("skill") == skill]
        snapshots = sorted(snapshots, key=lambda x: x.get("timestamp", ""), reverse=True)
        if limit:
            snapshots = snapshots[:limit]
        return snapshots

    def trend(self, skill: str, attribute: Optional[str] = None) -> Dict:
        snapshots = [s for s in self.history(skill) if s.get("skill") == skill]
        snapshots = sorted(snapshots, key=lambda x: x.get("timestamp", ""))
        if not snapshots:
            return {"error": "未找到升级记录"}
        if attribute:
            trend_data = []
            for snap in snapshots:
                if attribute in snap.get("attributes", {}):
                    trend_data.append({
                        "timestamp": snap["timestamp"],
                        "version": snap["version"],
                        "value": snap["attributes"][attribute],
                        "type": snap["type"]
                    })
            return {"attribute": attribute, "trend_data": trend_data}
        return {
            "skill": skill,
            "trend_data": [
                {"timestamp": s["timestamp"], "version": s["version"], "total_score": s["total_score"], "type": s["type"]}
                for s in snapshots
            ]
        }


def main():
    parser = argparse.ArgumentParser(description='Upgrade Tracker - 技能升级追踪')
    subparsers = parser.add_subparsers(dest='command', help='可用命令')

    snap_parser = subparsers.add_parser('snapshot', help='记录快照')
    snap_parser.add_argument('--skill', required=True, help='技能名称')
    snap_parser.add_argument('--version', required=True, help='版本号')
    snap_parser.add_argument('--attributes', required=True, help='属性 JSON 文件')
    snap_parser.add_argument('--type', required=True, choices=['before', 'after'], help='快照类型')
    snap_parser.add_argument('--notes', help='备注信息')

    report_parser = subparsers.add_parser('report', help='生成升级报告')
    report_parser.add_argument('--skill', required=True, help='技能名称')
    report_parser.add_argument('--before-version', required=True, help='升级前版本')
    report_parser.add_argument('--after-version', required=True, help='升级后版本')
    report_parser.add_argument('--output', help='输出文件路径')

    history_parser = subparsers.add_parser('history', help='查看升级历史')
    history_parser.add_argument('--skill', help='技能名称')
    history_parser.add_argument('--limit', type=int, help='返回数量')

    trend_parser = subparsers.add_parser('trend', help='趋势分析')
    trend_parser.add_argument('--skill', required=True, help='技能名称')
    trend_parser.add_argument('--attribute', help='属性名称')

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    tracker = UpgradeTracker()

    if args.command == 'snapshot':
        with open(args.attributes, 'r', encoding='utf-8') as f:
            payload = json.load(f)
        metadata = payload.get("metadata", {})
        evidence = payload.get("evidence", {})
        if args.notes:
            metadata["notes"] = args.notes
        snap = tracker.snapshot(args.skill, args.version, payload.get("attributes", {}), args.type, metadata, evidence)
        print(f"快照已记录: {snap['id']}")
        print(f"技能: {args.skill}")
        print(f"版本: {args.version}")
        print(f"类型: {args.type}")
        print(f"得分: {snap['total_score']}")

    elif args.command == 'report':
        report = tracker.report(args.skill, args.before_version, args.after_version)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(report)
            print(f"报告已生成: {args.output}")
        else:
            print(report)

    elif args.command == 'history':
        items = tracker.history(args.skill, args.limit)
        if not items:
            print("没有找到升级记录")
        else:
            print(f"找到 {len(items)} 条记录:\n")
            for snap in items:
                print(f"ID: {snap['id']}")
                print(f"技能: {snap['skill']}")
                print(f"版本: {snap['version']}")
                print(f"类型: {snap['type']}")
                print(f"得分: {snap['total_score']}")
                print(f"时间: {snap['timestamp']}")
                print('-' * 50)

    elif args.command == 'trend':
        print(json.dumps(tracker.trend(args.skill, args.attribute), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
