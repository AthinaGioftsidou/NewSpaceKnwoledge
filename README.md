# Space Knowledge

A multiplayer space game for CS412 (Option A: extending the Observatory).
Players fly between Earth, the Moon and Mars, mine resources, drop and pick up
items, and complete missions together. Every player sees what the others do,
as pop-ups in the browser and as news lines in the terminal.

Python 3.14 and the standard library only. Everything runs on `127.0.0.1`.

## The three parts

| Part | Owns | Folder |
|---|---|---|
| **Universe** | the world: map, deposits, missions, items on the ground, answered op_ids, the news | `universe/`, `world/` |
| **Broker** | the players: inventories, resources, operations in flight, accounts, sessions | `broker/`, `users/` |
| **broker_web** | the front door: checks every HTTP request, then calls the Front | `broker_web/` |

The two programs prove to each other that they know a shared secret key
(a mutual HMAC handshake, `transport/server_auth.py`) before they exchange any
request. Players never reach the Universe directly.

## Project layout

```
data/space.json            the world: places, routes, deposits, items, missions
spaceknowledge/
    common/                Refusal, messages, atomic saving, the item life cycle
    world/                 items, containers, doors, places, the world loader
    universe/              the Universe, its saved state, deposits, missions, news
    transport/             queues, channels, the wire format, the handshake, the listener
    broker/                the Broker, its saved files, proxies, commands, the parser
    users/                 accounts, login lockout, sessions, admin one-time codes
    app/                   settings, the Front, the programs that start everything
    broker_web/            the HTTP server, its checks, and the web page (web/)
    client/                the terminal game client and the admin client
    tests/                 one test module per production module, plus tests/system/
```

## Running the game

Open a terminal in the project folder (the folder that contains
`spaceknowledge`). Start the programs in this order, each in its own terminal.

**1. Start from a clean state (optional).** All saved game data lives in
`state/`. Deleting it gives a fresh world, no accounts and a closed gate:

```powershell
Remove-Item -Recurse -Force state
```

**2. The Universe** (always first: it creates the shared server key):

```powershell
python -m spaceknowledge.app.universe_program
```

**3. One or two Brokers:**

```powershell
python -m spaceknowledge.app.broker_program broker-1      # web on port 8400
python -m spaceknowledge.app.broker_program broker-2      # web on port 8401
```

**4. Players**

- Browser: `http://127.0.0.1:8400/` (broker-1) or `http://127.0.0.1:8401/` (broker-2).
  To play two players on one computer, use a normal window and a private window.
  Each Broker has its own accounts, so register on the Broker you play on.
- Terminal:

```powershell
python -m spaceknowledge.client.program --port 8400
```

Commands: `look`, `where`, `inventory` (or `i`), `drop torch`, `pick torch`,
`mine iron 5`, `fly mars`, `mission`, `answer rust`, `help`.

**5. The administrator**

```powershell
python -m spaceknowledge.client.admin_program --port 8400
```

Log in with an admin name from the settings (`root` by default). The one-time
code (8 digits, valid 5 minutes, 3 tries) is written to the Broker's mailbox
file:

```powershell
Get-Content state\broker-1\mailbox\admin_mailbox.txt
```

Admin commands: `players`, `stats`, `help`, `quit`.

**Stopping:** press Ctrl+C in each terminal: clients, then Brokers, then the
Universe last.

**Settings:** an optional `settings.json` in the project folder can change
`universe_port` (7400), `web_base_port` (8400), `brokers`
(`broker-1`, `broker-2`), the `start` place (`earth`) and the `admins`.
Without the file, these defaults are used.

## A short demo

1. Start the Universe, broker-1 and broker-2.
2. Ada registers and logs in on `8400`, Bob on `8401` (private window).
3. Ada types `drop torch`: Bob gets the pop-up "ada dropped a torch on Earth".
4. Bob types `mine iron 20`: Ada sees it, and her mission panel moves to the question by itself.
5. Ada types `answer rust`: everybody is told the route to Mars is open.
6. Bob types `fly mars`: Ada sees "bob flew from Earth to Mars".

## Running the tests

From the project folder:

```powershell
python -m unittest discover -s spaceknowledge/tests -t . -v
```

All 320 tests should pass. The tests never use the real `state/` folder or
the real ports: they work in temporary folders, and the network tests use
port 0 so the system picks free ports.

| Kind of test | Where |
|---|---|
| Unit tests, one folder per package | `spaceknowledge/tests/<package>/test_<module>.py` |
| Automated runtime tests: the real Universe and two real Brokers, played through the real clients, including a restart | `tests/system/test_runtime.py` |
| Simulation tests: five players type seeded random commands (one after another, and all at once on threads), then the game is checked for consistency | `tests/system/test_simulation.py` |
| Scenario test: one player's whole journey, step by step | `tests/system/test_scenario.py` |
| Recovery tests: lost answers and power cuts at exact moments | `tests/broker/test_broker.py` |

