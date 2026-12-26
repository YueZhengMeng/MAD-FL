import asyncio
import json
import os

from agents import Moderator
from config import CONFIG, EXP_SAVE_DIR, EXP_RESULT_FILE, EXP_RESULT_FILE_LOCK
from embedding_api_async import openai_embedding_async
from utils import match_json, cosine_similarity


async def get_fairness(a_embedding, n_embedding, m_content):
    """
    计算主持人总结的对程序意图的最终判断，与正反方辩手的最终观点的相似度。
    用于后续评估主持人的公正性。
    """
    m_embedding = await openai_embedding_async([m_content])
    m_embedding = m_embedding[0]
    similarity_a = cosine_similarity(a_embedding, m_embedding)
    similarity_n = cosine_similarity(n_embedding, m_embedding)
    return [similarity_a, similarity_n], m_embedding


async def directly_summary(data_item, similarity, affirmative_debater_message, negative_debater_message):
    id = data_item["id"]
    print(f"⏳ 开始处理数据 {id}")

    # 初始化日志
    log = {"id": id, "similarity": similarity,
           "affirmative_debater_message": affirmative_debater_message,
           "negative_debater_message": negative_debater_message}

    # 初始化主持人智能体
    moderator = Moderator("Moderator", CONFIG["Moderator"]["api_key"], CONFIG["Moderator"]["base_url"],
                          CONFIG["Moderator"]["model_name"])

    # 获取正反方辩手的初始观点
    affirmative_debater_content = affirmative_debater_message[-1]["content"]
    negative_debater_content = negative_debater_message[-1]["content"]

    # 主持人总结
    moderator_retry = 1
    # 因为llm生成json格式时，未必100%成功生成，所以需要重试
    while moderator_retry <= CONFIG["max_moderator_retry"]:
        print(f"⏳ 数据 {id} 总结开始，当前是第 {moderator_retry} 次尝试")
        moderator_retry += 1
        # 这里假设初始观点直接达成共识，即 round=0, is_consensus=True
        moderator_content, moderator_message = await moderator.summarize(data_item, affirmative_debater_content,
                                                                         negative_debater_content, 0,
                                                                         True)
        moderator_arbitrate_result = match_json(moderator_content, ["intentOfThisCode"])
        # 如果json解析失败，重试
        if moderator_arbitrate_result is None:
            print(f"❌ 数据 {id} 第 {moderator_retry} 次总结失败，重试")
            continue
        # 如果没有intentOfThisCode字段，重试
        if "intentOfThisCode" not in moderator_arbitrate_result:
            print(f"❌ 数据 {id} 第 {moderator_retry} 次总结失败，重试")
            continue

        # 成功解析程序意图共识，保存到日志
        consensus = moderator_arbitrate_result["intentOfThisCode"]
        log["intentOfThisCode"] = consensus

        # 计算主持人的公正性，保存到日志
        affirmative_debater_embedding = affirmative_debater_message[-1]["embedding"]
        negative_debater_embedding = negative_debater_message[-1]["embedding"]
        fairness, m_embedding = await get_fairness(affirmative_debater_embedding, negative_debater_embedding, consensus)
        log["fairness"] = [__builtins__.round(x, 4) for x in fairness]

        # 保存主持人总结的程序意图的向量
        moderator_message[-1]["embedding"] = [__builtins__.round(x, 4) for x in m_embedding]
        # 保存主持人的对话历史记录到日志
        log["moderator_message"] = moderator_message

        # 总结成功，保存实验结果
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
        print(f"✅ 数据 {id} 总结结束，对话历史记录与总结结果已保存")
        return id, True

    # 总结失败
    print(f"❌ 数据 {id} 总结失败")
    return id, False


async def process_all_code(dataset):
    # 划分数据集为多个batch，避免一次性创建太多的协程
    batch_size = CONFIG["process_batch_size"]
    results = []
    for i in range(0, len(dataset), batch_size):
        batch = dataset[i:i + batch_size]
        # 创建协程任务
        tasks = []
        for item in batch:
            tasks.append(
                directly_summary(item['data_item'], item["similarity"],
                                 item["affirmative_debater_message"], item["negative_debater_message"])
            )
        # 并发执行
        batch_results = await asyncio.gather(*tasks)
        results.extend(batch_results)
    return results


def calculate_similarity_distribution(similarities, bins=20):
    """
    计算相似度分布，每个区间宽度为0.1
    前9个区间为左闭右开[0.0,0.1), [0.1,0.2), ..., [0.8,0.9)
    最后一个区间为左闭右闭[0.9,1.0]
    """
    similarity_list = [0] * bins

    for sim in similarities:
        # 确定区间索引
        index = int(sim * bins)
        # 处理边界情况，确保不会超出范围
        if index >= bins:
            index = bins - 1
        similarity_list[index] += 1

    return similarity_list


if __name__ == "__main__":
    # 加载消融实验数据集
    dataset_path = os.path.join(os.path.dirname(__file__), "dataset/DebugBench/DebugBench4FL_ablation.json")
    with open(dataset_path, "r", encoding="utf-8") as f:
        dataset_ablation = json.load(f)

    # 先用1条样本测试
    # dataset_ablation = dataset_ablation[:1]

    # 加载实验3中基于高阈值辩论并总结的实验结果
    exp_3_result_path = os.path.join(EXP_SAVE_DIR.replace("_4", "_3"), "DebugBench_debate_log_2.json")
    with open(exp_3_result_path, "r", encoding="utf-8") as f:
        exp_3_result = json.load(f)

    # 转换为字典，加速查找
    exp_3_result_dict = {item["id"]: item for item in exp_3_result}

    # 加载已有的程序意图总结结果
    with open(EXP_RESULT_FILE, "r", encoding="utf-8") as f:
        existing_result = json.load(f)

    # 获取已达成共识的数据id
    summarized_id_set = set()
    for item in existing_result:
        if "intentOfThisCode" in item:
            summarized_id_set.add(item["id"])

    # 记录初始观点相似度
    origin_similarity = []
    # 记录题目难度
    difficulty = [0] * 3

    dataset = []
    for item in dataset_ablation:
        # 跳过已总结的
        if item["id"] in summarized_id_set:
            print(f"✅ 数据 {item['id']} 已总结共识，跳过")
            continue

        # 只保留正反方辩手的初始观点和相似度
        dataset.append({
            "data_item": item,
            "similarity": exp_3_result_dict[item["id"]]["similarity"][:1],
            "affirmative_debater_message": exp_3_result_dict[item["id"]]["affirmative_debater_message"][:2],
            "negative_debater_message": exp_3_result_dict[item["id"]]["negative_debater_message"][:2]
        })

        # 记录初始观点相似度
        origin_similarity.append(exp_3_result_dict[item["id"]]["similarity"][0])

        # 统计题目难度分布
        if item["level"] == "easy":
            difficulty[0] += 1
        elif item["level"] == "medium":
            difficulty[1] += 1
        elif item["level"] == "hard":
            difficulty[2] += 1

    # 统计相似度
    similarity_distribution = calculate_similarity_distribution(origin_similarity)
    print(similarity_distribution)

    # 输出题目难度统计结果
    print(difficulty)

    # 启动总结
    final_result = asyncio.run(process_all_code(dataset))

    # 输出汇总
    success_count = 0
    for id, success in final_result:
        if success:
            success_count += 1
            print(f"✅ 数据 {id} 总结共识成功")
        else:
            print(f"❌ 数据 {id} 总结共识失败")
    print(f"总成功数: {success_count}/{len(final_result)}")
