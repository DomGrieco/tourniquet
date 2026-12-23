#!/usr/bin/env python3
"""bin/render against a pretend fal on this computer, which keeps its own bill and fails in every way we could think of.

Nothing here reaches the internet, needs a key or costs money.
Run: python3 test/render.py [path to render [the name of one test]]
"""
import errno, http.server, importlib.machinery, importlib.util, json, os, pty, re, select, shutil, signal, subprocess, sys, tempfile, threading, time, traceback

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDER = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, "bin/render")
CAP = os.path.join(os.path.dirname(os.path.dirname(RENDER)), "tourniquet")
FILM = b"a film" * 1000
PROMPT = 'A cat says "no".\n\n0–5 s: it means it.'
SECOND = {"480p": 66_000, "1080p": 246_000}


class Fal(http.server.BaseHTTPRequestHandler):
    """`how` says what goes wrong. `seen` is every request, `bill` every run that was charged."""

    protocol_version = "HTTP/1.1"

    def do_POST(self):
        s = self.server
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s.seen.append(("POST", self.path, self.headers["Authorization"], self.headers["X-Fal-No-Retry"], body))
        if s.how == "no key":
            return self.say(401, {"detail": "Cannot access application"})
        if s.how == "refused":
            return self.say(422, {"detail": [{"msg": "prompt is too odd", "type": "value_error"}]})
        if s.how == "redirect":
            return self.say(307, {}, Location=f"http://127.0.0.1:{s.server_port}/elsewhere")
        s.bill.append(body)
        if s.how == "is slow to answer":
            s.stop()
            time.sleep(0.5)
        if s.how == "takes the disk away":
            os.rename(os.path.join(s.home, "requests"), os.path.join(s.home, "away"))
            open(os.path.join(s.home, "requests"), "w").close()
        if s.how == "hangs up":
            return self.hang_up()
        if s.how == "breaks":
            return self.say(502, {"detail": "bad gateway"})
        if s.how == "babbles":
            return self.say(200, ["yes"])
        root = f"http://127.0.0.1:{s.server_port}"
        there = "http://127.0.0.1:1" if s.how == "sends the key away" else root
        self.say(200, {"request_id": "r1", "status_url": f"{there}/status", "response_url": f"{root}/result", "queue_position": 0})
        if s.how == "answers and then":
            time.sleep(s.late)
            s.stop()

    def do_GET(self):
        s = self.server
        s.seen.append(("GET", self.path, self.headers["Authorization"], None, None))
        times = sum(1 for one in s.seen if one[1] == self.path)
        if self.path == "/status":
            if s.how == "stumbles" and times < 6:
                return self.hang_up() if times % 2 else self.say(503, {"detail": "busy"})
            if s.how == "slow" and times < 10:
                return self.say(202, {"status": "IN_PROGRESS"})
            if times < 3:
                return self.say(202, {"status": "IN_QUEUE" if times == 1 else "IN_PROGRESS"})
            if s.how == "fails":
                return self.say(200, {"status": "COMPLETED", "error": "the runner fell over", "error_type": "runner_error"})
            return self.say(200, {"status": "COMPLETED"})
        if self.path == "/result":
            if s.how == "loses the key" and times < 3:
                return self.say(401, {"detail": "not now"})
            if s.how == "forgets the film" or s.how == "is late with the film" and times < 4:
                return self.say(200, {})
            if s.how == "dislikes it":
                return self.say(422, {"detail": [{"msg": "that is not allowed", "type": "content_policy_violation"}]})
            place = "http://example.invalid" if s.how == "odd place" else f"http://127.0.0.1:{s.server_port}"
            film = {"video": {"url": f"{place}/film.mp4"}}
            if s.bill[-1].get("resolution") == "480p":
                film.update(draft_id="d1", draft_expires_at=s.lasts and int((time.time() + s.lasts) * 1000))
            return self.say(200, film)
        if self.path == "/film.mp4":
            broken = times < 3
            if s.how == "is not alone":
                with open(os.path.join(s.home, "../render-1.mp4"), "w") as f:
                    f.write("mine")
            self.send_response(200)
            if s.how in ("in pieces", "loses a piece"):
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                piece = b"%x\r\n%s\r\n" % (len(FILM) // 2, FILM[: len(FILM) // 2])
                self.wfile.write(piece if s.how == "loses a piece" and broken else piece * 2 + b"0\r\n\r\n")
                return self.hang_up()
            if s.how != "does not say how long":
                self.send_header("Content-Length", str(len(FILM)))
            self.end_headers()
            self.wfile.write(FILM[: 100 if s.how == "does not say how long" or s.how == "cut off" and broken else None])
            return self.hang_up()
        self.say(404, {})

    def hang_up(self):
        self.close_connection = True

    def say(self, status, what, **headers):
        text = json.dumps(what).encode()
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(text)))
        if self.server.how == "says goodbye":
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(text)

    def log_message(self, *_):
        pass


