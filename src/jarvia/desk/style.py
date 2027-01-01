"""The colours of the window, and its one style sheet. No other file in `desk/` names a colour."""

BACKGROUND = "#0d1117"
TEXT = "#c9d1d9"
SURE_WORDS = "#ffffff"
GUESSED_WORDS = "#5d6773"
LAST_ANSWER = "#8b949e"
FIELD_BACKGROUND = "#161b22"
BORDER = "#30363d"
# The light blue of a link. It reads well on both bubbles and on the background.
LINK = "#79c0ff"

ORB_RESTING = "#2bb8c9"
ORB_LISTENING = "#7ef0e0"
ORB_THINKING = "#b392f0"
ORB_SPEAKING = "#f0b429"
ORB_FAILED = "#f85149"

CARD_WORKING = "#58a6ff"
CARD_ASKS = "#f0b429"
CARD_DONE = "#3fb950"
CARD_IDLE = "#6e7681"
# The grey of a line with no data, such as `No sessions yet.`
EMPTY_LINE = CARD_IDLE
# The teal of the card and the line of the session that the owner is connected to.
CONNECTED = ORB_RESTING

CHAT_OWNER_BUBBLE = "#1f3a5f"
CHAT_OTHER_BUBBLE = FIELD_BACKGROUND

BUTTON_ICON = TEXT
BUTTON_ICON_MUTED = ORB_FAILED
# The bin of the button that deletes a thread.
DELETE_ICON = LAST_ANSWER

TRAY_IDLE = "#4a7bd0"
TRAY_THINKING = "#d09a2a"
TRAY_SPEAKING = "#3aa05a"
TRAY_LISTENING = "#2a9fb0"
TRAY_UNREAD = "#b44fc0"
TRAY_FAILED = "#c83c3c"
TRAY_LETTER = "#ffffff"

WINDOW_STYLE_SHEET = f"""
QWidget {{
    background-color: {BACKGROUND};
    color: {TEXT};
}}
QLabel#ownerWords {{
    font-size: 22px;
}}
QLabel#lastAnswer {{
    color: {TEXT};
    font-size: 15px;
    padding-left: 24px;
    padding-right: 24px;
}}
QLabel#stateWord {{
    font-size: 11px;
}}
QPlainTextEdit, QLineEdit, QPushButton {{
    background-color: {FIELD_BACKGROUND};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 4px;
}}
QPushButton:checked {{
    border-color: {ORB_RESTING};
}}
QLabel#columnTitle {{
    color: {LAST_ANSWER};
    font-size: 11px;
}}
QLabel#emptyLine {{
    color: {EMPTY_LINE};
}}
QLabel#note {{
    border-top: 1px solid {BORDER};
    padding-top: 6px;
}}
QLabel#cardLine {{
    color: {LAST_ANSWER};
    font-size: 11px;
}}
QFrame#sessionCard {{
    border: 1px solid {BORDER};
    border-radius: 4px;
}}
QFrame#sessionCard[asks="true"] {{
    border-color: {CARD_ASKS};
}}
QFrame#sessionCard[connected="true"] {{
    border: 2px solid {CONNECTED};
}}
QLabel#connectedTo {{
    color: {CONNECTED};
}}
QFrame#sessionCard QLabel {{
    border: none;
}}
QLabel#questionTitle {{
    color: {CARD_ASKS};
}}
QFrame#threadRow {{
    border: 1px solid {BORDER};
    border-radius: 4px;
}}
QFrame#threadRow QLabel {{
    border: none;
}}
QLabel#threadTitle, QLabel#openThreadTitle {{
    font-weight: bold;
}}
QLabel#threadLine {{
    color: {LAST_ANSWER};
    font-size: 11px;
}}
QLabel#chatOwnerBubble {{
    background-color: {CHAT_OWNER_BUBBLE};
    color: {TEXT};
    border-radius: 8px;
    padding: 6px;
}}
QLabel#chatOtherBubble {{
    background-color: {CHAT_OTHER_BUBBLE};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px;
}}
QPushButton#deleteThread {{
    border: none;
    background-color: transparent;
}}
QPushButton#deleteThread:hover {{
    background-color: {FIELD_BACKGROUND};
}}
QLabel#chatLineHead, QLabel#chatNote {{
    color: {LAST_ANSWER};
    font-size: 11px;
}}
"""
