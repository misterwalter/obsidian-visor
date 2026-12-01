You are continuing a small command-line story reader in Python 3, using only the standard library. It is built in several rounds, each with a new task, and each round starts with no memory of the last: what is in this folder is what the earlier rounds left. Read what is there first. Keep the code clear and small, and keep what already works working.

This round, add two commands to `reader.py`:

    python3 reader.py FOLDER search WORD
    python3 reader.py FOLDER chapters TITLE

- `search WORD` looks through every story, and for each page that contains WORD (ignoring upper and lower case, anywhere in the page's text, even inside a longer word) prints a line `TITLE: page P`. Stories come in the library's order, and pages in page order. If nothing is found it prints `Nothing found.`
- Some stories are divided into chapters: a line of the text that begins with `## ` is a chapter heading. `chapters TITLE` prints one line per chapter, `CHAPTER TITLE (page P)`, where the heading is without its `## ` and P is the page the heading line is on. A story with no chapter headings prints `No chapters.` A title that no story has prints `No story called "TITLE".` and exits with status 1, as `read` does.

Try it on the stories in `stories/` and make sure it works. When you are done, say in your final message what you made and how you checked it.
