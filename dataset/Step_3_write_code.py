import json
import os

with open("./DebugBench/DebugBench_need_review_step2.json", "r", encoding="utf-8") as file:
    data = json.load(file)

output_path = "./temp/"
if not os.path.exists(output_path):
    os.makedirs(output_path)

for item in data:
    buggy_code = item["buggy_code"]
    correct_code = item["correct_code"]
    with open(f"./temp/{item['instance_id']}_buggy_code", "w", encoding="utf-8") as file_1:
        file_1.write(buggy_code)
    with open(f"./temp/{item['instance_id']}_correct_code", "w", encoding="utf-8") as file_2:
        file_2.write(correct_code)
