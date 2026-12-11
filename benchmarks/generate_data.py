"""Utility script to generate random assembly files for testing."""

import argparse
import contextlib
import hashlib
import os
import random
import sys
import tempfile
import threading
import time
from collections.abc import Callable

DEFAULT_NUM_FILES = 1000
DEFAULT_DATA_DIR = "data"


def _named_count(value) -> str:
    """Return *value* named for a count refusal, spelling-safe.

    ``repr`` on an int past CPython's 4300-digit conversion limit
    raises a bare ``ValueError`` about ``sys.set_int_max_str_digits``
    instead of the refusal the caller is raising
    (``num_files=-(10**5000)``), so a huge int is named by bit length
    and every other value keeps its ``repr`` -- the same rule as
    ``benchmarks.benchmark._named_number``.
    """
    if isinstance(value, int) and not isinstance(value, bool) and value.bit_length() > 64:
        return f"<{value.bit_length()}-bit int>"
    return repr(value)


# Threads of this process currently inside ``_data_dir_lock`` for a canonical
# data directory, keyed by the ``Thread`` object itself.  ``flock`` excludes
# separate open file descriptions, so a thread re-entering for its own
# directory would otherwise wait the full 30s against itself and fail; the
# guard makes that re-entry a no-op (the outer flock already excludes every
# other holder).  Keying on the ``Thread`` object -- held alive in the map's
# counts for the hold's lifetime -- rather than on ``threading.get_ident()``:
# idents are recycled when a thread exits, so a thread started after a
# holder died without exiting its lock (its fd still flocking) reused the
# dead holder's ident and falsely re-entered unlocked instead of flocking.
# Guarded by ``_held_lock``; the value is a per-directory re-entry count
# (nested entries in one thread recount, never double-count presence), and
# entries are removed on exit, so the map stays bounded by live generations.
_held_lock = threading.Lock()
_held_dirs: dict[threading.Thread, dict[str, int]] = {}

# One unseeded stream per thread for ``_generate_one``: constructing a
# fresh ``random.Random()`` per file pays an OS-entropy seed plus a full
# MT19937 state init (~12 us) for every file, so an unseeded 50k-file
# generation spent ~0.6 s merely constructing generators nobody reads
# seeded output from.  A thread-local stream keeps the property the
# per-file stream exists for -- concurrent generation in threads or
# reused pool workers never interleaves draws on one generator, because
# each thread draws only from its own -- while successive unseeded files
# in one thread continue that thread's stream (uniform draws, exactly
# as a fresh entropy seed's were; unseeded output makes no
# reproducibility promise, and seeded files never touch this).
_unseeded_local = threading.local()

# Lock for the module RNG (``random._inst``).  The default (``rng=None``)
# block generators draw a whole block's worth of values from it; unlocked,
# two threads interleave those draws and seeded output becomes a function
# of scheduling -- two builders, one seed, files no replay reproduces.
# Holding this lock for one whole default-rng call makes each block (or
# operand) one atomic run of draws: concurrent callers queue, and the
# pair of blocks equals the serial pair in some order.  Seeded callers
# pass their own per-file stream and never touch it, so generation
# throughput on the seeded path -- the path every timed run takes -- is
# unaffected.  A plain ``Lock`` (not ``RLock``): no default-rng call path
# re-enters another while holding it -- ``generate_control_flow_block``
# delegates with the caller's *rng* resolved, see ``_default_rng``.
_module_rng_lock = threading.Lock()


def _default_rng() -> random.Random:
    """Return the process-wide module RNG instance.

    Every ``rng=None`` entry point resolves its stream through here so
    the lock decision lives with the lookup: callers that got the module
    RNG hold ``_module_rng_lock`` for their whole draw run; callers that
    passed their own ``random.Random`` never do.
    """
    return random._inst  # pylint: disable=protected-access


def _unseeded_rng() -> random.Random:
    """Return this thread's reused unseeded generator, built on first use."""
    rng = getattr(_unseeded_local, "rng", None)
    if rng is None:
        rng = random.Random()
        _unseeded_local.rng = rng
    return rng


REGISTERS_32 = ["eax", "ebx", "ecx", "edx", "esi", "edi", "ebp", "esp"]
REGISTERS_8 = ["al", "ah", "bl", "bh", "cl", "ch", "dl", "dh"]
ARITHMETIC_OPS = ["add", "sub", "and", "or", "xor", "inc", "dec", "neg"]
BITWISE_OPS = ["rol", "ror", "shl", "shr", "sal", "sar"]
STACK_OPS = ["push", "pop"]
DATA_OPS = ["mov", "lea", "xchg"]
CONTROL_FLOW_OPS = ["jmp", "call", "ret"]
CONDITIONAL_JUMPS = ["je", "jne", "jg", "jl", "jge", "jle", "jz", "jnz"]
TEST_OPS = ["test", "cmp"]

ALL_REGISTERS = REGISTERS_32 + REGISTERS_8

