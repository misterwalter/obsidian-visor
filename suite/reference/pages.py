"""Splitting a story into pages."""


def paginate(text, width, height):
    """Pages of a story: a list of pages, each a list of lines. A line holds at most `width` characters, broken
    between words (a word longer than a line is cut into pieces that fit); a page holds at most `height` lines.
    A blank line between paragraphs is an empty line in the page, but a page never begins with one."""
    lines = []
    for paragraph in text.replace("\r\n", "\n").split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        line = ""
        for word in words:
            while len(word) > width:
                if line:
                    lines.append(line)
                    line = ""
                lines.append(word[:width])
                word = word[width:]
            if line and len(line) + 1 + len(word) > width:
                lines.append(line)
                line = word
            else:
                line = f"{line} {word}" if line else word
        if line:
            lines.append(line)
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    pages = []
    for line in lines:
        if not pages or len(pages[-1]) == height:
            if line == "" and pages:
                continue
            pages.append([])
        pages[-1].append(line)
    return pages
