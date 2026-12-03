import json
import time

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    message_to_dict,
    messages_from_dict,
)

from assistant.config import CHAT_TTL_SECONDS, WINDOW, redis_client


def history_key(user_id: str, thread_id: str) -> str:
    # user_id comes from the token, never from the request, so nobody can read another user's chat.
    return f"hopscotch:chat:{user_id}:{thread_id}:messages"


def save_messages(user_id: str, thread_id: str, messages: list) -> None:
    """Add one turn (the question and the answer) to the chat history in Redis."""
    key = history_key(user_id, thread_id)
    as_json = [json.dumps(message_to_dict(m)) for m in messages]
    redis_client.lpush(key, *as_json)  # one round trip; newest ends up at position 0
    redis_client.expire(key, CHAT_TTL_SECONDS)  # every new turn resets the 7-day clock


def load_history(user_id: str, thread_id: str, window: int = WINDOW) -> list:
    """Return the latest `window` messages of this chat, oldest first, ready for the model."""
    key = history_key(user_id, thread_id)
    stored = redis_client.lrange(key, 0, window - 1)  # newest first
    stored.reverse()  # the model must read the conversation in order
    return messages_from_dict([json.loads(s) for s in stored])


def threads_key(user_id: str) -> str:
    return f"hopscotch:user:{user_id}:threads"


def touch_thread(user_id: str, thread_id: str) -> None:
    """Record activity on a chat. The score is the time, so the most recent chat sorts first."""
    redis_client.zadd(threads_key(user_id), {thread_id: time.time()})
    redis_client.expire(threads_key(user_id), CHAT_TTL_SECONDS)


def list_threads(user_id: str) -> list[str]:
    """This user's chats, most recent first. A new sign-in opens the first one."""
    return redis_client.zrevrange(threads_key(user_id), 0, -1)


if __name__ == "__main__":
    save_messages("user_42", "thread_test", [HumanMessage("My son wears 5-6Y."), AIMessage("Noted: size 5-6Y.")])
    save_messages("user_42", "thread_test", [HumanMessage("Show me jackets."), AIMessage("1. JK-102 ...")])

    for message in load_history("user_42", "thread_test"):
        print(f"{message.type}: {message.content}")

    print("window of 2:", [m.content for m in load_history("user_42", "thread_test", window=2)])
    print("other user, same thread id:", load_history("user_57", "thread_test"))

    touch_thread("user_42", "thread_test")
    touch_thread("user_42", "thread_new")
    print("chats, most recent first:", list_threads("user_42"))
    touch_thread("user_42", "thread_test")  # a new message in the older chat moves it to the top
    print("after a message in thread_test:", list_threads("user_42"))
    redis_client.delete(history_key("user_42", "thread_test"), threads_key("user_42"))
