"""Collections, binary data, math, decimal, statistics, bitsets & graph RAD modules (100% stdlib)."""

from __future__ import annotations

import array as _array
import binascii
import bisect
import cmath
import copy
import decimal
import fractions
import functools
import graphlib
import heapq
import itertools
import math
import pprint
import quopri
import random
import reprlib
import secrets
import statistics
import struct
import types
from collections import Counter, deque
from typing import Any, Callable, Sequence

from ._ns import _RadModule

_UNSAFE_KEYS = frozenset({"__proto__", "constructor", "prototype", "__class__", "__dict__"})
_SENTINEL = object()


# ===========================================================================
# 1. arrutils (+ sliceutils alias)
# ===========================================================================


def _arr_at(seq: Sequence[Any], idx: int, default: Any = None) -> Any:
    try:
        return seq[idx]
    except IndexError:
        return default


def _arr_compact(seq: Sequence[Any]) -> list[Any]:
    return [x for x in seq if x]


def _arr_uniq_by(seq: Sequence[Any], key_fn: Callable[[Any], Any]) -> list[Any]:
    seen: set[Any] = set()
    out: list[Any] = []
    for item in seq:
        k = key_fn(item)
        if k not in seen:
            seen.add(k)
            out.append(item)
    return out


def _arr_chunk(seq: Sequence[Any], size: int) -> list[list[Any]]:
    sz = max(1, int(size))
    return [list(seq[i : i + sz]) for i in range(0, len(seq), sz)]


def _arr_windowed(seq: Sequence[Any], size: int) -> list[list[Any]]:
    sz = max(1, int(size))
    if sz > len(seq):
        return []
    return [list(seq[i : i + sz]) for i in range(len(seq) - sz + 1)]


def _arr_flatten(seq: Sequence[Any]) -> list[Any]:
    out: list[Any] = []
    for x in seq:
        if isinstance(x, (list, tuple)):
            out.extend(x)
        else:
            out.append(x)
    return out


def _arr_flatten_deep(seq: Sequence[Any]) -> list[Any]:
    out: list[Any] = []
    for x in seq:
        if isinstance(x, (list, tuple)):
            out.extend(_arr_flatten_deep(x))
        else:
            out.append(x)
    return out


def _arr_partition(seq: Sequence[Any], pred: Callable[[Any], bool]) -> tuple[list[Any], list[Any]]:
    t_list: list[Any] = []
    f_list: list[Any] = []
    for x in seq:
        (t_list if pred(x) else f_list).append(x)
    return t_list, f_list


def _arr_group_by(seq: Sequence[Any], key_fn: Callable[[Any], Any]) -> dict[Any, list[Any]]:
    out: dict[Any, list[Any]] = {}
    for x in seq:
        k = key_fn(x)
        out.setdefault(k, []).append(x)
    return out


def _arr_count_by(seq: Sequence[Any], key_fn: Callable[[Any], Any]) -> dict[Any, int]:
    return dict(Counter(key_fn(x) for x in seq))


def _arr_key_by(seq: Sequence[Any], key_fn: Callable[[Any], Any]) -> dict[Any, Any]:
    return {key_fn(x): x for x in seq}


def _arr_order_by(seq: Sequence[Any], key_fn: Callable[[Any], Any], desc: bool = False) -> list[Any]:
    return sorted(seq, key=key_fn, reverse=desc)


def _arr_binary_search(sorted_seq: Sequence[Any], target: Any) -> int:
    idx = bisect.bisect_left(sorted_seq, target)
    if idx < len(sorted_seq) and sorted_seq[idx] == target:
        return idx
    return -1


def _arr_rotate(seq: Sequence[Any], k: int) -> list[Any]:
    if not seq:
        return []
    n = len(seq)
    shift = k % n
    return list(seq[shift:]) + list(seq[:shift])


def _arr_toggle_item(seq: Sequence[Any], item: Any) -> list[Any]:
    lst = list(seq)
    if item in lst:
        lst.remove(item)
    else:
        lst.append(item)
    return lst


