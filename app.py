"""Homeboy chat page in the browser. Run with:  uv run streamlit run app.py

Click "Listen" to talk, or type a message. Homeboy replies on screen and out loud.

It shares its chats with the voice assistant (see homeboy/chats.py): start one by
voice and go on here, or the other way round.
"""
import streamlit as st

from homeboy import chats
from homeboy.llm import get_reply
from homeboy.stt import calibrate, listen
from homeboy.tts import speak

RECENT = 10  # chats listed in the sidebar; the History page has them all


def open_chat(number: int | None) -> None:
    """Show this chat. None: a new, empty one."""
    st.session_state["chat"] = number


st.set_page_config(page_title="Homeboy Voice Assistant", page_icon="🎤")
st.title("Homeboy Voice Assistant")
st.caption("Speak or type → LLM replies → spoken aloud")

# Streamlit re-runs this whole file on every click. Only the number of the open chat
# is kept in between: its messages are read from the database each time, so what
# you said by voice meanwhile shows up too.
if "chat" not in st.session_state:
    chats.continue_last()  # go on where you were, by voice or here
    open_chat(chats.current.number)

recent = chats.all_chats()
if st.session_state["chat"] not in [chat["number"] for chat in recent]:
    open_chat(None)  # it was deleted

with st.sidebar:
    st.button("➕ New chat", on_click=open_chat, args=(None,), use_container_width=True)
    for chat in recent[:RECENT]:
        is_open = chat["number"] == st.session_state["chat"]
        st.button(chat["title"], key=f"chat{chat['number']}", on_click=open_chat, args=(chat["number"],),
                  type="primary" if is_open else "secondary", use_container_width=True)

# Show the open chat.
if st.session_state["chat"] is not None:
    for message in chats.messages_of(st.session_state["chat"]):
        with st.chat_message(message["role"]):
            st.write(message["text"])

if not chats.is_on():
    st.info("Saving chats is switched off on the History page, so this page can't show or remember them.")

listen_clicked = st.button("🎤 Listen", use_container_width=True)

# Get the user's message: from the microphone, or from the text box.
user_text = None

if listen_clicked:
    with st.spinner("Listening… speak now"):
        try:
            calibrate(seconds=0.5)
            user_text = listen()
        except Exception as error:
            st.error(f"Mic error: {error}")

    if user_text:
        st.info(f"You said: {user_text}")
    else:
        st.warning("Couldn't understand audio. Try again.")

typed = st.chat_input("Or type a message…")
if typed:
    user_text = typed

# Reply to it.
if user_text:
    with st.chat_message("user"):
        st.write(user_text)

    if st.session_state["chat"] is None:
        chats.start_new()
    else:
        chats.open_chat(st.session_state["chat"])

    with st.spinner("Thinking…"):
        reply = get_reply(chats.for_llm() + [("user", user_text)])
    chats.save_turn(user_text, reply)
    open_chat(chats.current.number)
    with st.chat_message("assistant"):
        st.write(reply)

    with st.spinner("Speaking…"):
        try:
            speak(reply)
        except Exception as error:
            st.error(f"Speech error: {error}")

    if chats.is_on():
        st.rerun()  # read it back from the database, and update the list of chats
