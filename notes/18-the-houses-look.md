# 18. The house's look

Samay's page had its own colours and its own fonts, and no way back to
where you came from. It now has the look Sarathi's page has (Sarathi's
notes/45): the same colours and fonts, समय hanging from a line that runs
across the page, and the same menu beside it.

**RUNS HANG FROM A LINE.** Each schedule is a line on the timeline. What
ran hangs from it filled; what will run is hollow. Length says it as well
as colour: nothing new is short, a failure hangs lowest. A schedule that
runs too often for its marks to stand apart gets thin strokes.

**THE MENU IS SARATHI'S, AND SO ARE THE KEYS.** Samay knows nothing of the
other programs. Sarathi opens this page with its own address and the
menu's words after the key (`#token=…&house=…&menu=…`), and `house.js`
draws the menu from them. Each program in it is a link back to Sarathi
(`#open=vidhi`), which has that program's key and sends you on. So no
program's page ever holds another's key. `samay serve` opened by itself
has no menu.

**ONLY THIS COMPUTER'S ADDRESS.** The page remembers where the house is. A
link made elsewhere could have named a copy of it, and left a menu leading
there. So the address is taken only when its host is the page's own.

**FEWER BUTTONS.** Each schedule had seven. **Time** and **Delete** moved
into **Change**: a time limit is one more thing about the schedule, and
deleting is not something to sit beside Pause.

`house.css`, `house.js` and `fonts/` are the same files in each program
that has this look. Change one, and copy it to the others.