#: Lengths of the fixed register lists, taken once at import.
#: ``get_random_operand`` runs per operand (the hottest generation call)
#: and these lists are never mutated in this module, so the import-time
#: length is the length every call would otherwise recompute with ``len``.
_LEN_REGISTERS_32 = len(REGISTERS_32)
_LEN_REGISTERS_8 = len(REGISTERS_8)
_LEN_TEST_OPS = len(TEST_OPS)
_LEN_CONDITIONAL_JUMPS = len(CONDITIONAL_JUMPS)
_LEN_ARITHMETIC_OPS = len(ARITHMETIC_OPS)
_LEN_BITWISE_OPS = len(BITWISE_OPS)
_LEN_STACK_OPS = len(STACK_OPS)
_LEN_DATA_OPS = len(DATA_OPS)

#: Shift-amount strings for ``generate_bitwise_block``: ``1 + randbelow(7)``
#: reaches only 1..7, so the seven strings are built once instead of
#: allocating a fresh ``str`` per instruction.  Indexing by the same draw
#: value keeps seeded output byte-identical.
_SHIFT_AMOUNTS = ("1", "2", "3", "4", "5", "6", "7")

#: Arithmetic ops taking no second operand.  A frozenset keeps the
#: per-instruction membership test off a list built for ``random.choice``
#: and off the tuple's linear scan on the common (binary) miss.
_UNARY_OPS = frozenset(("inc", "dec", "neg"))

#: ``(registers, count, memory-prefix)`` per strict width, keyed by the
#: width itself: ``get_random_operand`` runs per operand and re-selected
#: the register list and prefix from ``size`` on every call.  Same lists,
#: same prefix strings, same ``_randbelow`` draws -- byte-identical output.
_OPERAND_SHAPE = {
    32: (REGISTERS_32, _LEN_REGISTERS_32, "dword"),
    8: (REGISTERS_8, _LEN_REGISTERS_8, "byte"),
}

#: Block generators ``_generate_one`` chooses from per block; assigned after
#: the generator definitions below so the list is built once, not per file.
_block_generators: list = []


def _operand32(  # pylint: disable=dangerous-default-value
    rand: Callable[[], float],
    randbelow: Callable[[int], int],
    registers: list[str] = REGISTERS_32,
    n_registers: int = _LEN_REGISTERS_32,
) -> str:
    """Build one width-32 operand from bound RNG methods.

    The block generators always need width 32 for a whole block, so
    they resolve the stream's bound methods once and pass them here
    per instruction.  Draw order is :func:`get_random_operand`'s for
    size 32: one ``random()`` draw, then the same ``_randbelow``
    draws in branch order, so seeded output is byte-identical to
    routing every operand through the validating helper -- which
    re-checked the literal ``32`` and re-fetched ``rng._randbelow``
    per operand for a value fixed for the block.  The register list
    and its length ride as default arguments, bound once at definition
    (they are never mutated in this module), so the per-operand body
    reads locals instead of re-resolving two globals per operand --
    the hottest generation call makes ~2 operands per instruction.
    """
    rand_value = rand()
    if rand_value < 0.6:  # 60% chance of a register
        return registers[randbelow(n_registers)]
    if rand_value < 0.9:  # 30% chance of a memory operand
        base_reg = registers[randbelow(n_registers)]
        return f"dword [{base_reg}+{4 + randbelow(253):#x}]"
    # 10% chance of an immediate value
    return f"{randbelow(0x10000):#x}"


def get_random_operand(size: int = 32, rng: random.Random | None = None) -> str:
    """Returns a random operand (register, memory, or immediate).

    Draws from *rng* when given (the per-file stream _generate_one
    builds), else from the module RNG.  Threading the stream through
    keeps concurrent generation in threads -- and reused pool workers --
    from interleaving draws on the one process-wide generator: the
    module RNG is shared mutable state with no lock, and random.Random
    draws are not atomic, so two builders racing it produce files no
    seed can reproduce and, when a seed is set, files whose content
    depends on scheduling instead of on (seed, index).

    *size* is a register width, strict int 8 or 32 only: any other
    value (16, 64, ``True``, ``32.0``, ``"32"``) has no register set
    here, and silently taking the 8-bit branch would build operands
    at a width the caller did not ask for.
    """
    if isinstance(size, bool) or not isinstance(size, int) or size not in (8, 32):
        raise ValueError(f"size must be 8 or 32, got {size!r}")
    if rng is None:
        # Unseeded direct callers keep the historical module-RNG stream;
        # _generate_one always passes its per-file stream explicitly.
        # The draw run is atomic under _module_rng_lock (see its note):
        # one operand's kind draw plus its index draws are one unit, so a
        # concurrent default-rng caller cannot split them.
        with _module_rng_lock:
            return _get_random_operand(size, _default_rng())
    return _get_random_operand(size, rng)


def _get_random_operand(size: int, rng: random.Random) -> str:
    """Draw one operand from an already-resolved *rng* (no locking here)."""
    # One ``random()`` draw decides the operand kind, and ``_randbelow``
    # indexing is exactly what ``choice``/``randint`` do internally
    # (``choice`` is ``seq[self._randbelow(len(seq))]``; ``randint(a, b)``
    # is ``a + self._randbelow(b - a + 1)``), so seeded output is
    # byte-identical without the method-call layers per operand.  The
    # operand is the hottest per-instruction call in generation.
    randbelow = rng._randbelow  # ty: ignore[missing-attribute]  # pylint: disable=protected-access
    # The width check above already refused every size but 8/32, so the
    # shape lookup cannot miss; it replaces the per-call selection of
    # the same tuples and prefix.  Draw order is unchanged verbatim.
    registers, n_registers, prefix = _OPERAND_SHAPE[size]
    rand = rng.random()
    if rand < 0.6:  # 60% chance of a register
        return registers[randbelow(n_registers)]
    if rand < 0.9:  # 30% chance of a memory operand
        base_reg = REGISTERS_32[randbelow(_LEN_REGISTERS_32)]
        return f"{prefix} [{base_reg}+{4 + randbelow(253):#x}]"
    # 10% chance of an immediate value
    return f"{randbelow(0x10000):#x}"


