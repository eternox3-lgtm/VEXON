# VEXON

A private AI chat app that runs on your own Windows PC, powered by Ollama and Gemma 3.

## Features
- Local AI: choose Gemma 3 1B (lightweight) or Gemma 3 4B (advanced)
- Your chats and documents stay on your computer
- Chat with your own PDFs through the knowledge library
- Image understanding (Gemma 4B directly, or Gemini for the 1B model with your own API key)

## Install
1. Open the [Releases page](https://github.com/<your-username>/VEXON/releases/latest)
2. Download `VEXON-Setup.exe` and run it
3. If Windows shows "Windows protected your PC", click **More info**, then **Run anyway** (the installer is not code-signed yet)
4. Setup installs Ollama if needed, then asks which model to download

Requires Windows 10 or 11 (64-bit) and an internet connection for the first model download.

## Run from source
Install Python 3.12, then in a virtual environment: `pip install streamlit requests pypdf pywebview`
Run `python desktop.py`

## License
MIT
