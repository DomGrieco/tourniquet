#!/usr/bin/env python3
"""200 programs at once, a cap of one dollar, and kill -9 at any moment. Before that, eight that start one ledger, 20 times.

A pretend provider on this computer keeps its own bill. It charges whoever asks, however they got there, and sometimes
hangs up after charging, so that nobody learns what happened. Then all 200 start again. At the end its bill has to be
at most one dollar. Nothing here reaches the internet, and nothing costs money.

Run: python3 test/storm.py [path to tourniquet]
"""
import http.client, http.server, os, random, re, signal, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAM = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, "tourniquet")
CAP = 1_000_000  # millionths of a dollar
HOW_MANY = 200

bill = []
given = []
seen = {"killed": 0, "refused": 0, "unknown": 0}
one_at_a_time = threading.Lock()


class Provider(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        price = int(self.rfile.read(int(self.headers["Content-Length"])))
        time.sleep(random.random() * 0.05)
        with one_at_a_time:
            bill.append(price)
        if random.random() < 0.1:
            self.connection.close()  # charged, and nobody is told
            return
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_):
        pass


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 512

    def handle_error(self, *_):
        pass


def ask(home, *words):
    """Runs tourniquet, and one time in three kills it somewhere on the way."""
    p = subprocess.Popen([PROGRAM, *words], env={"TOURNIQUET_HOME": home}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if random.random() < 0.33:
        time.sleep(random.random() * 0.02)
        p.send_signal(signal.SIGKILL)
    out, err = p.communicate()
    with one_at_a_time:
        if p.returncode == -signal.SIGKILL:
            seen["killed"] += 1
        elif p.returncode == 1:
            seen["refused"] += 1
        elif p.returncode != 0:
            sys.exit(f"storm: it could not check: {err}")
    return out


def client(home, port):
    price = random.randint(1, 20) * 1000  # up to two cents
    # A number that was printed counts, even when the program was killed right after it.
    ticket = ask(home, "hold", f"0.{price:06}", "storm").strip()
    if not ticket:
        return
    with one_at_a_time:
        given.append(ticket)
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        c.request("POST", "/", str(price))
        c.getresponse().read()
    except (OSError, http.client.HTTPException):
        with one_at_a_time:
            seen["unknown"] += 1
        return  # nobody knows, so the ticket stays open
    ask(home, "paid", ticket)


def many_starts(folder):
    """Several start a ledger at the same moment, each with its own caps. One may, and only its caps count."""
    for turn in range(20):
        home = os.path.join(folder, f"start-{turn}")
        crowd = {str(day): subprocess.Popen([PROGRAM, "init", "1", str(day), "99"], env={"TOURNIQUET_HOME": home}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for day in range(10, 18)}
        first = [day for day, p in crowd.items() if p.wait() == 0]
        with open(os.path.join(home, "caps")) as f:
            day = re.search(r"^day (\d+)$", f.read(), re.M).group(1)
        assert first == [day], f"{first} were told that their caps count, and {day} counts"


def main():
    seed = int(os.environ.get("STORM", random.randrange(1 << 30)))
    random.seed(seed)
    threading.excepthook = lambda a: (print(a.exc_value, file=sys.stderr), os._exit(1))
    server = Server(("127.0.0.1", 0), Provider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(prefix="tourniquet-storm.") as folder:
        many_starts(folder)
        home = os.path.join(folder, "home")
        subprocess.run([PROGRAM, "init", "0.10", "1", "20"], env={"TOURNIQUET_HOME": home}, check=True, stdout=subprocess.DEVNULL)
        start = time.time()
        for _ in range(2):  # and all of them once more, after everything went down
            crowd = [threading.Thread(target=client, args=(home, server.server_port)) for _ in range(HOW_MANY)]
            for t in crowd:
                t.start()
            for t in crowd:
                t.join()
        status = subprocess.run([PROGRAM, "status"], env={"TOURNIQUET_HOME": home}, check=True, capture_output=True, text=True).stdout
        taken = round(float(re.search(r"24 hours: \$([0-9.]+) of", status).group(1)) * 1_000_000)
        print(f"{2 * HOW_MANY} programs, {len(given)} sent a request, {seen['refused']} were told no, {seen['killed']} were killed, {seen['unknown']} never got an answer")
        print(f"the provider's own bill: ${sum(bill) / 1e6:.3f}   the ledger: ${taken / 1e6:.3f}   the cap: $1.000   ({time.time() - start:.1f} s, STORM={seed})")
        assert sum(bill) <= CAP, "the provider charged more than the cap"
        assert sum(bill) <= taken <= CAP, "the ledger does not cover the bill"
        assert len(given) == len(set(given)), "one ticket was given out twice"
        assert sum(bill) > CAP / 4 and seen["killed"] > 10, "nothing much happened, so this proves nothing"


main()