def _require_block_count(num_instructions: int) -> None:
    """Refuse non-int/negative block counts by name.

    ``range(num_instructions)`` silently empties for negatives and
    ``True`` (``range(True) == range(1)``): a block asking for -3 or
    True instructions built a header-only block and timed as a block
    of that many instructions. ``0`` stays valid (header only).
    """
    if (
        isinstance(num_instructions, bool)
        or not isinstance(num_instructions, int)
        or num_instructions < 0
    ):
        raise ValueError(f"num_instructions must be a non-negative int, got {num_instructions!r}")


def generate_arithmetic_block(num_instructions: int, rng: random.Random | None = None) -> list[str]:
    """Generates a block of random arithmetic operations."""
    _require_block_count(num_instructions)
    if rng is None:
        # Default-rng blocks run as one atomic draw sequence under
        # _module_rng_lock: without it two threads split the module
        # RNG's draws between their blocks and seeded output depends on
        # scheduling.  Seeded callers pass their own stream (unlocked).
        with _module_rng_lock:
            return generate_arithmetic_block(num_instructions, rng=_default_rng())
    lines = ["; --- Arithmetic Block ---"]
    append = lines.append
    randbelow = rng._randbelow  # ty: ignore[missing-attribute]  # pylint: disable=protected-access
    rand = rng.random
    operand = _operand32
    # Bound once per block: ``ARITHMETIC_OPS``/``_UNARY_OPS`` are never
    # mutated in this module and ``_LEN_ARITHMETIC_OPS`` is their
    # import-time length, so each local is the same object/value the
    # per-instruction global read resolved -- same op, same draws.
    ops = ARITHMETIC_OPS
    unary = _UNARY_OPS
    n_ops = _LEN_ARITHMETIC_OPS
    for _ in range(num_instructions):
        # ``choice(seq)`` is ``seq[self._randbelow(len(seq))]``; indexing
        # directly spends the same draw without the call layer. Operands
        # are width 32 for the whole block: the bound methods are passed
        # directly, skipping the per-operand ``size`` re-validation and
        # RNG method re-fetch the public helper would repeat verbatim.
        op = ops[randbelow(n_ops)]
        if op in unary:
            append(f"    {op} {operand(rand, randbelow)}")
        else:
            append(f"    {op} {operand(rand, randbelow)}, {operand(rand, randbelow)}")
    return lines


def generate_bitwise_block(num_instructions: int, rng: random.Random | None = None) -> list[str]:
    """Generates a block of random bitwise shift/rotate operations."""
    _require_block_count(num_instructions)
    if rng is None:
        with _module_rng_lock:
            return generate_bitwise_block(num_instructions, rng=_default_rng())
    lines = ["; --- Bitwise Block ---"]
    append = lines.append
    randbelow = rng._randbelow  # ty: ignore[missing-attribute]  # pylint: disable=protected-access
    rand = rng.random
    operand = _operand32
    # Bound once per block, as in ``generate_arithmetic_block``: same
    # objects/value (never mutated here), so same op, same draws.
    ops = BITWISE_OPS
    n_ops = _LEN_BITWISE_OPS
    shift_amounts = _SHIFT_AMOUNTS
    for _ in range(num_instructions):
        op = ops[randbelow(n_ops)]
        reg = operand(rand, randbelow)
        # Draw the number unconditionally (as the ``choice([...])`` form
        # did: the list was built, so its element was drawn, on every
        # instruction), then let a coin pick it or ``"cl"``.  The forms
        # consume the same RNG stream -- ``choice`` on a two-element
        # sequence draws the same ``_randbelow(2)`` -- and yield the
        # same amount, so seeded output is byte-identical, without
        # allocating a two-element list (and its ``str``) per
        # instruction.  ``randint`` precedes the coin, as it preceded
        # the ``choice`` in the list literal.
        shift = shift_amounts[randbelow(7)]
        amount = shift if randbelow(2) == 0 else "cl"
        append(f"    {op} {reg}, {amount}")
    return lines


def generate_stack_block(num_instructions: int, rng: random.Random | None = None) -> list[str]:
    """Generates a block of random stack operations."""
    _require_block_count(num_instructions)
    if rng is None:
        with _module_rng_lock:
            return generate_stack_block(num_instructions, rng=_default_rng())
    lines = ["; --- Stack Manipulation ---"]
    append = lines.append
    randbelow = rng._randbelow  # ty: ignore[missing-attribute]  # pylint: disable=protected-access
    rand = rng.random
    operand = _operand32
    # Bound once per block, as in ``generate_arithmetic_block``.
    ops = STACK_OPS
    n_ops = _LEN_STACK_OPS
    for _ in range(num_instructions):
        op = ops[randbelow(n_ops)]
        append(f"    {op} {operand(rand, randbelow)}")
    return lines


