"""Local hidden input, including explicit Ctrl+V paste in a Windows console.

The clipboard is read only by the local foreground tool when its user presses
Ctrl+V. Its content is never printed, sent to chat, or placed in command arguments.
"""
import getpass
import os
import sys
import warnings


def clipboard_text():
    import win32clipboard
    win32clipboard.OpenClipboard()
    try: return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
    finally: win32clipboard.CloseClipboard()


def read_windows(getch, paste, emit):
    chars = []
    while True:
        ch = getch()
        if ch in ('\r', '\n'):
            emit('\n'); return ''.join(chars)
        if ch == '\x03': raise KeyboardInterrupt
        if ch in ('\x04', '\x1a'): raise EOFError
        if ch in ('\x00', '\xe0'): getch(); continue
        if ch in ('\b', '\x7f'):
            if chars: chars.pop()
        elif ch == '\x16':
            text = paste()
            if not isinstance(text, str) or any(ord(c) < 32 or ord(c) == 127 for c in text):
                raise ValueError('Clipboard is not a single-line credential')
            chars.extend(text)
        elif ord(ch) < 32:
            raise ValueError('Control characters are forbidden in credentials')
        else: chars.append(ch)


def hidden_key(prompt):
    if os.name == 'nt':
        if not sys.stdin.isatty(): raise RuntimeError('A local interactive terminal is required')
        import msvcrt
        sys.stderr.write(prompt); sys.stderr.flush()
        return read_windows(msvcrt.getwch, clipboard_text,
                            lambda text: (sys.stderr.write(text), sys.stderr.flush()))
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        return getpass.getpass(prompt)
