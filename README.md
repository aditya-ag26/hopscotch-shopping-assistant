# Hopscotch winter sale assistant

A shopping assistant for Hopscotch's kids' winter sale. A parent gives the child's size and a budget once, asks for jackets or sweaters, says "add the second one", keeps more than one chat, and signs in again later to find everything where it was. On sale day the app runs as several copies behind a load balancer, so every message can land on a different copy. The memory therefore lives in Redis, outside every copy.

| What the parent expects | What is remembered | Redis key | Redis type |
|---|---|---|---|
| The parent says the size and budget once, and every search uses them. | The conversation is remembered. | `hopscotch:chat:{user_id}:{thread_id}:messages` | It is a list. |
| "Add the second one" adds the right jacket. | The last answer's numbered list is remembered. | It is in the same history. | It is a list. |
| The parent keeps several chats and can reopen any of them. | The user's chats are remembered, most recent first. | `hopscotch:user:{user_id}:threads` | It is a sorted set. |
| The cart is there whichever copy answers. | The cart is remembered. | `hopscotch:cart:{user_id}` | It is a hash. |
| Only this parent can see these chats, even after a new sign-in. | A token that proves who is asking is remembered. | `hopscotch:token:{token}` | It is a string. |

This builds on Memory 1. The `save_message` and `load_history` from the Redis notebook become two nodes of the LangGraph agent and tools loop from LangGraph 3 and 4, and the thread ID now separates a user's chats.

```mermaid
flowchart LR
  C["app.py<br/>sends each request to the next copy"] --> A["api.py<br/>copy on :8001"]
  C --> B["api.py<br/>copy on :8002"]
  A --> G["graph: load_memory, agent, tools, save_memory"]
  B --> G
  G --> R[("Redis<br/>tokens, chats, chat lists, carts")]
```

## What is in the repo

| File | What it does |
|---|---|
| `assistant/config.py` | It loads `.env`, creates the model and one Redis connection, and holds the expiry times and the window of 20. |
| `assistant/data.py` | It holds the sample parents and the winter sale catalogue. |
| `assistant/prompts.py` | It holds the assistant's instructions: remember the size and budget, always search, number the results. |
| `assistant/tools.py` | It has `search_products`, `add_to_cart` and `view_cart`. The cart tools keep the cart in Redis and read the user ID from the config, never from the model. |
| `assistant/auth.py` | Sign-in stores a token for a user ID with a 1-hour expiry, and `resolve_token` turns it back into a user ID. |
| `assistant/memory.py` | It saves each turn, loads the latest 20 messages in order, and keeps each user's list of chats. |
| `assistant/graph.py` | It is the agent: `load_memory`, then `agent` and `tools` in a loop, then `save_memory`. |
| `api.py` | It is the backend, with `/login`, `/threads`, `/chat`, `/history` and `/health`. Each reply says which copy answered. |
| `app.py` | It is the Streamlit demo: the chat, your chats, example questions, the cart, which copies are up, and what Redis holds. |
| `surge.py` | It sends many parents at once across both copies and checks the answers and the carts. |
| `check_setup.py` | It checks the packages, Redis and the model in one run. |

## Setup

You need Python 3.11 or newer, an OpenRouter key, and the Redis URL from Memory 1 (Upstash or local). Windows commands are in [COMMANDS.md](COMMANDS.md).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python check_setup.py
```

## Run two copies and the demo

Use three terminals, each with the venv active.

```bash
python api.py 8001
```

```bash
python api.py 8002
```

```bash
streamlit run app.py
```

Sign in as `asha@example.com`. Every question below is also a button under **Try asking**, so nobody has to type.

1. Send "My son is 5 and wears 5-6Y. Keep each item under 1,500."
2. Send "Show me jackets." The list only has jackets in 5-6Y under INR 1,500. The label under each answer says which copy wrote it.
3. Send "Add the second one." The cart shows the jacket.
4. Click **Sign out**, then **Sign in** again. The new sign-in gets a new token, and the same chats and cart come back, because they are stored by user ID.
5. Send "Any sweaters?" The search still uses 5-6Y and 1,500, although nobody repeated them.
6. Click **New chat** and send "Show me jackets." This chat has its own history, so it does not know the size. **Chats** now shows 2.
7. Click the first chat under **Your chats**. Its history comes back from Redis.
8. Stop the copy on 8001 with Ctrl+C. It shows as down, and "What's in my cart?" is answered by the other copy.

## Sale-day surge

With both copies running:

```bash
python surge.py 10
```

Ten parents shop at the same moment. Each gives a size and adds a thermal set on one copy, then asks "Which size did I tell you?" on the other. The script reports how many answers recalled the right size, and how many carts hold only their owner's size. Both should be 10 of 10. Each parent costs about three calls to a small, cheap model.

## Each file runs on its own

| Command | What you should see |
|---|---|
| `python -m assistant.tools` | It shows three jackets, one added, one size error, and a cart total of 1299. |
| `python -m assistant.auth` | It shows a token, `user_42`, about 3600 seconds left, and `None` twice. |
| `python -m assistant.memory` | It shows four messages in order, a window of two, an empty list for another user, and two chats that swap places after a new message. |
| `python -m assistant.graph` | It shows three answers. The jacket search uses the size and budget from the first message, and "the second one" is added. |

## What this version leaves out on purpose

- Only the question and the final answer are saved. Tool calls and results are not replayed, so the numbered list in the answer is what "the second one" points at.
- Messages older than the window of 20 stay in Redis until the chat expires, but the model never sees them. Summarising them is a later step.
- The memory nodes are written by hand. LangGraph's checkpointers can take over that job later (Persistence).
- The child's size is remembered per chat. Remembering it across chats is long-term memory, a later step.