arrutils = _RadModule(
    "arrutils",
    {
        "at": _arr_at,
        "first": lambda s, d=None: s[0] if s else d,
        "head": lambda s, d=None: s[0] if s else d,
        "last": lambda s, d=None: s[-1] if s else d,
        "tail": lambda s: list(s[1:]),
        "initial": lambda s: list(s[:-1]),
        "range": lambda start, stop=None, step=1: list(range(start)) if stop is None else list(range(start, stop, step)),
        "compact": _arr_compact,
        "filter_map": lambda s, fn: [r for x in s if (r := fn(x)) is not None],
        "unique": lambda s: list(dict.fromkeys(s)),
        "uniq_by": _arr_uniq_by,
        "chunk": _arr_chunk,
        "windowed": _arr_windowed,
        "pairwise": lambda s: list(itertools.pairwise(s)),
        "flatten": _arr_flatten,
        "flatten_deep": _arr_flatten_deep,
        "partition": _arr_partition,
        "count": lambda s, pred=None: len(s) if pred is None else sum(1 for x in s if pred(x)),
        "intersection": lambda a, b: [x for x in dict.fromkeys(a) if x in set(b)],
        "intersection_by": lambda a, b, fn: [x for x in a if fn(x) in {fn(y) for y in b}],
        "difference": lambda a, b: [x for x in a if x not in set(b)],
        "difference_by": lambda a, b, fn: [x for x in a if fn(x) not in {fn(y) for y in b}],
        "union": lambda a, b: list(dict.fromkeys([*a, *b])),
        "union_by": lambda a, b, fn: _arr_uniq_by([*a, *b], fn),
        "xor": lambda a, b: [x for x in a if x not in set(b)] + [y for y in b if y not in set(a)],
        "drop": lambda s, n=1: list(s[n:]),
        "drop_right": lambda s, n=1: list(s[:-n]) if n > 0 else list(s),
        "drop_while": lambda s, pred: list(itertools.dropwhile(pred, s)),
        "drop_right_while": lambda s, pred: list(reversed(list(itertools.dropwhile(pred, reversed(s))))),
        "take": lambda s, n=1: list(s[:n]),
        "take_right": lambda s, n=1: list(s[-n:]) if n > 0 else [],
        "take_while": lambda s, pred: list(itertools.takewhile(pred, s)),
        "take_right_while": lambda s, pred: list(reversed(list(itertools.takewhile(pred, reversed(s))))),
        "key_by": _arr_key_by,
        "count_by": _arr_count_by,
        "group_by": _arr_group_by,
        "min_by": lambda s, fn: min(s, key=fn) if s else None,
        "max_by": lambda s, fn: max(s, key=fn) if s else None,
        "sum_by": lambda s, fn: sum(fn(x) for x in s),
        "zip": lambda *seqs: [list(t) for t in zip(*seqs)],
        "zip_with": lambda a, b, fn: [fn(x, y) for x, y in zip(a, b)],
        "unzip": lambda pairs: [list(t) for t in zip(*pairs)] if pairs else [],
        "zip_object": lambda keys, vals: dict(zip(keys, vals)),
        "without": lambda s, *vals: [x for x in s if x not in vals],
        "shuffle": lambda s: random.sample(list(s), len(s)),
        "sample": lambda s: random.choice(list(s)) if s else None,
        "sample_size": lambda s, n: random.sample(list(s), min(len(s), max(0, int(n)))),
        "sort_by": lambda s, fn: sorted(s, key=fn),
        "order_by": _arr_order_by,
        "is_sorted": lambda s: all(s[i] <= s[i + 1] for i in range(len(s) - 1)),
        "binary_search": _arr_binary_search,
        "sorted_index": lambda s, val: bisect.bisect_left(s, val),
        "frequency": lambda s: dict(Counter(s)),
        "insert_at": lambda s, i, v: [*s[:i], v, *s[i:]],
        "remove_at": lambda s, i: [x for idx, x in enumerate(s) if idx != i],
        "move_item": lambda s, frm, to: (lambda lst, val: (lst.insert(to, val), lst)[1])(
            [x for idx, x in enumerate(s) if idx != frm], s[frm]
        ),
        "rotate": _arr_rotate,
        "toggle_item": _arr_toggle_item,
        "cartesian_product": lambda *seqs: [list(t) for t in itertools.product(*seqs)],
    },
    category="Data Structures",
    description="Sequence helpers: chunk, windowed, key_by, group_by, order_by, binary_search, rotate.",
    stdlib_modules=("itertools", "collections", "bisect", "random"),
)


# ===========================================================================
# 2. objutils
# ===========================================================================


def _to_path(path: str | Sequence[str]) -> list[str]:
    if isinstance(path, (list, tuple)):
        return [str(p) for p in path]
    return [p for p in str(path).replace("[", ".").replace("]", "").split(".") if p]


def _obj_get(obj: Any, path: str | Sequence[str], default: Any = None) -> Any:
    parts = _to_path(path)
    curr = obj
    for p in parts:
        if p in _UNSAFE_KEYS:
            return default
        if isinstance(curr, dict) and p in curr:
            curr = curr[p]
        elif isinstance(curr, (list, tuple)) and p.isdigit():
            idx = int(p)
            if 0 <= idx < len(curr):
                curr = curr[idx]
            else:
                return default
        else:
            return default
    return curr


def _obj_set(obj: dict[str, Any], path: str | Sequence[str], value: Any) -> dict[str, Any]:
    parts = _to_path(path)
    if not parts or any(p in _UNSAFE_KEYS for p in parts):
        return obj
    curr: dict[str, Any] = obj
    for p in parts[:-1]:
        if not isinstance(curr.get(p), dict):
            curr[p] = {}
        curr = curr[p]
    curr[parts[-1]] = value
    return obj


def _obj_unset(obj: dict[str, Any], path: str | Sequence[str]) -> bool:
    parts = _to_path(path)
    if not parts or any(p in _UNSAFE_KEYS for p in parts):
        return False
    curr: Any = obj
    for p in parts[:-1]:
        if not isinstance(curr, dict) or p not in curr:
            return False
        curr = curr[p]
    if isinstance(curr, dict) and parts[-1] in curr:
        del curr[parts[-1]]
        return True
    return False


