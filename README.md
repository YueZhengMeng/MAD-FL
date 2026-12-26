# MAD-FL

## 项目介绍

本仓库为 QRS 2026（The 26th International Conference on Software Quality, Reliability, and Security）workshop 论文
**《MAD-FL: Grounding LLMs for Novice Program Fault Localization with Multi-Agent Debated Program Intent》** 的开源代码仓库。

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

## DebugBench4FL 更新

DebugBench4FL 于 2026 年 12 月更新，主要变化如下：

- Step 2 在清理和格式化代码后，按语言及规范化后的 `buggy_code` 去重。
- Step 3 人工复核之前的审核记录，修复了1条数据的故障行标签。该数据在 Step4 被移除，对最终数据集无影响。
- Step 5 改进了多故障版本的合并规则，根据故障行数及补丁包含关系，过滤低故障数版本。
- Step 6 对主集进行 AI 质量审核，并由人工复核疑似存在明显 bug 注入痕迹的数据。使用的 LLM 为 DeepSeek V4.1-Flash-1214。
- 最终数据集的编号统一在 Step 6 汇总时完成：保留的911条数据按顺序连续重新编号为1–911。

更新后的最终数据集 `DebugBench4FL.json` 包含911条数据。与第1版相比，删除了66条数据，无新增记录。

详细流程见 [dataset/README.md](dataset/README.md)。

复现论文实验时，建议通过 Git 还原第1版数据集；新的工作可以使用更新后的第2版 DebugBench4FL。
