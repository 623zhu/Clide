from clide.loop.providers.OpenAI_Provider import OpenAILLMProvider
from clide.loop.tools.registry import ToolRegistry
from clide.loop.core.react import ReactLoop
import pathlib
import json

def load_settings()->dict:
    path = pathlib.Path(__file__).parent /".clide"/ "settings.json"
    if not path.exists():
        raise FileNotFoundError(f"Settings file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def main()->None:
    settings = load_settings()
    provider = OpenAILLMProvider(
        model = settings["model_name"],
        api_key = settings["api_key"],
        url = settings["base_url"],
    )

    registry = ToolRegistry()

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
