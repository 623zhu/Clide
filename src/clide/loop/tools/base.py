from abc import abstractmethod,ABC
from typing import Any
from clide.loop.core.schema import ToolDef


class BaseTool(ABC):
    name:str
    description:str
    parameters:dict[str,Any]

    def to_tool_def(self)->ToolDef:
        return ToolDef(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
        )
    @abstractmethod
    def run(self,**kwargs:Any)->Any:
        pass