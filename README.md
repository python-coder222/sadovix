# Sadovix

**Smart, lightweight voice & vision AI desktop agent for Linux & Windows.**

Sadovix sits as a sleek dark glassmorphic floating pill on your desktop. It understands **any language you speak or type** (English, Uzbek, Russian, etc.), defaults to **English UI**, and lets you switch the app language between **English**, **O'zbekcha**, and **Русский** in Settings.

## Features
- **One-step AI setup:** Pick your provider — **Google Gemini**, **OpenAI**, **OpenRouter**, **Groq**, **DeepSeek**, **Ollama (local)**, or **Offline** — paste a single API key, and the **best model is selected automatically**.
- **Built-in voice preview:** Test and switch neural voices (`edge-tts`: English Aria/Andrew, Uzbek Madina/Sardor, Russian Svetlana/Dmitry) directly inside Settings.
- **Screen vision & X11 control (Linux):** Click, drag, scroll, type, press shortcuts, and draw click-through highlight boxes/arrows.
- **Real-time Gemini Live mode (`⚡`):** Bidirectional audio + screen streaming with barge-in.
- **Privacy-first:** API keys are stored only on your own machine (`~/.config/sadovix/config.json`, chmod `600`).

## Install on Linux (Ubuntu / Xubuntu / Debian / Linux Mint)
```bash
sudo apt install ./sadovix_1.0.0_all.deb
sadovix
```

## Build on Windows (`.exe`)
Double-click `build_windows.bat` or run:
```bat
pip install -r requirements-windows.txt
pyinstaller --noconfirm --onefile --windowed --name Sadovix windows_app.py
```
Or push this repository to **GitHub** — the included `.github/workflows/build.yml` automatically builds both **`sadovix_1.0.0_all.deb`** and **`Sadovix.exe`** in GitHub Actions!

## License
MIT
