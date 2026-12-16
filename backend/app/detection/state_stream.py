from __future__ import annotations

import asyncio

QUEUE_SIZE = 100


class StateBroadcaster:
  def __init__(self) -> None:
    self._loop: asyncio.AbstractEventLoop | None = None
    self._subs: set[asyncio.Queue] = set()

  def bind(self, loop: asyncio.AbstractEventLoop) -> None:
    self._loop = loop

  def subscribe(self) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_SIZE)
    self._subs.add(q)
    return q

  def unsubscribe(self, q: asyncio.Queue) -> None:
    self._subs.discard(q)

  def publish(self, msg: dict) -> None:
    if self._loop is None:
      return
    for q in list(self._subs):
      self._loop.call_soon_threadsafe(self._put, q, msg)

  @staticmethod
  def _put(q: asyncio.Queue, msg: dict) -> None:
    if q.full():
      try:
        q.get_nowait()
      except asyncio.QueueEmpty:
        pass
    q.put_nowait(msg)
