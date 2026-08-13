SMALL_CAPS = {
    'a': 'ᴀ', 'b': 'ʙ', 'c': 'ᴄ', 'd': 'ᴅ', 'e': 'ᴇ', 'f': 'ғ', 'g': 'ɢ',
    'h': 'ʜ', 'i': 'ɪ', 'j': 'ᴊ', 'k': 'ᴋ', 'l': 'ʟ', 'm': 'ᴍ', 'n': 'ɴ',
    'o': 'ᴏ', 'p': 'ᴘ', 'q': 'Q', 'r': 'ʀ', 's': 'ꜱ', 't': 'ᴛ', 'u': 'ᴜ',
    'v': 'ᴠ', 'w': 'ᴡ', 'x': 'x', 'y': 'ʏ', 'z': 'ᴢ',
    'A': 'ᴀ', 'B': 'ʙ', 'C': 'ᴄ', 'D': 'ᴅ', 'E': 'ᴇ', 'F': 'ғ', 'G': 'ɢ',
    'H': 'ʜ', 'I': 'ɪ', 'J': 'ᴊ', 'K': 'ᴋ', 'L': 'ʟ', 'M': 'ᴍ', 'N': 'ɴ',
    'O': 'ᴏ', 'P': 'ᴘ', 'Q': 'Q', 'R': 'ʀ', 'S': 'ꜱ', 'T': 'ᴛ', 'U': 'ᴜ',
    'V': 'ᴠ', 'W': 'ᴡ', 'X': 'x', 'Y': 'ʏ', 'Z': 'ᴢ',
}

def sc(text: str) -> str:
    return ''.join(SMALL_CAPS.get(c, c) for c in str(text))

DIVIDER = '━━━━━━━━━━━━━━━━━━━━━━━━━━'

def box(title: str, lines: list, emoji: str = '🔷') -> str:
    header = f"{DIVIDER}\n   {emoji} {sc(title)}\n{DIVIDER}"
    processed = []
    for line in lines:
        if isinstance(line, str) and line == DIVIDER:
            processed.append(line)
        elif isinstance(line, str) and line == '':
            processed.append('')
        else:
            processed.append(sc(str(line)))
    body = '\n'.join(processed)
    footer = DIVIDER
    return f"{header}\n{body}\n{footer}"

def field(label: str, value, emoji: str = 'ℹ️') -> str:
    label_sc = sc(label)
    value_sc = sc(str(value))
    return f"{emoji} {label_sc:<12}: {value_sc}"
