"""Settings page: choose which LLM Homeboy uses. Opens with the chat page:

    uv run streamlit run app.py      (then click "settings" in the sidebar)

Your choice is saved in your data folder (see homeboy/storage.py), and API keys
in the .env file there. A running Homeboy uses them from the next question on.
"""
import streamlit as st

from homeboy import config, storage
from homeboy.errors import explain
from homeboy.llm import chat_limit, context_window, list_models, notes_words, try_model, unload_model, warm_up

st.set_page_config(page_title="Homeboy Settings", page_icon="⚙️")
st.title("Settings")
st.subheader("Brain (LLM)")

# What's saved now. Read from storage each time, since this page re-runs after every click.
saved_provider = storage.get_setting("llm_provider", config.LLM_PROVIDER)
saved_model = storage.get_setting("llm_model", config.LLM_MODEL)

# 1. Which provider.
names = list(config.PROVIDERS)
provider = st.selectbox(
    "Provider",
    names,
    index=names.index(saved_provider) if saved_provider in names else 0,
    format_func=lambda name: config.PROVIDERS[name]["label"],
)
key_name = config.PROVIDERS[provider]["key_name"]

# 2. Its API key (online providers only). We never show a saved key, only its last 4 letters.
if key_name:
    st.warning(f"With {provider}, what you say to Homeboy is sent to {provider}'s servers, "
               "and they may charge you per question.")
    hint = storage.key_hint(key_name)
    st.caption(f"{key_name}: saved ✓ ({hint})" if hint else f"{key_name}: not saved yet")
    new_key = st.text_input("API key", type="password", placeholder="Paste a new key to save it")
    if st.button("Save key") and new_key.strip():
        storage.save_key(key_name, new_key.strip())
        st.success("Key saved.")
        st.rerun()

# 3. Which model. The list comes from the provider itself, so new models show up on their own.
try:
    models = list_models(provider)
except Exception as error:
    models = []
    st.error(explain(error, provider, ""))

if models:
    current = saved_model if provider == saved_provider else None
    model = st.selectbox("Model", models, index=models.index(current) if current in models else 0)

    left, right = st.columns(2)

    # 4. Try it before saving.
    if left.button("Test", use_container_width=True):
        with st.spinner(f"Asking {model}..."):
            try:
                reply, seconds = try_model(provider, model)
                st.success(f"It works ({seconds:.1f} s): {reply}")
            except Exception as error:
                st.error(explain(error, provider, model))

    # 5. Save the choice.
    if right.button("Save", type="primary", use_container_width=True):
        storage.save_setting("llm_provider", provider)
        storage.save_setting("llm_model", model)
        if saved_provider == "ollama" and saved_model != model:
            unload_model(saved_model)  # two models at once is a lot of memory
        with st.spinner(f"Getting {model} ready..."):
            problem = warm_up()
        if problem:
            st.warning(f"Saved, but there's a problem: {problem}")
        else:
            st.success(f"Saved: {provider} / {model}. Homeboy uses it from your next question.")

# 6. May the LLM run the commands it picks without asking?
st.subheader("Commands the LLM picks")
st.caption("When no rule understands a command, the LLM may pick one (\"put some lofi on\"). "
           "Homeboy then asks first: \"Play lofi on YouTube?\". "
           "Only looking in your old chats needs no question. "
           "Risky ones (like \"cancel all reminders\") always ask.")
acts = st.toggle("Do them without asking (only for a strong model)",
                 value=storage.get_setting("llm_acts_without_asking", False))
if acts != storage.get_setting("llm_acts_without_asking", False):
    storage.save_setting("llm_acts_without_asking", acts)
    st.success("Saved.")
if acts and saved_provider == "ollama":
    st.warning("Small local models pick the wrong command often (qwen2.5:3b: see "
               "evals/llm_tool_selection.py). Keep this off for them.")

# 7. Long chats
st.subheader("Long chats")
st.caption(f"When a chat gets too long, its older part is turned into short notes for the LLM (you still see "
           f"every message on the History page). {saved_model} can read about {context_window():,} tokens "
           f"(a token is about 4 letters). Homeboy lets a chat fill 70% of that, but never more than:")
most = st.number_input("Longest chat the LLM reads (tokens)", min_value=2000, max_value=1_000_000, step=1000,
                       value=storage.get_setting("max_chat", config.MAX_CHAT))
st.caption("Longer means fewer notes, but slower answers and, for online models, higher costs: the whole "
           "chat is sent with every question. Models also get less reliable with very long texts.")
words = st.number_input("Longest notes (words)", min_value=config.NOTES_MIN_WORDS, max_value=3000, step=50,
                        value=storage.get_setting("max_notes_words", config.MAX_NOTES_WORDS))
if (most, words) != (storage.get_setting("max_chat", config.MAX_CHAT),
                     storage.get_setting("max_notes_words", config.MAX_NOTES_WORDS)):
    storage.save_setting("max_chat", int(most))
    storage.save_setting("max_notes_words", int(words))
    st.success("Saved.")
st.caption(f"With {saved_model}: notes start at {chat_limit():,} tokens, and are at most {notes_words()} words.")

# 8. May the log contain what you say?
st.subheader("Log file")
words = st.toggle("Write what I say in the log",
                  value=storage.get_setting("log_what_you_say", False))
st.caption("Off: the log only shows which commands ran and what went wrong. Switch it on for a "
           "while when Homeboy keeps misunderstanding you, to see what it heard. It's a plain text "
           "file on this PC, never sent anywhere. Passwords and PINs are always left out.")
if words != storage.get_setting("log_what_you_say", False):
    storage.save_setting("log_what_you_say", words)
    st.success("Saved.")

st.caption(f"Your settings are kept in {storage.DATA_FOLDER}")