class Server(http.server.ThreadingHTTPServer):
    def handle_error(self, *_):
        pass


class Try:
    """One home, one pretend fal, and as many runs as you like."""

    def __init__(self, how="", caps=("5", "10", "50")):
        self.folder = tempfile.TemporaryDirectory(prefix="tourniquet-render.")
        self.home = os.path.join(self.folder.name, "home")
        self.server = Server(("127.0.0.1", 0), Fal)
        self.server.how, self.server.seen, self.server.bill, self.server.lasts, self.server.home = how, [], [], 86400, self.home
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_port
        self.render = RENDER
        self.env = {"PATH": "/usr/bin:/bin", "TOURNIQUET_HOME": self.home, "RENDER_KEY_COMMAND": "/usr/bin/false"}
        self.cap("init", *caps)
        with open(os.path.join(self.folder.name, "shot.txt"), "w") as f:
            f.write(PROMPT + "\n")

    def run(self, *words, answer="yes", think=0, stop_at=None, pipe=None):
        """In a terminal of its own, with somebody who types `answer`. `pipe` comes in from another program."""
        words = [sys.executable, self.render, "--pretend", str(self.port), *words]
        if pipe:
            words = ["/bin/sh", "-c", 'printf %s "$0" | "$@"', pipe, *words]
        pid, terminal = pty.fork()
        if pid == 0:
            signal.signal(signal.SIGINT, signal.SIG_DFL)  # a shell switches it off for whatever it starts with "&"
            os.chdir(self.folder.name)
            os.execve(words[0], words, self.env)
        said, answered = "", False
        self.server.stop = lambda: os.write(terminal, b"\x03")
        while True:
            if not select.select([terminal], [], [], 30)[0]:
                os.kill(pid, signal.SIGKILL)
                said += "\n(it hung)"
            try:
                piece = os.read(terminal, 65536)
            except OSError:
                break
            if not piece:
                break
            said += piece.decode("utf-8", "replace")
            if not answered and "Type yes" in said:
                answered = True
                time.sleep(think)
                os.write(terminal, answer.encode() + b"\n")
            if stop_at and stop_at in said:
                stop_at = None
                os.write(terminal, b"\x03")
        os.close(terminal)
        self.code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        self.said = said.replace("\r\n", "\n")
        return self

    def without_a_terminal(self, *words):
        return subprocess.Popen([sys.executable, self.render, "--pretend", str(self.port), *words], cwd=self.folder.name, env=self.env, start_new_session=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)

    def with_trouble(self, code):
        """From here on `code` runs before render does."""
        self.render = os.path.join(self.folder.name, "render.py")
        with open(self.render, "w") as f:
            f.write(f"import http.client, os, runpy, signal, time\n{code}\nrunpy.run_path({RENDER!r}, run_name='__main__')")
        return self

    def cap(self, *words):
        subprocess.run([CAP, *words], env=self.env, check=True, stdout=subprocess.DEVNULL)

    def posts(self):
        return [one for one in self.server.seen if one[0] == "POST"]

    def ledger(self):
        with open(os.path.join(self.home, "ledger")) as f:
            return [" ".join(row.split(" ")[1:4]) for row in f.read().splitlines()]

    def film(self, name="render-1.mp4"):
        try:
            with open(os.path.join(self.folder.name, name), "rb") as f:
                return f.read()
        except OSError:
            return None


