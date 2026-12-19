"""Memory page: see, add, change and forget what Homeboy remembers about you.

    uv run streamlit run app.py      (then click "memory" in the sidebar)

Same data as the voice commands ("remember that...", "forget that..."): the
memories table in your data folder (see homeboy/tools/memory.py).
"""
from datetime import datetime

import streamlit as st

from homeboy import config, storage
from homeboy.tools import memory

st.set_page_config(page_title="Homeboy Memory", page_icon="🧠")
st.title("Memory")
st.caption("Things you asked Homeboy to remember. They're added to every question you ask, "
           "so the answers can use them.")

# The on/off switch. Off: nothing new is saved, and nothing is sent to the LLM.
on = st.toggle("Use memory", value=memory.is_on())
if on != memory.is_on():
    storage.save_setting("memory_on", on)
    st.rerun()

provider = storage.get_setting("llm_provider", config.LLM_PROVIDER)
if on and config.PROVIDERS.get(provider, {}).get("key_name"):
    st.warning(f"You're using {provider}, so your memories are sent to {provider}'s servers "
               "with each question. Switch memory off above if you'd rather not.")

memories = memory.all_memories()
st.subheader(f"Remembered ({len(memories)} of {config.MAX_MEMORIES})")
if not memories:
    st.write("Nothing yet. Say \"homeboy, remember that ...\", or add one below.")

# One row per memory: its text (edit it in place), when and how it was saved, and buttons.
for m in memories:
    text_box, save_box, forget_box = st.columns([6, 1, 1], vertical_alignment="bottom")
    made = datetime.fromisoformat(m["made"]).strftime("%d %b %Y")
    new_text = text_box.text_input(f"From {m['source']}, {made}", m["text"], key=f"memory{m['number']}")
    if save_box.button("Save", key=f"save{m['number']}", disabled=new_text.strip() == m["text"]):
        memory.change(m["number"], new_text.strip(), "settings")
        st.rerun()
    if forget_box.button("Forget", key=f"forget{m['number']}"):
        memory.forget(m["number"])
        st.rerun()

# Add one by typing. The same check as by voice: no passwords or PINs.
with st.form("add", clear_on_submit=True):
    new = st.text_input("Add a memory", placeholder="my sister's name is Priya")
    if st.form_submit_button("Add") and new.strip():
        if memory.looks_secret(new):
            st.error("Passwords, PINs and card numbers aren't saved. A password manager is safer for those.")
        elif len(memories) >= config.MAX_MEMORIES:
            st.error("Memory is full. Forget something first.")
        else:
            memory.add(new.strip(), "settings")
            st.rerun()

# Forgotten ones can come back (also after "forget everything").
gone = memory.forgotten()
if gone:
    with st.expander(f"Recently forgotten ({len(gone)})"):
        for g in gone:
            text_box, back_box = st.columns([6, 1], vertical_alignment="center")
            text_box.write(g["text"])
            if back_box.button("Bring back", key=f"back{g['number']}"):
                memory.bring_back(g["number"])
                st.rerun()

if memories:
    sure = st.checkbox("Yes, forget everything")
    if st.button("Forget everything", disabled=not sure):
        memory.forget_all()
        st.rerun()
