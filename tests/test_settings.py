"""Tests for saving settings and keys, and for choosing the LLM. Run with:  uv run pytest

Nothing here goes online: model lists are faked.
"""
import os

import pytest
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from homeboy.errors import explain
from homeboy import config, llm, storage


@pytest.fixture
def data_folder(tmp_path, monkeypatch):
    """A fresh, empty data folder for one test."""
    monkeypatch.setattr(storage, "DATA_FOLDER", tmp_path)
    return tmp_path


def test_tests_never_use_the_real_data_folder():
    assert "homeboy-test-" in str(storage.DATA_FOLDER)


def test_setting_not_saved_gives_the_default(data_folder):
    assert storage.get_setting("llm_model", "qwen2.5:3b") == "qwen2.5:3b"


def test_saved_setting_comes_back(data_folder):
    storage.save_setting("llm_model", "gpt-mini")
    storage.save_setting("llm_model", "llama3.2:3b")  # saving again replaces it
    storage.save_setting("numbers", [1, 2, 3])
    assert storage.get_setting("llm_model") == "llama3.2:3b"
    assert storage.get_setting("numbers") == [1, 2, 3]


def test_key_goes_in_env_file_not_in_database(data_folder, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    storage.save_setting("llm_provider", "openai")
    storage.save_key("OPENAI_API_KEY", "sk-test-1234abcd")
    assert "sk-test-1234abcd" in (data_folder / ".env").read_text()
    with storage.database() as db:
        assert "sk-test-1234abcd" not in str(db.execute("SELECT * FROM settings").fetchall())
    assert os.environ["OPENAI_API_KEY"] == "sk-test-1234abcd"  # works without a restart


def test_key_hint_shows_only_the_end(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_value_9xyz")
    assert storage.key_hint("GROQ_API_KEY") == "...9xyz"
    monkeypatch.delenv("GROQ_API_KEY")
    assert storage.key_hint("GROQ_API_KEY") == ""


def test_every_online_provider_has_a_key_name():
    for name, settings in config.PROVIDERS.items():
        assert "label" in settings
        if name != "ollama":
            assert settings["key_name"].endswith(("_API_KEY", "_TOKEN"))  # Hugging Face: HF_TOKEN
        if name not in ("ollama", "anthropic"):
            assert settings["url"].startswith("https://")


def test_create_llm_picks_the_right_kind(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    assert isinstance(llm.create_llm("ollama", "qwen2.5:3b"), ChatOpenAI)
    assert isinstance(llm.create_llm("openai", "gpt-test"), ChatOpenAI)
    assert isinstance(llm.create_llm("anthropic", "claude-test"), ChatAnthropic)


def test_missing_key_gives_a_clear_message(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="Your Groq key is missing"):
        llm.create_llm("groq", "some-model")


def test_unknown_provider_is_refused():
    with pytest.raises(ValueError):
        llm.create_llm("skynet", "t-800")


class FakeReply:
    def __init__(self, data, status_code=200):
        self.data = data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise llm.requests.HTTPError(f"{self.status_code} Error", response=self)

    def json(self):
        return self.data


def test_model_list_leaves_out_non_chat_models(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    names = ["gpt-b", "text-embedding-3-small", "whisper-1", "gpt-a", "tts-1", "dall-e-3"]
    monkeypatch.setattr(llm.requests, "get",
                        lambda *args, **kwargs: FakeReply({"data": [{"id": n} for n in names]}))
    assert llm.list_models("openai") == ["gpt-a", "gpt-b"]


def test_ollama_model_list_shows_downloaded_models(monkeypatch):
    monkeypatch.setattr(llm.requests, "get", lambda *args, **kwargs: FakeReply(
        {"models": [{"name": "qwen2.5:3b"}, {"name": "nomic-embed-text:latest"}, {"name": "llama3.2:3b"}]}))
    assert llm.list_models("ollama") == ["llama3.2:3b", "qwen2.5:3b"]


def test_wrong_key_says_so(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_wrong")
    monkeypatch.setattr(llm.requests, "get", lambda *args, **kwargs: FakeReply({}, status_code=401))
    with pytest.raises(llm.requests.HTTPError) as caught:
        llm.list_models("groq")
    assert explain(caught.value, "groq", "") == "Groq didn't accept your key. Check it on the Settings page."


def test_model_list_needs_a_key_first(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="Anthropic key"):
        llm.list_models("anthropic")


# ----- Changing the model while Homeboy runs -----

def test_a_new_model_or_key_is_used_without_a_restart(monkeypatch):
    made = []
    monkeypatch.setattr(llm, "create_llm", lambda provider, model: made.append((provider, model)) or object())
    monkeypatch.setattr(llm, "_connected", None)
    monkeypatch.setenv("GROQ_API_KEY", "")
    try:
        storage.save_setting("llm_provider", "ollama")
        storage.save_setting("llm_model", "small")
        first = llm.chosen_llm()
        assert llm.chosen_llm() is first  # nothing changed: the same connection

        storage.save_setting("llm_model", "bigger")
        assert llm.chosen_llm() is not first

        storage.save_setting("llm_provider", "groq")
        storage.save_key("GROQ_API_KEY", "old")
        llm.chosen_llm()
        # The Settings page is another program: it changes the file, not our environment.
        storage.keys_file().write_text("GROQ_API_KEY='new'\n")
        llm.chosen_llm()
        assert llm._connected == ("groq", "bigger", "new")
        assert made == [("ollama", "small"), ("ollama", "bigger"), ("groq", "bigger"), ("groq", "bigger")]
    finally:
        storage.save_setting("llm_provider", "ollama")
        storage.save_setting("llm_model", "qwen2.5:3b")
        storage.keys_file().unlink()
