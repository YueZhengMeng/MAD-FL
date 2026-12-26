import json

# 处理人工审核过程中发现的需要删除的数据
with open("./DebugBench/DebugBench_reviewed_step3.json", "r", encoding="utf-8") as f:
    data2 = json.load(f)

with open("./DebugBench/DebugBench_need_review_step2.json", "r", encoding="utf-8") as f:
    pending_review = json.load(f)
print(len(data2), len(pending_review))

# 这些记录经人工决定放弃，直接写入 Step 3 的 give_up 文件。
move_to_give_up = [3022, 1200, 3311, 2032, 3025]
item_to_move = [item for item in pending_review if item['instance_id'] in move_to_give_up]
found_ids = {item['instance_id'] for item in pending_review}
missing_ids = set(move_to_give_up) - found_ids
if missing_ids:
    raise ValueError(f"Manually rejected IDs missing from review queue: {sorted(missing_ids)}")
data2 = [item for item in data2 if item['instance_id'] not in set(move_to_give_up)]
data2.sort(key=lambda x: (x['slug_id'], x['solution_id'], x['buggy_code_id']))
item_to_move.sort(key=lambda x: (x['slug_id'], x['solution_id'], x['buggy_code_id']))
print(len(data2), 'moved', len(item_to_move))

with open("./DebugBench/DebugBench_reviewed_step3.json", "w", encoding="utf-8") as f:
    json.dump(data2, f, ensure_ascii=False, indent=4)
with open("./DebugBench/DebugBench_give_up_step3.json", "w", encoding="utf-8") as f:
    json.dump(item_to_move, f, ensure_ascii=False, indent=4)
