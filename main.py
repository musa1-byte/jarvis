#!/usr/bin/env python3
"""
Jarvis (starter) — Python + VS Code
- Works in text mode everywhere.
- Optional voice mode with microphone (SpeechRecognition + PyAudio) and TTS (pyttsx3).
- Simple intent system (open site/app, search, time/date, notes, timer, system info).
- Cleanly structured; easy to extend.

Run (text mode, recommended first):
    python main.py --text

Run (voice mode, Windows/Mac with mic):
    python main.py

Tips:
- If PyAudio install fails, use text mode or try: pip install pipwin && pipwin install pyaudio (Windows).
- For Linux, install portaudio dev headers before pip installing pyaudio.
"""

import argparse
import datetime as _dt
import json, os, re, threading, time, webbrowser, subprocess, sys
from pathlib import Path

# ---- Optional imports (handled gracefully) ----
try:
    import pyttsx3  # TTS
except Exception:
    pyttsx3 = None

try:
    import speech_recognition as sr  # STT
except Exception:
    sr = None

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)
NOTES_FILE = DATA_DIR / "notes.json"


def say(text: str, *, also_print=True):
    """Speak text via TTS if available; always print when also_print."""
    if also_print:
        print(f"Jarvis: {text}")
    engine = None
    try:
        if pyttsx3 is not None:
            engine = pyttsx3.init()
            engine.setProperty("rate", 180)
            engine.say(text)
            engine.runAndWait()
    except Exception:
        # If TTS fails silently continue
        pass
    finally:
        if engine:
            try:
                engine.stop()
            except Exception:
                pass


def listen_text_mode(prompt="You: "):
    """Fallback input for text mode."""
    return input(prompt).strip()


def listen_voice_mode(rec, mic):
    """Listen through microphone using SpeechRecognition."""
    with mic as source:
        print("🎤 Listening... (say 'exit' to quit)")
        rec.adjust_for_ambient_noise(source, duration=0.4)
        audio = rec.listen(source, phrase_time_limit=6)
    try:
        txt = rec.recognize_google(audio)
        print(f"You: {txt}")
        return txt.strip()
    except Exception as e:
        print(f"(could not understand, {e})")
        return ""


