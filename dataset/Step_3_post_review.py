import json

# 处理人工审核过程中发现的需要删除的数据
with open("./DebugBench/DebugBench_reviewed.json", "r", encoding="utf-8") as f:
    data2 = json.load(f)

with open("./DebugBench/DebugBench_give_up.json", "r", encoding="utf-8") as f:
    data3 = json.load(f)
print(len(data2), len(data3))

move_to_give_up = [3022, 1200, 3311, 2032, 3025]
item_to_move = [item for item in data2 if item['instance_id'] in move_to_give_up]
data2 = [item for item in data2 if item['instance_id'] not in move_to_give_up]
data2.sort(key=lambda x: (x['slug_id'], x['solution_id'], x['buggy_code_id']))
data3 = data3 + item_to_move
data3.sort(key=lambda x: (x['slug_id'], x['solution_id'], x['buggy_code_id']))
print(len(data2), len(data3))

with open("./DebugBench/DebugBench_reviewed.json", "w", encoding="utf-8") as f:
    json.dump(data2, f, ensure_ascii=False, indent=4)
with open("./DebugBench/DebugBench_give_up.json", "w", encoding="utf-8") as f:
    json.dump(data3, f, ensure_ascii=False, indent=4)
