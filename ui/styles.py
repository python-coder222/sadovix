"""Ultra-clean dark glassmorphic GTK3 CSS theme for Sadovix."""

PILL_CSS = """
window.sadovix-pill {
    background-color: transparent;
}

.pill-container {
    background-image: linear-gradient(135deg, rgba(12, 16, 30, 0.96), rgba(8, 11, 22, 0.94));
    border: 1px solid rgba(110, 175, 255, 0.36);
    border-radius: 32px;
    padding: 7px 12px 7px 9px;
    box-shadow: 0 14px 36px rgba(0, 0, 0, 0.65), 0 0 22px rgba(124, 92, 255, 0.14);
}

.pill-container.listening {
    border: 1.5px solid rgba(56, 214, 255, 0.95);
    box-shadow: 0 0 30px rgba(56, 214, 255, 0.45), 0 14px 36px rgba(0, 0, 0, 0.65);
}

.pill-container.thinking {
    border: 1.5px solid rgba(168, 122, 255, 0.95);
    box-shadow: 0 0 30px rgba(168, 122, 255, 0.45), 0 14px 36px rgba(0, 0, 0, 0.65);
}

.pill-container.speaking {
    border: 1.5px solid rgba(58, 232, 168, 0.95);
    box-shadow: 0 0 30px rgba(58, 232, 168, 0.45), 0 14px 36px rgba(0, 0, 0, 0.65);
}

.pill-container.acting, .pill-container.live {
    border: 1.5px solid rgba(255, 179, 64, 0.95);
    box-shadow: 0 0 30px rgba(255, 179, 64, 0.40), 0 14px 36px rgba(0, 0, 0, 0.65);
}

.pill-status-title {
    color: #f6f9ff;
    font-weight: 800;
    font-size: 13.5px;
    letter-spacing: 0.35px;
}

.pill-status-sub {
    color: #93accf;
    font-size: 10.5px;
    font-weight: 500;
}

button.pill-btn {
    background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.12), rgba(255, 255, 255, 0.05));
    color: #eef4ff;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 19px;
    padding: 5px 10px;
    font-size: 13px;
    font-weight: 600;
    min-width: 32px;
    min-height: 32px;
    transition: all 140ms ease;
}

button.pill-btn:hover {
    background-image: linear-gradient(135deg, rgba(56, 214, 255, 0.34), rgba(124, 92, 255, 0.28));
    border-color: rgba(110, 210, 255, 0.72);
    color: #ffffff;
}

button.pill-btn.active {
    background-image: linear-gradient(135deg, rgba(56, 214, 255, 0.48), rgba(124, 92, 255, 0.42));
    border-color: rgba(56, 214, 255, 0.95);
    color: #ffffff;
    box-shadow: 0 0 14px rgba(56, 214, 255, 0.38);
}

button.pill-btn.stop {
    background-image: linear-gradient(180deg, rgba(255, 86, 102, 0.32), rgba(215, 50, 72, 0.20));
    border-color: rgba(255, 86, 102, 0.68);
    color: #ffe2e6;
}

button.pill-btn.stop:hover {
    background-image: linear-gradient(180deg, rgba(255, 86, 102, 0.58), rgba(215, 50, 72, 0.42));
    border-color: rgba(255, 130, 145, 0.95);
}

.transcript-box {
    background-image: linear-gradient(160deg, rgba(11, 15, 28, 0.96), rgba(7, 10, 20, 0.95));
    border: 1px solid rgba(110, 175, 255, 0.26);
    border-radius: 18px;
    padding: 10px 14px;
    margin-top: 6px;
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.55);
}

.transcript-user {
    color: #5ee2ff;
    font-size: 12px;
    font-weight: 700;
}

.transcript-agent {
    color: #edf3ff;
    font-size: 12px;
}

entry.pill-entry {
    background-color: rgba(255, 255, 255, 0.08);
    color: #f4f8ff;
    border: 1px solid rgba(110, 185, 255, 0.34);
    border-radius: 16px;
    padding: 7px 13px;
    font-size: 12px;
    caret-color: #38d6ff;
}

entry.pill-entry:focus {
    border-color: rgba(56, 214, 255, 0.95);
    background-color: rgba(255, 255, 255, 0.13);
    box-shadow: 0 0 12px rgba(56, 214, 255, 0.24);
}

window.settings-window, dialog.settings-window {
    background-color: #0b0f1e;
    color: #edf3ff;
}

.settings-hero {
    background-image: linear-gradient(135deg, rgba(56, 214, 255, 0.16), rgba(124, 92, 255, 0.18), rgba(58, 232, 168, 0.10));
    border: 1px solid rgba(120, 190, 255, 0.28);
    border-radius: 16px;
    padding: 14px 18px;
}

.settings-title {
    color: #ffffff;
    font-size: 18px;
    font-weight: 800;
}

.settings-badge {
    background-color: rgba(58, 232, 168, 0.18);
    color: #62f2bd;
    border: 1px solid rgba(58, 232, 168, 0.48);
    border-radius: 10px;
    padding: 2px 9px;
    font-size: 10px;
    font-weight: 700;
}

.settings-card {
    background-color: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 14px;
    padding: 12px 15px;
}

label.settings-heading {
    color: #6be2ff;
    font-weight: 700;
    font-size: 12.5px;
    letter-spacing: 0.3px;
}

label.settings-hint {
    color: #8fa6c8;
    font-size: 11px;
}

label.auto-model-pill {
    color: #62f2bd;
    font-size: 11px;
    font-weight: 600;
}

dialog.settings-window entry,
dialog.settings-window combobox button {
    background-color: rgba(255, 255, 255, 0.07);
    color: #f4f8ff;
    border: 1px solid rgba(255, 255, 255, 0.15);
    border-radius: 10px;
    padding: 6px 10px;
}

dialog.settings-window entry:focus {
    border-color: #38d6ff;
}

dialog.settings-window button.suggested-action {
    background-image: linear-gradient(135deg, #27b9ff, #7c5cff);
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 7px 18px;
    font-weight: 700;
}
"""
