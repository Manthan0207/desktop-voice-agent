"""History page: your chats, exactly as they were said.

    uv run streamlit run app.py      (then click "history" in the sidebar)

You see what Homeboy heard, which tool it used, and what it answered. Everything
is in the database in your data folder (see homeboy/chats.py).
"""
import re
from datetime import datetime

import streamlit as st

from homeboy import chats, config, storage

SHOW = 20  # chats on the page at once; more with a button

st.set_page_config(page_title="Homeboy History", page_icon="💬")
st.title("History")
st.caption("What you said, as Homeboy heard it, and what it answered. Kept only on this PC. "
           "Anything that looks like a password or PIN is hidden.")

on = st.toggle("Save my chats", value=chats.is_on())
if on != chats.is_on():
    storage.save_setting("history_on", on)
    st.rerun()
if not on:
    st.info("New chats aren't saved, and Homeboy forgets them when it closes. Chats saved before stay "
            "here until you delete them.")

DAYS = {30: "30 days", 90: "90 days", 365: "a year", 0: "forever"}
saved_days = storage.get_setting("keep_chats_days", config.KEEP_CHATS_DAYS)
days = st.selectbox("Delete chats I haven't used for", list(DAYS), format_func=DAYS.get,
                    index=list(DAYS).index(saved_days))
if days != saved_days:
    storage.save_setting("keep_chats_days", days)
    st.success("Saved. Older chats are deleted the next time a new chat starts." if days
               else "Saved. Chats are kept until you delete them.")

search = st.text_input("Search", placeholder="goa trip")
only_wrong = st.toggle("Only what Homeboy misunderstood")

found = chats.find(search) if search.strip() else chats.all_chats()
if only_wrong:
    wrong = chats.misunderstood()
    found = [chat for chat in found if chat["number"] in wrong]
if not found:
    st.write("Nothing here yet." if not search and not only_wrong else "Nothing found.")

show = st.session_state.get("show", SHOW)
for chat in found[:show]:
    messages = chats.messages_of(chat["number"])
    used = datetime.fromisoformat(chat["last_used"]).strftime("%a %d %b %Y, %I:%M %p")
    title = re.sub(r"[^\w\s.,'?-]", "", chat["title"])  # no links or formatting in the heading
    with st.expander(f"**{title}** · {used} · {len(messages)} messages"):
        for message in messages:
            with st.chat_message(message["role"]):
                st.text(message["text"])  # plain text: nothing in it is treated as formatting or a link
                if message["role"] == "assistant" and message["tool"]:
                    st.caption(f"Used: {message['tool']}")
                if message["role"] == "user":
                    marked = bool(message["misunderstood"])
                    now = st.checkbox("Homeboy misunderstood this", value=marked, key=f"wrong{message['number']}")
                    if now != marked:
                        chats.mark_misunderstood(message["number"], now)
                        st.rerun()
            if message["number"] == chat["summarized_up_to"]:
                st.info(f"The LLM no longer gets the messages above word for word, only this summary: {chat['summary']}")
        if st.button("Go on with this chat", key=f"continue{chat['number']}"):
            st.session_state["chat"] = chat["number"]  # the chat page opens it (see app.py)
            st.switch_page("app.py")
        if st.button("Delete this chat", key=f"delete{chat['number']}"):
            chats.delete([chat["number"]])
            st.rerun()

if len(found) > show and st.button("Show more"):
    st.session_state["show"] = show + SHOW
    st.rerun()

everything = chats.all_chats()
if everything:
    st.divider()
    sure = st.checkbox(f"Yes, delete all {len(everything)} chats for good")
    if st.button("Delete all chats", disabled=not sure):
        chats.delete([chat["number"] for chat in everything])
        st.rerun()
