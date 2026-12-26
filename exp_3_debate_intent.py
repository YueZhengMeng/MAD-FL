import asyncio
import json
import os

from agents import AffirmativeDebater, NegativeDebater, Moderator
from config import CONFIG, EXP_SAVE_DIR, EXP_RESULT_FILE, EXP_RESULT_FILE_LOCK
from embedding_api_async import openai_embedding_async
from utils import match_json, cosine_similarity


async def judge_consensus(a_content, n_content, threshold):
    """
    计算两个文本的相似度，并判断是否达到阈值。
    """
    # 获取意图
    a_intent = match_json(a_content, ["intentOfThisCode"])
    n_intent = match_json(n_content, ["intentOfThisCode"])
    # 如果json解析失败或关键字段不存在，则无法判断共识
    if a_intent is None or n_intent is None:
        return False, None, None
    if "intentOfThisCode" not in a_intent or "intentOfThisCode" not in n_intent:
        return False, None, None  # 返回 None 表示相似度无法计算
    # 获取正反双方对原代码意图的推测
    a_intent = a_intent["intentOfThisCode"]
    n_intent = n_intent["intentOfThisCode"]
    # 计算意图的相似度
    embeddings = await openai_embedding_async([a_intent, n_intent])
    similarity = cosine_similarity(embeddings[0], embeddings[1])
    # 判断相似度是否达到阈值，并返回
    return similarity >= threshold, similarity, embeddings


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


