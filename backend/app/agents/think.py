"""Split a token stream into answer text and inline <think> reasoning."""

OPEN, CLOSE = "<think>", "</think>"


class ThinkSplitter:
    """Incremental parser: tags may be cut anywhere between two chunks."""

    def __init__(self) -> None:
        self._buffer = ""
        self._thinking = False

    def feed(self, text: str) -> list[tuple[str, str]]:
        """Return the ("token" | "reasoning", text) pieces that are complete."""
        self._buffer += text
        pieces: list[tuple[str, str]] = []
        while True:
            tag = CLOSE if self._thinking else OPEN
            index = self._buffer.find(tag)
            if index < 0:
                break
            self._emit(pieces, self._buffer[:index])
            self._buffer = self._buffer[index + len(tag):]
            self._thinking = not self._thinking

        # Hold back a tail that could be the beginning of the next tag
        held = next(
            (n for n in range(len(tag) - 1, 0, -1) if self._buffer.endswith(tag[:n])),
            0,
        )
        cut = len(self._buffer) - held
        self._emit(pieces, self._buffer[:cut])
        self._buffer = self._buffer[cut:]
        return pieces

    def flush(self) -> list[tuple[str, str]]:
        """Return what is still buffered at the end of the stream."""
        pieces: list[tuple[str, str]] = []
        self._emit(pieces, self._buffer)
        self._buffer = ""
        self._thinking = False
        return pieces

    def _emit(self, pieces: list[tuple[str, str]], text: str) -> None:
        if text:
            pieces.append(("reasoning" if self._thinking else "token", text))
