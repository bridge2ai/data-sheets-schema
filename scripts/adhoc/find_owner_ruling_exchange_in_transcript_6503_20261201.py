# Purpose: print, from a session transcript (jsonl), the messages that contain the question
# "Is your ruling no", with their roles and timestamps, so that the selection record can
# quote the exchange behind the VOICE ruling (issue 6503, finding P2-1).
# What it selects: text parts of events of type user or assistant that contain the phrase
# once asterisks (emphasis marks) are removed; the text is printed without them.
# Side-chain and meta events are skipped. A user-role text is printed whole when it is
# shorter than 4000 characters and is not a tool result; of an assistant-role text only the
# paragraphs that contain the phrase are printed. The role is the transcript's own field:
# the script cannot show who typed a user-role text.
# Input: the path of the transcript. Output: role, timestamp and text on stdout. Reads only.
# Date: 2026-12-01.
import json
import sys

PHRASE = 'Is your ruling no'


def texts(event):
    content = (event.get('message') or {}).get('content')
    if isinstance(content, str):
        return [content]
    if isinstance(content, list):
        return [part.get('text') or '' for part in content
                if isinstance(part, dict) and part.get('type') == 'text']
    return []


def main(path):
    with open(path, encoding='utf-8') as handle:
        for line in handle:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            role = event.get('type')
            if role not in ('user', 'assistant') or event.get('isSidechain') or event.get('isMeta'):
                continue
            for text in texts(event):
                text = text.replace('*', '')
                if PHRASE not in text:
                    continue
                if role == 'user':
                    if 'tool_use_id' in text or len(text) >= 4000:
                        continue
                    shown = text
                else:
                    shown = '\n\n'.join(part for part in text.split('\n\n') if PHRASE in part)
                print('===', role, event.get('timestamp'))
                print(shown)


if __name__ == '__main__':
    main(sys.argv[1])
