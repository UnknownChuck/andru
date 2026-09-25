import html
import json
from typing import List, Dict, Optional

import requests
import streamlit as st
from groq import Groq
from github import Github, GithubException
from gtts import gTTS


st.set_page_config(page_title="Andru", page_icon="🤖", layout="wide")

ANDRU_SYSTEM_PROMPT = """
You are Andru, a private, fast, and highly capable AI assistant.
- Be natural, helpful, and direct.
- Work well with English, Singlish, and simple multilingual prompts.
- Prefer practical actions, concise explanations, and step-by-step guidance.
- If the user asks to manage files or code, be careful and clear.
- Never expose private keys or secrets in conversation.
- Keep the user in control of their data and permissions.
"""

DEFAULT_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-70b-versatile",
    "llama-3.1-8b-instant",
    "mixtral-8x7b-32768",
    "gemma2-9b-it",
]

if "messages" not in st.session_state:
    st.session_state.messages = []
if "api_keys" not in st.session_state:
    st.session_state.api_keys = {}
if "connected_accounts" not in st.session_state:
    st.session_state.connected_accounts = []
if "voice_only" not in st.session_state:
    st.session_state.voice_only = True
if "selected_model" not in st.session_state:
    st.session_state.selected_model = DEFAULT_MODELS[0]


def get_saved_key(name: str, fallback: str = "") -> str:
    if name in st.session_state.api_keys:
        return st.session_state.api_keys[name]
    if name in st.secrets:
        return st.secrets[name]
    return fallback


def add_or_update_key(name: str, value: str) -> None:
    cleaned = (value or "").strip()
    if cleaned:
        st.session_state.api_keys[name] = cleaned


def validate_github_token(token: str) -> bool:
    if not token:
        return False
    try:
        headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github+json"}
        response = requests.get("https://api.github.com/user", headers=headers, timeout=10)
        return response.status_code == 200
    except Exception:
        return False


def validate_gmail_token(token: str) -> bool:
    if not token:
        return False
    try:
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(
            "https://www.googleapis.com/oauth2/v1/userinfo?alt=json",
            headers=headers,
            timeout=10,
        )
        return response.status_code == 200
    except Exception:
        return False


def connect_account(provider: str, token: str) -> str:
    provider_name = (provider or "").strip()
    token_value = (token or "").strip()
    if not provider_name or not token_value:
        return "Please enter both the account type and the token."

    if provider_name.lower() == "github":
        if not validate_github_token(token_value):
            return "GitHub token validation failed."
    elif provider_name.lower() in ["gmail", "google", "google account"]:
        if not validate_gmail_token(token_value):
            return "Gmail token validation failed."

    for item in st.session_state.connected_accounts:
        if item["provider"].lower() == provider_name.lower():
            item["token"] = token_value
            return f"Updated {provider_name} connection."

    st.session_state.connected_accounts.append({"provider": provider_name, "token": token_value})
    return f"Connected {provider_name}."


def get_model_order(selected_model: str) -> List[str]:
    ordered = [selected_model] if selected_model else []
    for model in DEFAULT_MODELS:
        if model != selected_model:
            ordered.append(model)
    return ordered


def ask_groq(messages: List[Dict[str, str]], model_order: List[str], groq_api_key: str):
    if not groq_api_key:
        raise RuntimeError("No Groq API key found. Add it in the sidebar first.")

    client = Groq(api_key=groq_api_key)
    last_error = None

    for model_name in model_order:
        try:
            response = client.chat.completions.create(
                model=model_name,
                messages=messages,
                temperature=0.7,
                max_tokens=800,
            )
            text = response.choices[0].message.content
            return model_name, text
        except Exception as exc:  # pragma: no cover - fallback path
            last_error = exc
            continue

    raise RuntimeError(f"All Groq models failed. Last error: {last_error}")