Run one kind only, for example:

```powershell
python -m unittest spaceknowledge.tests.system.test_scenario -v
```

## Design patterns

| Pattern | Where | What it does here |
|---|---|---|
| Value Object | `common/refusal.py` (`Refusal`) | every "no" says what, why and what to do next; it never changes |
| Data Transfer Object | `common/messages.py` (`Request`, `Response`, `ItemInfo`, `WorldEvent`, `News`) | plain data that can travel between the programs |
| State | `common/item_cycle.py` (`State`, `ItemCycle`), `world/door.py` (`DoorState`) | an item is owned, in flight or done; a door is locked, unlocked or broken |
| Template Method | `common/item_cycle.py` (`State.refuse`) | one recipe builds every refusal; each state fills in its name and advice |
| Composite | `world/item.py`, `world/container.py` | a container of items is itself an item |
| Composition | `world/holder.py` (`ItemHolder`) | places and players have a holder instead of inheriting one |
| Builder | `world/builder.py` (`DestinationBuilder`) | a place is built step by step and checked at the end |
| Factory Method | `world/loader.py` (`WorldLoader.make_item`) | the world file names the kind; the factory makes the item |
| Repository | `universe/universe_repository.py`, `broker/inventory_repository.py`, `broker/pending_repository.py`, `users/account_repository.py` | the game rules call save and load; in memory for tests, JSON files for the game |
| Producer–Consumer | `transport/work_queue.py` (`WorkQueue`, `Ticket`), `broker/broker_server.py`, `transport/universe_server.py` | many request threads push tickets; one thread serves them in order |
| Adapter | `transport/threaded_channel.py`, `transport/socket_channel.py`, `broker_web/http_adapter.py` | the Broker always calls `send`; HTTP is turned into plain calls on the Front |
| Decorator | `transport/server_auth.py` (`AuthenticatedChannel`) | the same channel, with the handshake's guarantee added |
| Proxy | `broker/item_proxy.py`, `broker/universe_proxy.py` | the Broker works with items it does not own, through a stand-in |
| Command | `broker/command.py`, with a dispatch table in `broker/parser.py` | one class per action; the parser maps each word to its command |
| Observer | `universe/world_events.py` (`WorldObserver`, `EventFeed`, `EventLogger`), subject in `universe/universe.py` | after every successful drop, pick, mining, flight and mission, the Universe notifies its observers; players see it as news |

Other techniques: a write-ahead log with idempotent `op_id`s
(`broker/broker.py`, `broker/pending_repository.py`), thread confinement (one
thread owns the Broker), atomic saves (`common/atomic_json.py`), and a
mutual HMAC handshake between the servers (`transport/server_auth.py`).

## Saved state and recovery

| File | Holds |
|---|---|
| `state/universe/universe.json` | deposits, missions, items on the ground, answered op_ids |
| `state/universe/server.key` | the shared server key (readable by its owner only) |
| `state/broker-N/players.json` | inventories, resources, and the op_ids already applied ("settled") |
| `state/broker-N/pending.json` | operations in flight: written before a request is sent, crossed off after its answer is applied |
| `state/broker-N/accounts.json` | names, salts and password digests (never passwords) |
| `state/broker-N/mailbox/admin_mailbox.txt` | the newest admin one-time code |

Every change is saved at once, atomically (temporary file, fsync, replace).
Every file is checked field by field when it is read; a broken file stops the
program with a message that names it. After a power cut, the Broker compares
`pending.json` with `players.json`: an operation already applied is crossed
off, and one still in flight is put back into its flight state and sent again
with the same op_id, which the Universe recognises, so nothing is lost or done
twice. Tokens, the login lockout and the news are kept in memory only.

## Security in short

- **The front door** checks the size (4096 bytes at most, from the header),
  JSON only, known fields only, and text lengths. It serves only the three page
  files and `/health`, and never shows inside names.
- **Passwords** are stored as salted PBKDF2-SHA256 digests (200,000 rounds).
  Unknown names and wrong passwords get the same answer and take the same time.
  Five wrong tries lock a name for five minutes.
- **Tokens** are random and expire after 30 minutes idle or 8 hours in all.
  Asking for news does not keep an idle session alive.
- **Admins** log in with a one-time code from the mailbox file.
- **The servers** trust each other only after the mutual handshake.

## Use of AI

An AI assistant (Claude) was used to help write some of the code and explain the code and the tests, including the changes made after the teacher's feedback (renaming the DMZ to broker_web, the Observer news, pending.json, and the runtime, simulation and scenario tests). The prompts are attached to the submission.
