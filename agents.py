from openai import AsyncOpenAI

from llm_api_async import openai_complete_async


class BaseAgent:
    def __init__(self, agent_name, api_key, base_url, model_name):
        self.agent_name = agent_name
        self.api_key = api_key
        self.base_url = base_url
        self.model_name = model_name
        self.prompt = {}
        # 调用LLM的API客户端
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
        )


class BaseDebater(BaseAgent):
    def __init__(self, agent_name, api_key, base_url, model_name):
        super().__init__(agent_name, api_key, base_url, model_name)
        self.prompt["intention_inference"] = """
You are an experienced code reviewer. Now, you are analyzing a piece of code from a programming practice platform, which is known to contain errors.
Your task is to determine the original, intended purpose of this code, ignoring the bugs.

---Problem Description---
<|>Problem Description Here<|>

---Example Test Cases---
<|>Example Test Cases Here<|>

---Constraints---
<|>Constraints Here<|>

---Buggy Code---
<|>Buggy Code Here<|>

You should return the result in JSON format. It consists of a JSON object with two fields:
```json
{
    "intentOfThisCode": "(describing the intended purpose of the program)",
    "evidences": "(evidence of your inference, citing relevant code lines or external references)"
}
```
"""

    async def intention_inference(self, data_item):
        messages = [
            {
                "role": "user",
                "content": self.prompt["intention_inference"]
                .replace("<|>Problem Description Here<|>", data_item["question"])
                .replace("<|>Example Test Cases Here<|>", "\n".join(data_item["examples"]))
                .replace("<|>Constraints Here<|>", data_item["constraints"])
                .replace("<|>Buggy Code Here<|>", data_item["buggy_code"])
                .strip()
            }
        ]
        messages = await openai_complete_async(messages, self.client, self.model_name)
        content = messages[-1]["content"]
        return content, messages


class NegativeDebater(BaseDebater):
    def __init__(self, agent_name, api_key, base_url, model_name):
        super().__init__(agent_name, api_key, base_url, model_name)
        self.prompt["negative_debater_start"] = """
Now, You are the NegativeDebater in a debate about the true intended purpose of a piece of buggy code. It is now round <|>round<|> of the debate.
Below is the AffirmativeDebater's judgment.
Compare it with yours and identify the key differences.
You may either incorporate the merits of their viewpoint or refute it.
Remember, the ultimate goal is to collaboratively determine the most accurate intent of the code, not to simply win the argument.

---AffirmativeDebater's Argument---
<|>AffirmativeDebater Content Here<|>

You should return in JSON format. It consists of a JSON object with three fields:
```json
{
    "refutation": "(Your refutation of the AffirmativeDebater's judgment, if necessary)",
    "intentOfThisCode": "(refined description of the program's purpose, incorporating updates if applicable)",
    "evidences": "(evidence of your inference, citing relevant code lines or external references)"
}
```
"""

        self.prompt["negative_debater_continue"] = """
You are still the NegativeDebater in a debate about the true intended purpose of a piece of buggy code. It is now round <|>round<|> of the debate.
The AffirmativeDebater may have adjusted their judgment, but it is still inconsistent with yours. They have also responded to your rebuttal.
Continue to compare their judgment with yours and identify the key differences.
You may either incorporate the merits of their viewpoint or continue to refute it.
Remember, the ultimate goal is to collaboratively determine the most accurate intent of the code, not to simply win the argument.

---AffirmativeDebater's Argument---
<|>AffirmativeDebater Content Here<|>

You should return in JSON format. It consists of a JSON object with three fields:
```json
{
    "refutation": "(Your refutation of the AffirmativeDebater's judgment, if necessary)",
    "intentOfThisCode": "(refined description of the program's purpose, incorporating updates if applicable)",
    "evidences": "(evidence of your inference, citing relevant code lines or external references)"
}
```
"""

    async def rebuttal(self, negative_debater_history, affirmative_debater_content, round):
        if round == 1:
            negative_debater_history.append(
                {
                    "role": "user",
                    "content": self.prompt["negative_debater_start"]
                    .replace("<|>AffirmativeDebater Content Here<|>", affirmative_debater_content)
                    .replace("<|>round<|>", str(round))
                    .strip()
                }
            )
        else:
            negative_debater_history.append(
                {
                    "role": "user",
                    "content": self.prompt["negative_debater_continue"]
                    .replace("<|>AffirmativeDebater Content Here<|>", affirmative_debater_content)
                    .replace("<|>round<|>", str(round))
                    .strip()
                }
            )

        negative_debater_history = await openai_complete_async(negative_debater_history, self.client, self.model_name)
        content = negative_debater_history[-1]["content"]
        return content, negative_debater_history