def _obj_deep_merge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(a)
    for k, v in b.items():
        if k in _UNSAFE_KEYS:
            continue
        if isinstance(out.get(k), dict) and isinstance(v, dict):
            out[k] = _obj_deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _obj_deep_freeze(obj: Any) -> Any:
    if isinstance(obj, dict):
        return types.MappingProxyType({k: _obj_deep_freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_obj_deep_freeze(x) for x in obj)
    return obj


def _obj_flatten(obj: dict[str, Any], prefix: str = "", sep: str = ".") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in obj.items():
        key = f"{prefix}{sep}{k}" if prefix else str(k)
        if isinstance(v, dict) and v:
            out.update(_obj_flatten(v, key, sep))
        else:
            out[key] = v
    return out


def _obj_unflatten(obj: dict[str, Any], sep: str = ".") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in obj.items():
        _obj_set(out, k.split(sep), v)
    return out


def _obj_diff(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    added = {k: b[k] for k in b if k not in a}
    removed = {k: a[k] for k in a if k not in b}
    changed = {k: {"old": a[k], "new": b[k]} for k in a if k in b and a[k] != b[k]}
    return {"added": added, "removed": removed, "changed": changed}


objutils = _RadModule(
    "objutils",
    {
        "is_nil": lambda v: v is None,
        "is_plain_object": lambda v: isinstance(v, dict),
        "is_primitive": lambda v: isinstance(v, (str, int, float, bool)) or v is None,
        "is_equal": lambda a, b: a == b,
        "is_empty": lambda v: (len(v) == 0) if hasattr(v, "__len__") else (v is None),
        "to_path": _to_path,
        "get": _obj_get,
        "has": lambda o, p: _obj_get(o, p, _SENTINEL) is not _SENTINEL,
        "set": _obj_set,
        "unset": _obj_unset,
        "pick": lambda d, keys: {k: d[k] for k in keys if k in d},
        "omit": lambda d, keys: {k: v for k, v in d.items() if k not in set(keys)},
        "pick_by": lambda d, pred: {k: v for k, v in d.items() if pred(k, v)},
        "omit_by": lambda d, pred: {k: v for k, v in d.items() if not pred(k, v)},
        "compact_object": lambda d: {k: v for k, v in d.items() if v is not None},
        "find_key": lambda d, pred: next((k for k, v in d.items() if pred(k, v)), None),
        "map_keys": lambda d, fn: {fn(k): v for k, v in d.items()},
        "map_values": lambda d, fn: {k: fn(v) for k, v in d.items()},
        "rename_keys": lambda d, mapping: {mapping.get(k, k): v for k, v in d.items()},
        "invert": lambda d: {v: k for k, v in d.items()},
        "typed_keys": lambda d: list(d.keys()),
        "typed_entries": lambda d: list(d.items()),
        "defaults": lambda d, defs: {**defs, **d},
        "deep_clone": copy.deepcopy,
        "deep_merge": _obj_deep_merge,
        "deep_freeze": _obj_deep_freeze,
        "flatten_object": _obj_flatten,
        "unflatten_object": _obj_unflatten,
        "object_diff": _obj_diff,
    },
    category="Data Structures",
    description="Deep path access, pick/omit, deep_merge, deep_freeze, flatten/unflatten & object_diff.",
    stdlib_modules=("copy", "types"),
)


# ===========================================================================
# 3. structutils
# ===========================================================================


class SimpleStack:
    def __init__(self, items: Sequence[Any] = ()) -> None:
        self._items = list(items)

    def push(self, item: Any) -> None:
        self._items.append(item)

    def pop(self) -> Any:
        return self._items.pop() if self._items else None

    def peek(self) -> Any:
        return self._items[-1] if self._items else None

    def size(self) -> int:
        return len(self._items)

    def is_empty(self) -> bool:
        return not self._items

    def to_array(self) -> list[Any]:
        return list(self._items)


class SimpleQueue:
    def __init__(self, items: Sequence[Any] = ()) -> None:
        self._items = deque(items)

    def enqueue(self, item: Any) -> None:
        self._items.append(item)

    def dequeue(self) -> Any:
        return self._items.popleft() if self._items else None

    def peek(self) -> Any:
        return self._items[0] if self._items else None

    def size(self) -> int:
        return len(self._items)

    def is_empty(self) -> bool:
        return not self._items

    def to_array(self) -> list[Any]:
        return list(self._items)


class SimpleDeque(deque):
    pass


class SimpleRingBuffer:
    def __init__(self, capacity: int) -> None:
        self.capacity = max(1, int(capacity))
        self._buf: deque[Any] = deque(maxlen=self.capacity)

    def push(self, item: Any) -> None:
        self._buf.append(item)

    def pop(self) -> Any:
        return self._buf.popleft() if self._buf else None

    def is_full(self) -> bool:
        return len(self._buf) == self.capacity

    def size(self) -> int:
        return len(self._buf)

    def to_array(self) -> list[Any]:
        return list(self._buf)


class SimpleMinHeap:
    def __init__(self) -> None:
        self._seq = 0
        self._heap: list[tuple[Any, int, Any]] = []

    def push(self, item: Any, key: Any = None) -> None:
        heapq.heappush(self._heap, (item if key is None else key, self._seq, item))
        self._seq += 1

    def pop(self) -> Any:
        return heapq.heappop(self._heap)[2] if self._heap else None

    def peek(self) -> Any:
        return self._heap[0][2] if self._heap else None

    def size(self) -> int:
        return len(self._heap)


class SimplePriorityQueue:
    def __init__(self) -> None:
        self._seq = 0
        self._heap: list[tuple[float, int, Any]] = []

    def enqueue(self, item: Any, priority: float = 0.0) -> None:
        heapq.heappush(self._heap, (float(priority), self._seq, item))
        self._seq += 1

    def dequeue(self) -> Any:
        return heapq.heappop(self._heap)[2] if self._heap else None

    def peek(self) -> Any:
        return self._heap[0][2] if self._heap else None

    def size(self) -> int:
        return len(self._heap)


class SimpleTrie:
    """Prefix trie supporting insert, search, starts_with, autocomplete & delete."""

    def __init__(self) -> None:
        self._root: dict[str, Any] = {}
        self._end = "__end__"

    def insert(self, word: str) -> None:
        node = self._root
        for ch in str(word):
            node = node.setdefault(ch, {})
        node[self._end] = True

    def _find_node(self, prefix: str) -> dict[str, Any] | None:
        node = self._root
        for ch in str(prefix):
            if ch not in node:
                return None
            node = node[ch]
        return node

    def search(self, word: str) -> bool:
        node = self._find_node(word)
        return bool(node and node.get(self._end))

    def starts_with(self, prefix: str) -> bool:
        return self._find_node(prefix) is not None

    startsWith = starts_with

    def autocomplete(self, prefix: str, limit: int = 20) -> list[str]:
        node = self._find_node(prefix)
        if node is None:
            return []
        out: list[str] = []

        def _dfs(curr: dict[str, Any], path: str) -> None:
            if len(out) >= limit:
                return
            if curr.get(self._end):
                out.append(path)
            for k in sorted(curr.keys()):
                if k == self._end:
                    continue
                _dfs(curr[k], path + k)

        _dfs(node, str(prefix))
        return out

    def delete(self, word: str) -> bool:
        def _del(node: dict[str, Any], idx: int) -> bool:
            if idx == len(word):
                if not node.get(self._end):
                    return False
                del node[self._end]
                return True
            ch = word[idx]
            if ch not in node:
                return False
            removed = _del(node[ch], idx + 1)
            if removed and not node[ch]:
                del node[ch]
            return removed

        return _del(self._root, 0)


class DisjointSet:
    """Union-Find data structure with path compression and union by rank."""

    def __init__(self, items: Sequence[Any] = ()) -> None:
        self._parent: dict[Any, Any] = {}
        self._rank: dict[Any, int] = {}
        for x in items:
            self.find(x)

    def find(self, x: Any) -> Any:
        if x not in self._parent:
            self._parent[x] = x
            self._rank[x] = 0
        if self._parent[x] != x:
            self._parent[x] = self.find(self._parent[x])
        return self._parent[x]

    def union(self, a: Any, b: Any) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self._rank[ra] < self._rank[rb]:
            ra, rb = rb, ra
        self._parent[rb] = ra
        if self._rank[ra] == self._rank[rb]:
            self._rank[ra] += 1

    def connected(self, a: Any, b: Any) -> bool:
        return self.find(a) == self.find(b)

    def groups(self) -> list[list[Any]]:
        buckets: dict[Any, list[Any]] = {}
        for x in self._parent:
            buckets.setdefault(self.find(x), []).append(x)
        return list(buckets.values())


structutils = _RadModule(
    "structutils",
    {
        "SimpleStack": SimpleStack,
        "SimpleQueue": SimpleQueue,
        "SimpleDeque": SimpleDeque,
        "SimpleRingBuffer": SimpleRingBuffer,
        "SimpleMinHeap": SimpleMinHeap,
        "SimplePriorityQueue": SimplePriorityQueue,
        "SimpleTrie": SimpleTrie,
        "DisjointSet": DisjointSet,
    },
    category="Data Structures",
    description="Stack, Queue, Deque, RingBuffer, MinHeap, PriorityQueue, Trie & DisjointSet.",
    stdlib_modules=("collections", "heapq"),
)


# ===========================================================================
# 4. binaryutils (Python Stdlib Bible: struct, array, bisect, binascii, quopri, copy, pprint, reprlib)
# ===========================================================================


class SortedList:
    """Sorted list wrapper powered by stdlib `bisect`."""

    def __init__(self, items: Sequence[Any] = ()) -> None:
        self._data = sorted(items)

    def add(self, item: Any) -> None:
        bisect.insort(self._data, item)

    def contains(self, item: Any) -> bool:
        idx = bisect.bisect_left(self._data, item)
        return idx < len(self._data) and self._data[idx] == item

    def to_list(self) -> list[Any]:
        return list(self._data)

    def __len__(self) -> int:
        return len(self._data)


binaryutils = _RadModule(
    "binaryutils",
    {
        "pack_struct": struct.pack,
        "unpack_struct": struct.unpack,
        "typed_array": lambda typecode, values=(): _array.array(typecode, values),
        "array_to_bytes": lambda arr: arr.tobytes(),
        "array_from_bytes": lambda typecode, raw: (lambda a: (a.frombytes(bytes(raw)), a)[1])(_array.array(typecode)),
        "bisect_left": bisect.bisect_left,
        "bisect_right": bisect.bisect_right,
        "insort_sorted": bisect.insort,
        "SortedList": SortedList,
        "hexlify": lambda b: binascii.hexlify(bytes(b) if isinstance(b, (bytes, bytearray)) else str(b).encode("utf-8")).decode("ascii"),
        "unhexlify": lambda s: binascii.unhexlify(str(s).strip()),
        "crc32_hex": lambda b: f"{binascii.crc32(bytes(b) if isinstance(b, (bytes, bytearray)) else str(b).encode('utf-8')) & 0xFFFFFFFF:08x}",
        "quopri_encode": lambda s: quopri.encodestring(bytes(s) if isinstance(s, (bytes, bytearray)) else str(s).encode("utf-8")).decode("ascii"),
        "quopri_decode": lambda s: quopri.decodestring(bytes(s) if isinstance(s, (bytes, bytearray)) else str(s).encode("ascii")),
        "deep_copy": copy.deepcopy,
        "shallow_copy": copy.copy,
        "pretty_format": pprint.pformat,
        "compact_repr": reprlib.repr,
    },
    category="Binary Data & Data Types",
    description="Python Stdlib Bible `struct`, `array`, `bisect`, `binascii`, `quopri`, `copy`, `pprint` & `reprlib`.",
    stdlib_modules=("struct", "array", "bisect", "binascii", "quopri", "copy", "pprint", "reprlib"),
)


# ===========================================================================
# 5. statutils
# ===========================================================================


def _stat_percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(float(x) for x in values)
    idx = (float(p) / 100.0) * (len(s) - 1)
    lo, hi = math.floor(idx), math.ceil(idx)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def _stat_quartiles(values: Sequence[float]) -> dict[str, float]:
    q1 = _stat_percentile(values, 25)
    q2 = _stat_percentile(values, 50)
    q3 = _stat_percentile(values, 75)
    return {"q1": q1, "q2": q2, "q3": q3, "iqr": q3 - q1}


def _stat_linear_regression(xs: Sequence[float], ys: Sequence[float]) -> dict[str, float]:
    n = min(len(xs), len(ys))
    if n < 2:
        return {"slope": 0.0, "intercept": 0.0, "r2": 0.0}
    mx = sum(xs[:n]) / n
    my = sum(ys[:n]) / n
    ss_xx = sum((xs[i] - mx) ** 2 for i in range(n))
    ss_xy = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    ss_yy = sum((ys[i] - my) ** 2 for i in range(n))
    slope = ss_xy / ss_xx if ss_xx else 0.0
    intercept = my - slope * mx
    r2 = (ss_xy ** 2) / (ss_xx * ss_yy) if (ss_xx and ss_yy) else 0.0
    return {"slope": slope, "intercept": intercept, "r2": r2}


def _stat_pearson(xs: Sequence[float], ys: Sequence[float]) -> float:
    reg = _stat_linear_regression(xs, ys)
    n = min(len(xs), len(ys))
    if n < 2:
        return 0.0
    mx = sum(xs[:n]) / n
    my = sum(ys[:n]) / n
    num = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    return num / math.sqrt(sum((xs[i] - mx) ** 2 for i in range(n)) * sum((ys[i] - my) ** 2 for i in range(n))) if num else 0.0


def _stat_rank(values: Sequence[float]) -> list[float]:
    indexed = sorted(enumerate(values), key=lambda p: p[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i
        while j + 1 < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_r = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_r
        i = j + 1
    return ranks


def _stat_histogram(values: Sequence[float], bins: int = 5) -> list[dict[str, Any]]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    b = max(1, int(bins))
    if lo == hi:
        return [{"low": lo, "high": hi, "count": len(values)}]
    width = (hi - lo) / b
    counts = [0] * b
    for v in values:
        idx = min(b - 1, int((v - lo) / width))
        counts[idx] += 1
    return [{"low": lo + i * width, "high": lo + (i + 1) * width, "count": counts[i]} for i in range(b)]


def _stat_summarize(values: Sequence[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "mean": 0.0, "median": 0.0, "min": 0.0, "max": 0.0, "std_dev": 0.0}
    return {
        "count": len(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
        "std_dev": statistics.stdev(values) if len(values) > 1 else 0.0,
        **_stat_quartiles(values),
    }


def _stat_moving_avg(values: Sequence[float], window: int) -> list[float]:
    w = max(1, int(window))
    return [sum(values[i : i + w]) / w for i in range(len(values) - w + 1)]


def _stat_ema(values: Sequence[float], alpha: float = 0.3) -> list[float]:
    if not values:
        return []
    out = [float(values[0])]
    for v in values[1:]:
        out.append(alpha * float(v) + (1.0 - alpha) * out[-1])
    return out


statutils = _RadModule(
    "statutils",
    {
        "mean": lambda v: float(statistics.mean(v)) if v else 0.0,
        "weighted_mean": lambda v, w: sum(a * b for a, b in zip(v, w)) / sum(w) if v and sum(w) else 0.0,
        "geometric_mean": lambda v: float(statistics.geometric_mean(v)) if v else 0.0,
        "harmonic_mean": lambda v: float(statistics.harmonic_mean(v)) if v else 0.0,
        "median": lambda v: float(statistics.median(v)) if v else 0.0,
        "mode": lambda v: statistics.mode(v) if v else None,
        "min_max": lambda v: (min(v), max(v)) if v else (0.0, 0.0),
        "variance": lambda v: float(statistics.variance(v)) if len(v) > 1 else 0.0,
        "std_dev": lambda v: float(statistics.stdev(v)) if len(v) > 1 else 0.0,
        "sem": lambda v: (float(statistics.stdev(v)) / math.sqrt(len(v))) if len(v) > 1 else 0.0,
        "percentile": _stat_percentile,
        "quartiles": _stat_quartiles,
        "iqr": lambda v: _stat_quartiles(v)["iqr"],
        "detect_outliers": lambda v, k=1.5: (lambda q: [x for x in v if x < q["q1"] - k * q["iqr"] or x > q["q3"] + k * q["iqr"]])(_stat_quartiles(v)),
        "skewness": lambda v: (
            (sum(((x - statistics.mean(v)) / statistics.stdev(v)) ** 3 for x in v) / len(v))
            if len(v) > 2 and statistics.stdev(v) > 0
            else 0.0
        ),
        "kurtosis": lambda v: (
            (sum(((x - statistics.mean(v)) / statistics.stdev(v)) ** 4 for x in v) / len(v) - 3.0)
            if len(v) > 3 and statistics.stdev(v) > 0
            else 0.0
        ),
        "covariance": lambda x, y: (
            sum((a - statistics.mean(x)) * (b - statistics.mean(y)) for a, b in zip(x, y)) / (min(len(x), len(y)) - 1)
            if min(len(x), len(y)) > 1
            else 0.0
        ),
        "pearson_correlation": _stat_pearson,
        "rank": _stat_rank,
        "spearman_correlation": lambda x, y: _stat_pearson(_stat_rank(x), _stat_rank(y)),
        "linear_regression": _stat_linear_regression,
        "predict_linear": lambda reg, x: reg["slope"] * x + reg["intercept"],
        "z_score": lambda x, mu, sd: (x - mu) / sd if sd else 0.0,
        "z_scores": lambda v: (
            [(x - statistics.mean(v)) / statistics.stdev(v) for x in v]
            if len(v) > 1 and statistics.stdev(v) > 0
            else [0.0 for _ in v]
        ),
        "normalize": lambda v: (
            [(x - min(v)) / (max(v) - min(v)) for x in v] if v and max(v) != min(v) else [0.0 for _ in v]
        ),
        "moving_average": _stat_moving_avg,
        "exponential_moving_average": _stat_ema,
        "histogram": _stat_histogram,
        "summarize": _stat_summarize,
    },
    category="Numeric and Mathematical Modules",
    description="Descriptive stats, quartiles, outlier detection, OLS regression, correlation & histograms.",
    stdlib_modules=("statistics", "math"),
)


# ===========================================================================
# 6. mathutils
# ===========================================================================


def _is_prime(n: int) -> bool:
    if n < 2:
        return False
    if n in (2, 3):
        return True
    if n % 2 == 0 or n % 3 == 0:
        return False
    i = 5
    while i * i <= n:
        if n % i == 0 or n % (i + 2) == 0:
            return False
        i += 6
    return True


def _prime_factors(n: int) -> list[int]:
    val = abs(int(n))
    factors: list[int] = []
    d = 2
    while d * d <= val:
        while val % d == 0:
            factors.append(d)
            val //= d
        d += 1
    if val > 1:
        factors.append(val)
    return factors


def _safe_factorial(n: int) -> int:
    k = int(n)
    if k < 0 or k > 2000:
        raise ValueError("factorial input must be in range 0..2000")
    return math.factorial(k)


mathutils = _RadModule(
    "mathutils",
    {
        "lerp": lambda a, b, t: a + (b - a) * t,
        "inverse_lerp": lambda a, b, v: (v - a) / (b - a) if b != a else 0.0,
        "remap": lambda v, a1, b1, a2, b2: a2 + ((v - a1) / (b1 - a1) if b1 != a1 else 0.0) * (b2 - a2),
        "clamp": lambda v, lo, hi: max(lo, min(hi, v)),
        "wrap": lambda v, lo, hi: lo + ((v - lo) % (hi - lo)) if hi != lo else lo,
        "round_to_step": lambda v, step: round(v / step) * step if step else v,
        "round": lambda v, dec=0: round(v, int(dec)),
        "approx_equal": lambda a, b, eps=1e-9: math.isclose(a, b, abs_tol=eps),
        "distance": lambda p1, p2: math.hypot(p2[0] - p1[0], p2[1] - p1[1]),
        "midpoint": lambda p1, p2: ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0),
        "angle_between": lambda p1, p2: math.atan2(p2[1] - p1[1], p2[0] - p1[0]),
        "rotate_point": lambda p, rad, origin=(0.0, 0.0): (
            origin[0] + (p[0] - origin[0]) * math.cos(rad) - (p[1] - origin[1]) * math.sin(rad),
            origin[1] + (p[0] - origin[0]) * math.sin(rad) + (p[1] - origin[1]) * math.cos(rad),
        ),
        "deg_to_rad": math.radians,
        "rad_to_deg": math.degrees,
        "rect_intersects": lambda r1, r2: not (
            r1["x"] + r1["w"] <= r2["x"] or r2["x"] + r2["w"] <= r1["x"]
            or r1["y"] + r1["h"] <= r2["y"] or r2["y"] + r2["h"] <= r1["y"]
        ),
        "rect_intersection": lambda r1, r2: (
            {"x": max(r1["x"], r2["x"]), "y": max(r1["y"], r2["y"]),
             "w": min(r1["x"] + r1["w"], r2["x"] + r2["w"]) - max(r1["x"], r2["x"]),
             "h": min(r1["y"] + r1["h"], r2["y"] + r2["h"]) - max(r1["y"], r2["y"])}
            if (min(r1["x"] + r1["w"], r2["x"] + r2["w"]) > max(r1["x"], r2["x"])
                and min(r1["y"] + r1["h"], r2["y"] + r2["h"]) > max(r1["y"], r2["y"]))
            else None
        ),
        "rect_union": lambda r1, r2: {
            "x": min(r1["x"], r2["x"]), "y": min(r1["y"], r2["y"]),
            "w": max(r1["x"] + r1["w"], r2["x"] + r2["w"]) - min(r1["x"], r2["x"]),
            "h": max(r1["y"] + r1["h"], r2["y"] + r2["h"]) - min(r1["y"], r2["y"]),
        },
        "rect_contains_point": lambda r, px, py: r["x"] <= px <= r["x"] + r["w"] and r["y"] <= py <= r["y"] + r["h"],
        "rect_area": lambda r: r["w"] * r["h"],
        "gcd": math.gcd,
        "lcm": math.lcm,
        "is_power_of_two": lambda n: n > 0 and (n & (n - 1)) == 0,
        "next_power_of_two": lambda n: 1 if n <= 1 else 1 << (int(n) - 1).bit_length(),
        "is_prime": _is_prime,
        "prime_factors": _prime_factors,
        "factorial": _safe_factorial,
        "binomial": math.comb,
        "in_range": lambda v, lo, hi: lo <= v <= hi,
        "sum": sum,
        "sum_by": lambda seq, fn: sum(fn(x) for x in seq),
        "product": math.prod,
        "percent_of": lambda part, total: (part / total * 100.0) if total else 0.0,
        "percent_change": lambda old, new: ((new - old) / old * 100.0) if old else 0.0,
        "random_int": random.randint,
        "random_float": random.uniform,
        "secure_random_int": lambda lo, hi: lo + secrets.randbelow(max(1, hi - lo + 1)),
        "seeded_random": lambda seed: random.Random(seed),
    },
    category="Numeric and Mathematical Modules",
    description="Geometry, interpolation, number theory, combinatorics & secure RNG helpers.",
    stdlib_modules=("math", "random", "secrets"),
)


# ===========================================================================
# 7. decimalutils (Python Stdlib Bible: decimal, fractions, cmath)
# ===========================================================================


def _to_dec(val: Any) -> decimal.Decimal:
    if isinstance(val, decimal.Decimal):
        return val
    return decimal.Decimal(str(val))


def _quantize_money(val: Any, places: int = 2) -> decimal.Decimal:
    q = decimal.Decimal("1").scaleb(-int(places))
    return _to_dec(val).quantize(q, rounding=decimal.ROUND_HALF_UP)


def _split_amount(total: Any, parts: int) -> list[decimal.Decimal]:
    n = max(1, int(parts))
    total_cents = int((_quantize_money(total, 2) * 100))
    base, rem = divmod(total_cents, n)
    cents = [base + (1 if i < rem else 0) for i in range(n)]
    return [decimal.Decimal(c) / decimal.Decimal(100) for c in cents]


decimalutils = _RadModule(
    "decimalutils",
    {
        "to_decimal": _to_dec,
        "quantize_money": _quantize_money,
        "money_add": lambda a, b: _quantize_money(_to_dec(a) + _to_dec(b)),
        "money_sub": lambda a, b: _quantize_money(_to_dec(a) - _to_dec(b)),
        "money_mul": lambda a, b: _quantize_money(_to_dec(a) * _to_dec(b)),
        "money_div": lambda a, b: _quantize_money(_to_dec(a) / _to_dec(b)),
        "split_amount": _split_amount,
        "to_fraction": lambda val, max_denom=1_000_000: fractions.Fraction(str(val)).limit_denominator(max_denom),
        "simplify_ratio": lambda a, b: (lambda f: (f.numerator, f.denominator))(fractions.Fraction(int(a), int(b))),
        "to_polar": lambda z: cmath.polar(complex(z)),
        "from_polar": lambda r, phi: cmath.rect(float(r), float(phi)),
    },
    category="Numeric and Mathematical Modules",
    description="Python Stdlib Bible exact `Decimal` money math, penny-exact splitting, `Fraction` & `cmath`.",
    stdlib_modules=("decimal", "fractions", "cmath"),
)


# ===========================================================================
# 8. bitutils
# ===========================================================================


class BitSet:
    """Dynamic arbitrary-width BitSet backed by Python's arbitrary-precision int."""

    def __init__(self, initial: int = 0) -> None:
        self._bits = int(initial)

    def set(self, idx: int) -> None:
        self._bits |= 1 << int(idx)

    def clear(self, idx: int) -> None:
        self._bits &= ~(1 << int(idx))

    def toggle(self, idx: int) -> None:
        self._bits ^= 1 << int(idx)

    def get(self, idx: int) -> bool:
        return bool((self._bits >> int(idx)) & 1)

    def popcount(self) -> int:
        return self._bits.bit_count()

    def to_int(self) -> int:
        return self._bits


bitutils = _RadModule(
    "bitutils",
    {
        "BitSet": BitSet,
        "popcount": lambda n: int(n).bit_count(),
        "get_bit": lambda n, i: bool((int(n) >> int(i)) & 1),
        "set_bit": lambda n, i: int(n) | (1 << int(i)),
        "clear_bit": lambda n, i: int(n) & ~(1 << int(i)),
        "toggle_bit": lambda n, i: int(n) ^ (1 << int(i)),
        "count_trailing_zeros": lambda n: (int(n) & -int(n)).bit_length() - 1 if int(n) != 0 else 0,
        "to_binary": lambda n, width=8: format(int(n), f"0{int(width)}b"),
        "set_flag": lambda mask, flag: int(mask) | int(flag),
        "has_flag": lambda mask, flag: (int(mask) & int(flag)) == int(flag),
        "has_any_flag": lambda mask, flags: (int(mask) & int(flags)) != 0,
        "clear_flag": lambda mask, flag: int(mask) & ~int(flag),
        "toggle_flag": lambda mask, flag: int(mask) ^ int(flag),
        "define_flags": lambda names: {name: 1 << i for i, name in enumerate(names)},
        "combine_flags": lambda *flags: functools.reduce(lambda a, b: a | int(b), flags, 0),
        "describe_flags": lambda mask, defs: [name for name, bit in defs.items() if (int(mask) & int(bit)) == int(bit)],
    },
    category="Data Structures",
    description="Dynamic `BitSet`, popcount, and bitmask flag helpers.",
    stdlib_modules=("builtins", "functools"),
)


# ===========================================================================
# 9. graphutils (graphlib.TopologicalSorter + BFS/DFS/Dijkstra)
# ===========================================================================


class Graph:
    """Directed or undirected weighted graph with topological sort, cycle detection, BFS/DFS & Dijkstra."""

    def __init__(self, directed: bool = True) -> None:
        self.directed = directed
        self._adj: dict[Any, list[tuple[Any, float]]] = {}

    def add_node(self, node: Any) -> None:
        self._adj.setdefault(node, [])

    def add_edge(self, src: Any, dst: Any, weight: float = 1.0) -> None:
        self._adj.setdefault(src, []).append((dst, float(weight)))
        self._adj.setdefault(dst, [])
        if not self.directed:
            self._adj[dst].append((src, float(weight)))

    def neighbors(self, node: Any) -> list[Any]:
        return [dst for dst, _ in self._adj.get(node, [])]

    def bfs(self, start: Any) -> list[Any]:
        seen = {start}
        q = deque([start])
        order: list[Any] = []
        while q:
            u = q.popleft()
            order.append(u)
            for v in self.neighbors(u):
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        return order

    def dfs(self, start: Any) -> list[Any]:
        seen: set[Any] = set()
        order: list[Any] = []

        def _visit(u: Any) -> None:
            seen.add(u)
            order.append(u)
            for v in self.neighbors(u):
                if v not in seen:
                    _visit(v)

        _visit(start)
        return order

    def topological_sort(self) -> list[Any]:
        # graphlib expects predecessors mapping: node -> iterable of nodes that must precede it
        deps: dict[Any, set[Any]] = {n: set() for n in self._adj}
        for u, edges in self._adj.items():
            for v, _ in edges:
                deps.setdefault(v, set()).add(u)
        return list(graphlib.TopologicalSorter(deps).static_order())

    topologicalSort = topological_sort

    def has_cycle(self) -> bool:
        try:
            self.topological_sort()
            return False
        except graphlib.CycleError:
            return True

    hasCycle = has_cycle

    def shortest_path(self, start: Any, end: Any) -> tuple[list[Any], float]:
        dist: dict[Any, float] = {start: 0.0}
        prev: dict[Any, Any] = {}
        pq: list[tuple[float, int, Any]] = [(0.0, 0, start)]
        seq = 1
        while pq:
            d, _, u = heapq.heappop(pq)
            if u == end:
                path: list[Any] = []
                cur: Any = end
                while cur in prev or cur == start:
                    path.append(cur)
                    if cur == start:
                        break
                    cur = prev[cur]
                return list(reversed(path)), d
            if d > dist.get(u, float("inf")):
                continue
            for v, w in self._adj.get(u, []):
                nd = d + w
                if nd < dist.get(v, float("inf")):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(pq, (nd, seq, v))
                    seq += 1
        return [], float("inf")

    shortestPath = shortest_path


graphutils = _RadModule(
    "graphutils",
    {
        "Graph": Graph,
        "new_graph": lambda directed=True: Graph(directed=directed),
    },
    category="Data Structures",
    description="Weighted graphs, `graphlib.TopologicalSorter`, cycle detection, BFS/DFS & Dijkstra.",
    stdlib_modules=("graphlib", "collections", "heapq"),
)


COLLECTIONS_MATH_MODULES = (
    arrutils,
    objutils,
    structutils,
    binaryutils,
    statutils,
    mathutils,
    decimalutils,
    bitutils,
    graphutils,
)
