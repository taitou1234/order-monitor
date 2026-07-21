"""EventBus 单元测试"""

import threading
import pytest

from order_monitor.core.event_bus import Event, EventBus


@pytest.fixture(autouse=True)
def reset_bus():
    """每个测试前重置单例"""
    EventBus.reset_singleton()
    yield
    EventBus.reset_singleton()


class TestEventBus:
    def test_singleton(self):
        bus1 = EventBus()
        bus2 = EventBus()
        assert bus1 is bus2

    def test_publish_subscribe(self):
        bus = EventBus()
        received = []
        bus.subscribe("test.event", lambda e: received.append(e))
        bus.publish(Event(type="test.event", data="hello"))
        assert len(received) == 1
        assert received[0].data == "hello"

    def test_subscribe_multiple_handlers(self):
        bus = EventBus()
        results = []
        bus.subscribe("test.event", lambda e: results.append("A"))
        bus.subscribe("test.event", lambda e: results.append("B"))
        bus.publish(Event(type="test.event"))
        assert results == ["A", "B"]

    def test_subscribe_all(self):
        bus = EventBus()
        received = []
        bus.subscribe_all(lambda e: received.append(e.type))
        bus.publish(Event(type="event.a"))
        bus.publish(Event(type="event.b"))
        assert received == ["event.a", "event.b"]

    def test_unsubscribe(self):
        bus = EventBus()
        received = []
        handler = lambda e: received.append(e)
        bus.subscribe("test.event", handler)
        bus.unsubscribe("test.event", handler)
        bus.publish(Event(type="test.event"))
        assert len(received) == 0

    def test_handler_exception_does_not_break(self):
        bus = EventBus()
        results = []

        def bad_handler(e):
            raise ValueError("boom")

        bus.subscribe("test.event", bad_handler)
        bus.subscribe("test.event", lambda e: results.append("ok"))
        bus.publish(Event(type="test.event"))
        assert results == ["ok"]

    def test_history(self):
        bus = EventBus()
        bus.publish(Event(type="a"))
        bus.publish(Event(type="b"))
        bus.publish(Event(type="a"))
        assert len(bus.get_history()) == 3
        assert len(bus.get_history(event_type="a")) == 2

    def test_thread_safety(self):
        bus = EventBus()
        counter = {"value": 0}
        lock = threading.Lock()

        def handler(e):
            with lock:
                counter["value"] += 1

        bus.subscribe("test.event", handler)

        threads = []
        for _ in range(100):
            t = threading.Thread(target=lambda: bus.publish(Event(type="test.event")))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        assert counter["value"] == 100

    def test_clear(self):
        bus = EventBus()
        bus.subscribe("test.event", lambda e: None)
        bus.publish(Event(type="test.event"))
        bus.clear()
        assert len(bus.get_history()) == 0