class AffirmativeDebater(BaseDebater):
    def __init__(self, agent_name, api_key, base_url, model_name):
        super().__init__(agent_name, api_key, base_url, model_name)
        self.prompt["affirmative_debater_start"] = """
Now, You are the AffirmativeDebater in a debate about the true intended purpose of a piece of buggy code. It is now round <|>round<|> of the debate.
The NegativeDebater disagreed with your judgment and refuted it, presenting their own in the process.
Compare their judgment with yours and identify the key differences.
You may either incorporate the merits of their viewpoint, or respond to the refutation.
Remember, the ultimate goal is to collaboratively determine the most accurate intent of the code, not to simply win the argument.

---NegativeDebater's Argument---
<|>NegativeDebater Content Here<|>

You should return in JSON format. It consists of a JSON object with three fields:
```json
{
    "response": "(Your response to the NegativeDebater's refutation, if necessary)",
    "intentOfThisCode": "(refined description of the program's purpose, incorporating updates if applicable)",
    "evidences": "(evidence of your inference, citing relevant code lines or external references)"
}
```
"""

        self.prompt["affirmative_debater_continue"] = """
You are still the AffirmativeDebater in a debate about the true intended purpose of a piece of buggy code. It is now round <|>round<|> of the debate.
The NegativeDebater may have adjusted their judgment, but it is still disagree with yours. They have now presented a new refutation of your latest argument.
Continue to compare their judgment with yours and identify the key differences.
You may either incorporate the merits of their viewpoint, or continue respond to the refutation.
Remember, the ultimate goal is to collaboratively determine the most accurate intent of the code, not to simply win the argument.

---NegativeDebater's Argument---
<|>NegativeDebater Content Here<|>

You should return in JSON format. It consists of a JSON object with three fields:
```json
{
    "response": "(Your response to the NegativeDebater's refutation, if necessary)",
    "intentOfThisCode": "(refined description of the program's purpose, incorporating updates if applicable)",
    "evidences": "(evidence of your inference, citing relevant code lines or external references)"
}
```
"""

    async def counter_rebuttal(self, affirmative_debater_history, negative_debater_content, round):
        if round == 1:
            affirmative_debater_history.append(
                {
                    "role": "user",
                    "content": self.prompt["affirmative_debater_start"]
                    .replace("<|>NegativeDebater Content Here<|>", negative_debater_content)
                    .replace("<|>round<|>", str(round))
                    .strip()
                }
            )
        else:
            affirmative_debater_history.append(
                {
                    "role": "user",
                    "content": self.prompt["affirmative_debater_continue"]
                    .replace("<|>NegativeDebater Content Here<|>", negative_debater_content)
                    .replace("<|>round<|>", str(round))
                    .strip()
                }
            )
        affirmative_debater_history = await openai_complete_async(affirmative_debater_history, self.client,
                                                                  self.model_name)
        content = affirmative_debater_history[-1]["content"]
        return content, affirmative_debater_history


