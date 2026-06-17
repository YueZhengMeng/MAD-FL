import asyncio

from openai import AsyncOpenAI

from config import CONFIG, EMB_CONCURRENCY_SEM
from utils import cosine_similarity

# 为了简单，先这样设计
# 目前该文件只会在debate.py中import一次，即只初始化一次
# 后面改成通过专用的 配置与全局变量class 进行统一初始化
# 初始化client
client = AsyncOpenAI(
    api_key=CONFIG["embedding"]["api_key"],
    base_url=CONFIG["embedding"]["base_url"],
)


async def openai_embedding_async(texts: list[str]):
    """
    :param texts: 一组文本
    :return: 每一条文本的embedding
    """
    global client
    # 重试次数
    retries = 0
    while retries < CONFIG["emb_max_retries"]:
        try:
            # 限制并发数
            async with EMB_CONCURRENCY_SEM:
                # print("当前剩余emb信号量", EMB_CONCURRENCY_SEM._value)
                # 调用模型
                completion = await client.embeddings.create(
                    model=CONFIG["embedding"]["model"],
                    input=texts,
                    # 虽然Qwen3 Embedding可以动态设置输出维度
                    # 但最好是用默认的
                    # dimensions=4096,
                    encoding_format="float"
                )
            # 返回形状为(len(texts), dimensions)的二维列表
            return [data.embedding for data in completion.data]

        except Exception as e:
            print(f"Attempt {retries + 1} failed: {e}")
            retries += 1
            if retries >= CONFIG["emb_max_retries"]:
                # 达到最大重试次数后，抛出异常
                # 这种情况下，肯定是网络出现了严重故障，实验无法继续进行
                raise Exception("Embedding 请求失败，已达到最大重试次数")

    # 理论上不会执行到这里，因为循环要么成功返回，要么在最后一次重试失败后抛出异常
    # 为了代码完整性或如果逻辑改变，保留占位
    return None


if __name__ == '__main__':
    text1 = "Hello, world!"
    text2 = "你好，世界！"
    embedding = asyncio.run(openai_embedding_async([text1, text2]))
    print(embedding)
    # 计算余弦相似度
    similarity = cosine_similarity(embedding[0], embedding[1])
    print(similarity)
