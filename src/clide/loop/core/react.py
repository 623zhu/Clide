from re import A
from openai.types.responses import Tool
from clide.loop.core.schema import UnifiedMessage, ToolResult
from clide.loop.core.system_prompt import SYSTEM_PROMPT
from clide.loop.providers.base import BasellmProvider
from clide.loop.tools.registry import ToolRegistry

class ReactLoop:
    def __init__(
        self,
        provider:BasellmProvider,
        registry:ToolRegistry,
        max_step:int = 50,
    )->None:
        self.provider = provider
        self.registry = registry
        self.max_step = max_step
        self.messages:list[UnifiedMessage]= []

    def run(self,user_prompt:str)->str:
        self.messages.append(UnifiedMessage(role="user",content=user_prompt))
        tools_defs = self.registry.get_tools()
        
        for _ in range(self.max_step):
            assistant_msg = self.provider.chat_completion(
                SYSTEM_PROMPT,self.messages,tools_defs
            )
            self.messages.append(assistant_msg)

            if assistant_msg.content:
                print(f"\n[Thought / Reply]\n{assistant_msg.content}")
            
            if not assistant_msg.tool_calls:
                return assistant_msg.content

            results:list[ToolResult]= []
            for tc in assistant_msg.tool_calls:
                result = self.registry.execute(tc)
                results.append(result)
                
                status = "ERROR" if result.is_error else "SUCCESS"
                preview = result.content[:200].replace("\n","")
                print(f"[Observation | {status}] {preview}")
            
            self.messages.append(UnifiedMessage(role="tool",tool_results=results))
        
        return f"已达到最大步数限制（{self.max_step} 步），任务暂停。你可以输入“继续”让我接着执行。"

    def reset(self)->None:
        self.messages.clear()