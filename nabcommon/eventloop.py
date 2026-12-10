import asyncio
import warnings


def get_event_loop() -> asyncio.AbstractEventLoop:
    """
    Event loop of the current thread, created if needed.

    Services and devices get the loop before it runs (constructors, run()).
    asyncio.get_event_loop() no longer creates it there: it warns since
    Python 3.12 and fails since Python 3.14.
    """
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        pass
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            return asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop
