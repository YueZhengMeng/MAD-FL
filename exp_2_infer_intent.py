import asyncio
import json
import os

from agents import AffirmativeDebater
from config import CONFIG, EXP_RESULT_FILE, EXP_RESULT_FILE_LOCK
from utils import match_json


async def infer_intent(data_item):
    id = data_item["id"]
    print(f"⏳ 开始处理数据 {id}")

    # 初始化日志
    log = {"id": id}

    # 初始化智能体
    debater = AffirmativeDebater("AffirmativeDebater", CONFIG["AffirmativeDebater"]["api_key"],
                                 CONFIG["AffirmativeDebater"]["base_url"],
                                 CONFIG["AffirmativeDebater"]["model_name"])

    # 辩手推断程序意图，并保存日志
    debater_content, debater_message = await debater.intention_inference(data_item)
    log["debater_message"] = debater_message
    print(f"✅ 数据 {id} 程序意图生成完成")

    # 解析程序意图推断结果
    intent_of_code_with_evidences = match_json(debater_content, ["intentOfThisCode"])
    # 如果json解析失败，放弃
    if intent_of_code_with_evidences is None:
        print(f"❌ 数据 {id} 程序意图推断失败，放弃")
        return id, False
    # 如果没有intentOfThisCode字段，放弃
    if "intentOfThisCode" not in intent_of_code_with_evidences:
        print(f"❌ 数据 {id} 程序意图推断失败，放弃")
        return id, False

    # 成功解析程序意图，保存到日志
    log["intentOfThisCode"] = intent_of_code_with_evidences["intentOfThisCode"]

    # 保存程序意图推断结果
    # 将log的内容append到EXP_RESULT_FILE中
    # 注意加互斥锁，避免多个协程同时写入
    async with EXP_RESULT_FILE_LOCK:
        # 加载现有数据
        with open(EXP_RESULT_FILE, "r", encoding="utf-8") as f:
            existing_data = json.load(f)
        # 追加新数据
        existing_data.append(log)
        # 保存更新后的数据
        with open(EXP_RESULT_FILE, "w", encoding="utf-8") as f:
            json.dump(existing_data, f, ensure_ascii=False, indent=4)
    print(f"✅ 数据 {id} 意图推断结束，对话历史记录与结果已保存")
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
            tasks.append(infer_intent(item))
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

    # 获取已完成程序意图推断的数据id
    finished_id_set = set()
    for item in existing_result:
        if "intentOfThisCode" in item:
            finished_id_set.add(item["id"])

    # 过滤，只保留未完成程序意图推断的数据
    dataset = []
    for item in dataset_all:
        if item['id'] not in finished_id_set:
            dataset.append(item)
        else:
            print(f"✅ 数据 {item['id']} 已推断程序意图，跳过")

    # 启动推断
    final_result = asyncio.run(process_all_code(dataset))

    # 输出汇总
    success_count = 0
    for id, success in final_result:
        if success:
            success_count += 1
            print(f"✅ 数据 {id} 程序意图推断成功")
        else:
            print(f"❌ 数据 {id} 程序意图推断失败")
    print(f"总成功数: {success_count}/{len(final_result)}")
