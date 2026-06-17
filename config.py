import asyncio
import json
import os

EXP_METHOD_ID = 1
EXP_RESULT_FILE_SUFFIX = f"ds_v32_think"

#  实验名称
EXP_NAME = f"exp_{EXP_METHOD_ID}"

CONFIG = {
    "dataset_name": "DebugBench",
    "AffirmativeDebater": {"api_key": os.getenv("DEEPSEEK_API_KEY"),
                           "base_url": "https://api.deepseek.com/v1",
                           "model_name": "deepseek-reasoner"},
    "NegativeDebater": {"api_key": os.environ.get("DEEPINFRA_API_KEY"),
                        "base_url": "https://api.deepinfra.com/v1/openai",
                        "model_name": "openai/gpt-oss-120b"},
    "Moderator": {"api_key": os.getenv("DASHSCOPE_API_KEY"),
                  "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                  "model_name": "qwen3-235b-a22b-instruct-2507"},
    "FaultLocator": {"api_key": os.getenv("DEEPSEEK_API_KEY"),
                     "base_url": "https://api.deepseek.com/v1",
                     "model_name": "deepseek-reasoner"},
    "embedding": {"api_key": os.getenv("SILICON_API_KEY"),
                  "base_url": "https://api.siliconflow.cn/v1",
                  "model": "Qwen/Qwen3-Embedding-8B"},
    "llm_concurrency_limit": 200,
    "llm_max_retries": 3,
    "emb_concurrency_limit": 200,
    "emb_max_retries": 3,
    "process_batch_size": 200,
    "max_debate_round": 3,
    "consensus_threshold": 0.8,
    "max_moderator_retry": 3,
}

"""
{"api_key": os.getenv("DASHSCOPE_API_KEY"),
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "model_name": "qwen3-30b-a3b-instruct-2507"}
{"api_key": os.environ.get("DEEPINFRA_API_KEY"),
            "base_url": "https://api.deepinfra.com/v1/openai",
            "model_name": "openai/gpt-oss-20b"}
"meta-llama/Llama-3.3-70B-Instruct"
"meta-llama/Meta-Llama-3.1-8B-Instruct"
"""

EXP_PATH_PREFIX = "exp"

# 创建实验文件夹
EXP_SAVE_DIR = os.path.join(os.path.dirname(__file__), EXP_PATH_PREFIX, EXP_NAME)
os.makedirs(EXP_SAVE_DIR, exist_ok=True)

# 创建实验结果文件
EXP_RESULT_FILE = os.path.join(EXP_SAVE_DIR, CONFIG["dataset_name"] + f"_{EXP_RESULT_FILE_SUFFIX}.json")

# 如果EXP_RESULT_FILE不存在，则创建一个空的列表
if not os.path.exists(EXP_RESULT_FILE):
    with open(EXP_RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump([], f)

# 创建实验结果文件互斥锁，避免多个协程同时写入
EXP_RESULT_FILE_LOCK = asyncio.Lock()

# 创建LLM接口并行信号量
LLM_CONCURRENCY_SEM = asyncio.Semaphore(CONFIG["llm_concurrency_limit"])

# 创建Embedding接口并行信号量
EMB_CONCURRENCY_SEM = asyncio.Semaphore(CONFIG["emb_concurrency_limit"])
