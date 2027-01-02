"""Who does the work when a time comes: never Samay itself.

Samay is a clock and a logbook. When a schedule is due it hands a prompt
to a RUNNER and writes down what came back. Every runner gives back the
same thing -- a ``RunResult`` -- so the clock does not know or care
which road the turn took.

THE DIRECT ROAD (this module) runs Yantra as a program:

    yantra --agent DIR --cwd WORK --json --unattended \\
           --allow-tools 'browser_*' --prompt "..."

and reads the one JSON object Yantra prints. A PROCESS, NOT AN IMPORT,
for three reasons. A turn that hangs -- a page that never finishes
loading -- can be killed, browser and all, by killing its process
group; a thread cannot be. Yantra usually lives in its own environment
with its own ``.env``, and a program is the one interface that does not
care. And Samay stays a small thing with no dependency on the framework
it schedules: the JSON's ``format`` is the whole contract, and a format
it does not know is refused rather than guessed at.

The Dvara road -- the same turn, run as a person through Dvara, so their
allowance, rules and channels apply -- is a second runner with the same
shape.

THE TESTS ROAD is not a turn at all. ``yantra --tests --json`` replays
every conversation kept as a test (Yantra's note 141), each suite
against its own agent, and prints one summary (``yantra.tests.v1``).
This writes it in the logbook and answers NOTHING NEW when nothing broke
and every suite ran, so a ``when_new`` schedule says something only on
the morning there is something to say.

THE DOCTOR ROAD is not a turn either. Sarathi's doctor (``sarathi
doctor``) says what's wrong in the house, each line with its fix; this
asks it over HTTP -- ``$SAMAY_DOCTOR_URL`` with ``$SAMAY_DOCTOR_TOKEN``,
which ``sarathi up`` sets, a key that opens that one check and nothing
else -- because the doctor has to look from the computer itself
(systemd, Podman, the firewall), and Samay may be in a container. The
doctor says what is NEW since the last time it was asked this way, and
an answer with nothing new red or amber is NOTHING NEW: a phone left
unplugged all week is said once, not every morning.

THE BACKUP ROAD is the doctor road's twin: Sarathi makes the backup
(``sarathi backup``: every program's files in one locked file), asked
with POST ``$SAMAY_BACKUP_URL`` and ``$SAMAY_BACKUP_TOKEN``, a key that
makes a backup and opens nothing -- a backup is sealed to a public key,
so no passphrase is in Samay. A night that went well is NOTHING NEW; a
backup that couldn't be made, or was made without something (a program
that couldn't say what it keeps, a database that wasn't running), is a
failed run that says what.

A RUN STOPPED BY A RESTART IS CARRIED ON, NOT RUN AGAIN. Each run is a
``Job`` (its id, and whether this is a carry-on), set by the clock for
the runner it calls (``JOB``). On the direct road the job names a
checkpoint file, ``yantra --job FILE``: Yantra saves the run after every
step, and given a file holding a run that was stopped, goes on from its
last step (Yantra's carry.py). On the Dvara road it names the thread,
and a carry-on asks Dvara with ``carry_on: true``. ``can_carry`` says
whether there is anything saved to go on from: with nothing, the run
stays ``interrupted`` and is not started over (it may have spent money
or done something). The job file is kept after the run, for its steps
(``yantra --steps``, the page's Steps), and let go after ``KEEP_JOBS``.

WHERE YANTRA RUNS FROM. Yantra reads ``.env`` from the directory it
starts in, which is where a person keeps their model and keys. So the
process starts in ``$SAMAY_YANTRA_HOME`` when it is set (typically the
Yantra checkout), and the agent's tools are confined to a work folder
of the schedule's own with ``--cwd``, so a scheduled run never writes
into the place it was started from.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import signal
import subprocess
import sqlite3
import sys
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from samay.store import Schedule

#: The only shape of ``yantra --json`` this reads.
YANTRA_FORMAT = "yantra.run.v1"
#: The only shape of ``yantra --tests --json`` this reads.
TESTS_FORMAT = "yantra.tests.v1"
#: The only shape of Sarathi's doctor this reads.
DOCTOR_FORMAT = "sarathi.doctor.v1"
#: How long the doctor may take to look.
DOCTOR_TIMEOUT = 120
#: The only shape of Sarathi's backup answer this reads.
BACKUP_FORMAT = "sarathi.backup.made.v1"

#: How long a killed run gets to exit after SIGTERM before SIGKILL.
KILL_GRACE = 5.0

#: The tail of a failed run's stderr kept as its detail.
STDERR_TAIL = 15


#: How much of a schedule's prompt names it on a phone's log.
LABEL_WORDS = 40


def label(schedule: Schedule) -> str:
    """A schedule in a few words: its prompt's start and its id ("Tell me
    my phone's battery (bfaea182)"), the way its page lists it."""
    words = " ".join(schedule.prompt.split())
    if len(words) > LABEL_WORDS:
        words = words[:LABEL_WORDS].rsplit(" ", 1)[0] + "…"
    return f"{words} ({schedule.id})" if words else schedule.id


