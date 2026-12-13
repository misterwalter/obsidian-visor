#!/usr/bin/env python3
"""Keeping the galleries (gallery.py): a `_gallery.md` in every folder of the notes that holds media, or none, as VISOR.md's
`Galleries` box says.

Every pass, visor works out what each folder's gallery should hold and writes the ones that changed, so a new
picture is in its folder's gallery within a pass or two. What a gallery was last written as is remembered
between passes, so a pass that finds nothing new reads and writes nothing; once an hour, and whenever the box
is ticked or unticked, every gallery is read afresh, in case one was changed without visor seeing it. Unticked,
visor takes its galleries away in the pass after it reads the box, and looks again once an hour.
"""

import time

import gallery
from dispatcher.notes import write_file

AFRESH = 3600   # seconds between reading every gallery afresh


class Galleries:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    def sync_galleries(self):
        on = bool(self.galleries)
        now = time.time()
        fresh = getattr(self, "_gallery_on", None) != on or now - getattr(self, "_gallery_read", 0) >= AFRESH
        if fresh:
            self._gallery_known, self._gallery_read, self._gallery_on = {}, now, on
        elif not on:
            return  # taken away already; looked at again within the hour
        done = gallery.apply(self.tasks, write_file, on=on, known=self._gallery_known, skip=self.apart())
        if done["written"] or done["removed"]:
            self.log(f"galleries: {done['written']} written, {done['removed']} taken away")
        said = getattr(self, "_gallery_said", set())
        for path in done["left"]:
            if path not in said:
                self.log(f"galleries: {path} holds more than visor's links and embeds, so it is yours: left alone")
                said.add(path)
        self._gallery_said = said
