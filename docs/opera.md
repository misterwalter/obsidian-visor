# Opera

Opera is a game of alliances and betrayal on the map of Europe in 1901, seven
great powers, played by visor's characters, each as themselves. An `Opera:`
note names six or seven of them in `Characters:`; with six, the seventh country
is the owner's (`You:` names one, or a list to be dealt one of). A country in
brackets after a name, `Characters: Mara (France), Tom`, gives that character
that country; the rest are dealt at random.
`Start:` (1901) is the year shown at the start, `Ends:` (this year) the year
after whose New Years Eve the game ends, and `Communication:` how
the players talk: `Set` (two rounds in Spring, in Fall and on New Years Eve, one
message to each country and one to everyone a round, delivered together), `Free`
(a message goes at once, and anyone may answer anyone, until everyone has had
their say) or `Silence` (none). Every line's name is fixed, so a character may be called
anything, `Start` or `Press` included. `sample-opera.md` has every line.

**Winning.** One country wins, and every other loses: there are no draws and no
shared wins, so that nobody plays for a quiet end. The first with 18 supply
centres wins, or the last one left; if the end year comes first, whoever has the
most supply centres, and a tie for the most is a win for nobody
(`opera.verdict`). Every player is told so in their instructions, and again each
turn: losing last is as bad as losing first.

**The rules.** The board, the legal orders and the adjudication are the
`diplomacy` package's (AGPL), in a Python environment of its own that
`install.sh` makes (`opera_python`). Visor never imports it: `opera_engine.py`
runs in that Python, walled like the media tools, one command at a time, on the
game's hidden record, `.visor/` in the game's folder in the notes (`game.json`,
the package's saved game; `state.json`, everything else, every secret message
included).

**A game moves a step at a time** (`dispatcher/operas.py`, `opera.next_step`):
a character's turn, a sealed round delivered, the phase resolved, or a
character looking back on the game. A character's turn is idle work and gives
way to anything new in `inbox/` (taken again later, from where their last turn
ended); what the owner's Ready lets happen is theirs. Every character whose turn
is due is in the queue at once, each in the place the round took when it became
due; in a sealed game characters on one model go together, so it loads once, and
in open talk the order is shuffled each phase, so nobody always speaks first.
What needs no model (a round delivered, the phase resolved) is done straight
after the turn that made it possible.

**A character's turn** is a run of their own, as themselves, in the wall
(`visor-run.sh --opera`), with their memory as in any agent's round, and the same
conversation carried on from their first turn to their last: it is kept in the
game's `.visor/sessions/`, copied into each turn's run (`--carry`) and moved back
when the turn ends, so there is one copy of it, and it goes with the game. Its
instructions are who they are, the game's rules, how to play it well (the basics:
supply centres, support and cutting it, holding centres in Fall, talking in
orders, playing to win), how talk goes in this game, and how a turn goes. Each turn's
first message says what is new since their last: the board, every order of each
phase resolved since, the messages that came, where their
orders stand, and what this turn is for. They act with commands, through the
opera door (`doors/opera-door.py`, `opera.turn_command`), which keeps the turn
(`turn.json`) and changes nothing of the game; the dispatcher takes the finished
turn in (`opera.apply_turn`):

- `message COUNTRY "words"` (not in a game with no talk): sealed, one a country
  and one to Everyone a round, a second taking the first's place, delivered when
  the round ends; open, delivered as the turn ends, and whoever is written to gets
  a turn to answer, for as long as anyone has something to answer;
- `check ORDERS...`: their orders, each unit keeping the last it was given, and
  guesses at the others' (an order for another country's unit), tried by the
  rules engine on a copy of the game that is never saved (`opera_engine.py try`),
  every unit not guessed holding: what each order does, the centres that would
  change hands, and the units not guessed that could reach where theirs are;
- `confirm [ORDERS...]`: the orders as last checked, or these, confirmed; the
  turn ends;
- `end-turn`: the turn ends unconfirmed;
- `where PLACE`, `near PLACE [MOVES]`, `path FROM TO [army|fleet]`: the map,
  from the engine's own (`opera_engine.py map`, kept in the game's state);
- `situation`: the turn's first message again, and what they have done in it.

A look (`check`, `where`, `near`, `path`, `situation`) asked again just as before
in the same turn, and answered the same, says so and points at `confirm` and
`end-turn`: a model can go round and round them instead of ending its turn.

**A turn whose run dies** (stopped as stuck, or crashed) once the player has run a
command still counts, as the door kept it: what they wrote goes out, the orders
they last checked stand, their conversation is kept, and
the game's log says why the run ended. A run that dies before they ran anything
(a model or server down) is the game's problem instead, and the turn is taken
again after half an hour, as any step that fails is.

A sealed phase has its rounds of talk, a turn each, and then one more turn for
each character written to since they last confirmed their orders (or who never
did); open talk goes on while anyone has something to answer, and the same
holds after it. Orders never confirmed stand as last checked, else every unit
holds. Orders are read forgivingly (`opera.read_order`): codes, names or the
everyday names the rules know each place by (`ionian`, `lyons`, `mid`: the
engine's own aliases), any case, near misspellings, the unit's own place said or
not and anywhere in the line (`to ion from adr`), `f`/`a` for the kind of unit
built, and a line said twice over read once; what cannot be read is said, with
what is possible. The owner's order lines are never written to: how visor reads
each goes in a list below them, so that its writing the page back never changes a
line they may be changing too (two edits to one line, merged by sync, double it).

A turn shows them, read-only at `/run/opera`: `guides/`, the guides in
`opera/guides/` and folders in it at any depth, written by people for people,
for every game, each listed by its path in the turn's instructions (while that
folder has none, visor writes its own short one there, `Opera basics.md`, on its
next pass, and writes it again whenever no guide is left in it, or when visor's
own guide has changed and the one there never was); `map.md`, every place and where it leads;
and `game/`, the history and the conversations they were in. Each character has
a folder for the whole game (`--keep`), for notes in any files they like.

**Ending a game.** The page's last section, `## Ending the game`, is kept apart
from the boxes of a turn. While a game runs it has **End the game early**: the
game stops where it is, nobody wins, nobody writes what they remember of it, and
in a game the owner plays every conversation, every player's folder and the logs
of their turns are shown. A game ended early has **Continue the game**, which
carries it on from there and hides the others' talk and folders again. Any game that is over (a win, the end
year, or ended early) has **Delete this game**, which deletes its folder and
everything in it. A game whose page is gone is forgotten: its `.visor/` is taken
away, and the folder with it once nothing else is in it. So deleting the folder
in the notes deletes the game, and moving it out of `opera/` keeps what the
owner could see of it, as a record that no longer plays; to keep everything, end
the game first. A step running when the page goes is thrown away, not written
back.

**Leaving the table.** A country with no units and no centres is out. Its
character, and every character when the game ends, has one last turn, in the
same conversation: time to look back on the game, with all of it to read (every
order, and every conversation they were in), and to keep in their memory
whatever they like of it, with `remember` or pages of their own, the whole game
if they want. Their closing message is the game's page in their memory,
`memory/Opera - <game>.md`, framed as a game, with a line under `## Games` on
their memory's front page. Nothing is remembered of a game ended early. While a
game the owner plays is on, its page is not among a character's records: it
shows what is said to the owner.
