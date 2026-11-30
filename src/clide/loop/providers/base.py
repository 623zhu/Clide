from abc import abstractmethod,ABC
from clide.loop.core.schema import UnifiedMessage,ToolDef

class BasellmProvider(ABC):
    @abstractmethod
    def chat_completion(self,
            system_prompt:str,
            messages:list[UnifiedMessage],
            tools:list[ToolDef],
        )->UnifiedMessage:
        pass