class Moderator(BaseAgent):
    def __init__(self, agent_name, api_key, base_url, model_name):
        super().__init__(agent_name, api_key, base_url, model_name)
        self.prompt["moderator"] = """
You are an experienced code reviewer. Now, you are the Moderator in a debate about the true intended purpose of a piece of buggy code.
Following is a piece of code from a programming practice platform, which is known to contain errors.

---Problem Description---
<|>Problem Description Here<|>

---Example Test Cases---
<|>Example Test Cases Here<|>

---Constraints---
<|>Constraints Here<|>

---Buggy Code---
<|>Buggy Code Here<|>

<|>Scene Prompt Here<|>

---AffirmativeDebater's Argument---
<|>AffirmativeDebater Content Here<|>

---NegativeDebater's Argument---
<|>NegativeDebater Content Here<|>

Your task is to impartially review the judgments and evidences from both sides and summarize the most accurate final conclusion about the buggy code's intended purpose.
Remember, do not introduce your own opinions.

You only need to return the intent of the code in JSON format.
```json
{
    "intentOfThisCode": "(synthesized description of the intended purpose of the program)"
}
```
"""

        self.prompt["scene_prompt_1"] = """
Previously, the AffirmativeDebater and the NegativeDebater have presented their initial arguments.
Their initial viewpoints have directly reached a consensus.
Below are their final judgments and evidences regarding the intended purpose of this buggy code.
"""

        self.prompt["scene_prompt_2"] = """
Previously, the AffirmativeDebater and the NegativeDebater have engaged in <|>round<|> rounds of debate.
They have reviewed and considered each other's points, <|>Consensus Prompt Here<|>
Below are their final judgments and evidences regarding the intended purpose of this buggy code.
"""

    async def summarize(self, data_item, affirmative_debater_content, negative_debater_content, round, is_consensus):
        # 先插入必要信息
        user_prompt = (self.prompt["moderator"]
                       .replace("<|>Problem Description Here<|>", data_item["question"])
                       .replace("<|>Example Test Cases Here<|>", "\n".join(data_item["examples"]))
                       .replace("<|>Constraints Here<|>", data_item["constraints"])
                       .replace("<|>Buggy Code Here<|>", data_item["buggy_code"])
                       .replace("<|>AffirmativeDebater Content Here<|>", affirmative_debater_content)
                       .replace("<|>NegativeDebater Content Here<|>", negative_debater_content)
                       .strip())

        # 如果直接达成共识
        if round == 0:
            # 插入场景提示
            user_prompt = user_prompt.replace("<|>Scene Prompt Here<|>", self.prompt["scene_prompt_1"].strip())
        else:
            # 如果经过辩论后达成共识
            if is_consensus:
                consensus_prompt = "and ultimately reached a consensus."
            # 如果经过辩论后仍未达成共识
            else:
                consensus_prompt = "but ultimately failed to reach a consensus."

            # 插入辩论相关信息
            scene_prompt = self.prompt["scene_prompt_2"].replace(
                "<|>round<|>", str(round)).replace("<|>Consensus Prompt Here<|>", consensus_prompt.strip())
            # 插入场景提示
            user_prompt = user_prompt.replace("<|>Scene Prompt Here<|>", scene_prompt.strip())

        # 创建对话
        moderator_history = [
            {"role": "user", "content": user_prompt.strip()}
        ]
        moderator_history = await openai_complete_async(moderator_history, self.client, self.model_name)
        moderator_content = moderator_history[-1]["content"]
        return moderator_content, moderator_history