def is_so(t, code, posts, ledger, words=""):
    assert t.code == code, f"it said {t.code}, not {code}:\n{t.said}"
    assert len(t.posts()) == posts, f"{len(t.posts())} requests were sent, not {posts}:\n{t.said}"
    assert t.ledger() == ledger, f"the ledger says {t.ledger()}, not {ledger}:\n{t.said}"
    assert words in t.said, f'it does not say "{words}":\n{t.said}'
    # Whatever happened: what fal charged is never more than what the ledger counts.
    counted = {}
    for row in t.ledger():
        what, id, *price = row.split(" ")
        counted[id] = 0 if what == "free" else round(float(price[0]) * 1_000_000)
    charged = sum(SECOND[b.get("resolution", "1080p")] * b.get("duration", 5) for b in t.server.bill)
    assert charged <= sum(counted.values()), f"fal charged {charged}, the ledger counts {sum(counted.values())}"


HELD, PAID = "hold 1 0.33", "paid 1 0.33"


def a_draft_and_then_the_full_size():
    t = Try().run("--seconds", "5", "shot.txt")
    is_so(t, 0, 1, [HELD, PAID], "render finish 1")
    assert PROMPT in t.said and "It costs $0.33." in t.said and "$10.00 left" in t.said, t.said
    assert t.film() == FILM
    _, path, secret, once, body = t.posts()[0]
    assert path == "/kling/v4.5-preview/text-to-video" and secret == "Key pretend" and once == "1"
    assert body == {"prompt": PROMPT, "duration": 5, "resolution": "480p", "aspect_ratio": "16:9"}, body
    assert [one[2] for one in t.server.seen if one[1] == "/film.mp4"] == [None], "the key went to the film"
    t.run("finish", "1", "--out", "full.mp4")
    is_so(t, 0, 2, [HELD, PAID, "hold 2 1.23", "paid 2 1.23"], "It costs $1.23.")
    assert PROMPT in t.said, t.said
    assert t.posts()[1][1] == "/kling/v4.5-preview/draft-to-video" and t.posts()[1][4] == {"draft_id": "d1"}
    assert t.film("full.mp4") == FILM
    t.run("resume", "1", "--out", "again.mp4")  # the film once more, without another payment
    is_so(t, 0, 2, [HELD, PAID, "hold 2 1.23", "paid 2 1.23"])


def a_prompt_from_a_pipe():
    t = Try().run("--seconds", "5", "-", pipe=PROMPT)
    is_so(t, 0, 1, [HELD, PAID])
    assert t.posts()[0][4]["prompt"] == PROMPT and t.film() == FILM