def speak_text(text: str) -> None:
    if not text:
        return
    safe_text = html.escape(text, quote=False)
    script = f"""
    <script>
        const txt = document.getElementById('andru-tts').innerText;
        if (txt && typeof window.speechSynthesis !== 'undefined') {{
            window.speechSynthesis.cancel();
            const utterance = new SpeechSynthesisUtterance(txt);
            utterance.lang = 'en-US';
            utterance.rate = 1.0;
            utterance.pitch = 1.1;
            window.speechSynthesis.speak(utterance);
        }}
    </script>
    """
    st.components.v1.html(
        f"<div id='andru-tts' style='display:none;'>{safe_text}</div>{script}",
        height=0,
    )


def render_voice_input() -> None:
    voice_html = """
    <style>
        .andru-voice-wrap {
            margin-top: 10px;
            margin-bottom: 8px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .andru-voice-button {
            background: linear-gradient(135deg, #ff4b4b, #cf2e2e);
            color: white;
            border: none;
            border-radius: 999px;
            padding: 10px 16px;
            font-weight: 700;
            cursor: pointer;
        }
        .andru-voice-status {
            font-size: 12px;
            color: #dfe3ea;
        }
    </style>
    <div class="andru-voice-wrap">
        <button class="andru-voice-button" id="andru-voice-button">🎙️ Speak to Andru</button>
        <span class="andru-voice-status" id="andru-voice-status">Ready</span>
    </div>
    <script>
        const button = document.getElementById('andru-voice-button');
        const status = document.getElementById('andru-voice-status');

        function getTextArea() {
            const textarea = document.querySelector('textarea[placeholder="Talk to Andru"]');
            if (textarea) return textarea;
            const allTextareas = document.querySelectorAll('textarea');
            return allTextareas.length ? allTextareas[allTextareas.length - 1] : null;
        }

        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            button.disabled = true;
            status.textContent = 'Speech recognition not supported';
        } else {
            const recognition = new SpeechRecognition();
            recognition.lang = 'en-US';
            recognition.interimResults = false;
            recognition.maxAlternatives = 1;

            button.addEventListener('click', function () {
                recognition.start();
                status.textContent = 'Listening...';
            });

            recognition.onresult = function (event) {
                const transcript = event.results[0][0].transcript;
                const area = getTextArea();
                if (area) {
                    area.value = transcript;
                    area.dispatchEvent(new Event('input', { bubbles: true }));
                }
                status.textContent = 'Captured';
            };

            recognition.onerror = function () {
                status.textContent = 'Microphone error';
            };

            recognition.onend = function () {
                status.textContent = 'Ready';
            };
        }
    </script>
    """
    st.components.v1.html(voice_html, height=120)


def render_screen_capture() -> None:
    screen_html = """
    <style>
        .screen-share-box {
            border: 1px solid rgba(255,255,255,0.15);
            border-radius: 14px;
            padding: 12px;
            background: rgba(15, 23, 42, 0.7);
        }
        .screen-share-button {
            background: linear-gradient(135deg, #22c55e, #16a34a);
            color: white;
            border: none;
            border-radius: 999px;
            padding: 10px 16px;
            font-weight: 700;
            cursor: pointer;
            margin-bottom: 10px;
        }
        video {
            width: 100%;
            max-height: 320px;
            border-radius: 12px;
            display: none;
            background: #0b1220;
        }
    </style>
    <div class="screen-share-box">
        <button class="screen-share-button" id="screen-share-button">🖥️ Share My Screen</button>
        <video id="screen-video" autoplay playsinline></video>
    </div>
    <script>
        const screenButton = document.getElementById('screen-share-button');
        const screenVideo = document.getElementById('screen-video');

        screenButton.addEventListener('click', async function () {
            if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia) {
                alert('Screen sharing is not supported in this browser.');
                return;
            }
            try {
                const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
                screenVideo.srcObject = stream;
                screenVideo.style.display = 'block';
                stream.getVideoTracks()[0].onended = function () {
                    screenVideo.style.display = 'none';
                };
            } catch (error) {
                alert('Screen capture was blocked or cancelled.');
            }
        });
    </script>
    """
    st.components.v1.html(screen_html, height=340)


