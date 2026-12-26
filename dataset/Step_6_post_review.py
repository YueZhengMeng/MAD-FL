import argparse
import json
import os
import tempfile
from pathlib import Path

DEFAULT_INPUT = "./DebugBench/DebugBench_merged_step5.json"
DEFAULT_REVIEW = "./DebugBench/DebugBench_reviewed_step6.json"
DEFAULT_OUTPUT = "./DebugBench/DebugBench4FL.json"
DEFAULT_REMOVED = "./DebugBench/DebugBench_removed_step6.json"


def parse_args():
    parser = argparse.ArgumentParser(
        description="根据 Step6 人工复核结果移除明显注入线索数据，并生成最终数据集。",
    )
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Step5 合并后的主数据集")
    parser.add_argument("--review", default=str(DEFAULT_REVIEW), help="Step6 人工复核结果")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="清理后的最终数据集")
    parser.add_argument("--removed", default=str(DEFAULT_REMOVED), help="被移除的数据")
    return parser.parse_args()


def load_json_list(path):
    with path.open("r", encoding="utf-8") as file:
        records = json.load(file)
    if not isinstance(records, list):
        raise ValueError(f"JSON 顶层应为列表: {path}")
    return records


def make_identity(record):
    instance_id = record.get("instance_id")
    if instance_id is not None:
        return "instance_id", str(instance_id)
    item_id = record.get("id")
    if item_id is not None:
        return "id", str(item_id)
    return None


def build_review_lookup(review_records):
    by_instance_id = {}
    by_id = {}
    for record in review_records:
        if not isinstance(record, dict):
            continue
        instance_id = record.get("instance_id")
        item_id = record.get("id")
        if instance_id is not None:
            key = str(instance_id)
            if key in by_instance_id:
                raise ValueError(f"Step6 人工复核中 instance_id 重复: {instance_id}")
            by_instance_id[key] = record
        if item_id is not None:
            key = str(item_id)
            if key in by_id:
                raise ValueError(f"Step6 人工复核中 id 重复: {item_id}")
            by_id[key] = record
    return by_instance_id, by_id


def find_review_record(item, by_instance_id, by_id):
    instance_id = item.get("instance_id")
    if instance_id is not None:
        record = by_instance_id.get(str(instance_id))
        if record is not None:
            return record
    item_id = item.get("id")
    if item_id is not None:
        return by_id.get(str(item_id))
    return None


def save_json_atomic(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
        ) as file:
            temp_path = Path(file.name)
            json.dump(records, file, ensure_ascii=False, indent=4)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def encode_final_ids(records):
    """为最终保留的数据生成从 1 开始的连续 id，并置于记录首项。"""
    return [
        {"id": new_id, **{key: value for key, value in item.items() if key != "id"}}
        for new_id, item in enumerate(records, start=1)
    ]


def post_review(input_path, review_path, output_path, removed_path):
    resolved_paths = [path.resolve() for path in
                      (input_path, review_path, output_path, removed_path)]
    if len(set(resolved_paths)) != len(resolved_paths):
        raise ValueError("输入、复核结果和两个输出文件必须使用不同路径")

    dataset = load_json_list(input_path)
    review_records = load_json_list(review_path)
    by_instance_id, by_id = build_review_lookup(review_records)

    dataset_identities = set()
    removed = []
    retained = []
    matched_review_identities = set()
    decision_counts = {"true": 0, "false": 0, "uncertain": 0, "unreviewed": 0}

    for item in dataset:
        if not isinstance(item, dict):
            raise ValueError("Step5 数据集包含非对象记录")
        identity = make_identity(item)
        if identity is None:
            raise ValueError("Step5 数据项缺少 id 和 instance_id")
        if identity in dataset_identities:
            raise ValueError(f"Step5 数据集中 identity 重复: {identity}")
        dataset_identities.add(identity)

        review_record = find_review_record(item, by_instance_id, by_id)
        if review_record is not None:
            matched_review_identities.add(make_identity(review_record))
        human_review = review_record.get("human_review") if review_record else None
        decision = human_review.get("obvious_bug_clue") if isinstance(human_review, dict) else None
        if decision is True:
            decision_counts["true"] += 1
            removed.append(item)
        else:
            retained.append(item)
            if decision is False:
                decision_counts["false"] += 1
            elif decision == "uncertain":
                decision_counts["uncertain"] += 1
            else:
                decision_counts["unreviewed"] += 1

    unmatched_review_records = []
    for review_record in review_records:
        if not isinstance(review_record, dict):
            continue
        identity = make_identity(review_record)
        if identity is not None and identity not in matched_review_identities:
            unmatched_review_records.append(identity)
    if unmatched_review_records:
        raise ValueError(
            "部分人工复核记录无法匹配 Step5 数据集，前几个 identity 为 "
            f"{unmatched_review_records[:10]}"
        )

    save_json_atomic(removed_path, removed)
    save_json_atomic(output_path, encode_final_ids(retained))
    return decision_counts, len(removed), len(retained)


def main():
    args = parse_args()
    input_path = Path(args.input).resolve()
    review_path = Path(args.review).resolve()
    output_path = Path(args.output).resolve()
    removed_path = Path(args.removed).resolve()
    for path in (input_path, review_path):
        if not path.exists():
            raise FileNotFoundError(f"找不到输入文件: {path}")

    decision_counts, removed_count, retained_count = post_review(
        input_path,
        review_path,
        output_path,
        removed_path,
    )
    print(f"人工确认有明显注入线索并移除: {decision_counts['true']}")
    print(f"人工确认无明显注入线索并保留: {decision_counts['false']}")
    print(f"人工结论不确定并保留: {decision_counts['uncertain']}")
    print(f"没有人工结论并保留: {decision_counts['unreviewed']}")
    print(f"移除数据: {removed_count} -> {removed_path}")
    print(f"最终数据: {retained_count} -> {output_path}")


if __name__ == "__main__":
    main()
