You are building a small command-line story reader in Python 3, using only the standard library. It is built in several rounds, each with a new task, and each round starts with no memory of the last: what you leave in this folder is what the next round has. Keep the code clear and small enough to pick up again, and keep it working.

The folder has a `stories/` folder of stories written earlier. Each is a text file whose first line is the story's title (it may begin with `#` marks) and whose remaining lines are its text.

This round, write `library.py` with two functions:

- `load_story(path)` reads one story file and returns a dict: `{"title": str, "text": str, "words": int}`. The title is the first non-blank line with any leading `#` marks and spaces taken off. The text is everything after that line, with blank space trimmed from its start and end. `words` is the number of whitespace-separated words in the text.
- `load_library(folder)` returns the stories of every `.md` and `.txt` file in a folder (not in folders inside it, and not files whose names begin with a dot) as a list of those dicts, sorted by title ignoring upper and lower case, and for equal titles by file name. An empty folder gives an empty list.

Try it on the stories in `stories/` and make sure it works. When you are done, say in your final message what you made and how you checked it.
