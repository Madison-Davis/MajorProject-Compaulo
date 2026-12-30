import os
import requests

OBSIDIAN_URL = os.environ["OBSIDIAN_URL"] # e.g., https://127.0.0.1:27124
OBSIDIAN_KEY = os.environ["OBSIDIAN_API_KEY"]
LLM_API_KEY = os.environ["OPENROUTER_API_KEY"] # Or OpenAI/Anthropic key

obs_headers = {"Authorization": f"Bearer {OBSIDIAN_KEY}"}

# 1. Fetch the list of files/topics in your vault
# Note: verify=False is needed if using Obsidian REST API's default self-signed cert
vault_res = requests.get(f"{OBSIDIAN_URL}/vault/", headers=obs_headers, verify=False)
files = vault_res.json().get("files", [])

# Filter for markdown files and clean up titles
topics = [f.replace(".md", "") for f in files if f.endswith(".md")]
topic_list_str = "\n".join(topics[:200]) # Cap to avoid token limits if vault is huge

# 2. Ask an LLM to generate the 10 topics
prompt = f"""
Here is a list of topics from my Obsidian vault:
{topic_list_str}

Based on these, generate 10 new topics for me to explore:
- 5 topics strictly adjacent/complementary to what I have already studied.
- 5 completely new or less-explored topics that expand my horizons.

Format the output cleanly in Markdown with brief 1-sentence explanations for each.
"""

llm_res = requests.post(
    "https://openrouter.ai",
    headers={"Authorization": f"Bearer {LLM_API_KEY}"},
    json={
        "model": "openrouter/free", # Swap for your preferred model
        "messages": [{"role": "user", "content": prompt}]
    }
)
generated_markdown = llm_res.json()["choices"][0]["message"]["content"]

# 3. Write the new note back to Obsidian
target_note = "Suggested Topics.md"
put_headers = {
    "Authorization": f"Bearer {OBSIDIAN_KEY}",
    "Content-Type": "text/markdown"
}

requests.put(
    f"{OBSIDIAN_URL}/vault/{target_note}",
    headers=put_headers,
    data=generated_markdown.encode("utf-8"),
    verify=False
)
print("Successfully updated Obsidian note!")
