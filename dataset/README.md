# 数据集下载

1. DebugBench  
   从 [HuggingFace DebugBench](https://huggingface.co/datasets/Rtian/DebugBench) 下载，选择 `Files and versions` 中的
   `eval.json`，保存为 `dataset/DebugBench/eval.json`。该文件是 Step 1 的原始输入。

## DebugBench 预处理过程

### 第1步，编号与去重

原始DebugBench数据集包括587道题目，以及对应的720份正确答案代码。  
作者使用GPT-4，向正确答案代码中注入bug，生成了4253份buggy code。  
bug类型包括syntax error、logic error、reference error，以及合并数个以上种类的bug构造的multiple error。

1. 根据每条数据在原数据集中的序号，赋予唯一ID(instance_id)
2. 根据题目在原数据集中的序号，赋予唯一ID(slug_id)
3. 同一题目对应的多个正确解答代码，赋予内部自增ID(solution_id)
4. 同一正确解答代码对应的多个buggy code，赋予内部自增ID(buggy_code_id)
5. 简单去重。同一语言下完全相同的 buggy code 只保留一个，去重后的4158条数据写入
   `DebugBench/DebugBench_deduplicated_step1.json`，移出的95条记录写入 `DebugBench/DebugBench_duplicated_step1.json`。

### 第2步，标注故障行号

设计了一条代码错误行号自动标注流水线：

1. 清理。去掉所有的空行和注释，以及多余的空格。
2. 格式化。针对C++/Java代码，将所有大括号风格统一为K&R风格（开括号不换行）。
3. 规范化后去重。按语言及清理、格式化后的 `buggy_code` 去重，同一键只保留一条；重复记录的 `category`、`subtype` 和
   `bug_explanation` 直接追加到保留记录。移出的85条记录写入 `DebugBench/DebugBench_duplicated_step2.json`。
4. 差异对比。基于difflib库计算从correct code到buggy code的差异行，以及从buggy code到correct code的差异行，双向验证。
5. 标注。放弃差异行数大于3的数据；单纯的插入、删除、对称替换（N-to-N）自动标注行号，非对称替换（N-to-M）等其他复杂情况需要人工审核。

Step 2 以 `DebugBench/DebugBench_deduplicated_step1.json` 为输入，按标注结果输出：

- `DebugBench/DebugBench_ok_step2.json`：自动标注结果，共2621条。
- `DebugBench/DebugBench_need_review_step2.json`：待人工审核的数据，共133条。
- `DebugBench/DebugBench_give_up_step2.json`：因差异行过多而放弃的数据，共1319条。

上述三份文件与去重移出的85条记录合计4158条。

### 第3步，人工审核

人工审核第2步中需要审核的数据。  
实现了一个故障代码行号标注结果人工审核小工具：

1. 通过方向键切换上/下一条数据
2. Editable Labels是之前自动标注的行号，人工审核如果发现错误，可以在这里直接修改
3. 切换上/下一条数据时，会自动保存修改后的labels到内存，并写入到原文件
4. 实时审核进度展示、可以根据索引跳转

审核工具读取 `DebugBench/DebugBench_need_review_step2.json`，将人工审核结果写入
`DebugBench/DebugBench_reviewed_step3.json`。133条待审核数据中，共修正15条数据的故障行号标注；另有5条数据不符合要求，被移入
`DebugBench/DebugBench_give_up_step3.json`，不再保留在审核通过的数据中。

### 第4步，只保留可编译的buggy code

由简单语法错误引发的bug通常能被编译器或集成开发环境（IDE）轻易定位并辅助修复，因此不在我们的研究范围内。  
依赖测试用例反馈的传统故障定位方法（如MBFL或SBFL），其研究范围通常也不涵盖会导致运行时崩溃的 bug。

基于以上考虑，我们选择仅保留可编译的buggy code，但并未进一步排除在运行测试用例时会导致崩溃的代码。原因如下：

1. 原始数据集的代码是LeetCode格式的Solution类，其上下文不完整，尤其是缺乏输入输出部分，因此无法实际运行测试。
2. 我们采用的是基于LLM的方法，不强烈依赖于测试用例的反馈，能够通过推理尝试定位并修复运行时错误。

具体流程如下：

1. 对于C++与Java代码，编写通用模板（导入常用的工具类/函数导入，预置链表、二叉树等数据结构定义），将Solution类插入到模板中，并保存为.cpp/.java文件。
2. 通过Python代码，批量执行命令行编译命令，并保存编译是否成功的标志，以及可能的报错信息。
3. 对于Python代码，编写通用模板（导入常用的工具类/函数导入，预置链表、二叉树等数据结构定义），将Solution类插入到模板中。
4. 在Python代码中，直接调用ast.parse函数进行语法分析，然后保存是否有语法错误的标志，以及可能的语法错误信息。
5. 在实际执行buggy code的编译检查前，我们使用数据集中的correct code测试编译检查功能的正确性。
   C++与Python的正确代码全部通过，但是Java的正确代码有15份未通过编译。
   人工检查发现，9条数据本身就是损坏的（掺入了Python语法），另有4条数据中的预置类未定义且较为复杂，2条数据导入了非标准库。
   这些失败是数据集本身的问题，而非我们的检查流程有缺陷，不需要处理。

此外，我们并未简单地移除数据集中所有类型为syntax error的buggy code。  
因为我们发现，这些能够通过编译的语法错误往往非常隐蔽和巧妙，很适合作为评测LLM能力的工具。

Step 4 读取 `DebugBench/DebugBench_ok_step2.json` 和 `DebugBench/DebugBench_reviewed_step3.json`
，合并后按上述方式检查可编译性。可编译的1180条数据写入 `DebugBench/DebugBench_compilable_step4.json`，不可编译的1569条数据写入
`DebugBench/DebugBench_not_compilable_step4.json`。

### 第5步，根据故障行的合并关系去重

Step 5 读取 `DebugBench/DebugBench_compilable_step4.json`，根据多个 buggy code 版本之间的补丁包含关系去除低故障数版本，输出主集
`DebugBench/DebugBench_merged_step5.json` 和子集 `DebugBench/DebugBench_sub_set_step5.json`。输出记录保留 `instance_id`
，不再写入 `id`。

如前文所述，一个包含多行故障的 buggy code 可能由数个 buggy code 通过类似 git merge 的方法合并得到。Step 5 以 `labels`
中不同故障行号的数量作为错误数，`subtype` 只作描述。在同一语言、题目和正确代码基准下，如果一个较低错误数版本的相对补丁被更高错误数版本精确包含，就将其移入子集；无法唯一对齐的候选保留在主集，由
Notebook 输出候选 ID 供人工判断。同组多个版本构成包含链时，只保留错误数最高的版本。移出记录的 `step5_parent_instance_id`
指向选定的父版本，同时记录父版本错误数和移出原因。

补丁包含关系只说明代码层面的组合关系，不能证明 DebugBench 的实际生成历史。人工复核后，将 `instance_id`
为3003的记录关联到父版本3238并移入子集；`instance_id` 为3059的记录保留在主集。最终主集953条，子集227条。

### 第6步，AI辅助质量审核

在 Step 5 主集 `DebugBench/DebugBench_merged_step5.json` 的基础上，对明显的 bug 注入痕迹进行两轮AI审核，两轮结果分别保存为
`DebugBench/DebugBench_ai_review_step6_1.json` 和 `DebugBench/DebugBench_ai_review_step6_2.json`。至少有一轮将
`obvious_bug_clue` 判为 `true` 或 `uncertain` 的记录会进入人工复核队列 `DebugBench/DebugBench_need_review_step6.json`
，人工复核结论保存在 `DebugBench/DebugBench_reviewed_step6.json`。

在 `dataset/` 目录下设置 DeepSeek API Key，依次执行两轮审核、人工复核和结果汇总：

```powershell
$env:DEEPSEEK_API_KEY = "你的 DeepSeek API Key"
python Step_6_ai_quality_review.py --output DebugBench/DebugBench_ai_review_step6_1.json
python Step_6_ai_quality_review.py --output DebugBench/DebugBench_ai_review_step6_2.json
python Step_6_review_tool.py
python Step_6_post_review.py
```

审核结束后，仅将人工确认 `obvious_bug_clue` 为 `true` 的42条记录移入 `DebugBench/DebugBench_removed_step6.json`
，其余911条保留在最终数据集 `DebugBench/DebugBench4FL.json` 中。汇总时按保留记录的顺序连续编号为1–911，写入每条记录的 `id`
；移出记录不编号。

### 消融实验数据集

`DebugBench/DebugBench4FL_ablation.json` 是第1版时期留下的消融实验快照，共204条，由 `ana_result.ipynb` 按实验三的辩论日志从当时的
`DebugBench/DebugBench4FL.json` 中筛选生成。本次更新没有改动该文件，它仍沿用第1版的 `id`，不能与第2版的
`DebugBench/DebugBench4FL.json` 按 `id` 对应或合并。复现时应使用配套的第1版主数据集和实验日志。
