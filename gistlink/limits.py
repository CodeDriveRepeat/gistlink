"""Fixed receiver budgets, enforced before allocating from wire lengths."""
import lzma
import time
import zlib

MAX_INPUT_BYTES = 8 * 1024 * 1024
MAX_OUTPUT_BYTES = 16 * 1024 * 1024
MAX_WINDOW_BYTES = 128 * 1024 * 1024
MAX_FOUNTAIN_EDGES = 1_000_000
MAX_FOUNTAIN_WORK = 10_000_000
MAX_DECODE_SECONDS = 5.0


class DecodeLimitError(ValueError):
    """The input exceeds a receiver resource budget."""


def check_size(size, limit=MAX_OUTPUT_BYTES):
    if size < 0 or size > limit:
        raise DecodeLimitError(f"decode size {size} exceeds limit {limit}")


def entropy_decode(data, coder, limit=MAX_OUTPUT_BYTES, dictionary=None):
    check_size(len(data), MAX_INPUT_BYTES)
    check_size(limit)
    if coder == 0:
        decoder = lzma.LZMADecompressor(memlimit=MAX_WINDOW_BYTES)
        out = decoder.decompress(data, max_length=limit + 1)
    elif coder == 1:
        decoder = zlib.decompressobj()
        out = decoder.decompress(data, max_length=limit + 1)
    elif coder == 2:
        import zstandard

        parameters = zstandard.get_frame_parameters(data)
        if parameters.content_size not in (zstandard.CONTENTSIZE_UNKNOWN,
                                           zstandard.CONTENTSIZE_ERROR):
            check_size(parameters.content_size, limit)
        decoder = zstandard.ZstdDecompressor(
            dict_data=dictionary, max_window_size=MAX_WINDOW_BYTES // 1024
        )
        # Known frame sizes are checked above: max_output_size alone ignores them.
        out = decoder.decompress(data, max_output_size=max(1, limit), allow_extra_data=False)
        check_size(len(out), limit)
        return out
    elif coder == 255:
        check_size(len(data), limit)
        return data
    else:
        raise ValueError(f"Unknown entropy coder: 0x{coder:02X}")
    check_size(len(out), limit)
    if not decoder.eof or decoder.unused_data:
        raise ValueError("truncated compressed frame or trailing data")
    return out


class DecodeBudget:
    def __init__(self):
        self.remaining = MAX_FOUNTAIN_WORK
        self.deadline = time.monotonic() + MAX_DECODE_SECONDS

    def spend(self, work=1):
        self.remaining -= work
        if self.remaining < 0 or time.monotonic() > self.deadline:
            raise DecodeLimitError("fountain decode work/time limit exceeded")
