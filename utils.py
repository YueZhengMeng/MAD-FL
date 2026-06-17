import json
import re

import numpy as np


def repair_json(json_string: str) -> str:
    """
    尝试修复常见的JSON格式错误。
    """
    # 1. 移除最外层的Markdown代码块标记
    json_string = re.sub(r'^```json\s*\n|```$', '', json_string, flags=re.MULTILINE).strip()

    # 2. 修复结尾多余的逗号 (trailing comma)
    # 例如：{"key": "value",} -> {"key": "value"}
    # 正则表达式寻找一个逗号，其后可以是任意空白符，然后紧跟着一个 '}' 或 ']'
    json_string = re.sub(r',\s*([}\]])', r'\1', json_string)

    # 3. 尝试闭合未完成的JSON对象
    # 如果字符串以 '{' 开头但没有以 '}' 结尾，则添加 '}'
    if json_string.startswith('{') and not json_string.endswith('}'):
        json_string += '}'
    # 如果字符串以 '[' 开头但没有以 ']' 结尾，则添加 ']'
    if json_string.startswith('[') and not json_string.endswith(']'):
        json_string += ']'

    # 4. (可选) 转换 Pythonic bool/None 为 JSON bool/null
    #    使用单词边界 \b 避免错误替换 (e.g., "NoneType" 中的 "None")
    json_string = re.sub(r'\bTrue\b', 'true', json_string)
    json_string = re.sub(r'\bFalse\b', 'false', json_string)
    json_string = re.sub(r'\bNone\b', 'null', json_string)

    # 5. 修复字符串中未转义的换行符（这是一个比较激进的修复，可能不适用于所有情况）
    # 这里我们只处理一种简单情况：将JSON结构外的换行符移除
    # 一个更复杂的修复可能需要更智能的解析
    # 此处暂时省略，因为它风险较高，容易破坏合法换行。
    # 简单的修复可以像这样，但要小心：
    # repaired_string = re.sub(r'(?<!\\)\n', '', repaired_string)

    return json_string.strip()  # 最终清理


def extract_and_parse_json(text):
    """
    从字符串中提取并解析所有 JSON 格式的数据，使用 json.JSONDecoder().raw_decode() 以提高稳健性。

    参数:
        text (str): 可能包含 JSON 数据的字符串

    返回:
        list or dict or None: 如果找到多个JSON，返回序列化后最长的那个；
                              如果只找到一个，返回该JSON对象；
                              如果没有找到，返回 None。
    """
    json_objects = []
    pos = 0
    decoder = json.JSONDecoder()

    while pos < len(text):
        # 跳过当前位置之前的非JSON字符（主要是空格，raw_decode本身会处理JSON前的空格）
        # 找到下一个可能的JSON起始符 '{' 或 '['
        current_search_pos = pos
        start_char_found_at = -1
        while current_search_pos < len(text):
            char = text[current_search_pos]
            if char.isspace():  # 跳过空格
                current_search_pos += 1
                continue
            if char in '{[':  # 找到了可能的JSON起始符
                start_char_found_at = current_search_pos
                break
            # 如果不是空格也不是起始符，说明这里不是JSON的开始，从下一个字符继续主循环的扫描
            current_search_pos += 1  # 确保 pos 至少前进1
            break  # 跳出内部while，让外部while用新的pos（如果被修改）

        if start_char_found_at == -1:  # 没有更多JSON起始符了
            break

        pos = start_char_found_at  # 更新主扫描位置到找到的起始符

        try:
            # 从当前位置开始尝试解码
            # text[pos:] 会创建一个子字符串，raw_decode 从这个子字符串的开头解析
            json_obj, end_offset = decoder.raw_decode(text[pos:])
            json_objects.append(json_obj)
            # 更新 pos 到已解析JSON对象的末尾之后
            pos += end_offset
        except json.JSONDecodeError:
            # 如果在 pos 位置无法解码出JSON，说明这里的 '{' 或 '[' 不是一个有效JSON的开始
            # (或者JSON本身是坏的)。将 pos 向前移动一位，然后继续搜索。
            pos += 1

    if not json_objects:
        return None
    elif len(json_objects) == 1:
        return json_objects[0]
    else:
        # 返回序列化为字符串后最长的那个JSON对象
        # 使用 ensure_ascii=False 以正确处理中文字符的长度
        try:
            longest_json = max(json_objects, key=lambda x: len(json.dumps(x, ensure_ascii=False)))
            return longest_json
        except TypeError:  # 万一json_objects为空或包含非序列化内容（理论上不应发生）
            return None