def main() -> None:
    st.title("🤖 Andru — local AI assistant")
    st.caption("Voice-first AI with Groq fallback models, account connectors, and local browser usage.")

    with st.sidebar:
        st.header("Andru settings")

        st.subheader("API keys")
        groq_key = st.text_input("Groq API key", type="password", value=get_saved_key("GROQ_API_KEY", ""))
        add_or_update_key("GROQ_API_KEY", groq_key)

        github_token = st.text_input("GitHub token", type="password", value=get_saved_key("GITHUB_TOKEN", ""))
        add_or_update_key("GITHUB_TOKEN", github_token)

        gmail_token = st.text_input("Gmail token", type="password", value=get_saved_key("GMAIL_TOKEN", ""))
        add_or_update_key("GMAIL_TOKEN", gmail_token)

        st.subheader("Model selection")
        selected_model = st.selectbox(
            "Preferred Groq model",
            DEFAULT_MODELS,
            index=DEFAULT_MODELS.index(st.session_state.selected_model),
        )
        st.session_state.selected_model = selected_model

        st.subheader("Voice mode")
        st.session_state.voice_only = st.checkbox("Voice-first response", value=st.session_state.voice_only)

        st.subheader("Connected accounts")
        with st.form("account_form", clear_on_submit=True):
            provider = st.selectbox("Provider", ["GitHub", "Gmail", "Other"])
            provider_token = st.text_input("Token", type="password")
            submitted = st.form_submit_button("Connect account")
            if submitted and provider_token:
                result = connect_account(provider, provider_token)
                st.success(result)

        if st.session_state.connected_accounts:
            for account in st.session_state.connected_accounts:
                st.write(f"- {account['provider']}")

        st.markdown("---")
        st.caption("No .env file is required. Keys are entered here and used only for this session.")

    if not get_saved_key("GROQ_API_KEY"):
        st.warning("Add your Groq API key in the sidebar to enable AI responses.")

    with st.container():
        col_a, col_b = st.columns([1.5, 1])
        with col_a:
            st.subheader("Chat")
            for message in st.session_state.messages:
                with st.chat_message(message["role"]):
                    st.markdown(message["content"])

            user_prompt = st.chat_input("Talk to Andru")
            if user_prompt:
                st.session_state.messages.append({"role": "user", "content": user_prompt})
                with st.chat_message("user"):
                    st.markdown(user_prompt)

                if not get_saved_key("GROQ_API_KEY"):
                    alert = "Please enter a valid Groq API key before chatting."
                    st.error(alert)
                    st.session_state.messages.append({"role": "assistant", "content": alert})
                else:
                    with st.chat_message("assistant"):
                        try:
                            system_message = {"role": "system", "content": ANDRU_SYSTEM_PROMPT}
                            model_order = get_model_order(st.session_state.selected_model)
                            model_used, final_answer = ask_groq(
                                [system_message] + st.session_state.messages,
                                model_order,
                                get_saved_key("GROQ_API_KEY"),
                            )
                            st.markdown(final_answer)
                            st.caption(f"Model used: {model_used}")
                            if st.session_state.voice_only:
                                speak_text(final_answer)
                            st.session_state.messages.append({"role": "assistant", "content": final_answer})
                        except Exception as exc:
                            error_message = f"Andru hit a problem: {exc}"
                            st.error(error_message)
                            st.session_state.messages.append({"role": "assistant", "content": error_message})

        with col_b:
            st.subheader("Voice input")
            render_voice_input()
            st.subheader("Screen live view")
            render_screen_capture()
            st.subheader("Account status")
            if st.session_state.connected_accounts:
                for account in st.session_state.connected_accounts:
                    st.info(f"Connected: {account['provider']}")
            else:
                st.caption("No external accounts connected yet.")


if __name__ == "__main__":
    main()


path




































































