def a_computer_with_old_letters():
    t = Try()
    t.env.update(LC_ALL="en_US.ISO8859-1", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
    is_so(t.run("--seconds", "5", "shot.txt"), 0, 1, [HELD, PAID])
    assert t.posts()[0][4]["prompt"] == PROMPT, t.posts()
    is_so(t.run("finish", "1", answer="no"), 1, 1, [HELD, PAID])


def the_full_size_at_once():
    is_so(Try().run("--seconds", "3", "--size", "1080p", "--shape", "9:16", "shot.txt"), 0, 1, ["hold 1 0.738", "paid 1 0.738"])


def without_a_yes_nothing_is_sent():
    is_so(Try().run("--seconds", "5", "shot.txt", answer="y"), 1, 0, [], "Nothing was sent")
    is_so(Try().run("--seconds", "5", "shot.txt", answer=""), 1, 0, [], "Nothing was sent")
    is_so(Try().run("--seconds", "5", "shot.txt", stop_at="Type yes", answer=""), 1, 0, [])


def without_a_terminal_nothing_is_sent():
    t = Try()
    p = t.without_a_terminal("--seconds", "5", "-")
    t.said, t.code = p.communicate("yes\nyes\n")[0], p.returncode
    is_so(t, 2, 0, [], "there is none")


def the_length_has_to_be_said():
    is_so(Try().run("shot.txt"), 2, 0, [], "--seconds")
    is_so(Try().run("--seconds", "46", "shot.txt"), 2, 0, [], "--seconds")


def nothing_in_a_prompt_can_hide():
    t = Try()
    with open(os.path.join(t.folder.name, "shot.txt"), "w") as f:
        f.write("a cat\x1b[2K\u202e and a dog")
    is_so(t.run("--seconds", "5", "shot.txt", answer="no"), 1, 0, [], "a cat\\x1b[2K\\u202e and a dog")


def over_the_cap_nothing_is_sent():
    is_so(Try(caps=("0.32", "10", "50")).run("--seconds", "5", "shot.txt"), 1, 0, [], "more than one request may cost")
    is_so(Try(caps=("5", "0.65", "50")).run("--seconds", "5", "shot.txt").run("--seconds", "5", "shot.txt"), 1, 1, [HELD, PAID], "does not fit")


def nobody_there():
    t = Try()
    t.server.shutdown()
    t.server.server_close()
    is_so(t.run("--seconds", "5", "shot.txt"), 2, 0, [], "nothing was held")


def no_place_to_write_it_down():
    t = Try()
    open(os.path.join(t.home, "requests"), "w").close()
    is_so(t.run("--seconds", "5", "shot.txt"), 2, 0, [HELD, "free 1"], "so I sent nothing")
    # The answer is there, and the disk is not. The address is on the screen, and it is enough later.
    t = Try("takes the disk away").run("--seconds", "5", "shot.txt")
    is_so(t, 2, 1, [HELD], "render resume 1 http://127.0.0.1")
    os.remove(os.path.join(t.home, "requests"))
    os.rename(os.path.join(t.home, "away"), os.path.join(t.home, "requests"))
    where = re.search(r"render resume 1 (\S+) (\S+)", t.said).groups()
    is_so(t.run("resume", "1"), 2, 1, [HELD], "I do not know whether fal ever got it")
    is_so(t.run("resume", "1", where[0], "http://example.invalid/result"), 2, 1, [HELD], "not one at fal")
    is_so(t.run("resume", "1", *where), 0, 1, [HELD, PAID])
    assert t.film() == FILM
    is_so(t.run("resume", "1", *where, "--out", "again.mp4"), 2, 1, [HELD, PAID], "has an address already")


def a_disk_that_fails_is_not_a_disk_that_cannot():
    render = the_script()
    really = render.fcntl.fcntl
    try:
        for problem, passes in ((errno.ENOTSUP, True), (errno.EIO, False)):
            def fcntl(*_):
                raise OSError(problem, "trouble")

            render.fcntl.fcntl = fcntl
            try:
                render.to_the_disk(HERE)
                went = True
            except OSError:
                went = False
            assert went == passes, f"it {'went on' if went else 'stopped'} after {errno.errorcode[problem]}"
    finally:
        render.fcntl.fcntl = really


def trouble_after_the_answer_is_only_trouble():
    for how in ("", "says goodbye"):  # then http.client closes it before it hands over the answer
        t = Try(how).with_trouble('def close(self): raise OSError("it does not close")\nhttp.client.HTTPConnection.close = close')
        is_so(t.run("--seconds", "5", "shot.txt"), 0, 1, [HELD, PAID])


def fal_does_not_let_us_in():
    is_so(Try("no key").run("--seconds", "5", "shot.txt"), 1, 1, [HELD, "free 1"], "Cannot access application")


def a_refusal_counts_in_full():
    is_so(Try("refused").run("--seconds", "5", "shot.txt"), 1, 1, [HELD, PAID], "prompt is too odd")


def what_nobody_knows_stays_open():
    for how in ("hangs up", "breaks", "babbles", "redirect", "sends the key away"):
        t = Try(how).run("--seconds", "5", "shot.txt")
        is_so(t, 2, 1, [HELD], "stays open")
        assert not any(one[1] == "/elsewhere" for one in t.server.seen), "it followed a redirect"
        is_so(t.run("resume", "1"), 2, 1, [HELD], "I do not know whether fal ever got it")


def it_waits_through_trouble():
    is_so(Try("stumbles").run("--seconds", "5", "shot.txt"), 0, 1, [HELD, PAID])
    t = Try("loses the key").run("--seconds", "5", "shot.txt")
    is_so(t, 0, 1, [HELD, PAID])
    assert t.film() == FILM


def an_answer_without_a_film_is_not_the_end():
    is_so(Try("is late with the film").run("--seconds", "5", "shot.txt"), 0, 1, [HELD, PAID])
    t = Try("forgets the film").run("--seconds", "5", "shot.txt")
    is_so(t, 2, 1, [HELD], "render resume 1")
    t.server.how = ""
    is_so(t.run("resume", "1"), 0, 1, [HELD, PAID])
    assert t.film() == FILM


def a_failed_run_counts_in_full():
    is_so(Try("dislikes it").run("--seconds", "5", "shot.txt"), 1, 1, [HELD, PAID], "that is not allowed")
    t = Try("fails").run("--seconds", "5", "shot.txt")
    is_so(t, 1, 1, [HELD, PAID], "the runner fell over")
    # Somebody has seen on the bill that it cost nothing. Another look does not change that.
    t.cap("paid", "1", "0")
    t.server.bill.clear()
    is_so(t.run("resume", "1"), 1, 1, [HELD, PAID, "paid 1 0.00"])


def what_was_closed_as_free_stays_free_without_a_film():
    for how, ledger, code in (("fails", [HELD, "free 1"], 1), ("", [HELD, "free 1", PAID], 0)):
        t = Try("slow").run("--seconds", "5", "shot.txt", stop_at="rendering")
        is_so(t, 2, 1, [HELD])
        t.cap("free", "1")
        t.server.how = how
        if how == "fails":
            t.server.bill.clear()
        is_so(t.run("resume", "1"), code, 1, ledger)


def half_a_film_is_not_a_film():
    for how in ("cut off", "in pieces", "loses a piece"):  # the first two times
        t = Try(how).run("--seconds", "5", "shot.txt")
        is_so(t, 0, 1, [HELD, PAID])
        assert t.film() == FILM, f"the film is not whole when it {how}"
    t = Try("does not say how long").run("--seconds", "5", "shot.txt")
    is_so(t, 2, 1, [HELD, PAID], "render resume 1")
    assert sorted(os.listdir(t.folder.name)) == ["home", "shot.txt"], os.listdir(t.folder.name)


def a_film_never_goes_over_another_file():
    t = Try()
    with open(os.path.join(t.folder.name, "render-1.mp4"), "w") as f:
        f.write("mine")
    is_so(t.run("--seconds", "5", "--out", "render-1.mp4", "shot.txt"), 2, 0, [], "there already")
    is_so(t.run("--seconds", "5", "shot.txt"), 2, 1, [HELD], "there already")
    is_so(t.run("resume", "1", "--out", "other.mp4"), 0, 1, [HELD, PAID])
    assert t.film() == b"mine" and t.film("other.mp4") == FILM
    t = Try("is not alone").run("--seconds", "5", "shot.txt")
    is_so(t, 2, 1, [HELD, PAID], "The film is in")
    assert t.film() == b"mine" and t.film(re.search(r"The film is in (\S+)", t.said).group(1)) == FILM


def an_odd_place_gets_no_visit():
    t = Try("odd place").run("--seconds", "5", "shot.txt")
    is_so(t, 2, 1, [HELD, PAID], "not at a place I know")
    t.server.how = ""  # and what it said once is not kept for ever
    is_so(t.run("resume", "1"), 0, 1, [HELD, PAID])
    assert t.film() == FILM


def stopped_and_picked_up():
    t = Try("slow").run("--seconds", "5", "shot.txt", stop_at="rendering")
    is_so(t, 2, 1, [HELD], "render resume 1")
    t.run("resume", "1")
    is_so(t, 0, 1, [HELD, PAID])
    assert t.film() == FILM


def many_pick_it_up_at_once():
    for _ in range(3):
        t = Try("slow").run("--seconds", "5", "shot.txt", stop_at="rendering")
        crowd = [t.without_a_terminal("resume", "1", "--out", f"{n}.mp4") for n in range(8)]
        for n, p in enumerate(crowd):
            t.said = p.communicate()[0]
            assert p.returncode == 0 and t.film(f"{n}.mp4") == FILM, t.said
        is_so(t.run("resume", "1"), 0, 1, [HELD, PAID])
        assert os.listdir(os.path.join(t.home, "requests")) == ["1.json"]


def one_that_dies_while_it_writes_spoils_nothing():
    render = the_script()
    with tempfile.TemporaryDirectory(prefix="tourniquet-render.") as render.HOME:
        really, me = os.replace, os.getpid()

        def replace(part, path):
            """Another one wants to write as well, and dies in the middle, right before the first one is done."""
            os.replace, os.getpid, dump, json.dump = really, lambda: me + 1, json.dump, lambda *_, **__: 1 / 0
            try:
                render.save("1", {"from": "the other one"})
            except ZeroDivisionError:
                pass
            json.dump = dump
            os.replace(part, path)

        getpid, os.replace = os.getpid, replace
        try:
            render.save("1", {"from": "me"})
        finally:
            os.replace, os.getpid = really, getpid
        with open(render.file_of("1")) as f:
            left = f.read()
        assert "me" in left and json.loads(left) == {"from": "me"}, f"this is left: {left!r}"


def stopped_before_the_yes():
    is_so(Try().run("--seconds", "5", "shot.txt", answer="\x03"), 1, 0, [], "Nothing was sent")


def stopped_while_it_connects():
    t = Try().with_trouble("def connect(self): os.kill(os.getpid(), signal.SIGINT); time.sleep(5)\nhttp.client.HTTPConnection.connect = connect")
    is_so(t.run("--seconds", "5", "shot.txt"), 1, 0, [], "nothing was held")


def stopped_with_a_ticket_in_the_hand():
    t = Try()
    os.mkdir(os.path.join(t.folder.name, "bin"))
    t.render = shutil.copy(RENDER, os.path.join(t.folder.name, "bin/render"))
    with open(os.path.join(t.folder.name, "tourniquet"), "w") as f:
        f.write(f'#!/bin/sh\n"{CAP}" "$@" || exit\n[ "$1" != hold ] || kill -INT $PPID\n')
    os.chmod(f.name, 0o755)
    is_so(t.run("--seconds", "5", "shot.txt"), 1, 0, [HELD, "free 1"], "Nothing was sent")


def stopped_while_it_was_sent():
    t = Try("is slow to answer").run("--seconds", "5", "shot.txt")
    is_so(t, 2, 1, [HELD], "render resume 1")
    is_so(t.run("resume", "1"), 0, 1, [HELD, PAID])


def stopped_at_any_moment_after_that():
    for step in range(30):
        t = Try("answers and then")
        t.server.late = step / 2000
        is_so(t.run("--seconds", "5", "shot.txt"), 2, 1, [HELD], "render resume 1")
        is_so(t.run("resume", "1"), 0, 1, [HELD, PAID])


def an_old_draft():
    t = Try()
    t.server.lasts = -60
    is_so(t.run("--seconds", "5", "shot.txt").run("finish", "1"), 1, 1, [HELD, PAID], "too old")
    t = Try()
    t.server.lasts = None
    is_so(t.run("--seconds", "5", "shot.txt").run("finish", "1"), 2, 1, [HELD, PAID], "did not say how long")
    # It gets too old while somebody thinks about it, or while it connects.
    slow = "really = http.client.HTTPConnection.connect\ndef connect(self): time.sleep(2); really(self)\nhttp.client.HTTPConnection.connect = connect"
    for think, trouble in ((2, ""), (0, slow)):
        t = Try()
        t.server.lasts = 2
        t.run("--seconds", "5", "shot.txt").with_trouble(trouble).run("finish", "1", think=think)
        is_so(t, 1, 1, [HELD, PAID, "hold 2 1.23", "free 2"], "By now the draft is too old")


def the_script():
    spec = importlib.util.spec_from_loader("render", importlib.machinery.SourceFileLoader("render", RENDER))
    render = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(render)
    return render


def the_key_has_one_place():
    render = the_script()
    assert render.is_fal("https://queue.fal.run/kling/requests/r1/status")
    for address in ("http://queue.fal.run/a", "https://queue.fal.run.example.invalid/a", "https://queue.fal.run@example.invalid/a", "https://queue.fal.run:8443/a", "https://example.invalid/https://queue.fal.run/", "https://fal.run/a", "", "//queue.fal.run/a"):
        assert not render.is_fal(address), f"the key would go to {address}"
    assert render.is_file("https://v3b.fal.media/files/a.mp4")
    for address in ("http://v3.fal.media/a", "https://xfal.media/a", "https://fal.media.example.invalid/a", "https://a:b" + "@v3.fal.media/a", "file:///etc/hosts", ""):
        assert not render.is_file(address), f"it would fetch {address}"


sys.dont_write_bytecode = True  # no cache folder next to render
tests = {name.replace("_", " "): test for name, test in globals().items() if getattr(test, "__module__", "") == "__main__" and callable(test) and not isinstance(test, type) and name not in ("is_so", "the_script")}
bad = 0
for name in sys.argv[2:] or tests:
    try:
        tests[name]()
        print(f"ok    {name}")
    except AssertionError as e:
        bad += 1
        print(f"FAIL  {name}\n{e}")
    except Exception:  # not an answer: the test itself did not work
        bad += 1
        print(f"BROKE {name}\n{traceback.format_exc()}")
sys.exit(1 if bad else 0)
