"""Unit tests for universe/world_events.py, and for the Universe as the
Observer's subject: who is told what, and when."""

import unittest
from itertools import count

from spaceknowledge.common.messages import Request, WorldEvent
from spaceknowledge.tests.universe.test_universe import a_universe
from spaceknowledge.universe.world_events import (
    MAX_EVENTS_PER_ANSWER, EventFeed, EventLogger, WorldObserver,
)


class Recorder(WorldObserver):
    """A test observer: it only writes down what it is told."""

    def __init__(self):
        self.heard = []

    def notify(self, event):
        self.heard.append(event.describe())


def an_event(seq, player="ada", action="drop", item="torch", place="Earth"):
    return WorldEvent(seq, place, player, action, item)


class TestEventFeed(unittest.TestCase):

    def test_it_gives_everybody_the_news_except_their_own(self):
        feed = EventFeed()
        for event in (an_event(1), an_event(2, player="bob"), an_event(3, place="Mars")):
            feed.notify(event)
        self.assertEqual(["bob dropped a torch on Earth"],
                         [e.describe() for e in feed.since(0, "ada")])
        self.assertEqual([1, 2, 3], [e.seq for e in feed.since(0, "eve")])   # every place
        self.assertEqual([2, 3], [e.seq for e in feed.since(1, "eve")])      # only newer

    def test_it_keeps_only_the_newest(self):
        feed = EventFeed(keep=3)
        for seq in range(1, 6):
            feed.notify(an_event(seq))
        self.assertEqual(3, feed.count())
        self.assertEqual([3, 4, 5], [e.seq for e in feed.since(0, "eve")])

    def test_one_answer_is_never_too_long(self):
        feed = EventFeed()
        for seq in range(1, 51):
            feed.notify(an_event(seq))
        news = feed.since(0, "eve")
        self.assertEqual(MAX_EVENTS_PER_ANSWER, len(news))
        self.assertEqual(50, news[-1].seq)                       # the newest are kept

    def test_the_logger_writes_every_event_to_the_log(self):
        with self.assertLogs("spaceknowledge.universe.world_events", "INFO") as logged:
            EventLogger().notify(an_event(7, action="pick"))
        self.assertIn("ada picked up a torch on Earth", logged.output[0])


class TestTheUniverseAsSubject(unittest.TestCase):

    def setUp(self):
        self.universe = a_universe()
        self.numbers = count(1)
        self.recorder = Recorder()
        self.universe.subscribe(self.recorder)
        for player in ("ada", "bob"):
            self.ask(player, "join", "earth")

    def ask(self, player, action, target, name=None, amount=1, op_id=None):
        op_id = op_id or f"op{next(self.numbers)}"
        return self.universe.handle(Request(op_id, action, player, target, amount, name))

    def test_a_drop_and_a_pick_are_told_to_every_observer(self):
        self.ask("ada", "add_item", "torch-1", "torch")
        self.ask("bob", "pick", "torch-1")
        self.assertEqual(["ada dropped a torch on Earth", "bob picked up a torch on Earth"],
                         self.recorder.heard)

    def test_a_refused_drop_tells_nobody(self):
        self.ask("ada", "add_item", "torch-1", "torch")
        self.ask("ada", "add_item", "torch-1", "torch")            # the same id again: refused
        self.ask("bob", "pick", "nothing-here")                     # refused too
        self.assertEqual(["ada dropped a torch on Earth"], self.recorder.heard)

    def test_a_repeated_request_is_not_news_twice(self):
        self.ask("ada", "add_item", "torch-1", "torch", op_id="x-op1")
        self.ask("ada", "add_item", "torch-1", "torch", op_id="x-op1")   # remembered answer
        self.assertEqual(1, len(self.recorder.heard))

    def test_an_unsubscribed_observer_hears_nothing_more(self):
        self.universe.unsubscribe(self.recorder)
        self.ask("ada", "add_item", "torch-1", "torch")
        self.assertEqual([], self.recorder.heard)

    def test_mining_is_news_and_a_refused_mining_is_not(self):
        self.ask("ada", "mine", "iron", amount=5)
        self.ask("ada", "mine", "gold")                             # no gold on Earth: refused
        self.assertEqual(["ada mined 5 iron on Earth"], self.recorder.heard)

    def test_the_last_of_the_iron_makes_the_question_news(self):
        self.ask("ada", "mine", "iron", amount=15)
        self.ask("bob", "mine", "iron", amount=5)                   # 20 of 20: the question waits
        self.ask("bob", "mine", "iron", amount=5)                   # more mining: no second notice
        self.assertEqual(["ada mined 15 iron on Earth", "bob mined 5 iron on Earth",
                          "bob finished gathering for the mission Upgrade the ship: "
                          "type mission to see its question",
                          "bob mined 5 iron on Earth"], self.recorder.heard)

    def test_a_right_answer_is_news_and_a_wrong_one_is_not(self):
        self.ask("ada", "mine", "iron", amount=20)
        self.ask("ada", "answer", "copper")
        self.ask("ada", "answer", "rust")
        self.assertEqual("ada completed the mission Upgrade the ship: "
                         "a new route is open for everybody", self.recorder.heard[-1])
        self.assertEqual(3, len(self.recorder.heard))               # mined, ready, completed

    def test_a_flight_is_news(self):
        self.ask("ada", "fly", "moon")
        self.ask("ada", "fly", "pluto")                             # no such route: refused
        self.assertEqual(["ada flew from Earth to The Moon"], self.recorder.heard)

    def test_news_reaches_every_player_wherever_they_are(self):
        self.ask("bob", "fly", "moon")                              # bob is far away
        start = self.ask("bob", "news", "0").latest
        self.ask("ada", "mine", "iron", amount=5)
        news = self.ask("bob", "news", str(start))
        self.assertEqual(["ada mined 5 iron on Earth"], [e.describe() for e in news.events])
        self.assertEqual(news.events[-1].seq, news.latest)
        self.assertEqual((), self.ask("ada", "news", str(start)).events)        # not your own
        self.assertEqual((), self.ask("bob", "news", str(news.latest)).events)  # seen already

    def test_the_news_brings_the_mission_as_it_stands_now(self):
        self.ask("ada", "mine", "iron", amount=5)
        mission = self.ask("bob", "news", "0").items[0]
        self.assertEqual(("collecting", "Upgrade the ship"), (mission.item_id, mission.name))
        self.assertTrue(mission.description.startswith("Collected 5 of 20 iron."))

    def test_a_bad_news_number_is_refused(self):
        for cursor in ("-1", "ten", "1" * 19):
            with self.subTest(cursor=cursor):
                self.assertFalse(self.ask("bob", "news", cursor).ok)

    def test_asking_for_news_changes_nothing_and_is_not_remembered(self):
        before = self.universe.answer_count()
        self.ask("bob", "news", "0")
        self.assertEqual(before, self.universe.answer_count())


if __name__ == "__main__":
    unittest.main()