from openai import OpenAI
from openai.types.chat import (
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
    ChatCompletionAssistantMessageParam,
    ChatCompletionMessageFunctionToolCallParam,
)
from clide.loop.providers.base import BasellmProvider
from clide.loop.core.schema import UnifiedMessage,ToolDef,ToolCall
import json

class OpenAILLMProvider(BasellmProvider):
    def __init__(self,api_key:str,model:str,url:str | None):
        self.model = model
        self.client = OpenAI(api_key=api_key,base_url=url)

    def chat_completion(self,
            system_prompt:str,
            messages:list[UnifiedMessage],
            tools:list[ToolDef],
        )->UnifiedMessage:
        # 转化工具定义
        oai_tools:list[ChatCompletionToolParam] = [
            {
                "type":"function",
                "function":{
                    "name":tool.name,
                    "description":tool.description,
                    "parameters":tool.parameters,
                }
            }
            for tool in tools
        ]

        # 转换消息格式
        oai_messages:list[ChatCompletionMessageParam] = [
            {
                "role":"system",
                "content":system_prompt,
            }
        ]
        for m in messages:
            if m.role == "user":
                oai_messages.append({
                    "role":"user",
                    "content":m.content,
                })
            elif m.role == "assistant":
                msg:ChatCompletionAssistantMessageParam = {
                    "role":"assistant",
                    "content":m.content or None,
                }
                if m.tool_calls:
                    oai_msg_tool_calls:list[ChatCompletionMessageFunctionToolCallParam] = [
                        {
                            "id":tc.id,
                            "type":"function",
                            "function":{
                                "name":tc.name,
                                "arguments":json.dumps(tc.args,ensure_ascii=False),
                            },
                        }
                        for tc in m.tool_calls
                    ]
                    msg["tool_calls"] = oai_msg_tool_calls
                oai_messages.append(msg)
            elif m.role == "tool":
                for tr in m.tool_results:
                    # OpenAI 协议：每个 ToolResult 展开为一条独立的 role="tool" 消息
                    oai_messages.append({
                        "role":"tool",
                        "content":tr.content,
                        "tool_call_id":tr.tool_call_id,
                    })
        if oai_tools:
            rep = self.client.chat.completions.create(
                model=self.model,
                messages=oai_messages,
                tools=oai_tools,
            )
        else:
            rep = self.client.chat.completions.create(
                model=self.model,
                messages=oai_messages,
            )
        choice_msg = rep.choices[0].message

        parsed_calls: list[ToolCall] = []
        if choice_msg.tool_calls:
            for tc in choice_msg.tool_calls:
                if tc.type != "function":
                    continue
                try:
                    parsed = json.loads(tc.function.arguments or "{}")
                    if not isinstance(parsed,dict):
                        args = {"__raw_invalid_json__": tc.function.arguments}
                    else:
                        args= parsed
                except json.JSONDecodeError:
                    # 防止模型生成非法 JSON 导致程序崩溃，留给后续执行层报错自愈
                    args = {"__raw_invalid_json__": tc.function.arguments}
                parsed_calls.append(
                    ToolCall(id=tc.id, name=tc.function.name, args=args)
                    )
        return UnifiedMessage(
            role="assistant",
            content=choice_msg.content or "",
            tool_calls=parsed_calls
        )