def generate_data_block(num_instructions: int, rng: random.Random | None = None) -> list[str]:
    """Generates a block of random data movement operations."""
    _require_block_count(num_instructions)
    if rng is None:
        with _module_rng_lock:
            return generate_data_block(num_instructions, rng=_default_rng())
    lines = ["; --- Data Movement ---"]
    append = lines.append
    randbelow = rng._randbelow  # ty: ignore[missing-attribute]  # pylint: disable=protected-access
    rand = rng.random
    operand = _operand32
    # Bound once per block, as in ``generate_arithmetic_block``.
    ops = DATA_OPS
    n_ops = _LEN_DATA_OPS
    for _ in range(num_instructions):
        op = ops[randbelow(n_ops)]
        append(f"    {op} {operand(rand, randbelow)}, {operand(rand, randbelow)}")
    return lines


def generate_control_flow_block(
    label_id: str, function_names: list[str], rng: random.Random | None = None
) -> list[str]:
    """Generates a conditional jump block."""
    if rng is None:
        with _module_rng_lock:
            return generate_control_flow_block(label_id, function_names, rng=_default_rng())
    lines = ["; --- Control Flow Block ---"]
    append = lines.append
    extend = lines.extend
    randbelow = rng._randbelow  # ty: ignore[missing-attribute]  # pylint: disable=protected-access
    rand = rng.random
    operand = _operand32
    # ``len(function_names)`` taken once: the caller builds this list
    # once per file and this block never mutates it, so the length is
    # a per-file constant (as ``_LEN_*`` above) -- but the ``call``
    # branch below read it twice (truthiness, then the draw bound).
    # Same value, same ``_randbelow`` draw, byte-identical output.
    num_function_names = len(function_names)
    # ``TEST_OPS``/``CONDITIONAL_JUMPS`` are never mutated in this
    # module, so binding them once is verbatim, as in the blocks above.
    test_ops = TEST_OPS
    jump_ops = CONDITIONAL_JUMPS
    op = test_ops[randbelow(_LEN_TEST_OPS)]
    append(f"    {op} {operand(rand, randbelow)}, {operand(rand, randbelow)}")
    jump_op = jump_ops[randbelow(_LEN_CONDITIONAL_JUMPS)]
    append(f"    {jump_op} .label_{label_id}")

    extend(generate_arithmetic_block(1 + randbelow(2), rng))

    if rand() < 0.5 and num_function_names:
        append(f"    call {function_names[randbelow(num_function_names)]}")
    else:
        append(f"    jmp .end_{label_id}")

    append(f".label_{label_id}:")
    extend(generate_data_block(1, rng))
    append(f".end_{label_id}:")
    return lines


_block_generators = [
    generate_arithmetic_block,
    generate_stack_block,
    generate_data_block,
    generate_bitwise_block,
]

#: Length of ``_block_generators``, taken once after the list is built:
#: ``_generate_one_rng`` runs per file and reads it per block, so the
#: import-time length is the value every block would otherwise recompute.
_LEN_BLOCK_GENERATORS = len(_block_generators)

#: Fixed ``_generate_one_rng`` lines, the identical strings every file
#: carries: the header lines around the per-name ones and the whole
#: footer after the body.  Hoisted to module scope so the per-file
#: list build does not re-list them; the per-name lines and the one
#: ``randbelow`` draw still build per file, in the same order.
_CONTENT_LINE_DESCRIPTION = "; Description: A highly randomized, auto-generated function."
_CONTENT_LINE_SECTION = "section .text"
_CONTENT_LINE_PUSH_EBP = "    push    ebp"
_CONTENT_LINE_MOV_EBP_ESP = "    mov     ebp, esp"
_CONTENT_TAIL = (
    "    mov     esp, ebp",
    "    pop     ebp",
    "    ret",
)


