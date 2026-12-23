#!/usr/bin/env python3
"""Breaks the program in one place at a time. The test that is there for it has to notice, or it proves nothing.

It has to complain about what the mistake breaks, so each one comes with a part of that complaint. A program that does
not build, a test that breaks down and a number that is different now do not count.

First everything has to pass without a mistake. Run: python3 test/mistakes.py   (BLOOD names another blood program)
"""
import concurrent.futures, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOOD = os.environ.get("BLOOD", "blood")

# What is wrong, the file, what stands there, what stands there instead, the test that has to notice it, and its complaint:
# for a test in Blood the statement that fails, for the others a part of what they say.
MISTAKES = [
    ("open tickets do not count", "src/caps.blood", ".Open => t.price", ".Open => 0", "open tickets count for ever", r"counted\(tickets, 24 \* HOUR, now\) == 3500000"),
    ("a stretch is one second too short", "src/caps.blood", "at >= now - long", "at > now - long", "open tickets count for ever", r"counted\(tickets, 24 \* HOUR, now\) == 3500000"),
    ("the new price itself is left out", "src/caps.blood", "so_far + price > limit.cap", "so_far > limit.cap", "whatever happens", r"over the cap"),
    ("any price is fine for one request", "src/caps.blood", "price > caps.each", "false", "a request may cost its cap", r"is more than one request may cost"),
    ("a paid ticket counts from when it was asked for", "src/ledger.blood", ".Paid { price: p, at }", ".Paid { price: p, at: tickets[id - 1].at }", "what is written is read back", r"assert tickets == "),
    ("a line it cannot read is skipped", "src/ledger.blood", "read_line(mut tickets, row, line)?", "try { read_line(mut tickets, row, line)? } catch { BadLedger { .. } => () }", "a line it does not understand", r"said\.starts_with"),
    ("paid twice is paid again", "src/ledger.blood", "price is .None && t.fate is .Paid { .. }", "false", "saying paid twice", r"== once"),
    ("the end goes out before its line is on the disk", "src/book.blood", "write_at(fd, end, line)?\n        std.sys.Fs.sync(fd, .Stable)?", "write_at(fd, end, line)?", "two power cuts in a row", r'made_up\(\) == ""'),
    ("a line and its end go out in one piece", "src/book.blood", "write_at(fd, end, line)?", 'write_at(fd, end, "$line\\n")?', "two power cuts in a row", r'made_up\(\) == ""'),
    ("caps without a ledger get an empty one", "src/book.blood", "        if std.sys.Fs.exists(path)? { fail taken }\n        let fd", "        let fd", "the caps are written once", r'!std\.sys\.Fs\.exists\("\$HOME/ledger"\)'),
    ("a program that says it ran brings a free ticket back", "src/ledger.blood", "price is .None && t.fate == .Free", "false", "saying paid twice", r"\.Paid \{ id: 2, price: \.None \}"),
    ("it answers before the end is on the disk", "src/book.blood", '"\\n")?\n        std.sys.Fs.sync(fd, .Stable)?', '"\\n")?', "a power cut at any moment", r'missing\(told\) == ""'),
    ("the name of the ledger is not on the disk", "src/book.blood", "if end == 0 {", "if false {", "a disk that fails", r'missing\(told\) == ""'),
    ("it writes behind half a line", "src/book.blood", "let end = whole(bytes.view_of())", "let end = bytes.len()", "a power cut at any moment", r"assert id > 0"),
    ("it shows a ticket that a power cut can still take", "src/book.blood", ".Shared)?\n        std.sys.Fs.sync(fd, .Stable)?", ".Shared)?", "a disk that fails", r"all_tickets\(\) == seen"),
    ("two programs may write at once", "src/book.blood", ".Exclusive)?\n        let caps", ".Shared)?\n        let caps", "storm", r"could not check\. Line|more than the cap|does not cover the bill|given out twice"),
    ("two programs may start one ledger", "src/book.blood", ".Exclusive)?\n        if std.sys.Fs.exists", ".Shared)?\n        if std.sys.Fs.exists", "storm", r"were told that their caps count"),
    ("a disk that fails counts as one that cannot", "bin/render", "            raise\n        os.fsync(fd)", "            pass\n        os.fsync(fd)", "a disk that fails is not a disk that cannot", r"it went on after EIO"),
    ("anything but no is a yes", "bin/render", 'if answer.lower() != "yes":', 'if answer.lower() == "no":', "without a yes nothing is sent", r"it said 0, not 1:"),
    ("a prompt can hide something", "bin/render", "exactly this:\\n\\n{visible(prompt)}", "exactly this:\\n\\n{prompt}", "nothing in a prompt can hide", r'it does not say "a cat\\x1b'),
    ("Kling may choose the length", "bin/render", "not 3 <= a.seconds <= 45", "False", "the length has to be said", r"it said 0, not 2:"),
    ("what nobody knows costs nothing", "bin/render", "except Unknown as e:\n", 'except Unknown as e:\n        cap("free", ticket)\n', "what nobody knows stays open", r"not \['hold 1 0\.33'\]:"),
    ("what it does not understand costs nothing", "bin/render", "    if not good:\n", '    if not good:\n        cap("free", ticket)\n', "what nobody knows stays open", r"not \['hold 1 0\.33'\]:"),
    ("a refusal costs nothing", "bin/render", 'if 400 <= status < 500:\n        cap("paid", ticket)', 'if 400 <= status < 500:\n        cap("free", ticket)', "a refusal counts in full", r"'free 1'\], not"),
    ("trouble after the answer is trouble with the answer", "bin/render", "with contextlib.suppress(OSError):  # what", "if True:  # what", "trouble after the answer is only trouble", r"OSError: it does not close"),
    ("a stop takes fal's answer with it", "bin/render", "    signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)\n", "", "stopped while it was sent", r'it does not say "render resume 1":'),
    ("a stop before it was sent comes too late", "bin/render", "if late or signal.sigpending() & STOPS:", "if late:", "stopped with a ticket in the hand", r"it said 2, not 1:"),
    ("an answer without a film is the end", "bin/render", "film_of(a) if status == 200", "True if status == 200", "an answer without a film is not the end", r"it said 1, not 0:"),
    ("half a film is a film", "bin/render", "(answer.chunked or long == str(size))", "True", "half a film is not a film", r"the film is not whole"),
    ("a film goes over another file", "bin/render", "os.O_WRONLY | os.O_CREAT | os.O_EXCL", "os.O_WRONLY | os.O_CREAT", "a film never goes over another file", r"it said 0, not 2:"),
    ("an old answer is good enough", "bin/render", '= the_end_of(ticket, known, secret or key())', '= known.get("answer") or the_end_of(ticket, known, secret or key())', "an odd place gets no visit", r"it said 2, not 0:"),
    ("a film does not bring a free ticket back", "bin/render", "        if film:\n            cap(", "        if False:\n            cap(", "what was closed as free stays free without a film", r"not \['hold 1 0\.33', 'free 1', 'paid 1 0\.33'\]:"),
    ("two write into one file", "bin/render", 'part = f"{path}.{os.getpid()}"', 'part = f"{path}.new"', "one that dies while it writes spoils nothing", r"this is left: ''"),
    ("a draft gets too old while somebody thinks", "bin/render", "late = until is not None and until < time.time()", "late = False", "an old draft", r"it said 0, not 1:"),
    ("the key goes to a lookalike", "bin/render", 'address.startswith("https://queue.fal.run/")', 'address.startswith("https://queue.fal.run")', "the key has one place", r"the key would go to"),
    ("the key goes along to the film", "bin/render", 'line.request("GET", path)', 'line.request("GET", path, headers={"Authorization": "Key pretend"})', "a draft and then the full size", r"the key went to the film"),
]


