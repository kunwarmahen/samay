# samay — the clock that asks your agent to do something later

[![tests](https://github.com/kunwarmahen/samay/actions/workflows/tests.yml/badge.svg)](https://github.com/kunwarmahen/samay/actions/workflows/tests.yml)

"Check my email every two hours and tell me if anything needs me."
"Every weekday at 8, see what's new on my X timeline."

An agent can do either of those once, while you watch. **Samay** is
what makes it happen on a schedule, while you don't. It keeps a list
of schedules, wakes up when one is due, asks [Yantra](https://github.com/kunwarmahen/yantra)
to do the work, writes down what came back, and leaves you a record
you can read, pause, or delete.

### Samay or Prahari?

[Prahari](https://github.com/kunwarmahen/prahari), a sibling, also
repeats things, so here is the line between them. Ask *is this about a
time, or about something happening?*

| You say | It's | Use |
|---|---|---|
| "Every weekday at 8, see what's new on my X timeline" | something done **at a time** | **Samay**: at each time the agent does the whole job |
| "Check my email every two hours and tell me if anything needs me" | a judgement, **at a time** | **Samay**: "needs me" takes the agent's reading every time |
| "Tell me when ALAB drops under $50" | **waiting** for something to happen | **Prahari**: it peeks with no model and wakes the agent only when it happens |
| "Tell me as soon as the bank writes" | **waiting** | **Prahari**, with a mailbox that says so the moment mail lands |

The difference is what each repeat costs. A Samay run is a whole agent
turn, a model and all, which is right for a summary or a judgement. A
Prahari look is one tool call with no model, which is right for "has it
happened yet?", asked a hundred times. You don't have to pick: ask your
agent in plain words, and it is told the same line.

## The name

**samay** — समय (Sanskrit *samaya*; said roughly *suh-my*).

In Hindi, *samay* simply means **time**: *kya samay hua hai?* is
"what time is it?". The Sanskrit *samaya* it comes from means more than that: *a
coming together*, *an agreement*, and **the appointed time**, the
moment two parties settled on. That's this program's whole job. You
and your agent agree on something ("every weekday at 8, check X"),
and Samay keeps the appointment.

```
            ┌─────────────────────────────┐
  samay add │  schedules      runs        │  samay list / runs / show
  ─────────▶│  (what to do,   (what       │◀─────────────────────────
            │   and when)      happened)  │
            └──────┬──────────────▲───────┘
                   │ due          │ answer, cost, what it needed
                   ▼              │
            yantra --json --unattended --prompt "..."
                   │
                   └─▶ the browser, your mail, your skills ...
```

**Samay never does the work itself.** It's a clock and a logbook.
Opening a browser, reading mail, running a skill: that's always a
Yantra turn, the same one you'd get by typing the prompt yourself.
Samay starts Yantra as a program and reads the one JSON object it
prints. It imports nothing from Yantra and has no dependencies of its
own.

How it's built, and why, is in the notes:
[01 — a clock and a logbook](notes/01-a-clock-and-a-logbook.md);
[02 — as the person](notes/02-as-the-person.md), the Dvara road, and
how an answer reaches somebody who wasn't asked;
[03 — offered, then accepted](notes/03-offered-then-accepted.md), the
page, and the tools an agent uses to suggest a schedule;
[04 — new against what was told](notes/04-new-against-what-was-told.md),
what a `when_new` run is shown so it can tell what's new;
[05 — a lock, not a pid](notes/05-a-lock-not-a-pid.md), how "is the
clock running?" stays right after a crash and from another container.

## Works with

* **[Yantra](https://github.com/kunwarmahen/yantra)** does every run: Samay starts `yantra --json
  --unattended` (the direct road). Yantra also finds Samay by itself, so
  the agent can offer a schedule, with a card in words and a Schedules
  panel in `yantra --web` (Yantra's notes 115 and 116).
* **[dvara](https://github.com/kunwarmahen/dvara)** is the other road: a run as a person, on their
  allowance, answered on their Telegram (see *Two roads* below). With
  `dvara --samay`, a person's agent can offer a schedule in the chat
  (dvara's [tutorial §15](https://github.com/kunwarmahen/dvara/blob/main/TUTORIAL.md)).
* **[Prahari](https://github.com/kunwarmahen/prahari)** is the other half of "later": a schedule does
  something at a time, a watch waits for something to happen ("tell me
  when the price drops under $50") and looks with no model, waking the
  agent only when it does. An agent offered both is told which fits.
* **[Setu](https://github.com/kunwarmahen/setu)** is reached through Yantra: a direct-road run is an
  ordinary Yantra run, so it can read the accounts Setu keeps without
  asking. On the Dvara road a run reaches the person's own accounts,
  when dvara gives them a Setu folder ([dvara's note 19](https://github.com/kunwarmahen/dvara/blob/main/notes/19-their-own-accounts.md)).

## Setup

```bash
uv sync
# Tell Samay how to start Yantra, and where (Yantra reads .env from there):
export SAMAY_YANTRA=~/yantra/.venv/bin/yantra
export SAMAY_YANTRA_HOME=~/yantra
```

Local models and cloud ones are both fine. Samay doesn't choose: the
Yantra it starts uses whatever its `.env` says. To run schedules on
your own Ollama box, put `YANTRA_PROVIDER=ollama` and
`OLLAMA_MODEL=qwen3.8:latest` in Yantra's `.env`, or in Samay's
environment, which the runs inherit.

## Using it

```bash
# what a 'when' means, before anything is saved
samay preview "at 08:00 on weekdays"
#   at 08:00, Mon–Fri -- next: Mon 5 Oct 08:00, Tue 6 Oct 08:00, Wed 7 Oct 08:00 (America/New_York)

# a plain question every two hours, told to you only when there is news
samay add "Any mail that needs me today? Say who and why." --when "every 2h"

# a browser check: the browser tools are allowed ahead of time
samay add "Open https://news.ycombinator.com and tell me the top 3 stories." \
      --when "at 08:00 on weekdays" --allow-tools 'browser_*' --notify always

# run the clock, and its page (keep it running: nothing runs on time otherwise)
samay serve
#   page: http://127.0.0.1:8780/#token=…     open this once; the browser keeps it

# see, check, stop, take back
samay list
samay runs                 # newest first, every schedule
samay show 67cad6f8        # one schedule in full (an id's first few letters do too)
samay run-now 67cad6f8     # once, now, here -- and wait for it
samay pause 67cad6f8
samay resume 67cad6f8      # its next time is worked out from now
samay edit 67cad6f8 --when "at 08:00 on weekdays"   # change it in place: its runs stay
samay edit 67cad6f8 --prompt "my brief, and the weather in Cary" --notify always
samay allow 67cad6f8 'web_fetch'   # one more tool it may use unasked, next run on
samay limits 67cad6f8 --time-limit 1800   # runs came back "too long": 30 min of work
samay rm 67cad6f8          # the schedule and its history
samay rm 67cad6f8 --keep-runs   # gone, never runs again, but `samay runs 67cad6f8` still reads what it said
```

`samay list` looks like this:

```
67cad6f8  active  at 08:00, Mon–Fri -- next: Mon 5 Oct 08:00, Tue 6 Oct 08:00, Wed 7 Oct 08:00 (America/New_York)
          Open https://news.ycombinator.com with the browser and tell me the titles of the top 3…
          last: ok  Sun 4 Oct 20:42  'Here are the top 3 stories on Hacker News right now: 1. Run…'
```

Every command takes `--json`, for a page or a program to read.

**Removed means its history too, unless you say keep it.** What is kept
about something you asked to be gone isn't yours to find later, so `rm`
takes the runs with it. `--keep-runs` is the other wish -- the brief is
done with, but what it said all last month is worth having: the
schedule leaves every list and never runs again, its runs stay under its
id, and anything that would change it says *"was removed (its runs were
kept)"*. `samay rm ID` again deletes those for good too.

### Keeping it running

`samay serve` in a terminal stops when the terminal closes or the
machine restarts, and nothing tells you until the 08:00 check doesn't
come. On Linux, let systemd keep it running instead:

```bash
# in the shell where SAMAY_YANTRA, SAMAY_DVARA_URL etc. are already set
samay unit --install
#   wrote ~/.config/systemd/user/samay.service
#   wrote ~/.config/samay/samay.env (yours alone): PATH, SAMAY_STATE, SAMAY_YANTRA
#   nothing is started; to start it now and at every login:
systemctl --user daemon-reload
systemctl --user enable --now samay
journalctl --user -u samay -f            # what it says, including the page's address
loginctl enable-linger $USER             # optional: keep it running when you log out
```

A service starts with almost nothing set, so `--install` copies this
shell's `SAMAY_*` and `YANTRA_*` settings, and its `PATH`, into
`samay.env`. That file can hold tokens, so only you can read it; the
unit itself holds no setting. Change a setting by running `--install`
again from a shell that has it, then `systemctl --user restart samay`.
`samay unit` without `--install` only prints the unit. Nothing is
started for you: whether a program keeps running while you're logged
out is your decision. The page's address, token included, goes to your
own journal, the same as it would to your terminal.

### The page

`samay serve` also serves a page, at the address it prints. At the top
is a timeline with *now* in the middle. Each schedule is a line, and its
runs hang from it: on the left the last 24 hours, a filled mark for every
run that happened, coloured by how it went (done, nothing new, needs you,
failed, which also hangs lowest), and on the right the next 24 hours, a
hollow mark for every run due. Each line is named at the
left. **Week** stretches both sides to seven days. Drag it sideways to
look further back (up to 60 days) or ahead (up to 14, as far as Samay
lists times ahead); zoom with **+** and **−**, a pinch, or Ctrl and the
wheel, from two hours either side to two weeks. A plain wheel still
scrolls the page. With the timeline focused, the arrow keys move it,
**+** and **−** zoom and **0** comes back. Off *now*, the heading names
the stretch shown and **Now** brings you back; what's drawn is fetched
for exactly that stretch once you stop moving. Click a past mark and
that schedule's history opens below; click one to come and the schedule is
highlighted (a drag that ends on one doesn't open it). Then every
schedule: what it does, how often, when it next runs, how its last run
went, and why it's paused if something other than you paused it. Each one
has **Run now**, **Pause** or **Resume**, **Change** and **History**
(every run, with the full answer behind a click). **New schedule** says
your *when* back in words as you type it, before anything is saved, and so
does **Change**: it opens under the schedule with what it does, when, when
it tells you and how many minutes each run may take, and **Save changes**
sends only what you changed. **Delete** is in there too.

Opened from Sarathi's page, it has Sarathi's menu beside it
([notes/18](notes/18-the-houses-look.md)).

![Samay's page: the house's menu at the left, then a timeline with now in the middle, each schedule a line with its past runs hanging from it in colour and its coming ones hollow, then the schedules with how often, when next and how the last run went](docs/page.png)

It listens on localhost only (`--host` to change that, `--port` for
another port, `--port 0` for no page), and every request behind it
needs a token. Any website you visit could send a request to
127.0.0.1, so localhost alone isn't protection. The token is made once
and kept in the state folder, readable by you alone (or set
`SAMAY_TOKEN`). It reaches the page after the `#` in the printed
address, which a browser never sends to a server, so it doesn't end
up in any log.

The page is drawn from a small JSON API, which any program may use:

```
GET    /api/status                      is the clock running; how many schedules
GET    /api/schedules?ahead=DAYS        every schedule, its last run, its times in the next DAYS (1-14, default 1)
POST   /api/preview      {when, tz}     the sentence, before anything is saved
POST   /api/schedules    {prompt, when, notify, allow_tools, runner, agent, as, time_limit}
POST   /api/schedules/ID/pause | /resume | /run      (run answers 202 at once)
POST   /api/schedules/ID/limits  {time_limit, wait}  more time from its next run (the page's Change)
POST   /api/schedules/ID/edit    {prompt?, when?, tz?, notify?, phone_name?}  changed in place (the page's Change)
DELETE /api/schedules/ID[?keep_runs=1]
GET    /api/runs?schedule=ID&limit=N&since=ISO   newest first; since keeps runs at or after a time
GET    /api/runs/ID/steps                       that run, step by step (yantra.steps.v1)
```

### Your agent can offer it

The best moment to set something up is in the middle of a
conversation: "keep an eye on this for me". `samay mcp` is an MCP
server with the tools an agent uses to offer that:

```bash
samay mcp --for local --agent ~/agents/reader    # what a harness starts
```

| Tool | |
|---|---|
| `preview_schedule` | checks a *when* and says it back in words, with the next three times |
| `list_schedules`, `schedule_runs` | what this person has set up, and how it went |
| `create_schedule` | saves one; the prompt is written for the agent's future self; `routine` instead of a prompt starts one of the person's Vidhi routines at each time ([notes/16](notes/16-a-routine-on-time.md)) |
| `change_schedule` | changes one in place: what it asks, when, its zone, when it tells, which phone; its runs and allowed tools stay ([notes/17](notes/17-changed-in-place.md)) |
| `allow_for_schedule` | lets a schedule use a tool it was refused, from its next run |
| `give_schedule_time` | gives a schedule's runs more (or less) time, from its next run, when one came back *too long* |
| `pause_schedule`, `resume_schedule`, `delete_schedule` | |

**The agent proposes and you accept.** The three reading tools are
marked read-only and the seven that change something aren't, so a
harness that honours the mark (Yantra does) asks you before every
create, change, pause, resume, allow and delete. In the browser that's a card, at the
terminal a y/N, on Telegram two buttons. The tools tell the model to
preview first and tell you the sentence, so by the time the card
arrives you've read what it means.

**One person per server.** `--for` is fixed by the harness. The model
has no way to name anyone else, and someone else's schedule is "no
schedule" to every tool. `--agent` and `--runner` are the harness's to
set too: a schedule made while talking to your mail agent runs your
mail agent. There's no run-now tool, because a run is itself an agent
turn, minutes long, and starting one from inside another would hold it
up.

`samay status --json` tells a harness whether Samay is here, whether
its clock is running, how to start `samay mcp`, and where the running
clock sends answers: `dvara` (its address) and `local_to` (who hears a
schedule made at this computer). Those two are the clock's own, written
by `samay serve`, because a harness asks with its own environment.
`recent` counts the last day's runs and names the ones that failed,
timed out or were interrupted (the schedule's words, when, and the run's
summary, never its reply), so `sarathi doctor` can say "the 08:00 inbox
check failed" without reading the logbook.

`samay keeps --json` (`samay.keeps.v1`) says where the schedules and
the logbook are kept, for `sarathi backup`: the state folder, without
the running clock's record (`serve.json`). It answers before the file is
opened, so asking on a fresh computer makes no empty logbook.

**In Yantra, there's nothing to set up.** When `samay` is on `PATH` (or
`YANTRA_SAMAY` names it), Yantra reads `samay status --json` at startup,
starts `samay mcp --for local` itself, and writes the approval card for
a new schedule in words: when, who hears, what each `allow_tools` glob
reaches in that agent, and which of your accounts the run could change
or read, laid out like the new-schedule form on Samay's page, with where
the answer goes. `yantra --web` gets a Schedules panel that uses the
`--json` commands below, so it works whether or not `samay serve` is
running (Yantra's notes/115), and an answers chip for what this
computer's schedules said (Yantra's notes/125).

### Saying when

`--when` takes a short form, or the same thing as JSON, which is what an
agent sends:

| Short form | JSON |
|---|---|
| `every 3h` | `{"every": "3h"}` |
| `every 30m between 09:00-18:00 on mon-fri` | `{"every": "30m", "between": "09:00-18:00", "days": "mon-fri"}` |
| `at 08:00` (or `daily at 8am`) | `{"at": "08:00"}` |
| `at 08:00,20:00 on weekdays` | `{"at": ["08:00", "20:00"], "days": "weekdays"}` |
| `once 2026-10-06T15:00` | `{"once": "2026-10-06T15:00"}` |
| `cron 0 */2 * * *` | `{"cron": "0 */2 * * *"}` |

Times are in your time zone (`--tz`, `$SAMAY_TZ`, `$TZ`, or this
machine's; in a container `$TZ` is what knows yours),
and "08:00" stays 08:00 when the clocks change. When someone moves,
`samay zone asha --from America/New_York --to Europe/London` moves
their schedules that were in the zone they left, so 08:00 is 08:00
where they are now; one they put in another zone on purpose stays.
Dvara does this itself when a person's `zone` changes. Nothing runs more often
than every five minutes, however it's written. A mistake is refused
before anything is saved, with what to write instead:

```
$ samay add "x" --when '{"evry": "3h"}'
error: unknown key(s) evry in "when"; known: every, at, once, cron, between, days
```

### What gets sent to you

`--notify` decides, per schedule:

* `when_new` (default): the agent is asked to reply `NOTHING NEW` when
  it did the check and found nothing worth telling. Those runs are
  kept and not sent. To judge what's new, each run is shown what the
  last one that said something reported (up to 1,500 characters), and
  `NOTHING NEW` counts as the reply's first line or as its verdict on
  the last ([note 04](notes/04-new-against-what-was-told.md)).
* `always`: every answer is sent.
* `never`: everything is kept, nothing is sent.

If a schedule is paused (see below), you're always told, whatever
`--notify` says.

> **Where is "sent"?** Sending needs a channel, and the channels live
> in Dvara, the always-on service Yantra agents live behind. With
> `SAMAY_DVARA_URL` set, answers go to the person's own channels
> (Telegram, and Dvara's web channel) through Dvara, whichever road the
> run took. A schedule made at this computer (`local`) goes to
> `SAMAY_DVARA_ACTOR`; Sarathi sets it to its owner. Without a Dvara,
> runs are kept for `samay runs` and nothing more, and Yantra's page
> still shows them.

### When something goes wrong

| What happened | Recorded as | What Samay does |
|---|---|---|
| Dvara asked you to approve a tool, and you haven't answered yet | `held` | nothing more: you were asked on your channel; answer there and the turn carries on |
| The machine was off at the time | `missed` | runs it late if still within its grace (half its step, at most an hour), otherwise moves on. **Never replays a backlog.** |
| The last run was still going | `skipped` | waits for the next time |
| The browser profile was in use by another Yantra | `busy` | nothing; the next time tries again |
| A site needs you to sign in again, or the agent had a question | `needs_person` | **pauses the schedule** and tells you what's needed |
| It finished, but a tool it reached for wasn't allowed (or you said no) | `refused` | tells you what wasn't allowed and how to allow it (whatever `--notify` says, unless `never`); the schedule goes on |
| It failed 3 times in a row | `failed` | **pauses the schedule** and tells you |
| It ran past its time limit (default 10 minutes, plus the schedule's `wait` when it can ask) | `timed_out` | stops it, browser and all; on the Dvara road the turn may still finish there, and Dvara sends you its answer when it does (unless `--notify never`). Give it longer with `samay limits ID --time-limit SECONDS`, **Change** on the page, or ask your agent |
| Samay stopped while it ran, and came back soon (within the schedule's grace) | the run's own outcome, its detail *carried on after a restart* | **carries it on from its last step**: Yantra saved every step (`--job`), or Dvara did (`carry_on`); nothing done is done again, and the agent looks again before it acts ([notes/10](notes/10-a-run-a-restart-stopped.md)) |
| Samay stopped while it ran, longer ago, or with nothing saved | `interrupted` | doesn't run it again |

Each run's details on the page have a **Steps** button: the run's tools
in order, what each was given and what came back, when, how long (the
tool, and the model before it), and who said yes. A Dvara run's steps come from Dvara; a direct run's from its
job file, kept 30 days ([notes/11](notes/11-a-run-step-by-step.md)).

Tools a run reached for and wasn't allowed are listed under the run
(`not allowed: web_fetch, bash (samay allow ID TOOL)`), and the run is
`refused`, not done: its reply may say *couldn't do it*, and a run
filed as `ok` once left a light on that its person thought was off.
The message you get ends with what wasn't allowed and the way out: say
so in a chat with the agent (it calls `allow_for_schedule`, and you
approve that card), or `samay allow ID 'TOOL'`. A one-off that has had
its time says to ask for it again instead. A refused run doesn't count
towards pausing — the model often finishes without the tool, and a
pause would stop the part it could do
([notes/07](notes/07-a-refused-run-is-not-done.md)).

**A tool fixed to one thing.** `--allow-tools` (and an agent's
`allow_tools`) takes a tool name or glob, or one tool fixed to exact
argument values:

```bash
samay add "Turn off the stairs light" --when "once 2026-10-10T16:03" \
      --allow-tools 'mcp__homeassistant-home__call_service(domain=switch, service=turn_off, entity_id=switch.lights_2)'
```

That covers the stairs light, not the front door the same tool can
reach. Values match exactly (no globs); quote one with a comma in it.
One Samay can't read is refused when the schedule is saved.

### Browser schedules

Logins live in a browser profile, and only one browser can use a
profile at a time. If your `yantra --web` keeps its browser open all
day, a scheduled browser run on the same profile will keep coming back
`busy`. Give the schedule a profile of its own and sign in there once:

```bash
YANTRA_BROWSER_PROFILE=~/samay-browser yantra --browse-login https://x.com
samay add "What's new on my X timeline?" --when "every 4h" \
      --allow-tools 'browser_*' --browser-profile ~/samay-browser
```

Your [Setu](https://github.com/kunwarmahen/setu) connections are there
for a scheduled run too, exactly as for any Yantra run. Their read-only
tools run without being named in `--allow-tools`.

## Two roads

Every schedule that asks the agent something runs one of two ways. Both
run the same Yantra; they differ in *who* the run is, and where its
answer can go. (Three more roads, `tests`, `doctor` and `backup`, ask
nothing: see below.)

| | `--runner direct` (default) | `--runner dvara` |
|---|---|---|
| Who does the work | Yantra, started here as a program | Yantra, inside Dvara, **as a person** on Dvara's actors file |
| `--agent` | a package folder (or none) | an agent's name on Dvara's roster |
| What may run unasked | read-only tools, plus `--allow-tools` | the same, but only what that person could have been asked about: the owner's deny rules still refuse, and a read-only person is never answered for |
| A tool nobody allowed | **put to the person** through Dvara when Samay knows one (`SAMAY_DVARA_URL`, and `SAMAY_DVARA_ACTOR` for `local`), waiting `--wait` minutes in all, then refused; with no Dvara, refused. Either way listed under the run | **put to the person** on Telegram; if they don't answer in time, the run is `held` until they do |
| Who pays | nobody counts it | the person's **daily allowance** |
| Where the answer goes | Dvara, if set up (see below); otherwise only `samay runs` | the person's channels |

The Dvara road:

```bash
# Dvara running with its HTTP surface (and, for Telegram, a bot in the same process):
DVARA_TOKEN=... dvara --ask --on-timeout hold serve --telegram scribe

export SAMAY_DVARA_URL=http://127.0.0.1:8765
export SAMAY_DVARA_TOKEN=...          # Dvara's DVARA_TOKEN
samay add "Any mail that needs me today?" --when "every 2h" \
      --runner dvara --agent scribe --as mahen
```

`--as` names the person on Dvara's actors file; `SAMAY_DVARA_ACTOR` is
the default for both roads, so direct-road answers reach that person
too. A schedule is checked against Dvara when it is made: an agent
Dvara doesn't offer, or nobody to run as, is refused before anything
is saved. Each run tells Dvara it came from Samay, so Dvara's page
labels it `samay` beside Telegram, the web chat and the terminal, and
its owner can filter by it.

A schedule whose prompt is a slash word (`/doctor`) is sent to Dvara as
that word alone, without the framing a model's run gets, since Dvara
answers it itself; it's a run that went well unless Dvara refused it.
That's how a person's own morning check works: Dvara's `/doctor every
morning` makes one, and its run says only what's new, or `NOTHING NEW`.

**Your kept tests, every night** (`--runner tests`). A conversation
you kept as a test (Yantra's `--keep-test`, `/chats test`, the page's
History, Dvara's `/keep test`) is replayed with the tools answering from
what they said then, so nothing real runs (Yantra's note 141). This road
asks no agent anything. It runs `yantra --tests --json`, which covers
every suite, yours and each person's, each against its own agent, and
writes the night in the logbook:

```bash
export SAMAY_TESTS_PROVIDER=ollama SAMAY_TESTS_MODEL=qwen3.8:latest
samay add "the night's kept tests" --when "at 03:00" --runner tests \
      --time-limit 3600
```

A night where nothing broke and every suite ran is `NOTHING NEW`, and
with the usual `when_new` it is kept quiet. Red that was red the night
before isn't news either. Something that broke since last time is sent,
naming the cases. A suite that could not run (the model not answering,
a package gone) is a failed run with its reason. On Samay's page, it is
**New schedule** → *Which agent, and how it runs* → Run: *the kept
tests*. Sarathi's home page has a button that makes this one schedule
for you. See
[08 — a night of your own tests](notes/08-a-night-of-kept-tests.md).

**The house, every morning** (`--runner doctor`). Sarathi's doctor
(`sarathi doctor`) says what's wrong in the house, each line with its
fix: a stopped piece, a phone unplugged, an image older than the code,
a Google sign-in ending in two days, the iPhone's signature. This road
asks it over HTTP, at `SAMAY_DOCTOR_URL` with `SAMAY_DOCTOR_TOKEN`
(`sarathi up` sets both; the key opens that one answer and nothing
else), because the doctor looks from the computer itself and Samay may
be in a container:

```bash
samay add "the house, checked by Sarathi's doctor" --when "at 07:30" --runner doctor
```

The doctor says what's new since it was last asked this way. A morning
with nothing newly red or amber is `NOTHING NEW`, so a phone left
unplugged is told once, and then once a week, in a list of what has been
wrong for a week or more. Something new is sent with its fix,
and what was fixed since is mentioned. A doctor that can't be reached is
a failed run that says why. On Samay's page it's Run: *Sarathi's doctor*,
and Sarathi's Settings → Check has **Check every morning**. See
[09 — the house, every morning](notes/09-the-house-every-morning.md).

**The house, backed up every night** (`--runner backup`). Sarathi makes
the backup (`sarathi backup`: every program's files in one locked
file). This road asks it to, with `POST SAMAY_BACKUP_URL` and
`SAMAY_BACKUP_TOKEN`, a key that makes a backup and opens nothing else.
No passphrase is in Samay: a backup is sealed to a public key.

```bash
samay add "the house, backed up" --when "at 02:30" --runner backup
```

A night that worked is `NOTHING NEW`. A backup that couldn't be made,
or was made without part of the house, is a failed run that says what.
On Samay's page it's Run: *Sarathi's backup*, and Sarathi's Settings →
Check has **Back up every night**. See
[12 — the house, backed up every night](notes/12-the-house-backed-up-every-night.md).

**A routine, started on time** (`--runner vidhi`). A routine is steps a
person drew once in [Vidhi](https://github.com/kunwarmahen/vidhi): a
morning brief that fetches four things side by side and writes them
into one message. The schedule's prompt is the routine's name, and this
road runs `vidhi start NAME --as PERSON --by samay:ID`, which only adds
a run; Vidhi runs its steps and tells the person what it found.

```bash
samay add morning-brief --when "at 07:00" --runner vidhi
```

`--input city=Durham` (repeatable; `routine_inputs` from the agent)
gives this schedule its own values for the routine's blanks, over the
ones it was installed with, so the same routine can run for two cities
on two schedules.

A routine that started is `NOTHING NEW` (*Started the routine
morning-brief (run 60833e71); Vidhi tells you what it finds*), so you
hear about the morning once, from the routine. One that couldn't start
(paused, removed, five runs already open) is a failed run in Vidhi's
words. An agent asks for one with `routine` on `create_schedule`. On
the page, **New schedule → Start one of my routines** lists them from
Vidhi with their blanks; only a blank you fill becomes the schedule's
own. Vidhi's own page and `/routines at N 20:00` in a chat make the
same schedule. See [16 — a routine on time](notes/16-a-routine-on-time.md).

**Changing one.** "Make it 8 instead of 7" is `samay edit ID --when "at
08:00"`, the **Change** button on the page, or asking the agent
(`change_schedule`). It's the same schedule after: same id, same runs,
same tools allowed. A new *when* counts from the moment you change it,
so "every 2h" changed at 3 next runs at 5. What it runs (its road, its
agent, whether it works the phone) stays: that's a new schedule. See
[17 — changed in place](notes/17-changed-in-place.md).

`--wait MINUTES` (default 30) is how long, in all, a run's questions may
wait for the person. One that outwaits it **lapses**: refused, and the
run's record says what it was (`samay runs`: `asked, not answered: …`).
That waiting is added to the time limit, never taken from it: a run that
stops for a yes still has its whole limit for the work. See
[13 — a question is not the work](notes/13-a-question-is-not-the-work.md).

**A schedule that works your phone** (`--phone`, the Dvara road). Dvara
gives such a run the phone, after checking it's free: in your hand, it
waits up to ten minutes, then skips; locked, it asks you in your chat to
unlock it and waits `--wait`, then skips; asleep or behind a lock with
no PIN, it wakes it. A skip is
`skipped` in the logbook, with why, and isn't a failure. `--phone-step`
names a held step it may do without asking, in one form:

```bash
samay add "Text 555-0123: running late, home by 7" --when "daily at 08:00" \
      --runner dvara --agent phone --as mahen --wait 10 \
      --phone-step "send in Messages when the screen shows 555-0123"
```

That Send goes through only while 555-0123 is on the screen; anything
else held on the phone is asked in your chat. In a chat that has the
phone, your agent makes a phone schedule only when the job itself works
the phone (`phone: true`, or steps on it), and its card says what it may
do there. A job done with other tools (switching a light through Home
Assistant, reading mail) is not one, so it isn't held up, or skipped,
by a phone that isn't there ([notes/06](notes/06-a-schedule-on-the-phone.md)).
A person with several phones names one: `--phone nexus` (the agent's
`phone_name`). Dvara checks that phone free and gives the run only it;
for such a person, a schedule naming none is refused rather than run on
whichever phone answered. `samay show` says `works your phone (nexus)`.
A schedule made at this computer (the direct road) may work the phone
too, when the chat it was made in had the phone and this Samay knows a
Dvara to ask through (`SAMAY_DVARA_URL`, `SAMAY_DVARA_ACTOR`): before it
runs, Dvara checks the phone is free (`POST /phone/ready`), then Yantra
starts with the phone (`YANTRA_PHONE_RUN`) and asks a held Send in the
person's chat. With nobody to ask it is skipped, and says why. One that
grants the phone's tools without being a phone schedule is refused when
it's made: it would wake up without them.

Every step a schedule takes on a phone says which schedule asked, on
Sparsh's page: *Samay: Tell me my battery and any… (bfaea182)*, the start
of its prompt and its id. A run here gets it as `YANTRA_ASKED_BY`, which
Yantra hands to Sparsh; on the Dvara road it goes as the turn's `label`,
and Dvara adds the person. The same label, with `YANTRA_USAGE_BY=samay`,
is who the run's line in the house's usage file is for (Yantra's
notes/160; `sarathi usage`).

## Settings

| Variable | What |
|---|---|
| `SAMAY_STATE` | where schedules and runs are kept (default `~/.samay`; also `--state`) |
| `SAMAY_YANTRA` | the command that starts Yantra; may be several words (`uv run --project ~/yantra yantra`) |
| `SAMAY_YANTRA_HOME` | the folder Yantra starts in, for its `.env` |
| `SAMAY_TESTS_PROVIDER`, `SAMAY_TESTS_MODEL` | what `--runner tests` replays the kept tests on (`ollama`, `qwen3.8:latest`); unset, Yantra's own default. Give both: a model alone is guessed a provider |
| `SAMAY_DOCTOR_URL`, `SAMAY_DOCTOR_TOKEN` | where `--runner doctor` asks Sarathi's doctor (`…/api/doctor?news=1`), and the key that opens it; `sarathi up` sets both |
| `SAMAY_BACKUP_URL`, `SAMAY_BACKUP_TOKEN` | where `--runner backup` asks Sarathi for a backup (`…/api/backup`), and the key that makes one; `sarathi up` sets both |
| `SAMAY_VIDHI` | the command that starts Vidhi, for `--runner vidhi` (else `vidhi` beside Samay, else on PATH) |
| `SAMAY_TZ` | the default time zone for new schedules (else `$TZ` when it names a zone, else this machine's) |
| `SAMAY_DVARA_URL` | where Dvara's HTTP surface is; set, answers are sent and `--runner dvara` works |
| `SAMAY_DVARA_TOKEN` | Dvara's `DVARA_TOKEN` |
| `SAMAY_DVARA_ACTOR` | the person a schedule made here runs as and is sent to, when `--as` isn't given |
| `SAMAY_MAX_SCHEDULES` | how many schedules one person may have (default 20) |
| `SAMAY_TOKEN` | the page's token, instead of the one Samay makes and keeps in the state folder |
| `SAMAY_PUBLIC_URL` | where a browser reaches the page when that isn't where `samay serve` is bound -- a container's port mapping, a proxy (also `--public-url`). Bound to `0.0.0.0` without it, the page reports `127.0.0.1` |

Everything is in one SQLite file, `~/.samay/samay.sqlite3`, readable
with the `sqlite3` shell. Each schedule's runs work in a folder of
their own, `~/.samay/work/<id>`. The agent's tools can't write outside it.

## The source

```
src/samay/
├── when.py       the 'when' form: checked, said back in words, the next times,
│                 a five-minute floor, time zones that survive a clock change
├── store.py      the SQLite file: schedules (the promise) and runs (the receipt);
│                 a schedule removed with its runs kept stays as state "removed"
├── schedules.py  add / edit / pause / resume / allow / remove / zone, the
│                 per-person cap, preview; a tool to allow checked as a grant
│                 (notes/07); a schedule changed in place, a new when counting
│                 from the change (notes/17)
├── clock.py      the rules: missed, skipped, claimed before running, a run a
│                 restart stopped carried on when recent and saved (notes/10), paused
│                 after failures or a need, what is sent (a when_new run is
│                 shown the last report, note 04), a refused run said as
│                 one with the way to allow it (notes/07); samay serve's loop
├── runners.py    the direct road: yantra as a program, killed with its whole
│                 process group at the time limit, only its JSON believed;
│                 with a Dvara it tells that Yantra where to ask its person
│                 (YANTRA_ASK_URL) and adds the wait to the limit (notes/07);
│                 the tests road: yantra --tests --json, NOTHING NEW unless
│                 something broke or could not run (notes/08); the doctor
│                 road: Sarathi's doctor over HTTP, NOTHING NEW unless
│                 something newly red or amber (notes/09); each run a Job
│                 (JOB): its id names the run's --job checkpoint, and a
│                 restart carries a stopped one on from its last step,
│                 never beside a Yantra still holding it (notes/10); the file
│                 is kept 30 days after, and its steps read by `yantra
│                 --steps FILE --json` (notes/11); the backup road:
│                 Sarathi's backup over HTTP, NOTHING NEW when it was all
│                 made (notes/12); the routine road: `vidhi start`, as the
│                 schedule's person, NOTHING NEW when it started (notes/16)
├── dvara.py      the Dvara road: POST /message as the person, unattended, with
│                 what they allowed ahead of time, its wait, and the phone
│                 and its steps when it works one (notes/06), named as
│                 Samay's (came_by) and which schedule (label, for the
│                 phone's log); answers out through POST /notify.
│                 Standard library only
├── http.py       the page and its JSON API, beside the clock in samay serve:
│                 a token on every call, localhost by default
├── static/       the page (index.html), the look and menu it shares with the
│                 house (house.css, house.js, fonts/: notes/18), its icon;
│                 nothing fetched from anywhere
├── mcp.py        the agent's tools, for one person (stdio MCP, by hand)
├── keeps.py      samay keeps --json: where the schedules and logbook are, for
│                 Sarathi's backup (samay.keeps.v1), asked before the file opens
├── version.py    samay --version and status's "version": the day of the last
│                 commit and that day's count (2026.10.25.3), with the commit;
│                 from git, else the VERSION file `sarathi image` writes
├── status.py     samay status --json: is it here, is the clock running (a
│                 lock it holds, notes/05),
│                 how to start the tools, where the running clock
│                 sends answers, and the last day's failed runs (recent)
├── unit.py       samay unit: a systemd user unit for samay serve, and an env
│                 file (yours alone) with the settings a service would lack
└── cli.py        the commands above
```

## Status

The clock, the records, the rules above, all four roads, the page and the
agent's tools all work, and are covered by 301 tests. The API is not
stable.

Not here yet:
* ~~Yantra finding Samay by itself, with a Schedules tab in `yantra
  --web`.~~ Done on Yantra's side (its notes/115).
* ~~The Dvara road for agent-made schedules.~~ `dvara --samay` starts
  `samay mcp --for <their id> --runner dvara` for each person's turn
  (Dvara's note 18).

## Tests

```bash
uv run pytest -q          # offline: a fake clock, a fake runner, a fake yantra,
                          #   a fake Dvara and the page's own server on local
                          #   sockets, and samay mcp as a real process
```

GitHub runs the same on every push and pull request, on a clean machine with
no key and no model; a failed run says which test broke on its own page.