def load_notes():
    if NOTES_FILE.exists():
        try:
            with open(NOTES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_notes(notes):
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(notes, f, ensure_ascii=False, indent=2)


def add_note(text):
    notes = load_notes()
    note = {"text": text, "ts": _dt.datetime.now().isoformat(timespec="seconds")}
    notes.append(note)
    save_notes(notes)
    return note


def list_notes():
    notes = load_notes()
    if not notes:
        return "No notes yet."
    lines = [f"{i+1}. [{n['ts']}] {n['text']}" for i, n in enumerate(notes)]
    return "\n".join(lines)


def clear_notes():
    save_notes([])
    return "All notes cleared."


def open_website(query):
    # Extract domain or search
    m = re.search(r"\b(open|launch)\b (.+)", query, re.I)
    target = m.group(2) if m else query
    common = {
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "gmail": "https://mail.google.com",
        "github": "https://github.com",
        "facebook": "https://www.facebook.com",
        "whatsapp": "https://web.whatsapp.com",
        "stackoverflow": "https://stackoverflow.com",
    }
    url = None
    for key, val in common.items():
        if key in target.lower():
            url = val
            break
    if url is None:
        # Try to treat it as url or search
        if re.search(r"^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", target):
            url = f"https://{target}"
        else:
            url = f"https://www.google.com/search?q={webbrowser.quote(target)}"
    webbrowser.open(url)
    return f"Opening {url}"


def open_application(query):
    """
    Very basic app opener.
    - Windows: put .lnk or .exe paths into data/apps.json
    - Mac: add .app paths
    - Linux: add executable names
    """
    apps_path = DATA_DIR / "apps.json"
    if not apps_path.exists():
        # Create a sample map
        sample = {
            "vscode": "code",
            "chrome": "chrome" if os.name == "nt" else "google-chrome",
            "notepad": "notepad" if os.name == "nt" else "gedit",
        }
        with open(apps_path, "w", encoding="utf-8") as f:
            json.dump(sample, f, indent=2)
    with open(apps_path, "r", encoding="utf-8") as f:
        apps = json.load(f)

    for name, cmd in apps.items():
        if name.lower() in query.lower():
            try:
                if os.name == "nt":
                    os.startfile(cmd)  # type: ignore[attr-defined]
                else:
                    subprocess.Popen([cmd])
                return f"Launching {name}"
            except Exception as e:
                return f"Failed to launch {name}: {e}"
    return "App not found in apps.json. Edit data/apps.json to add it."


def set_timer(seconds):
    def _ding():
        time.sleep(seconds)
        say("Time's up!", also_print=True)
    threading.Thread(target=_ding, daemon=True).start()
    return f"Timer set for {seconds} seconds."


def parse_timer(cmd):
    # e.g., "set a timer for 2 minutes and 30 seconds"
    m = re.search(r"timer .*?(\d+)\s*(second|seconds|min|minute|minutes|hour|hours)", cmd, re.I)
    if not m:
        return None
    num = int(m.group(1))
    unit = m.group(2).lower()
    factor = 1
    if unit.startswith("min"):
        factor = 60
    elif unit.startswith("hour"):
        factor = 3600
    return num * factor


def intent_router(text):
    t = text.lower().strip()

    # Exit
    if t in {"exit", "quit", "bye", "stop"}:
        return ("exit", "Goodbye!")

    # Time & date
    if "time" in t:
        now = _dt.datetime.now().strftime("%I:%M %p")
        return ("say", f"The time is {now}.")
    if any(k in t for k in ["date", "day today"]):
        today = _dt.date.today().strftime("%A, %B %d, %Y")
        return ("say", f"Today is {today}.")

    # Websites
    if t.startswith("open ") or "open " in t or "launch " in t:
        return ("say", open_website(t))

    # Search
    if t.startswith("search ") or t.startswith("google "):
        q = re.sub(r"^(search|google)\s+", "", t, flags=re.I)
        url = f"https://www.google.com/search?q={webbrowser.quote(q)}"
        webbrowser.open(url)
        return ("say", f"Searching for {q}")

    # Notes
    if t.startswith("note ") or t.startswith("remember "):
        content = re.sub(r"^(note|remember)\s+", "", t, flags=re.I)
        note = add_note(content)
        return ("say", f"Saved note at {note['ts']}.")
    if "show notes" in t or "list notes" in t:
        return ("say", list_notes())
    if "clear notes" in t or "delete notes" in t:
        return ("say", clear_notes())

    # Apps
    if "launch" in t or "open app" in t or "start" in t:
        return ("say", open_application(t))

    # Timer
    if "timer" in t:
        seconds = parse_timer(t)
        if seconds:
            return ("say", set_timer(seconds))
        else:
            return ("say", "Say: set a timer for 5 minutes.")

    # Small talk
    if any(k in t for k in ["hello", "hi jarvis", "hey jarvis"]):
        return ("say", "Hello! How can I help?")
    if "your name" in t:
        return ("say", "I'm Jarvis. Your Python assistant.")

    # Default
    return ("say", "I didn't catch that. Try: 'open youtube', 'search AI', 'note buy milk', 'set a timer for 2 minutes', 'show notes'.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", action="store_true", help="Force text mode (no microphone)")
    args = parser.parse_args()

    voice_ok = (not args.text) and (sr is not None)
    say("Jarvis online.", also_print=True)

    if voice_ok:
        try:
            rec = sr.Recognizer()
            mic = sr.Microphone()
        except Exception as e:
            print(f"(Voice mode unavailable: {e})")
            voice_ok = False

    while True:
        try:
            user_text = listen_voice_mode(rec, mic) if voice_ok else listen_text_mode()
            if not user_text:
                continue
            action, message = intent_router(user_text)
            say(message, also_print=True)
            if action == "exit":
                break
        except (KeyboardInterrupt, EOFError):
            print("\nExiting...")
            break
        except Exception as e:
            print(f"(error: {e})")


if __name__ == "__main__":
    main()