def run(folder, *words, **more):
    r = subprocess.run(words, cwd=folder, env={**os.environ, **more}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return r.returncode, r.stdout


def script(folder, name, *words, **more):
    return run(folder, sys.executable, os.path.join(HERE, "test", name), *words, **more)


def complaint(folder, file, test):
    """What this test says against the program. Nothing when it is happy, or when something else is in its way."""
    if file == "bin/render":
        code, said = script(folder, "render.py", os.path.join(folder, file), test)
        found = re.search(rf"^FAIL  {test}$", said, re.M)
        return said[found.start():] if found else "", said
    if test != "storm":
        code, said = run(folder, BLOOD, "test", "-k", test)
        found = re.search(r"assert failed in .* \((\S+):(\d+)\)\n(.*)", said)
        if not found or "picked=1 " not in said:
            return "", said
        if not found.group(1).startswith("src/"):  # Blood's own model checker says it in its own words
            return found.group(3), said
        with open(os.path.join(folder, found.group(1))) as f:
            return f.read().splitlines()[int(found.group(2)) - 1], said
    code, said = run(folder, BLOOD, "build", "tourniquet.main", "-o", "./tourniquet")
    if code != 0:
        return "", said
    for seed in range(5):  # who comes first is up to chance
        code, said = script(folder, "storm.py", os.path.join(folder, "tourniquet"), STORM=str(seed))
        if code != 0:
            return said.strip().splitlines()[-1], said
    return "", said


def one(mistake):
    name, file, there, instead, test, proof = mistake
    with tempfile.TemporaryDirectory(prefix="tourniquet-mistake.") as t:
        folder = shutil.copytree(clean, os.path.join(t, "copy"))
        path = os.path.join(folder, file)
        with open(path) as f:
            text = f.read()
        assert text.count(there) == 1, f"{name}: \"{there}\" is not in {file} once"
        with open(path, "w") as f:
            f.write(text.replace(there, instead))
        found, said = complaint(folder, file, test)
        return name, bool(re.search(proof, found)), found, said


with tempfile.TemporaryDirectory(prefix="tourniquet-clean.") as t, concurrent.futures.ThreadPoolExecutor(4) as pool:
    clean = shutil.copytree(HERE, os.path.join(t, "copy"), ignore=shutil.ignore_patterns(".git", "test", "tourniquet"))
    for words in ([BLOOD, "build", "tourniquet.main", "-o", "./tourniquet"], [BLOOD, "test"]):
        code, said = run(clean, *words)
        if code != 0:
            sys.exit(f"without any mistake, \"{' '.join(words)}\" fails already:\n{said[-3000:]}")
    for name, *words in (("render.py", os.path.join(clean, "bin/render")), ("storm.py", os.path.join(clean, "tourniquet"))):
        code, said = script(clean, name, *words)
        if code != 0:
            sys.exit(f"without any mistake, test/{name} fails already:\n{said[-3000:]}")
    bad = 0
    for name, noticed, found, said in pool.map(one, MISTAKES):
        print(f"{'noticed' if noticed else 'MISSED '}  {name}", flush=True)
        if not noticed:
            bad += 1
            print(f"{found}\n{said[-1500:]}")
    print(f"{len(MISTAKES) - bad} of {len(MISTAKES)} noticed")
    sys.exit(1 if bad else 0)
