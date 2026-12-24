# Tourniquet

A spending cap for programs that pay for each request.

An agent that may pay for one request can pay for a thousand. Tourniquet makes it ask first. The answer is a ticket
number, or a no.

```
$ tourniquet init 0.50 1 20
The caps and the ledger are in /Users/you/.tourniquet

$ tourniquet hold 0.33 one leap, look 1
1
$ tourniquet hold 0.33 one leap, look 2
2
$ tourniquet hold 0.33 one leap, look 3
3
$ tourniquet hold 0.33 one leap, look 4
tourniquet: no. $0.99 of $1.00 for 24 hours is taken, so $0.33 does not fit
```

The three caps are the most that one request, any 24 hours and any 30 days may cost. Any 24 hours, not a calendar day:
nobody spends two days' money around midnight.

## In a script

```sh
ticket=$(tourniquet hold 0.33 "one leap") || exit   # the most it can cost
# send the request, once
tourniquet paid "$ticket"                            # or: paid "$ticket" 0.21, or: free "$ticket"
```

If the script dies in the middle, or the provider never answers, nobody knows whether it cost something. Then the
ticket stays open and counts, for a day, a month or a year, until a person looks at the bill and closes it.
`tourniquet status` lists the open ones.

It says 0 for yes, 1 for no, and 2 when it could not check: a full disk, a line in the ledger it does not understand,
a missing cap. Take 2 as a no.

## It cannot spend anything itself

Tourniquet is written in [Blood](https://blood-lang.org), where a program has to declare what it may touch:

```
caps: [.Stdio, .Fs, .Env, .Clock]
```

No network, and no other programs. The compiler refuses to build a version that tries, and `sh test/powers.sh` tries
both.

## Kling on fal, through the cap

`bin/render` is the other half for one provider: films from Kling 4.5 on [fal](https://fal.ai). It is a Python script
without any packages. It shows you the prompt, the length, the price and what is left, and sends the request only after
you typed `yes` in a terminal.

```
$ bin/render --seconds 5 leap.txt
To Kling 4.5 on fal, exactly this:

A girl in a yellow raincoat leaps from roof to roof. A fat grey cat waits on the other side.

5 seconds, 480p, 16:9. It costs $0.33.

One request may cost $0.50.
In 24 hours: $0.00 of $1.00 taken, $1.00 left.
In 30 days: $0.00 of $20.00 taken, $20.00 left.

Type yes to send it: yes
sending
waiting
rendering
done
render-1.mp4   $0.33
In 1080p it costs $1.23 more, until 06 January: render finish 1
```

- It sends a request once. If the connection breaks, it does not try again: the first one may have arrived.
- It always says how long the film is. Kling can also read the length from the prompt, and then nobody knows the price.
- It tells fal not to repeat a failed run by itself.
- If you stop it, the film goes on at fal, and `bin/render resume 1` picks it up without paying again. Between sending
  and fal's answer, Ctrl-C has to wait a moment, because only that answer says where the film will be. If the disk is
  full right then, it prints the command that picks the film up later. If the connection breaks or the power goes off
  right then, look for the film at fal.ai. The ticket stays open until you have.
- The prices are in the script, as fal showed them on 23 December 2026. If fal changes them, change them there.

Keep the key in the Mac's Keychain. This asks for it without showing it:

```sh
security add-generic-password -s tourniquet.fal -a "$USER" -T "" -w
```

`-T ""` takes away the usual free access, so your Mac asks you whenever something wants to read the key. On another
system, put a command that prints the key into `RENDER_KEY_COMMAND`.

For prompts worth the money, see [Sanguine](https://github.com/DomGrieco/sanguine): `sanguine prompt one-leap-six-looks | bin/render --seconds 5 -`

## What it cannot do

- It believes what it is told, before and after. If a request costs more than was held, `paid` says so, but the money is
  gone.
- A program that has the key can go around it. Give the key to the script that asks Tourniquet, not to your agent.
- Whoever may write in its folder can change the caps and the ledger. An agent should not.
- A program that drives a terminal can type `yes` too. Then the cap is what is left.
- It trusts the clock of the computer, and a disk that says that something is written.
- One computer, one ledger. A folder on a network drive is not the place for it.
- Blood had its first public release in December 2026, and Tourniquet is as young as that.

fal takes money in advance, so the credits you buy are a wall as well. This one stands in front of it.

## How it is tested

- **Every order of events.** In a model, programs ask, send, are charged, report back or die at any moment, any number
  of them, for ever. It tries all 321,332 situations that this can lead to, and the provider's own list of charges never
  passes the cap. The model is simpler than the world: the amounts are small, taking a ticket is a single step, which is
  what the lock is for, and a request that nobody hears of again costs all that was held. But the yes or no comes from
  the same function that the real program asks. Four versions with a plausible mistake, such as closing old tickets by
  itself, are each caught.
- **Power cuts.** The power goes off before and after everything it writes, each time in 16 ways: 1,056 cuts. Every
  ticket that anybody was told about is still there afterwards. The same on disks that fail, that forget when they fail,
  that write only a part or that are full, 7,552 times. That one found a real mistake: the first version could lose a
  whole new ledger, and with it the count.
- **Two power cuts in a row,** 201,728 pairs, the second while a line goes over what the first one left. A reviewer
  suspected that the two halves could make a payment that nobody had reported, and they could: `paid 3` and `2 0.05`
  became `paid 32 0.05`. Now a line gets its end only when the rest of it is on the disk.
- **A storm.** 200 real programs at once, twice, against a pretend provider with its own bill and a cap of one dollar.
  Every call has one chance in three to meet a `kill -9`. Before that, eight programs start the same ledger at the same
  moment, 20 times, and only the caps of the one that was told yes may count.
- **A pretend fal** that hangs up, stumbles, babbles, refuses, redirects, forgets the film and sends half of it. At the
  keyboard sits somebody who says no, thinks for too long, and presses Ctrl-C at the worst moment.
- **Mistakes on purpose.** 36 copies with one mistake each. The test that is there for it has to notice, every time,
  and has to complain about what the mistake breaks. Before that was a rule, one of them was only noticed because a
  number had changed.

```sh
blood test
python3 test/storm.py
python3 test/render.py
python3 test/mistakes.py
sh test/powers.sh
```

## Start

You need Blood 0.0.21 to build it, and Python 3.9 or newer for `bin/render`.

```sh
blood build tourniquet.main -o ./tourniquet
```

Put `tourniquet` in a folder on your `PATH`, choose your caps with `tourniquet init`, and buy as little credit as you
can stand to lose.

## Licence

MIT
