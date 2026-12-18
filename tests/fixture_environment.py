"""Change only the environment entries belonging to a test fixture."""

from contextlib import contextmanager
import os


@contextmanager
def environment(**overrides):
    # patch.dict clears and restores the entire process environment. On Windows,
    # assigning an empty string can delete an inherited GIT_CONFIG_VALUE_n.
    saved = {key: os.environ.get(key) for key in overrides}
    try:
        os.environ.update(overrides)
        yield
    finally:
        for key, original in saved.items():
            if original is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = original


class FocusInterrupted(InterruptedError):
    """The desktop fixture lost the foreground after confirming initial focus."""

    def __init__(self, step):
        self.step = step
        super().__init__(f"Desktop test interrupted at {step}. Leave the desktop idle and rerun.")