def asked_by(schedule: Schedule) -> str:
    """How a phone's log names this schedule's steps ("Samay: Tell me my
    phone's battery (bfaea182)"): Sparsh's page says who asked for each."""
    return f"Samay: {label(schedule)}"


@dataclass
class RunResult:
    ok: bool
    text: str = ""
    stop_reason: str = ""
    detail: str = ""
    cost_usd: float = 0.0
    needs: list[str] = field(default_factory=list)
    busy: list[str] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    timed_out: bool = False
    #: The turn stopped to wait for the person's approval (the Dvara road:
    #: they were asked, and have not answered yet).
    held: bool = False
    #: Not run at all, and why (``detail``): the phone was in use, or
    #: stayed locked. Not a failure.
    skipped: bool = False
    dvara_run_id: str = ""


class Runner(Protocol):
    def run(self, schedule: Schedule, prompt: str) -> RunResult: ...


@dataclass(frozen=True)
class Job:
    """The run a runner is doing: its id names what it saves (a
    checkpoint file, a thread), and ``carry`` asks it to go on from there."""
    id: str
    carry: bool = False


#: The run in hand, set by the clock around ``runner.run`` (its worker
#: thread's own). None: an extra run started some other way, nothing saved.
JOB: ContextVar[Job | None] = ContextVar("samay_job", default=None)

#: Where a direct run's checkpoint is, inside it: Yantra's one session.
JOB_SESSION = "job"
#: How long a direct run's job file is kept, for its steps.
KEEP_JOBS = 30 * 24 * 3600


