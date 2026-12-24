"""Pure-Python Base62 fractional ordering. No SQLite or external dependency.

Keys use an alphabet whose Python and SQLite BINARY order agree.
The caller owns concurrency control and persists keys only after validation.
"""
DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BASE = len(DIGITS)


class OrderingError(ValueError):
    """Invalid ordering key or interval."""


def _integer_length(head):
    if "a" <= head <= "z":
        return ord(head) - ord("a") + 2
    if "A" <= head <= "Z":
        return ord("Z") - ord(head) + 2
    raise OrderingError("invalid integer head")


def _integer(key):
    if not isinstance(key, str) or not key:
        raise OrderingError("empty or non-string key")
    length = _integer_length(key[0])
    if len(key) < length or any(c not in DIGITS for c in key[1:]):
        raise OrderingError("invalid key encoding")
    return key[:length]


def validate_key(key):
    integer = _integer(key)
    if integer == "A" + DIGITS[0] * 26:
        raise OrderingError("reserved minimum integer")
    if key[len(integer):].endswith(DIGITS[0]):
        raise OrderingError("trailing zero")
    return key


def _step(integer, direction):
    head, digits = integer[0], list(integer[1:])
    i = len(digits) - 1
    while i >= 0:
        n = DIGITS.index(digits[i]) + direction
        if 0 <= n < BASE:
            digits[i] = DIGITS[n]
            return head + "".join(digits)
        digits[i] = DIGITS[0 if direction == 1 else -1]
        i -= 1
    if direction == 1:
        if head == "z":
            return None
        if head == "Z":
            return "a0"
        head = chr(ord(head) + 1)
        if head > "a":
            digits.append(DIGITS[0])
        else:
            digits.pop()
    else:
        if head == "A":
            return None
        if head == "a":
            return "Zz"
        head = chr(ord(head) - 1)
        if head < "Z":
            digits.append(DIGITS[-1])
        else:
            digits.pop()
    return head + "".join(digits)


def _midpoint(left, right):
    """Find a fractional midpoint without recursion, even for long hot gaps."""
    if right is not None and left >= right:
        raise OrderingError("unordered fractional bounds")
    if left.endswith(DIGITS[0]) or (right and right.endswith(DIGITS[0])):
        raise OrderingError("trailing zero")
    prefix = []
    offset = 0
    # Walk equal digits once; never recurse or repeatedly slice a long key.
    while right is not None:
        a = DIGITS.index(left[offset]) if offset < len(left) else 0
        b = DIGITS.index(right[offset])
        if a != b:
            break
        prefix.append(DIGITS[a])
        offset += 1
    else:
        a = DIGITS.index(left[offset]) if offset < len(left) else 0
        b = BASE
    if b - a > 1:
        return "".join(prefix) + DIGITS[(a + b + 1) // 2]
    if right is not None and offset + 1 < len(right):
        return "".join(prefix) + right[offset]
    # Adjacent digits: extend the lower suffix in the unbounded upper space.
    prefix.append(DIGITS[a])
    offset += 1
    while offset < len(left):
        digit = DIGITS.index(left[offset])
        if BASE - digit > 1:
            return "".join(prefix) + DIGITS[(digit + BASE + 1) // 2]
        prefix.append(DIGITS[digit])
        offset += 1
    return "".join(prefix) + DIGITS[(BASE + 1) // 2]


def generate_key_between(left=None, right=None):
    if left is not None:
        validate_key(left)
    if right is not None:
        validate_key(right)
    if left is not None and right is not None and left >= right:
        raise OrderingError("left must precede right")
    if left is None and right is None:
        return "a0"
    if left is None:
        integer = _integer(right)
        fraction = right[len(integer):]
        if fraction:
            return integer
        previous = _step(integer, -1)
        if previous is None:
            return integer + _midpoint("", fraction)
        return previous
    if right is None:
        integer = _integer(left)
        next_integer = _step(integer, 1)
        return next_integer if next_integer is not None else left + _midpoint("", None)
    li, ri = _integer(left), _integer(right)
    if li == ri:
        return li + _midpoint(left[len(li):], right[len(ri):])
    next_integer = _step(li, 1)
    if next_integer is not None and next_integer < right:
        return next_integer
    return li + _midpoint(left[len(li):], None)


def generate_n_keys_between(left, right, count):
    """Return count strictly increasing keys in the open interval."""
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise OrderingError("count must be a non-negative integer")
    if left is not None:
        validate_key(left)
    if right is not None:
        validate_key(right)
    if left is not None and right is not None and left >= right:
        raise OrderingError("left must precede right")
    if count == 0:
        return []
    if left is None:
        result = []
        for _ in range(count):
            right = generate_key_between(None, right)
            result.append(right)
        return result[::-1]
    if right is None:
        result = []
        for _ in range(count):
            left = generate_key_between(left, None)
            result.append(left)
        return result
    # Iterative balanced subdivision avoids recursion for large batches.
    result = []
    stack = [(left, right, count, False)]
    while stack:
        lo, hi, n, emit = stack.pop()
        if emit:
            result.append(lo)
            continue
        if not n:
            continue
        middle = generate_key_between(lo, hi)
        before = n // 2
        stack.append((middle, hi, n - before - 1, False))
        stack.append((middle, hi, 0, True))
        stack.append((lo, middle, before, False))
    return result
