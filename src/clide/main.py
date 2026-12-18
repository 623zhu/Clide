from clide.loop.providers.OpenAI_Provider import OpenAILLMProvider
from clide.loop.tools.registry import ToolRegistry
from clide.loop.core.react import ReactLoop
from clide.loop.tools.file_ops import (
    ReadFileTool,
    GrepSearchTool,
    EditFileTool,
    WriteFileTool,
    ListDirTool,
)
from clide.loop.tools.web_ops import WebSearchTool, WebFetchTool
import os
import pathlib
import json
from pathlib import Path 

def load_settings()->dict:
    path = pathlib.Path(__file__).parent /".clide"/ "settings.json"
    if not path.exists():
        raise FileNotFoundError(f"Settings file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def main()->None:
    settings = load_settings()
    provider = OpenAILLMProvider(
        model = settings["model"],
        api_key = settings["api_key"],
        url = settings["base_url"],
    )
    workspace = Path.cwd()
    registry = ToolRegistry()
    registry.register_tool(ReadFileTool(workspace))
    registry.register_tool(GrepSearchTool(workspace))
    registry.register_tool(EditFileTool(workspace))
    registry.register_tool(WriteFileTool(workspace))
    registry.register_tool(ListDirTool(workspace))

    tavily_api_key = settings.get("tavily_api_key") or os.getenv("TAVILY_API_KEY", "")
    if tavily_api_key:
        registry.register_tool(WebSearchTool(tavily_api_key))
        registry.register_tool(WebFetchTool(tavily_api_key))

    agent = ReactLoop(provider,registry)
    print("终端编程智能体已启动（输入 exit 退出，输入 /clear 清空上下文）")
    
    while True:
        user_input = input("\nYou > ").strip()
        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            break
        if user_input == "/clear":
            agent.reset()
            print("上下文已清空。")
            continue

        agent.run(user_input)


if __name__ == "__main__":
    main()