def _generate_one(args: tuple[str, int, int, str, int | None]) -> None:
    """Worker: generate and write a single function file.

    Pure function (no shared state) so it can run in a process pool.  With a
    fixed seed, the global RNG is re-seeded per file from ``(seed, index)``,
    so the output is deterministic regardless of pool scheduling.
    """
    name, i, num_files, data_dir, seed = args
    # Per-file generator, not ``random.seed`` on the module RNG: pool
    # workers are reused across files (spawn) and threads share the
    # module RNG, so re-seeding it races any concurrent ``_generate_one``
    # running in another thread of this process (a caller generation
    # thread alongside the serial fallback, or two ``generate_files``
    # calls in threads).  The block helpers below draw from the module
    # ``random`` functions, so they must draw from this private stream
    # instead while this file is built.
    # ``seed + i`` is not injective: (seed=-1, i=1) and (seed=0, i=0) draw
    # the identical stream, so two differently-seeded corpora silently
    # share files shifted by one.  A string seed keeps the pair distinct
    # for every (seed, index), including negative seeds.
    # A seed past CPython's 4300-digit int-to-string limit cannot take
    # the decimal spelling (``f"{seed}:{i}"`` raises ``ValueError``), so
    # it keys on its exact bytes instead: sign byte, bit length, and
    # little-endian magnitude keep distinct (seed, index) pairs distinct
    # streams without a decimal conversion. Ordinary seeds keep the
    # decimal key, so their streams -- and seeded corpora -- are
    # byte-identical to before.
    if seed is None:
        rng = _unseeded_rng()
    elif seed.bit_length() <= 64 and (-seed).bit_length() <= 64:
        rng = random.Random(f"{seed}:{i}")
    else:
        magnitude = abs(seed)
        seed_key = magnitude.to_bytes((magnitude.bit_length() + 7) // 8, "little")
        rng = random.Random(
            (b"\xff" if seed < 0 else b"\x00") + seed_key + b":" + str(i).encode("ascii")
        )
    _generate_one_rng(rng, name, i, num_files, data_dir)


def _generate_one_rng(rng: random.Random, name: str, i: int, num_files: int, data_dir: str) -> None:
    """Build one file's content from *rng* and publish it atomically.

    Every draw comes from *rng* (never the module RNG), so concurrent
    calls in threads or reused pool workers cannot interleave generator
    state.  The file is written to a unique temp in the same directory
    and ``os.replace``d onto its final name: an in-place ``open(..., "w")``
    truncates the destination on open, so a reader (the timed ``import``,
    a second generator) racing the write sees an empty or half-written
    ``.asm``, and a crash mid-write leaves that truncated file behind
    with the right name and the right count -- the count check in
    :func:`generate_files` passes over corrupt content.  The rename
    publishes complete content or none.
    """
    # ``randrange(n)`` is ``self._randbelow(n)`` and ``randint(a, b)`` is
    # ``a + self._randbelow(b - a + 1)``; indexing directly spends the
    # same draws (byte-identical seeded output) without the call layers.
    randbelow = rng._randbelow  # ty: ignore[missing-attribute]  # pylint: disable=protected-access
    rand = rng.random
    function_names_sample = [f"generated_func_{randbelow(num_files):04d}" for _ in range(20)]

    body = []
    append = body.append
    extend = body.extend
    num_blocks = 3 + randbelow(6)
    # Per-file invariants bound once, before the block loop: the generator
    # table and its length never mutate after import, and the two tail
    # lines are the same strings for every file, so resolving these
    # locals is verbatim -- same generator, same draws, same lines.
    generators = _block_generators
    n_generators = _LEN_BLOCK_GENERATORS
    control_flow = generate_control_flow_block

    for j in range(num_blocks):
        if rand() < 0.3:  # 30% chance of a control flow block
            extend(control_flow(f"{i}_{j}", function_names_sample, rng))
        else:
            generator = generators[randbelow(n_generators)]
            extend(generator(1 + randbelow(3), rng))
        append("")

    # The header up to the stack-size line and the footer after the body
    # are the same strings in every file (only *name* and the one
    # ``randbelow`` draw vary), so they live as module constants below
    # instead of re-listing two literals per file; the list built here
    # carries the identical strings in the identical order.
    content = [
        f"; Function: {name}",
        _CONTENT_LINE_DESCRIPTION,
        _CONTENT_LINE_SECTION,
        f"global {name}",
        f"{name}:",
        _CONTENT_LINE_PUSH_EBP,
        _CONTENT_LINE_MOV_EBP_ESP,
        f"    sub     esp, {4 + randbelow(61)} ; Allocate stack space",
        *body,
        *_CONTENT_TAIL,
    ]

    file_path = os.path.join(data_dir, f"{name}.asm")
    # ``textwrap.indent(line, "    ")`` on a line with no line-break
    # characters yields "    " + line unless the line is empty or all
    # whitespace.  ``content`` holds single lines only, and by
    # construction none is non-empty all-whitespace (block headers and
    # labels start non-space, instruction lines carry an op after the
    # leading spaces, the sole blank line is ``""``), so the
    # ``isspace()`` call per line -- ~40 per file -- was dead work:
    # only the emptiness test decides.  (``"".isspace()`` is False, so
    # emptiness is tested separately, as ``indent`` does.)
    # The join reads the indented lines once, in order, so building
    # each indent inside the join avoids the intermediate indented
    # list.  Same strings, same separator, byte-identical payload.
    # ``content`` already star-spread ``body``'s lines; dropping the
    # duplicate list before the join frees one ~40-line list per file
    # on the generation path (same strings, same join output).
    del body
    payload = "\n".join("    " + line if line else line for line in content)
    # Unique temp (mkstemp is O_EXCL) in the target directory: two workers
    # writing the same name (a pool fallback redoing a file a failed pool
    # already wrote) publish complete content either way, instead of
    # truncating each other's destination.  Same-directory keeps the
    # rename on one filesystem (atomic).
    fd, tmp_path = tempfile.mkstemp(dir=data_dir, prefix=f".{name}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp_path, file_path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


@contextlib.contextmanager
def _data_dir_lock(data_dir: str):
    """Hold an exclusive advisory lock on *data_dir* for one generation.

    ``generate_files`` sweeps ``generated_func_*``, refuses on foreign
    ``.asm`` files, writes ``num_files`` files and counts them -- all
    assuming exclusive access to the directory.  Two concurrent
    generations into one directory (two benchmark processes given the
    same ``--data-dir``, or two callers in threads) interleave those
    steps: both sweep, both write the same names, and the count check
    reads the other's files (``wrote 19, expected 20`` while 20 land
    anyway) or dies on ``os.makedirs`` racing ``os.path.exists``.
    The lock is a sidecar file in the parent directory, never replaced,
    so ``os.replace`` of data files cannot swap the inode out from
    under it (the same pattern as ``resembl.config``'s config lock).
    Bounded wait (30s, poll) like that lock: an unbounded flock wedges
    forever behind a holder that never exits.  Platforms with neither
    ``fcntl`` nor ``msvcrt`` fall back to unlocked, as there.

    Yields ``True`` when the lock is held, ``False`` on the unlocked
    fallback.
    """
    # Canonical identity: ``realpath`` resolves ``.``/``..``, trailing
    # slashes and symlinks (``abspath`` alone maps a symlinked alias of
    # the directory to a different lockfile, so two generations through
    # the alias and the real path ran unserialized into one directory).
    # It also collapses the re-entrancy key below onto one spelling.
    canonical = os.path.realpath(data_dir)
    # A thread that already holds this directory's lock in this process
    # re-enters as a no-op: its own ``flock`` (a separate open file
    # description) would otherwise block against itself for the full
    # bounded wait and raise ``TimeoutError``.  The outer ``flock``
    # already excludes every other thread and process, so nothing is
    # weakened.  Registration happens before any blocking so concurrent
    # same-thread re-entry cannot race past the check.
    # The Thread object itself, not its ident: idents recycle at thread
    # exit, so a later thread reusing a dead holder's ident would falsely
    # re-enter (see ``_held_dirs``).  ``current_thread()`` creates the
    # main-thread object on demand and returns the same object for the
    # thread's whole life, so one thread's entries always meet.
    owner = threading.current_thread()

    def _held_release() -> None:
        """Drop one (re-)entry for *owner*/*canonical*; forget empty threads."""
        with _held_lock:
            counts = _held_dirs.get(owner)
            if counts is None:
                return
            remaining = counts.get(canonical, 0) - 1
            if remaining > 0:
                counts[canonical] = remaining
            else:
                counts.pop(canonical, None)
            if not counts:
                del _held_dirs[owner]

    with _held_lock:
        held = _held_dirs.setdefault(owner, {})
        if canonical in held:
            held[canonical] += 1
            reentrant = True
        else:
            held[canonical] = 1
            reentrant = False
    if reentrant:
        try:
            yield True
        finally:
            _held_release()
        return
    parent = os.path.dirname(canonical)
    try:
        os.makedirs(parent, exist_ok=True)
    except BaseException:
        # Unregister before propagating: the registration above is this
        # thread's claim to hold *canonical*, so leaving it behind makes
        # every later entry by this thread a reentrant no-op that never
        # flocks -- two generations from this thread and a contender
        # thread then run unserialized into one directory, the exact
        # interleaving this lock exists to prevent.
        _held_release()
        raise
    # One sidecar per target directory: a single parent-wide lockfile would
    # serialize generations into *different* directories under one parent
    # (serial/threaded probes in one temp dir) for their whole run and past
    # the 30s bound into a spurious TimeoutError, while protecting nothing
    # the per-directory lock would not. The name hashes the canonical
    # directory path: keying on the basename alone collides distinct
    # directories that share a basename under different parents
    # (``/tmp/a/data`` vs ``/tmp/b/data``), serializing unrelated
    # generations past that same bound, while a hash of the canonical
    # path is scoped to exactly the directory it guards. Eight hex
    # digits (32 bits) bound the collision risk negligible for a lock
    # sidecar name beside the data directories it already sits among.
    lock_name = f".generate_data-{hashlib.sha256(canonical.encode()).hexdigest()[:8]}.lock"
    try:
        fd = os.open(os.path.join(parent, lock_name), os.O_CREAT | os.O_RDWR, 0o600)
    except BaseException:
        _held_release()
        raise
    locked = False
    try:
        try:
            import fcntl

            deadline = time.monotonic() + 30.0
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(
                            f"timed out waiting to generate into {data_dir!r}: "
                            "another generation holds it"
                        ) from None
                    time.sleep(0.05)
        except ImportError:
            try:
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\0")
                    os.lseek(fd, 0, os.SEEK_SET)
                deadline = time.monotonic() + 30.0
                while True:
                    try:
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                        locked = True
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(
                                f"timed out waiting to generate into {data_dir!r}: "
                                "another generation holds it"
                            ) from None
                        time.sleep(0.05)
            except ImportError:
                pass
        yield locked
    finally:
        # Deregister before closing the fd: a thread reusing this thread
        # object cannot exist yet (the object stays this live thread), and
        # closing first would open a window where the flock is gone but
        # this owner still reads as reentrant to its own nested entry.
        _held_release()
        os.close(fd)


def _generate_files_body(
    data_dir: str = DEFAULT_DATA_DIR,
    num_files: int = DEFAULT_NUM_FILES,
    jobs: int | None = None,
    seed: int | None = None,
):
    """Generate random assembly files in data_dir.

    Generation is embarrassingly parallel (each file is independent), so a
    process pool is used by default.  Pass ``jobs=1`` to force a single
    process (e.g. inside a fork-sensitive environment).  A fixed *seed*
    makes the output deterministic (reproducible benchmarks): each file
    derives its randomness from ``f"{seed}:{index}"``, so the pool order never
    matters.
    """
    # Refuse before touching the filesystem: 0 files would leave callers
    # dividing/timing an empty workload (``random.choice`` over an empty
    # listing, a files/s over nothing), a negative count would only fail
    # as a misleading short-write count, and jobs < 1 can only reach the
    # pool as ``max_workers must be greater than 0``, which the fallback
    # below would silently degrade to a serial run.
    # Strict int, not ``< 1`` alone: ``True`` passes ``< 1`` (``True == 1``)
    # and generated one file named as ``True``, ``1.5``/NaN passed the
    # comparison then died in ``range`` with a bare TypeError, and a float
    # or NaN ``jobs`` was clamped by ``min`` into a silent serial-lookalike
    # run. Reject every non-int (bool included) by name, like
    # ``tests/lock_probe._valid_timeout`` rejects non-numbers.
    if isinstance(num_files, bool) or not isinstance(num_files, int) or num_files < 1:
        raise ValueError(f"num_files must be at least 1, got {_named_count(num_files)}")
    if jobs is not None and (isinstance(jobs, bool) or not isinstance(jobs, int) or jobs < 1):
        raise ValueError(f"jobs must be at least 1, got {_named_count(jobs)}")
    # Strict int seed, like the counts above: ``_generate_one`` stringifies
    # the seed into ``f"{seed}:{i}"`` for ``random.Random``, so a non-int
    # seed silently names a different corpus than its value suggests --
    # ``seed="0"`` collides byte-for-byte with ``seed=0``, and
    # ``1.5``/``True``/NaN were accepted as their spellings ("1.5:0",
    # "True:0", "nan:0") instead of being refused by name. No floor:
    # negative int seeds are distinct named workloads.
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        raise ValueError(f"seed must be an int or None, got {_named_count(seed)}")

    # ``exist_ok`` not exists-then-makedirs: on the unlocked fallback
    # (neither ``fcntl`` nor ``msvcrt``) two generations into one fresh
    # directory both pass the exists check and the loser's ``makedirs``
    # dies with ``FileExistsError`` -- a spurious failure for a directory
    # the winner is creating anyway. A path that exists as a file still
    # raises from ``makedirs``, as the old check-then-act let ``listdir``
    # refuse it below.
    os.makedirs(data_dir, exist_ok=True)

    # One listing, one pass: at 50k+ files a second ``listdir`` (or a
    # second comprehension re-testing every name) re-walks the whole
    # directory before generation (the timed work) even starts. Any
    # other ``.asm`` file left in the directory is imported (and timed)
    # too, but the caller divides by num_files, so refusal is decided
    # in this walk -- before anything is removed -- tracking only the
    # foreign count and smallest name the message reads, not a list.
    # The sweep below then removes stale generated files.
    listing = os.listdir(data_dir)
    foreign_count = 0
    foreign_min: str | None = None
    sweep: list[str] = []
    # Bound method locals: the sweep walks num_files names and the
    # literal prefix/suffix tests are the same strings every iteration;
    # binding them once is verbatim (same tests, same order), so the
    # sweep and the foreign-file verdict are unchanged byte for byte.
    startswith = str.startswith
    endswith = str.endswith
    for filename in listing:
        if startswith(filename, "generated_func_"):
            sweep.append(filename)
            continue
        if endswith(filename, ".asm"):
            foreign_count += 1
            if foreign_min is None or filename < foreign_min:
                foreign_min = filename
    if foreign_count:
        # ``foreign_min`` is set exactly when the count is non-zero.
        raise ValueError(
            f"{data_dir} already holds {foreign_count} .asm file(s) (e.g. {foreign_min}); "
            "generation writes exactly num_files files, so name an empty directory"
        )
    join = os.path.join
    remove = os.remove
    for filename in sweep:
        remove(join(data_dir, filename))

    # Generation is now O(n); the process pool only pays off for large runs
    # (spawning workers costs a couple of seconds regardless of size).
    # ``available_cpu_count``, not ``os.cpu_count()``: a pinned process
    # (``taskset``/cgroup) must not spawn one worker per machine CPU.
    # Imported here, only on the path that needs it: importing
    # ``resembl.core`` drags in the SQLAlchemy stack (~0.4s), which a
    # serial run -- the default at this size -- would otherwise pay for
    # a result it never reads.  ``multiprocessing`` is likewise only
    # imported in the pool branch below, for the same reason.
    if jobs is None:
        if num_files > 50_000:
            from resembl.core import available_cpu_count

            jobs = available_cpu_count()
        else:
            jobs = 1
    # An explicit request still caps at the CPUs this process may run
    # on, as the CLI import/reindex pools do: ``jobs=64`` under a
    # 2-CPU affinity mask (``taskset``/cgroup) must not spawn 64
    # bands. Read only above one band, so a serial explicit ``jobs=1``
    # (the default below the gate) pays no import for it; the default
    # branch already sized from the same count.
    if jobs > 1:
        from resembl.core import available_cpu_count

        jobs = min(jobs, available_cpu_count())
    jobs = min(jobs, max(1, num_files))

    # The serial path (the default below 50k files, i.e. both benchmark
    # scripts' workloads) builds each job tuple on the fly instead of
    # materializing the whole O(n) arg list first: at the scale this
    # generator exists for, that list is tens of thousands of tuples
    # held alive for a run that only ever reads them once in order.
    # The pool and its serial fallback still take the materialized
    # list, built once and reused by the fallback if the pool fails.
    if jobs == 1:
        for i in range(num_files):
            _generate_one((f"generated_func_{i:04d}", i, num_files, data_dir, seed))
    else:
        args = [(f"generated_func_{i:04d}", i, num_files, data_dir, seed) for i in range(num_files)]
        # A pool failure must not fail a run whose serial equivalent is
        # trivially available -- but it must never be silent either (see
        # the warning below).  ``_generate_one`` is deterministic per file,
        # so redoing jobs a failed pool already wrote overwrites identical
        # content; the file-count check below guards a short write.
        import multiprocessing as _mp
        from concurrent.futures import ProcessPoolExecutor

        ctx = _mp.get_context("spawn")
        try:
            with ProcessPoolExecutor(max_workers=jobs, mp_context=ctx) as executor:
                # Consume the map in order without materializing every
                # result: ``_generate_one`` returns ``None``, so
                # ``list(...)`` held one dead entry per file (the pool
                # path is the >50k-file path) only to surface worker
                # exceptions, which iterating raises the same way.
                # Chunked dispatch: the ``Executor.map`` default
                # ``chunksize=1`` sends one IPC task per file (50k+
                # round trips on the pooled path); grouping ~20 files
                # per task cuts dispatch overhead while each file still
                # runs the identical ``_generate_one`` job in order --
                # jobs are uniform, independent, and exceptions still
                # surface on iteration exactly as unchunked.
                chunksize = max(1, num_files // (jobs * 20)) if num_files > jobs * 20 else 1
                for _ in executor.map(_generate_one, args, chunksize=chunksize):
                    pass
        except Exception as pool_error:  # pool faults degrade to a serial run, below
            # The pool is unavailable (e.g. spawned from a stdin script):
            # regenerate in-process rather than fail. Print it — a silent
            # fallback means a later "parallel generation" figure was timed
            # serially and would be read as the pool's cost.
            print(
                f"warning: process pool unavailable ({pool_error!r}); "
                "generating in-process instead",
                file=sys.stderr,
            )
            for a in args:
                _generate_one(a)

    # A generation that wrote other than the named count (fewer: a worker
    # died while its siblings succeeded; more: a stale
    # ``generated_func_*.asm`` the sweep missed, or a concurrent writer
    # the unlocked fallback let in) times a different corpus under this
    # one's name; refuse it here, before any timing starts. The
    # ``!=`` already refuses both directions; the sweep above removes
    # only ``generated_func_``-prefixed names, so a stale file counting
    # toward ``written`` above the named count is the over-count case.
    # Count only the workload's own ``generated_func_*.asm`` files: a
    # ``listdir`` total also counts a leftover ``.{name}-*.tmp`` from an
    # interrupted earlier generation in this directory, which can mask a
    # short write (``written == num_files`` over fewer real files) or
    # saddle a complete generation with a spurious refusal -- either way
    # the count names a corpus other than the one timed.
    # Bound once, as in the sweep above: same tests, same order, so the
    # count and its verdict are unchanged byte for byte.
    written = sum(
        1
        for filename in os.listdir(data_dir)
        if startswith(filename, "generated_func_") and endswith(filename, ".asm")
    )
    if written != num_files:
        raise RuntimeError(
            f"generation wrote {written} files into {data_dir}, expected {num_files}"
        )
    print(f"Successfully generated {num_files} new, more random assembly files in '{data_dir}/'")


def generate_files(
    data_dir: str = DEFAULT_DATA_DIR,
    num_files: int = DEFAULT_NUM_FILES,
    jobs: int | None = None,
    seed: int | None = None,
):
    """Generate random assembly files in data_dir under an exclusive lock.

    See :func:`_data_dir_lock`: concurrent generations into one
    directory are serialized instead of interleaving sweep/write/count.
    Refusals (bad counts, foreign files, short writes) are unchanged.
    A platform with neither ``fcntl`` nor ``msvcrt`` yields from the
    lock unlocked (``False``): generation still runs, but the lock
    decides nothing there, so name it rather than letting concurrent
    generations interleave silently under a locked-run's verdict.
    """
    with _data_dir_lock(data_dir) as locked:
        if not locked:
            print(
                "warning: no file lock available on this platform; "
                f"generating into {data_dir!r} unlocked",
                file=sys.stderr,
            )
        _generate_files_body(data_dir=data_dir, num_files=num_files, jobs=jobs, seed=seed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate random assembly files for testing.")
    parser.add_argument(
        "--num-files",
        type=int,
        default=DEFAULT_NUM_FILES,
        help=f"Number of files to generate (default: {DEFAULT_NUM_FILES}).",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default=DEFAULT_DATA_DIR,
        help=f"Directory to store generated files (default: '{DEFAULT_DATA_DIR}').",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="RNG seed for a reproducible corpus (default: unseeded, "
        "a fresh corpus each run; pass a seed for a named workload "
        "two runs can be compared on).",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=None,
        help="Worker processes for generation (default: one per CPU "
        "for large runs, serial otherwise).",
    )
    args = parser.parse_args()
    if args.num_files < 1:
        parser.error(f"--num-files must be at least 1, got {args.num_files}")
    if args.jobs is not None and args.jobs < 1:
        parser.error(f"--jobs must be at least 1, got {args.jobs}")
    generate_files(data_dir=args.data_dir, num_files=args.num_files, jobs=args.jobs, seed=args.seed)
