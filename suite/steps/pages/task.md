You are continuing a small command-line story reader in Python 3, using only the standard library. It is built in several rounds, each with a new task, and each round starts with no memory of the last: what is in this folder is what the earlier rounds left. Read what is there first. Keep the code clear and small, and keep what already works working.

This round, write `pages.py` with one function:

`paginate(text, width, height)` splits a story's text into pages, and returns a list of pages, each page a list of lines (strings).

- A line holds at most `width` characters, and is broken between words. Fill each line with as many words as fit, separated by single spaces.
- A page holds at most `height` lines. Fill each page before starting the next.
- Paragraphs in the text are separated by a blank line. In the pages that is an empty string line between the paragraphs, but a page never begins with an empty line.
- All the words are kept, in order.

Try it on the stories in `stories/`, with a width of 60 and a height of 20, and make sure it works. When you are done, say in your final message what you made and how you checked it.
