from __future__ import annotations

import queue
import traceback
import threading
from typing import Any, Callable

_q: "queue.Queue[tuple[Callable | None, Any]]" = queue.Queue()


def run_bg(fn: Callable[[], Any], ok: Callable[[Any], None] | None = None,
           err: Callable[[Exception], None] | None = None) -> None:
  def work():
    try:
      res = fn()
    except Exception as e:
      _q.put((err, e))
    else:
      _q.put((ok, res))
  threading.Thread(target=work, daemon=True).start()


def pump(root) -> None:
  try:
    while True:
      cb, arg = _q.get_nowait()
      if cb:
        try:
          cb(arg)
        except Exception:
          traceback.print_exc()
  except queue.Empty:
    pass
  root.after(30, pump, root)
