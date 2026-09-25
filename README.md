# Andru

Andru is a local browser-based AI assistant designed to run on a Windows 7-friendly Python 3.8 setup.

Features:
- Groq-powered chat with automatic model fallback
- Local browser UI and local run support
- Voice input through browser speech recognition
- Voice output through browser speech synthesis
- Screen sharing support with browser permission
- GitHub and Gmail account connection fields using tokens
- No `.env` file required; API keys are entered directly in the app UI

## Run locally

1. Create a Python 3.8 virtual environment.
2. Install dependencies:

```bash
python -m pip install -r requirements.txt
```

3. Start the app:

```bash
streamlit run app.py
```

4. Open the browser URL shown by Streamlit.

## Use the app

- In the left sidebar, add your Groq API key.
- If needed, add GitHub or Gmail tokens.
- Pick the preferred Groq model.
- Start typing or use the microphone button.
- Andru will respond with voice-first output if voice mode is enabled.

## Notes

- This app is designed for browser-based local use and does not require environment variables.
- For real browser screen capture and voice features, your browser must allow microphone and screen permissions.
- If you want deeper OAuth login flows for Gmail/GitHub, the app can be extended later with a proper OAuth redirect flow.
