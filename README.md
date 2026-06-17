# MAD-FL

## 项目介绍

本仓库为 QRS26 论文 **《MAD-FL: Grounding LLMs for Novice Program Fault Localization with Multi-Agent Debated Program
Intent》** 的开源代码仓库。

## 项目结构

- `dataset/` — DebugBench4FL 数据集的筛选、标注全流程
- `exp/` — 实验日志与原始数据
- `paper/` — 论文全文

- `agents.py` — 各智能体的 Prompt 与代码实现
- `ana_result.ipynb` — 实验结果分析
- `config.py` — 配置文件与全局变量
- `embedding_api_async.py` — Embedding 模型接口
- `exp_1_directly_fault_locate.py` — Baseline：直接使用 LLM 进行故障定位
- `exp_2_infer_intent.py` — 单智能体推理程序意图（用作实验三的初始意图，也用于消融实验）
- `exp_3_debate_intent.py` — 多智能体辩论生成程序意图
- `exp_4_directly_summary.py` — 消融实验：跳过辩论，直接总结初始观点
- `exp_23_fault_locate_with_intent.py` — 使用程序意图引导 LLM 进行故障定位
- `llm_api_async.py` — LLM 接口
- `utils.py` — 工具函数

## 详细说明

更详尽的细节请参阅各子文件夹下的 `README.md` 文件。