class BaseFaultLocator(BaseAgent):
    def __init__(self, agent_name, api_key, base_url, model_name):
        super().__init__(agent_name, api_key, base_url, model_name)
        self.prompt["fault_locator"] = """
You are a skilled AI engineer and algorithm teacher who excels in locating novice program bugs accurately.
Now a student has written a program with bugs that fails to pass all the test cases for the problem.
Please identify all potential bugs in the provided code and specify the line number where it occurs.

You need to perform two steps for this task:
1. Identify ten lines in the following code that may contain hidden bug.
2. Rank these lines in descending order of the likelihood of causing the bug.

---Problem Description---
<|>Problem Description Here<|>

---Example Test Cases---
<|>Example Test Cases Here<|>

---Constraints---
<|>Constraints Here<|>

---Buggy Code With Line Number---
<|>Buggy Code With Line Number Here<|>

You should return the results in JSON format which is parseable by json.loads().
Consisting of an array containing ten JSON objects as shown in this example:
```json
[
    {
        "lineNumber": "(indicating the line number of the suspicious code)",
        "reason": (explaining why this location is identified as potentially faulty)
    },
    // more objects
]
```
Note: The codes in the array should be listed in descending order of bug suspicion.
"""

    async def fault_locate(self, data_item, buggy_code_with_line_number):
        fault_locator_history = [
            {
                "role": "user",
                "content": self.prompt["fault_locator"]
                .replace("<|>Problem Description Here<|>", data_item["question"])
                .replace("<|>Example Test Cases Here<|>", "\n".join(data_item["examples"]))
                .replace("<|>Constraints Here<|>", data_item["constraints"])
                .replace("<|>Buggy Code With Line Number Here<|>", buggy_code_with_line_number)
                .strip()
            }
        ]
        fault_locator_history = await openai_complete_async(fault_locator_history, self.client, self.model_name)
        if fault_locator_history is None:
            return None, None
        fault_locator_content = fault_locator_history[-1]["content"]
        return fault_locator_content, fault_locator_history


class FaultLocatorWithIntent(BaseFaultLocator):
    def __init__(self, agent_name, api_key, base_url, model_name):
        super().__init__(agent_name, api_key, base_url, model_name)
        self.prompt["fault_locator_with_intent"] = """
You are a skilled AI engineer and algorithm teacher who excels in locating novice program bugs accurately.
Now a student has written a program with bugs that fails to pass all the test cases for the problem.
Please identify all potential bugs in the provided code and specify the line number where it occurs.
The intended purpose of the code is provided for your reference.

You need to perform three steps for this task:
1. Thoroughly understand the intended use of the code.
2. Identify ten lines in the following code that may contain hidden bug.
3. Rank these lines in descending order of the likelihood of causing the bug.

---Problem Description---
<|>Problem Description Here<|>

---Example Test Cases---
<|>Example Test Cases Here<|>

---Constraints---
<|>Constraints Here<|>

---Intent Of Buggy Code---
<|>Intent Of Buggy Code Here<|>

---Buggy Code With Line Number---
<|>Buggy Code With Line Number Here<|>

You should return the results in JSON format which is parseable by json.loads().
Consisting of an array containing ten JSON objects as shown in this example:
```json
[
    {
        "lineNumber": "(indicating the line number of the suspicious code)",
        "reason": (explaining why this location is identified as potentially faulty)
    },
    // more objects
]
```
Note: The codes in the array should be listed in descending order of bug suspicion.
"""

    async def fault_locate_with_intent(self, data_item, buggy_code_with_line_number, intent_of_buggy_code):
        fault_locator_history = [
            {
                "role": "user",
                "content": self.prompt["fault_locator_with_intent"]
                .replace("<|>Problem Description Here<|>", data_item["question"])
                .replace("<|>Example Test Cases Here<|>", "\n".join(data_item["examples"]))
                .replace("<|>Constraints Here<|>", data_item["constraints"])
                .replace("<|>Buggy Code With Line Number Here<|>", buggy_code_with_line_number)
                .replace("<|>Intent Of Buggy Code Here<|>", intent_of_buggy_code)
                .strip()
            }
        ]
        fault_locator_history = await openai_complete_async(fault_locator_history, self.client, self.model_name)
        if fault_locator_history is None:
            return None, None
        fault_locator_content = fault_locator_history[-1]["content"]
        return fault_locator_content, fault_locator_history
