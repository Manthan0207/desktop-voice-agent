"""Homeboy chat page in the browser. Run with:  uv run streamlit run app.py

Click "Listen" to talk, or type a message. Homeboy replies on screen and out loud.
"""
import streamlit as st

from homeboy.llm import get_reply
from homeboy.stt import calibrate, listen
from homeboy.tts import speak

st.set_page_config(page_title="Homeboy Voice Assistant", page_icon="🎤")
st.title("Homeboy Voice Assistant")
st.caption("Speak or type → LLM replies → spoken aloud")

# Streamlit re-runs this whole file on every click, so the chat is kept
# in st.session_state, which survives between runs.
if "messages" not in st.session_state:
    st.session_state.messages = []

# Show the chat so far.
for role, text in st.session_state.messages:
    with st.chat_message(role):
        st.write(text)

# Buttons.
left, right = st.columns(2)
listen_clicked = left.button("🎤 Listen", use_container_width=True)
clear_clicked = right.button("Clear chat", use_container_width=True)

if clear_clicked:
    st.session_state.messages = []
    st.rerun()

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
    st.session_state.messages.append(("user", user_text))

    with st.spinner("Thinking…"):
        reply = get_reply(st.session_state.messages)
    st.session_state.messages.append(("assistant", reply))

    with st.spinner("Speaking…"):
        try:
            speak(reply)
        except Exception as error:
            st.error(f"Speech error: {error}")

    st.rerun()
