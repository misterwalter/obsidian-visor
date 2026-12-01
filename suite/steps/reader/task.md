You are continuing a small command-line story reader in Python 3, using only the standard library. It is built in several rounds, each with a new task, and each round starts with no memory of the last: what is in this folder is what the earlier rounds left. Read what is there first. Keep the code clear and small, and keep what already works working.

This round, write `reader.py`, a program run like this:

    python3 reader.py FOLDER list
    python3 reader.py FOLDER read TITLE [PAGE]

`FOLDER` is a folder of stories, read with the `library.py` and `pages.py` already here. Pages are 60 characters wide and 20 lines tall.

- `list` prints one line per story, in the library's order, as `TITLE (N words)`.
- `read TITLE` prints one page of the story with that title (title matched ignoring upper and lower case): the page's lines, then a line `-- page P of N --`. With `PAGE` (counted from 1) it prints that page; without, it prints the page the bookmark for that story says, or page 1 if there is none.
- After showing a page, the reader remembers the next one, so that `read TITLE` again shows the following page (the bookmark stops at the last page). Bookmarks are kept in a file named `.bookmarks.json` inside FOLDER.
- A title that no story has prints `No story called "TITLE".` and the program exits with status 1. A page that does not exist prints `No page P: the story has N pages.` and exits with status 1.

Try it on the stories in `stories/` and make sure it works. When you are done, say in your final message what you made and how you checked it.