async def debate(data_item):
    id = data_item["id"]
    print(f"⏳ 开始处理数据 {id}")

    # 初始化日志
    log = {"id": id, "is_consensus": False, "similarity": []}

    # 初始化多智能体
    affirmative_debater = AffirmativeDebater("AffirmativeDebater", CONFIG["AffirmativeDebater"]["api_key"],
                                             CONFIG["AffirmativeDebater"]["base_url"],
                                             CONFIG["AffirmativeDebater"]["model_name"])
    negative_debater = NegativeDebater("NegativeDebater", CONFIG["NegativeDebater"]["api_key"],
                                       CONFIG["NegativeDebater"]["base_url"],
                                       CONFIG["NegativeDebater"]["model_name"])
    moderator = Moderator("Moderator", CONFIG["Moderator"]["api_key"], CONFIG["Moderator"]["base_url"],
                          CONFIG["Moderator"]["model_name"])

    # 如果正反双方都有可复用的观点，则直接使用
    affirmative_history = data_item["affirmative_history"]
    negative_history = data_item["negative_history"]
    if affirmative_history is not None and negative_history is not None:
        affirmative_debater_message = affirmative_history
        affirmative_debater_content = affirmative_debater_message[-1]["content"]
        negative_debater_message = negative_history
        negative_debater_content = negative_debater_message[-1]["content"]
        print(f"✅ 数据 {id} 初步观点可复用历史记录")
    # 否则，重新生成
    else:
        # 正反方辩手先各自生成观点，并保存日志
        # 创建协程任务
        task1 = affirmative_debater.intention_inference(data_item)
        task2 = negative_debater.intention_inference(data_item)
        # 并发执行
        intention_inference_results = await asyncio.gather(task1, task2)
        # intention_inference_results 结构是 [(content1, message1), (content2, message2)]
        (affirmative_debater_content, affirmative_debater_message), \
            (negative_debater_content, negative_debater_message) = intention_inference_results
        print(f"✅ 数据 {id} 初步观点生成完成")

    # 先判断正反双方最初的观点是否已经达成共识
    is_consensus, similarity, embeddings = await judge_consensus(affirmative_debater_content, negative_debater_content,
                                                                 CONFIG["consensus_threshold"])

    # 如果相似度无法计算，说明模型输出内容出现无法修复的严重问题，放弃
    if similarity is None:
        print(f"❌ 数据 {id} 模型观点相似度无法计算，模型输出内容出现无法修复的严重问题，放弃")
        return id, False

    # 保存程序意图的向量
    affirmative_debater_message[-1]["embedding"] = [__builtins__.round(x, 4) for x in embeddings[0]]
    negative_debater_message[-1]["embedding"] = [__builtins__.round(x, 4) for x in embeddings[1]]
    # 保存正反双方初始观点到日志
    log["affirmative_debater_message"] = affirmative_debater_message
    log["negative_debater_message"] = negative_debater_message
    # 记录相似度
    log["similarity"].append(__builtins__.round(similarity, 4))

    # 辩论轮数
    round = 1

    # 如果已经达成共识，则直接跳过辩论
    if is_consensus:
        print(f"✅ 数据 {id} 初步观点直接达成共识，跳过辩论")
        log["is_consensus"] = True
        # 通过特殊赋值跳过循环
        round = 0

    # 开始辩论
    while round <= CONFIG["max_debate_round"]:
        # 如果直接达成共识，则直接跳过辩论
        if round == 0:
            break

        print(f"⏳ 数据 {id} 第 {round} 轮辩论开始")
        # 反方开始反驳
        negative_debater_content, negative_debater_message = await negative_debater.rebuttal(negative_debater_message,
                                                                                             affirmative_debater_content,
                                                                                             round)
        # 正方开始回应反驳
        affirmative_debater_content, affirmative_debater_message = await affirmative_debater.counter_rebuttal(
            affirmative_debater_message, negative_debater_content, round)

        # 判断正反双方每轮辩论后的观点是否已经达成共识
        is_consensus, similarity, embeddings = await judge_consensus(affirmative_debater_content,
                                                                     negative_debater_content,
                                                                     CONFIG["consensus_threshold"])
        # 如果相似度无法计算，说明模型输出内容出现无法修复的严重问题，放弃
        if similarity is None:
            print(f"❌ 数据 {id} 第 {round} 轮辩论结束，模型观点相似度无法计算，模型输出内容出现无法修复的严重问题，放弃")
            return id, False

        # 保存程序意图的向量
        affirmative_debater_message[-1]["embedding"] = [__builtins__.round(x, 4) for x in embeddings[0]]
        negative_debater_message[-1]["embedding"] = [__builtins__.round(x, 4) for x in embeddings[1]]
        # 保存正反双方辩论记录到日志
        log["negative_debater_message"] = negative_debater_message
        log["affirmative_debater_message"] = affirmative_debater_message
        # 记录相似度
        log["similarity"].append(__builtins__.round(similarity, 4))

        # 如果已经达成共识
        if is_consensus:
            print(f"✅ 数据 {id} 第 {round} 轮辩论结束，观点达成共识")
            log["is_consensus"] = True
            # 跳出循环
            break
        # 下一轮辩论
        print(f"⏳ 数据 {id} 第 {round} 轮辩论结束，尚未达成共识，继续进行下一轮")
        round += 1

    # 主持人总结
    moderator_retry = 1
    # 因为llm生成json格式时，未必100%成功生成，所以需要重试
    while moderator_retry <= CONFIG["max_moderator_retry"]:
        print(f"⏳ 数据 {id} 总结开始，当前是第 {moderator_retry} 次尝试")
        moderator_retry += 1
        moderator_content, moderator_message = await moderator.summarize(data_item, affirmative_debater_content,
                                                                         negative_debater_content, round,
                                                                         is_consensus)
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
        fairness, m_embedding = await get_fairness(embeddings[0], embeddings[1], consensus)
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
        print(f"✅ 数据 {id} 总结结束，对话历史记录与最终共识已保存")
        return id, True

    # 共识生成失败
    print(f"❌ 数据 {id} 总结结束，最终共识生成失败")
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
            tasks.append(debate(item))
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

    # 加载已有的程序意图辩论结果
    with open(EXP_RESULT_FILE, "r", encoding="utf-8") as f:
        existing_result = json.load(f)

    # 获取已达成共识的数据id
    consensus_id_set = set()
    for item in existing_result:
        if "intentOfThisCode" in item:
            consensus_id_set.add(item["id"])

    # 加载正反双方模型在实验2中的程序意图推断结果
    # 之后直接复用，确保控制变量最小化

    # 配置一：弱辩手强主持人
    affirmative_exp_2_result_path = os.path.join(EXP_SAVE_DIR.replace("_3", "_2"),
                                                 "DebugBench_intent_gpt_oss_120b.json")
    negative_exp_2_result_path = os.path.join(EXP_SAVE_DIR.replace("_3", "_2"), "DebugBench_intent_qwen3_235b.json")
    # 配置二：强辩手弱主持人
    # affirmative_exp_2_result_path = os.path.join(EXP_SAVE_DIR.replace("_3", "_2"), "DebugBench_intent_ds_v32_think.json")
    # negative_exp_2_result_path = os.path.join(EXP_SAVE_DIR.replace("_3", "_2"), "DebugBench_intent_gpt_oss_120b.json")

    # 初始化
    affirmative_exp_2_results = []
    negative_exp_2_results = []
    # 确认文件存在后加载
    if os.path.exists(affirmative_exp_2_result_path):
        with open(affirmative_exp_2_result_path, "r", encoding="utf-8") as f:
            affirmative_exp_2_results = json.load(f)
    if os.path.exists(negative_exp_2_result_path):
        with open(negative_exp_2_result_path, "r", encoding="utf-8") as f:
            negative_exp_2_results = json.load(f)

    # 转换为字典，加速查找
    affirmative_exp_2_results_dict = {item["id"]: item for item in affirmative_exp_2_results}
    negative_exp_2_results_dict = {item["id"]: item for item in negative_exp_2_results}

    # 过滤，只保留未达成共识的数据
    dataset = []
    for item in dataset_all:
        if item['id'] not in consensus_id_set:
            # 在affirmative_exp_2_results_dict中找到id相同的历史记录
            affirmative_exp_2_history = None
            if item['id'] in affirmative_exp_2_results_dict:
                affirmative_exp_2_history = affirmative_exp_2_results_dict[item['id']]["debater_message"]
            # 在negative_exp_2_results_dict中找到id相同历史记录
            negative_exp_2_history = None
            if item['id'] in negative_exp_2_results_dict:
                negative_exp_2_history = negative_exp_2_results_dict[item['id']]["debater_message"]
            # 添加历史记录
            item["affirmative_history"] = affirmative_exp_2_history
            item["negative_history"] = negative_exp_2_history
            # 加入到待辩论数据集
            dataset.append(item)
        else:
            print(f"✅ 数据 {item['id']} 已生成共识，跳过")

    # 启动辩论
    final_result = asyncio.run(process_all_code(dataset))

    # 输出汇总
    success_count = 0
    for id, success in final_result:
        if success:
            success_count += 1
            print(f"✅ 数据 {id} 生成共识成功")
        else:
            print(f"❌ 数据 {id} 生成共识失败")
    print(f"总成功数: {success_count}/{len(final_result)}")