def still_running(path: Path) -> bool:
    """Whether a Yantra still holds this job (``FILE.lock``): one Samay
    lost track of, alive and working, is never carried on beside itself."""
    import fcntl
    lock = Path(f"{path}.lock")
    if not lock.exists():
        return False
    with open(lock, "a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(handle, fcntl.LOCK_UN)
    return False


def stopped_part_way(path: Path) -> bool:
    """Whether a ``yantra --job`` file's newest checkpoint is a run still
    going (``unfinished``) that nothing is running now. Read with sqlite3
    alone: Samay imports nothing of Yantra's."""
    if not path.is_file() or still_running(path):
        return False
    try:
        with sqlite3.connect(path) as db:
            row = db.execute(
                "SELECT payload FROM checkpoints WHERE session_id = ? "
                "ORDER BY version DESC LIMIT 1", (JOB_SESSION,)).fetchone()
    except sqlite3.Error:
        return False
    if row is None:
        return False
    try:
        return bool(json.loads(row[0]).get("unfinished"))
    except (ValueError, AttributeError):
        return False


class RunnerMissing(RuntimeError):
    """The program a runner needs is not where it was looked for."""


def find_yantra() -> list[str]:
    """The command that starts Yantra: ``$SAMAY_YANTRA`` (may be several
    words, e.g. ``uv run --project ~/yantra yantra``), else ``yantra``
    beside this Python, else on PATH."""
    configured = os.environ.get("SAMAY_YANTRA", "").strip()
    if configured:
        return shlex.split(configured)
    beside = Path(sys.executable).parent / "yantra"
    if beside.exists():
        return [str(beside)]
    found = shutil.which("yantra")
    if found:
        return [found]
    raise RunnerMissing(
        "cannot find yantra: set SAMAY_YANTRA to the command that starts it "
        "(e.g. SAMAY_YANTRA='uv run --project ~/yantra yantra')")


class DirectRunner:
    """Run the turn as a Yantra process on this machine.

    A DIRECT RUN CAN STILL ASK, when this Samay knows a Dvara. Unattended
    meant "refuse what was not allowed ahead of time", and "turn off the
    stairs light at four" was refused while its person sat in front of
    Telegram. With a Dvara (``ask``: its address, token and who a
    schedule is for), the Yantra started here is told where to put a
    question (``$YANTRA_ASK_URL``): the person's chat, waiting the
    schedule's ``wait`` in all, and the time limit grows by that wait --
    waiting for a yes is not the work.

    A DIRECT RUN MAY WORK THE PHONE, the same way: only when its person
    can be asked. A phone schedule (made on Yantra's page, which had the
    phone and a Dvara to ask through) first gets Dvara's own check
    (``POST /phone/ready``: in someone's hand, waited on; locked, its
    person asked to unlock it; asleep, woken), then a Yantra told it may
    use the phone (``$YANTRA_PHONE_RUN``), whose held Sends are asked in
    the person's chat like every other question. With nobody to ask, it
    is skipped, and says why.
    """

    def __init__(self, work: Path, *, command: list[str] | None = None,
                 home: Path | None = None, ask=None) -> None:
        self.work = Path(work)
        self.command = command
        raw_home = os.environ.get("SAMAY_YANTRA_HOME", "").strip()
        self.home = home or (Path(raw_home).expanduser() if raw_home else None)
        #: A ``samay.dvara.Dvara``, or None: nobody to ask.
        self.ask = ask

    def asks_whom(self, schedule: Schedule) -> str:
        """Who this schedule's questions go to through Dvara ("" for nobody)."""
        return self.ask.actor_for(schedule) if self.ask is not None else ""

    def job_file(self, schedule: Schedule, job: Job) -> Path:
        """A run's checkpoint: beside the work folders, never in one, so
        the agent's own tools cannot read or change it."""
        return self.work / ".jobs" / f"{schedule.id}-{job.id}.sqlite"

    def can_carry(self, schedule: Schedule, job_id: str) -> bool:
        return stopped_part_way(self.job_file(schedule, Job(job_id)))

    def argv(self, schedule: Schedule, prompt: str) -> list[str]:
        command = self.command or find_yantra()
        argv = [*command, "--cwd", str(self.work / schedule.id),
                "--json", "--unattended"]
        if schedule.agent:
            argv += ["--agent", schedule.agent]
        for glob in schedule.allow_tools:
            argv += ["--allow-tools", glob]
        job = JOB.get()
        if job is not None:
            argv += ["--job", str(self.job_file(schedule, job))]
        return [*argv, "--prompt", prompt]

    def env(self, schedule: Schedule) -> dict[str, str]:
        # who asked, for the phone's log (Yantra hands it to Sparsh)
        env = {**os.environ, "YANTRA_UNATTENDED": "1", "YANTRA_ASKED_BY": asked_by(schedule)}
        if schedule.browser_profile:
            env["YANTRA_BROWSER_PROFILE"] = schedule.browser_profile
        whom = self.asks_whom(schedule)
        if whom:
            env.update(YANTRA_ASK_URL=self.ask.url, YANTRA_ASK_TOKEN=self.ask.token,
                       YANTRA_ASK_ACTOR=whom, YANTRA_ASK_WAIT=str(schedule.wait * 60))
        else:
            for key in ("YANTRA_ASK_URL", "YANTRA_ASK_TOKEN", "YANTRA_ASK_ACTOR",
                        "YANTRA_ASK_WAIT"):
                env.pop(key, None)
        if schedule.phone and whom:
            env["YANTRA_PHONE_RUN"] = "1"
        else:
            env.pop("YANTRA_PHONE_RUN", None)
        # the phone Dvara checked free, and no other (one of several named)
        if schedule.phone and whom and schedule.phone_name:
            env["YANTRA_PHONE"] = schedule.phone_name
        else:
            env.pop("YANTRA_PHONE", None)
        return env

    def time_limit(self, schedule: Schedule) -> int:
        """The work's limit, plus the wait for a yes when it can ask."""
        return schedule.time_limit + (schedule.wait * 60 if self.asks_whom(schedule) else 0)

    def ready(self, schedule: Schedule) -> RunResult | None:
        """For a phone schedule, Dvara's word that the phone is free; a
        skipped result when it isn't, or when there's nobody to ask."""
        if not schedule.phone:
            return None
        whom = self.asks_whom(schedule)
        if not whom:
            return RunResult(ok=True, stop_reason="skipped", skipped=True, detail=(
                "skipped: this schedule works the phone, and there's no Dvara here "
                "to ask its person through (SAMAY_DVARA_URL, SAMAY_DVARA_ACTOR)"))
        from samay.dvara import DvaraError

        try:
            why = self.ask.phone_ready(whom, schedule.wait * 60, schedule.prompt,
                                       schedule.phone_name)
        except (DvaraError, TimeoutError) as exc:
            return RunResult(ok=True, stop_reason="skipped", skipped=True,
                             detail=f"skipped: the phone couldn't be checked ({exc})")
        if why is not None:
            return RunResult(ok=True, stop_reason="skipped", skipped=True, detail=why)
        return None

    def run(self, schedule: Schedule, prompt: str) -> RunResult:
        try:
            argv = self.argv(schedule, prompt)
        except RunnerMissing as exc:
            return RunResult(ok=False, stop_reason="error", detail=str(exc))
        skipped = self.ready(schedule)
        if skipped is not None:
            return skipped
        (self.work / schedule.id).mkdir(parents=True, exist_ok=True)
        job = JOB.get()
        if job is not None:
            self.job_file(schedule, job).parent.mkdir(parents=True, exist_ok=True)
            self.prune_jobs()
        try:
            return self._run(schedule, argv)
        finally:
            # A run that came back is over: its file stays for its steps
            # (finished, so never carried on), its lock goes.
            if job is not None:
                Path(f"{self.job_file(schedule, job)}.lock").unlink(missing_ok=True)

    def prune_jobs(self, now: float | None = None) -> int:
        """Job files older than ``KEEP_JOBS``, let go; how many."""
        import time as clock
        cutoff = (now or clock.time()) - KEEP_JOBS
        gone = 0
        for path in (self.work / ".jobs").glob("*.sqlite"):
            if path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
                gone += 1
        return gone

    def steps(self, schedule: Schedule, run_id: str) -> dict:
        """A run's steps, as Yantra reads them from its job file
        (``yantra --steps FILE --json``, yantra.steps.v1). LookupError
        when the file is gone."""
        path = self.job_file(schedule, Job(run_id))
        if not path.is_file():
            raise LookupError("this run's steps are not kept (a run's are kept "
                              f"{KEEP_JOBS // 86400} days, and only on the direct road "
                              "since Samay began keeping them)")
        done = subprocess.run([*(self.command or find_yantra()), "--steps", str(path),
                               "--json"], capture_output=True, text=True, timeout=60)
        if done.returncode != 0:
            raise LookupError((done.stderr or "yantra could not read them").strip()[-300:])
        return json.loads(done.stdout)

    def _run(self, schedule: Schedule, argv: list[str]) -> RunResult:
        cwd = self.home if self.home and self.home.is_dir() else self.work
        try:
            # A session of its own, so the browser the turn started goes
            # down with it when the time limit is up.
            proc = subprocess.Popen(argv, cwd=cwd, env=self.env(schedule),
                                    stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True,
                                    start_new_session=True)
        except OSError as exc:
            return RunResult(ok=False, stop_reason="error",
                             detail=f"could not start {argv[0]}: {exc}")
        limit = self.time_limit(schedule)
        try:
            out, err = proc.communicate(timeout=limit)
        except subprocess.TimeoutExpired:
            out, err = _kill(proc)
            result = _read(out, err)
            result.ok = False
            result.timed_out = True
            result.stop_reason = "timed_out"
            result.detail = (f"stopped after {limit}s, the "
                             "time limit for this schedule. To give it longer: "
                             f"samay limits {schedule.id} --time-limit SECONDS")
            return result
        return _read(out, err)


def _kill(proc: subprocess.Popen) -> tuple[str, str]:
    for sig, wait in ((signal.SIGTERM, KILL_GRACE), (signal.SIGKILL, None)):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            break
        try:
            return proc.communicate(timeout=wait)
        except subprocess.TimeoutExpired:
            continue
    return proc.communicate()


def _read(out: str, err: str) -> RunResult:
    """The JSON line Yantra printed, or a failure that says why not."""
    for line in reversed((out or "").splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if data.get("format") != YANTRA_FORMAT:
            return RunResult(
                ok=False, stop_reason="error",
                detail=f"yantra answered in a format this Samay does not "
                       f"know ({data.get('format')!r}; want {YANTRA_FORMAT})")
        return RunResult(
            ok=bool(data.get("ok")), text=str(data.get("text") or ""),
            stop_reason=str(data.get("stop_reason") or ""),
            detail=str(data.get("detail") or ""),
            cost_usd=float(data.get("cost_usd") or 0.0),
            needs=[str(n) for n in data.get("needs_person") or []],
            busy=[str(b) for b in data.get("busy") or []],
            refused=[str(r) for r in data.get("refused") or []])
    tail = "\n".join((err or "").strip().splitlines()[-STDERR_TAIL:])
    return RunResult(ok=False, stop_reason="error",
                     detail=tail or "yantra printed no answer")


class KeptTestsRunner:
    """Run every kept test (``yantra --tests --json``) and say what moved.

    The schedule's prompt is only its name here: nobody is asked
    anything. ``$SAMAY_TESTS_PROVIDER`` and ``$SAMAY_TESTS_MODEL`` pick
    what the tests run on (``ollama`` and the tag loaded locally, say),
    else Yantra's own default. A model alone is guessed a provider by
    Yantra, which may not be the one that has it.
    """

    def __init__(self, *, command: list[str] | None = None,
                 home: Path | None = None) -> None:
        self.command = command
        raw_home = os.environ.get("SAMAY_YANTRA_HOME", "").strip()
        self.home = home or (Path(raw_home).expanduser() if raw_home else None)

    def argv(self) -> list[str]:
        argv = [*(self.command or find_yantra()), "--tests", "--json"]
        provider = os.environ.get("SAMAY_TESTS_PROVIDER", "").strip()
        model = os.environ.get("SAMAY_TESTS_MODEL", "").strip()
        if provider:
            argv += ["--provider", provider]
        return [*argv, "--model", model] if model else argv

    def run(self, schedule: Schedule, prompt: str) -> RunResult:
        try:
            argv = self.argv()
        except RunnerMissing as exc:
            return RunResult(ok=False, stop_reason="error", detail=str(exc))
        cwd = self.home if self.home and self.home.is_dir() else None
        try:
            proc = subprocess.Popen(argv, cwd=cwd, env={**os.environ,
                                                       "YANTRA_UNATTENDED": "1"},
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True,
                                    start_new_session=True)
        except OSError as exc:
            return RunResult(ok=False, stop_reason="error",
                             detail=f"could not start {argv[0]}: {exc}")
        try:
            out, err = proc.communicate(timeout=schedule.time_limit)
        except subprocess.TimeoutExpired:
            _kill(proc)
            return RunResult(ok=False, stop_reason="timed_out", timed_out=True,
                             detail=f"stopped after {schedule.time_limit}s, the "
                                    "time limit for this schedule. To give it "
                                    f"longer: samay limits {schedule.id} "
                                    "--time-limit SECONDS")
        return read_tests(out, err)


class DoctorRunner:
    """Ask Sarathi's doctor what's wrong, and say only what's new."""

    def __init__(self, *, url: str | None = None, token: str | None = None,
                 fetch=None) -> None:
        self.url = url if url is not None else os.environ.get("SAMAY_DOCTOR_URL", "").strip()
        self.token = (token if token is not None
                      else os.environ.get("SAMAY_DOCTOR_TOKEN", "").strip())
        self.fetch = fetch or _get_json

    def run(self, schedule: Schedule, prompt: str) -> RunResult:
        if not self.url or not self.token:
            return RunResult(ok=False, stop_reason="error", detail=(
                "no doctor to ask: SAMAY_DOCTOR_URL and SAMAY_DOCTOR_TOKEN are "
                "unset (`sarathi up` sets them)"))
        try:
            data = self.fetch(self.url, self.token,
                              min(schedule.time_limit, DOCTOR_TIMEOUT))
        except Exception as exc:          # unreachable, refused, not JSON
            return RunResult(ok=False, stop_reason="error",
                             detail=f"the doctor didn't answer: {_why(exc)}")
        if not isinstance(data, dict) or data.get("format") != DOCTOR_FORMAT:
            got = data.get("format") if isinstance(data, dict) else None
            return RunResult(ok=False, stop_reason="error", detail=(
                f"the doctor answered in a format this Samay does not know "
                f"({got!r}; want {DOCTOR_FORMAT})"))
        return RunResult(ok=True, text=doctor_said(data), stop_reason="doctor")


class VidhiRunner:
    """Start a routine (Vidhi): its name is the schedule's prompt.

    STARTING IS ALL SAMAY DOES. ``vidhi start NAME --as PERSON --by
    samay:ID`` only adds a run to Vidhi's list; Vidhi's own server runs
    its steps -- side by side, asking the person when a step says so --
    and tells the person what it found itself. So this run is quiet when
    the routine started, and says why when it couldn't (paused, gone,
    five runs already open, a blank the routine doesn't have).

    The schedule's own inputs go with it (``--input city=Cary``), over
    the routine's installed ones: the same routine, two schedules, two
    cities."""

    def __init__(self, *, command: list[str] | None = None) -> None:
        self.command = command

    def run(self, schedule: Schedule, prompt: str) -> RunResult:
        try:
            command = self.command or _find_vidhi()
        except RuntimeError as exc:
            return RunResult(ok=False, stop_reason="error", detail=str(exc))
        argv = [*command, "start", schedule.prompt.strip(), f"--as={schedule.owner}",
                f"--by=samay:{schedule.id}", "--json"]
        for name, value in (schedule.inputs or {}).items():
            argv.append(f"--input={name}={value}")
        try:
            done = subprocess.run(argv, capture_output=True, text=True, timeout=60,
                                  stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return RunResult(ok=False, stop_reason="error",
                             detail=f"vidhi didn't answer: {type(exc).__name__}")
        lines = (done.stdout or "").strip().splitlines()
        try:
            data = json.loads(lines[-1]) if lines else {}
        except json.JSONDecodeError:
            data = {}
        if done.returncode != 0 or not data.get("id"):
            said = data.get("error") or " ".join((done.stderr or "").split()).removeprefix(
                "error: ") or "vidhi said nothing"
            return RunResult(ok=False, stop_reason="error",
                             detail=f"the routine didn't start: {said}")
        return RunResult(ok=True, stop_reason="vidhi", text=(
            f"NOTHING NEW\nStarted the routine {schedule.prompt.strip()} (run "
            f"{data['id']}); Vidhi tells you what it finds."))


def _find_vidhi() -> list[str]:
    configured = os.environ.get("SAMAY_VIDHI", "").strip()
    if configured:
        return shlex.split(configured)
    beside = Path(sys.executable).parent / "vidhi"
    if beside.exists():
        return [str(beside)]
    found = shutil.which("vidhi")
    if found:
        return [found]
    raise RuntimeError("cannot find vidhi: set SAMAY_VIDHI to the command that starts it")


class BackupRunner:
    """Ask Sarathi to make a backup; quiet when it went well."""

    def __init__(self, *, url: str | None = None, token: str | None = None,
                 post=None) -> None:
        self.url = url if url is not None else os.environ.get("SAMAY_BACKUP_URL", "").strip()
        self.token = (token if token is not None
                      else os.environ.get("SAMAY_BACKUP_TOKEN", "").strip())
        self.post = post or _post_json

    def run(self, schedule: Schedule, prompt: str) -> RunResult:
        if not self.url or not self.token:
            return RunResult(ok=False, stop_reason="error", detail=(
                "nobody to make the backup: SAMAY_BACKUP_URL and SAMAY_BACKUP_TOKEN are "
                "unset (`sarathi up` sets them)"))
        try:
            data = self.post(self.url, self.token, schedule.time_limit)
        except Exception as exc:          # unreachable, refused (no passphrase yet), not JSON
            return RunResult(ok=False, stop_reason="error",
                             detail=f"the backup wasn't made: {_why(exc)}")
        if not isinstance(data, dict) or data.get("format") != BACKUP_FORMAT:
            got = data.get("format") if isinstance(data, dict) else None
            return RunResult(ok=False, stop_reason="error", detail=(
                f"Sarathi answered in a format this Samay does not know "
                f"({got!r}; want {BACKUP_FORMAT})"))
        text = backup_said(data)
        if data.get("ok"):
            return RunResult(ok=True, text=text, stop_reason="backup")
        return RunResult(ok=False, text=text, stop_reason="backup",
                         detail="; ".join(data.get("problems") or []) or "not all of it")


def backup_said(data: dict) -> str:
    """A night's backup in words: NOTHING NEW when it was all made."""
    made = f"{data.get('file')} ({_size(data.get('bytes') or 0)})"
    removed = data.get("removed") or []
    tail = f"; {len(removed)} older removed" if removed else ""
    if data.get("ok"):
        return f"NOTHING NEW\nBacked up: {made}{tail}."
    return "\n".join([f"Backed up, but not all of it: {made}{tail}.",
                      *(f"· not in it: {p}" for p in data.get("problems") or [])])


def _size(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def _why(exc: Exception) -> str:
    """An HTTP refusal's own words (``detail``), else the error."""
    try:
        detail = json.loads(exc.read() or b"{}").get("detail")       # type: ignore[attr-defined]
    except Exception:
        detail = None
    return str(detail or exc)


def _post_json(url: str, token: str, timeout: float) -> dict:
    import urllib.request

    request = urllib.request.Request(url, data=b"{}", method="POST", headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.loads(answer.read().decode("utf-8"))


def _get_json(url: str, token: str, timeout: float) -> dict:
    import urllib.request

    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.loads(answer.read().decode("utf-8"))


def doctor_said(data: dict) -> str:
    """The doctor's answer in words: what's new first, each with its fix;
    then, on the day a week it says so, what has been wrong for a week or
    more (``still``). NOTHING NEW when there is neither."""
    news = data.get("news") or {}
    new = [x for x in news.get("new") or [] if x.get("level") in ("red", "amber")]
    gone = news.get("gone") or []
    still = news.get("still") or []
    head = (f"{data.get('red', 0)} to fix, {data.get('amber', 0)} worth a look, "
            f"{data.get('green', 0)} fine")
    lines = []
    for line in new:
        mark = "needs fixing" if line["level"] == "red" else "worth a look"
        lines.append(f"· {mark} -- {line.get('about')}: {line.get('said')}")
        if line.get("fix"):
            lines.append(f"  fix: {line['fix']}")
    if gone:
        lines.append("Fixed since last time: " + "; ".join(
            f"{x.get('about')}: {x.get('said')}" for x in gone))
    if still:
        lines.append("Still wrong, a week or more (said once a week):")
        for x in still:
            lines.append(f"· {x.get('about')}: {x.get('said')}"
                         + (f" ({x['days']} days)" if x.get("days") else ""))
            if x.get("fix"):
                lines.append(f"  fix: {x['fix']}")
    if not new and not still:
        return "\n".join(["NOTHING NEW", head + ".", *lines])
    return "\n".join([f"{head}. New since last time:" if new else f"{head}.", *lines])


def read_tests(out: str, err: str) -> RunResult:
    """The summary ``yantra --tests --json`` printed, in words."""
    for line in reversed((out or "").splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if data.get("format") != TESTS_FORMAT:
            return RunResult(ok=False, stop_reason="error", detail=(
                f"yantra answered in a format this Samay does not know "
                f"({data.get('format')!r}; want {TESTS_FORMAT})"))
        return RunResult(ok=not data.get("errors"), text=night_said(data),
                         stop_reason="tests",
                         detail="" if not data.get("errors") else
                         f"{data['errors']} suite(s) could not run")
    tail = "\n".join((err or "").strip().splitlines()[-STDERR_TAIL:])
    return RunResult(ok=False, stop_reason="error",
                     detail=tail or "yantra printed no summary")


def night_said(data: dict) -> str:
    """A night in words. NOTHING NEW leads when nothing broke and every
    suite ran: red that was red yesterday is not news."""
    suites = data.get("suites") or []
    if not suites:
        return "NOTHING NEW\nNo conversation is kept as a test yet."
    head = f"{data.get('passed', 0)} of {data.get('cases', 0)} kept tests passed"
    if data.get("broke"):
        head += f", {data['broke']} broke since last time"
    if data.get("fixed"):
        head += f", {data['fixed']} fixed"
    lines = [head + "."]
    for row in suites:
        whose = (f"{row.get('person')}'s {row.get('agent')}" if row.get("person")
                 else str(row.get("agent")))
        if row.get("error"):
            lines.append(f"· {whose}: could not run -- {row['error']}")
        elif row.get("broke"):
            lines.append(f"· {whose}: broke {', '.join(row['broke'])}")
        elif row.get("fixed"):
            lines.append(f"· {whose}: fixed {', '.join(row['fixed'])}")
    if not data.get("broke") and not data.get("errors"):
        lines.insert(0, "NOTHING NEW")
    return "\n".join(lines)

