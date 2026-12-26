import asyncio
import json
import os

from agents import FaultLocatorWithIntent
from config import EXP_RESULT_FILE, CONFIG, EXP_RESULT_FILE_LOCK
from utils import match_json, add_line_number, calculate_topn_for_multiple_labels


async def fault_locate_with_intent(data_item, intent_of_buggy_code):
    id = data_item["id"]
    print(f"⏳ 开始处理数据 {id}")

    # 初始化故障定位智能体
    fault_locator = FaultLocatorWithIntent("FaultLocatorWithIntent", CONFIG["FaultLocator"]["api_key"],
                                           CONFIG["FaultLocator"]["base_url"],
                                           CONFIG["FaultLocator"]["model_name"])

    # 添加行号
    buggy_code_with_line_number = add_line_number(data_item["buggy_code"])

    # 执行故障定位
    fault_locator_content, fault_locator_message = await fault_locator.fault_locate_with_intent(data_item,
                                                                                                buggy_code_with_line_number,
                                                                                                intent_of_buggy_code)

    # 生成失败，返回
    if fault_locator_content is None or fault_locator_content is None:
        print(f"❌ 数据 {id} 故障定位失败，放弃")
        return id, False

    # 解析故障定位结果
    fault_location_list = match_json(fault_locator_content, ["lineNumber", "reason"])

    # 解析失败，返回
    if fault_location_list is None or len(fault_location_list) <= 0:
        print(f"❌ 数据 {id} 故障定位失败，放弃")
        return id, False

    # 计算topN
    topN = calculate_topn_for_multiple_labels(fault_location_list, data_item["labels"])

    print(f"✅ 数据 {id} 故障定位成功，topN: {topN}")

    # 保存实验结果
    # 注意加互斥锁，避免多个协程同时写入
    async with EXP_RESULT_FILE_LOCK:
        # 加载包含程序意图推断结果的数据
        with open(EXP_RESULT_FILE, "r", encoding="utf-8") as f:
            existing_data = json.load(f)

        # 找到id相同的数据
        for i in range(len(existing_data)):
            if existing_data[i]["id"] == id:
                # 加入故障定位结果数据
                existing_data[i]["fault_locator_message"] = fault_locator_message
                existing_data[i]["topN"] = topN
                break

        # 保存更新后的数据
        with open(EXP_RESULT_FILE, "w", encoding="utf-8") as f:
            json.dump(existing_data, f, ensure_ascii=False, indent=4)

    print(f"✅ 数据 {id} 故障定位结果已保存")
    return id, True


async def process_all_code(dataset):
    # 划分数据集为多个batch，避免一次性创建太多的协程
    batch_size = CONFIG["process_batch_size"]
    results = []
    for i in range(0, len(dataset), batch_size):
        batch = dataset[i:i + batch_size]
        # 创建协程任务
        tasks = []
        for item in batch:
            tasks.append(fault_locate_with_intent(item['data_item'],
                                                  item['intent_of_buggy_code']))
        # 并发执行
        batch_results = await asyncio.gather(*tasks)
        results.extend(batch_results)
    return results


if __name__ == "__main__":
    # 加载总数据集
    dataset_path = os.path.join(os.path.dirname(__file__), "dataset/DebugBench/DebugBench4FL.json")
    with open(dataset_path, "r", encoding="utf-8") as f:
        dataset_all = json.load(f)

    # 先用1条样本测试
    # dataset_all = dataset_all[:1]

    # 加载已有的实验结果
    with open(EXP_RESULT_FILE, "r", encoding="utf-8") as f:
        existing_result = json.load(f)

    # 获取已故障定位完成的数据id
    located_id_set = set()
    for item in existing_result:
        if "topN" in item:
            located_id_set.add(item["id"])

    # 过滤，只保留未故障定位的数据
    dataset = []
    for item1 in dataset_all:
        if item1['id'] not in located_id_set:
            # 在existing_result里找到id相同的数据，即程序意图推断结果
            for item2 in existing_result:
                if item2["id"] == item1['id']:
                    dataset.append({"data_item": item1, "intent_of_buggy_code": item2["intentOfThisCode"]})
        else:
            print(f"✅ 数据 {item1['id']} 已故障定位，跳过")

    # 启动故障定位
    final_result = asyncio.run(process_all_code(dataset))

    # 输出汇总
    success_count = 0
    for id, success in final_result:
        if success:
            success_count += 1
            print(f"✅ 数据 {id} 故障定位成功")
        else:
            print(f"❌ 数据 {id} 故障定位失败")
    print(f"总成功数: {success_count}/{len(final_result)}")
