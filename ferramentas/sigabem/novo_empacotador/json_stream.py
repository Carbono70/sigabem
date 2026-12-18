"""Bounded text buffering for large JSON records; standard-library semantics."""
import json
import re

_SPACE = re.compile(r'[ \t\r\n]*')
_DELIMITER = re.compile(r'[ \t\r\n,\]}]')


class _Reader:
    def __init__(self, stream, chunk_size):
        self.stream = stream
        self.chunk_size = chunk_size
        self.buffer = ''
        self.position = 0
        self.eof = False
        self.decoder = json.JSONDecoder()

    def more(self):
        self.buffer = self.buffer[self.position:]
        self.position = 0
        part = self.stream.read(self.chunk_size)
        if not isinstance(part, str):
            raise TypeError('JSON stream must be opened in text mode')
        self.buffer += part
        self.eof = not part

    def space(self):
        while True:
            self.position = _SPACE.match(self.buffer, self.position).end()
            if self.position < len(self.buffer) or self.eof:
                return
            self.more()

    def fail(self, message):
        raise json.JSONDecodeError(message, self.buffer, self.position)

    def take(self, character):
        self.space()
        if self.position >= len(self.buffer) or self.buffer[self.position] != character:
            self.fail('Expected '+character)
        self.position += 1

    def value(self):
        self.space()
        if self.position == len(self.buffer):
            self.fail('Expecting value')
        character = self.buffer[self.position]
        if character in '{[':
            # Most child objects fit in one buffer: use the C decoder directly.
            try:
                result, end = self.decoder.raw_decode(self.buffer, self.position)
            except json.JSONDecodeError:
                return self.object() if character == '{' else self.array()
            self.position = end
            return result
        if character == '"':
            while True:
                try:
                    result, end = self.decoder.raw_decode(self.buffer, self.position)
                except json.JSONDecodeError:
                    if self.eof:
                        raise
                    # A single scalar may exceed the normal buffer size.
                    self.more()
                    continue
                self.position = end
                return result
        # Wait for a full scalar token: a chunk may split 12.34e-5 or true.
        while True:
            match = _DELIMITER.search(self.buffer, self.position)
            if match is not None or self.eof:
                end = match.start() if match else len(self.buffer)
                result = json.loads(self.buffer[self.position:end])
                self.position = end
                return result
            self.more()

    def object(self):
        self.take('{')
        result = {}
        self.space()
        if self.position < len(self.buffer) and self.buffer[self.position] == '}':
            self.position += 1
            return result
        while True:
            self.space()
            if self.position == len(self.buffer) or self.buffer[self.position] != '"':
                self.fail('Expecting property name enclosed in double quotes')
            key = self.value()
            self.take(':')
            result[key] = self.value()
            self.space()
            if self.position < len(self.buffer) and self.buffer[self.position] == '}':
                self.position += 1
                return result
            self.take(',')

    def array(self):
        self.take('[')
        result = []
        self.space()
        if self.position < len(self.buffer) and self.buffer[self.position] == ']':
            self.position += 1
            return result
        while True:
            result.append(self.value())
            self.space()
            if self.position < len(self.buffer) and self.buffer[self.position] == ']':
                self.position += 1
                return result
            self.take(',')


def load(stream, *, chunk_size=256*1024):
    """Retain the decoded object, without retaining the entire encoded document."""
    if type(chunk_size) is not int or chunk_size <= 0:
        raise ValueError('chunk_size must be a positive integer')
    reader = _Reader(stream, chunk_size)
    result = reader.value()
    reader.space()
    if reader.position != len(reader.buffer):
        reader.fail('Extra data')
    return result
