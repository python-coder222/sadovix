<div align="center">

<img src="assets/sadovix.svg" width="150" alt="Sadovix Logo">

# S A D O V I X

### Your Desktop. Your Voice. Your AI.

**A smart, lightweight Voice & Vision AI desktop assistant for Linux and Windows.**

<br>

![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20Windows-blueviolet?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue?style=for-the-badge&logo=python&logoColor=white)
![AI](https://img.shields.io/badge/AI-Multi--Provider-purple?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)

<br>

[Features](#-features) • [Installation](#-installation) • [AI-providers](#-supported-ai-providers) • [Build](#-building-from-source) • [License](#-license)

</div>

---

## ✨ About Sadovix

**Sadovix** is a modern AI-powered desktop assistant designed to make your computer smarter.

It lives on your desktop as a sleek, dark, glassmorphic floating pill, ready to listen, understand, see, and help.

Speak naturally or type in your preferred language. Sadovix understands multiple languages, including English, Uzbek, and Russian.

Whether you need an AI assistant, voice interaction, screen control, or real-time visual intelligence — Sadovix brings everything together in one lightweight application.

## 🚀 Features

### 🧠 Multi-Provider AI Intelligence
Choose your preferred AI provider and connect it with a single API key.

Supported providers:
- Google Gemini
- OpenAI
- OpenRouter
- Groq
- DeepSeek
- Ollama (Local AI)
- Offline mode

**Automatic Model Discovery:** Sadovix automatically discovers available models and selects a suitable model for your provider.

### 🎙️ Voice Assistant
- Natural voice interaction.
- Neural text-to-speech using `edge-tts`.
- Built-in voice preview in Settings.
- Multiple languages and voices.

Available voices:
- 🇬🇧 English — Aria / Andrew
- 🇺🇿 Uzbek — Madina / Sardor
- 🇷🇺 Russian — Svetlana / Dmitry

### 👁️ Screen Vision & Control (Linux)
Interact with your desktop using AI-powered screen control.

- Mouse clicking.
- Drag and drop.
- Scrolling.
- Keyboard typing.
- Keyboard shortcuts.
- Visual highlights, boxes, and arrows.

Uses X11 desktop control.

### ⚡ Gemini Live Mode
Experience real-time AI interaction with Gemini Live.

- Bidirectional audio streaming.
- Real-time screen streaming.
- Natural voice conversations.
- Barge-in support.

### 🌍 Multilingual Interface
Sadovix supports three interface languages:

- 🇬🇧 English
- 🇺🇿 O'zbekcha
- 🇷🇺 Русский

The default interface language is English. You can change it anytime in Settings.

### 🔒 Privacy First
Your privacy matters.

- API keys are stored locally on your computer.
- Configuration is saved in `~/.config/sadovix/config.json`.
- Configuration permissions are restricted using `chmod 600`.
- No separate cloud account is required for local configuration storage.

---

## 📦 Installation

### 🐧 Linux

Supported distributions:
- Ubuntu
- Xubuntu
- Debian
- Linux Mint

Install the `.deb` package:

```bash
sudo apt install ./sadovix_1.0.0_all.deb
```

Launch Sadovix:

```bash
sadovix
```

### 🪟 Windows

Download the Windows executable from the project's GitHub Releases.

Run:

```text
Sadovix.exe
```

---

## 🤖 Supported AI Providers

| Provider | Support |
|---|---|
| Google Gemini | ☑️ |
| OpenAI | ☑️ |
| OpenRouter | ☑️ |
| Groq | ☑️ |
| DeepSeek | ☑️ |
| Ollama | ☑️ |
| Offline | ☑️ |

---

## 🛠️ Building From Source

### Linux

Install dependencies:

```bash
pip install -r requirements.txt
```

Build the Debian package:

```bash
./build_deb.sh
```

Build AppImage:

```bash
./build_appimage.sh
```

### Windows

Install dependencies:

```bat
pip install -r requirements-windows.txt
```

Build the executable:

```bat
build_windows.bat
```

Or manually:

```bat
pyinstaller --noconfirm --onefile --windowed --name Sadovix windows_app.py
```

The executable will be generated in:

```text
dist/Sadovix.exe
```

### ⚙️ Automatic GitHub Actions Builds

Sadovix includes a GitHub Actions workflow:

```text
.github/workflows/build.yml
```

Whenever you push code to GitHub, the workflow automatically builds:

- Linux `.deb` package.
- Windows `.exe` executable.

Build artifacts are available in the Actions workflow run.

---

## 📁 Project Structure

```text
sadovix/
│
├── assets/
│   └── sadovix.svg
│
├── core/
│   ├── actions.py
│   ├── ai_brain.py
│   ├── config.py
│   ├── i18n.py
│   ├── live_gemini.py
│   ├── local_intents.py
│   ├── model_discovery.py
│   ├── voice.py
│   └── x11_control.py
│
├── ui/
│   ├── floating_pill.py
│   ├── overlay.py
│   ├── settings_dialog.py
│   └── styles.py
│
├── .github/
│   └── workflows/
│       └── build.yml
│
├── main.py
├── windows_app.py
├── build_windows.bat
├── build_deb.sh
├── build_appimage.sh
├── requirements.txt
├── requirements-windows.txt
└── README.md
```

---

## 🗺️ Roadmap

- [x] Multi-provider AI support
- [x] Voice assistant
- [x] Multilingual interface
- [x] Screen vision and X11 control
- [x] Gemini Live integration
- [x] Windows and Linux build scripts
- [ ] More AI providers
- [ ] Improved Windows desktop control
- [ ] More voice options
- [ ] Additional languages

---

## 📜 License

Sadovix is open-source software licensed under the **MIT License**.

See the [LICENSE](LICENSE) file for details.

---

<div align="center">

<img src="assets/sadovix.svg" width="65" alt="Sadovix">

### Made with ❤️ by the Sadovix Project

**Smart Desktop. Smarter Future.**

[GitHub Repository](https://github.com/python-coder222/sadovix)

</div>
