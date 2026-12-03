from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from assistant.config import llm
from assistant.memory import load_history, save_messages
from assistant.prompts import SYSTEM_PROMPT
from assistant.tools import TOOLS


class ChatState(MessagesState):
    question: str  # this turn's question; `messages` holds history + question + this turn's work


def ids(config: RunnableConfig) -> tuple[str, str]:
    return config["configurable"]["user_id"], config["configurable"]["thread_id"]


def load_memory(state: ChatState, config: RunnableConfig):
    user_id, thread_id = ids(config)
    history = load_history(user_id, thread_id)
    return {"messages": history + [HumanMessage(state["question"])]}


llm_with_tools = llm.bind_tools(TOOLS)


def agent(state: ChatState):
    response = llm_with_tools.invoke([SystemMessage(SYSTEM_PROMPT)] + state["messages"])
    return {"messages": [response]}


def after_agent(state: ChatState) -> Literal["tools", "save_memory"]:
    if state["messages"][-1].tool_calls:
        return "tools"
    return "save_memory"


def save_memory(state: ChatState, config: RunnableConfig):
    user_id, thread_id = ids(config)
    answer = state["messages"][-1].content
    # Only the question and the final answer are kept. Tool calls stay in this turn.
    save_messages(user_id, thread_id, [HumanMessage(state["question"]), AIMessage(answer)])
    return {}


def build_graph():
    graph = StateGraph(ChatState)

    graph.add_node("load_memory", load_memory)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(TOOLS))
    graph.add_node("save_memory", save_memory)

    graph.add_edge(START, "load_memory")
    graph.add_edge("load_memory", "agent")
    graph.add_conditional_edges("agent", after_agent)
    graph.add_edge("tools", "agent")
    graph.add_edge("save_memory", END)

    return graph.compile()


graph = build_graph()  # built once when the copy starts, reused for every request


if __name__ == "__main__":
    from assistant.config import redis_client
    from assistant.memory import history_key
    from assistant.tools import cart_key

    redis_client.delete(history_key("user_test", "thread_try"), cart_key("user_test"))  # start clean each run
    config = {"configurable": {"user_id": "user_test", "thread_id": "thread_try"}}
    questions = [
        "My son is 5 and wears 5-6Y. Keep each item under 1,500 rupees.",
        "Show me jackets.",
        "Add the second one.",
    ]
    for question in questions:
        result = graph.invoke({"question": question}, config=config)
        print("Q:", question)
        print("A:", result["messages"][-1].content, "\n")