def match_json(text: str, keys: list[str] = None):
    """
    从字符串中匹配出json格式的数据。
    如果匹配失败，并尝试修复后进行解析。
    同时，根据keys进行过滤。
    """

    # 使用正则表达式，匹配```json```包裹的json块
    # 使用findall直接获取所有代码块
    json_blocks = re.findall(
        r'```json\s*(.*?)\s*```',  # 更简洁的正则表达式
        text,
        re.DOTALL | re.MULTILINE  # 同时支持跨行和跨段落匹配
    )
    # deepseek-r1-0528有时候会不把json数据放进```json```块中
    # 这种情况下，直接使用text进行解析
    if json_blocks is None or len(json_blocks) == 0:
        json_blocks = [text]
    # 匹配成功的结果可能有多个，通过keys过滤
    for json_block in json_blocks:
        if keys is not None:
            if not all(key in json_block for key in keys):
                continue
        try:
            # 解析并提取json数据
            return extract_and_parse_json(json_block)
        except json.JSONDecodeError as e:
            # 如果匹配失败，尝试修复并重新匹配
            repaired_json_block = repair_json(json_block)
            try:
                return extract_and_parse_json(repaired_json_block)
            except json.JSONDecodeError as e_repaired:
                # 如果修复后匹配失败，打印错误信息并返回None
                print(f"Repaired JSON parsing also failed: {e_repaired}")
    return None


def cosine_similarity(vector1, vector2):
    """
    计算两个向量的余弦相似度。
    """
    # 转换为numpy格式计算更快
    vector1, vector2 = np.array(vector1), np.array(vector2)
    norm1 = np.linalg.norm(vector1)
    norm2 = np.linalg.norm(vector2)
    return np.dot(vector1, vector2) / (norm1 * norm2)


def add_line_number(code_string):
    # 初始化行号计数器
    current_line_number = 1
    # 初始化带行号的代码列表
    lines_with_numbers = []

    # 遍历输入字符串中的每一行，添加行号并存入列表
    for line in code_string.splitlines():
        lines_with_numbers.append(f"{current_line_number} {line}")
        current_line_number += 1

    # 将带行号的各行合并为一个字符串并返回
    return '\n'.join(lines_with_numbers)


def calculate_topn_for_multiple_labels(fault_location_list, labels):
    """
    计算每个真实故障行在预测列表中的Top-N排名。
    :param fault_location_list: 一个按可疑度排序的预测故障位置列表，
                                 每个元素是包含 "lineNumber" 的字典。
    :param labels: 一个包含真实故障行号的列表 (e.g., [15, 28])。
    :return: 一个列表，包含 labels 中每个故障行对应的 Top-N 值。如果未找到，则为默认值（如999）。
    """
    # 1. 初始化结果列表，长度与labels相同，默认值为999（表示未找到）
    topN_results = [999] * len(labels)

    # 2. 遍历每一个真实的故障行 (label) 及其在labels列表中的索引
    for label_index, true_fault_line in enumerate(labels):

        # 3. 对于每一个真实故障行, 遍历整个预测排名列表来寻找它的位置
        for rank_index, fault_location in enumerate(fault_location_list):

            # 跳过无效的预测数据
            if "lineNumber" not in fault_location or "reason" not in fault_location:
                continue

            # 确保行号是整数类型以便比较
            try:
                predicted_line = int(fault_location["lineNumber"])
            except (ValueError, TypeError):
                # 如果转换失败（例如lineNumber是None或非数字字符串），跳过这个预测
                continue

            # 4. 如果在预测列表中找到了当前的真实故障行
            if predicted_line == true_fault_line:
                # 记录其排名 (1-based)，并更新结果列表中对应位置的值
                topN_results[label_index] = rank_index + 1

                # 5. 已经找到了这个label的排名，无需再继续遍历预测列表
                #    跳出内层循环，开始为下一个label寻找排名
                break

    return topN_results
