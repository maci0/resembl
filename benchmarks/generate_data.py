"""Utility script to generate random assembly files for testing."""

import argparse
import os
import random
import sys

# --- Configuration ---
DEFAULT_NUM_FILES = 1000
DEFAULT_DATA_DIR = "data"

# --- Helper Data ---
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

#: Arithmetic ops taking no second operand.  A tuple keeps the per-instruction
#: membership test off a list built for ``random.choice``.
_UNARY_OPS = ("inc", "dec", "neg")

#: Block generators ``_generate_one`` chooses from per block; assigned after
#: the generator definitions below so the list is built once, not per file.
_block_generators: list = []


def get_random_operand(size: int = 32) -> str:
    """Returns a random operand (register, memory, or immediate)."""
    rand = random.random()
    if rand < 0.6:  # 60% chance of a register
        return random.choice(REGISTERS_32 if size == 32 else REGISTERS_8)
    if rand < 0.9:  # 30% chance of a memory operand
        base_reg = random.choice(REGISTERS_32)
        offset = random.randint(4, 256)
        prefix = "dword" if size == 32 else "byte"
        return f"{prefix} [{base_reg}+{offset:#x}]"
    # 10% chance of an immediate value
    return f"{random.randint(0, 0xFFFF):#x}"


# --- Code Block Generators ---


def generate_arithmetic_block(num_instructions: int) -> list[str]:
    """Generates a block of random arithmetic operations."""
    lines = ["; --- Arithmetic Block ---"]
    append = lines.append
    choice = random.choice
    operand = get_random_operand
    for _ in range(num_instructions):
        op = choice(ARITHMETIC_OPS)
        if op in _UNARY_OPS:
            append(f"    {op} {operand()}")
        else:
            append(f"    {op} {operand()}, {operand()}")
    return lines


def generate_bitwise_block(num_instructions: int) -> list[str]:
    """Generates a block of random bitwise shift/rotate operations."""
    lines = ["; --- Bitwise Block ---"]
    append = lines.append
    choice = random.choice
    randint = random.randint
    operand = get_random_operand
    for _ in range(num_instructions):
        op = choice(BITWISE_OPS)
        reg = operand()
        amount = choice([str(randint(1, 7)), "cl"])
        append(f"    {op} {reg}, {amount}")
    return lines


def generate_stack_block(num_instructions: int) -> list[str]:
    """Generates a block of random stack operations."""
    lines = ["; --- Stack Manipulation ---"]
    append = lines.append
    choice = random.choice
    operand = get_random_operand
    for _ in range(num_instructions):
        op = choice(STACK_OPS)
        append(f"    {op} {operand()}")
    return lines


def generate_data_block(num_instructions: int) -> list[str]:
    """Generates a block of random data movement operations."""
    lines = ["; --- Data Movement ---"]
    append = lines.append
    choice = random.choice
    operand = get_random_operand
    for _ in range(num_instructions):
        op = choice(DATA_OPS)
        append(f"    {op} {operand()}, {operand()}")
    return lines


def generate_control_flow_block(label_id: str, function_names: list[str]) -> list[str]:
    """Generates a conditional jump block."""
    lines = ["; --- Control Flow Block ---"]
    op = random.choice(TEST_OPS)
    lines.append(f"    {op} {get_random_operand()}, {get_random_operand()}")
    jump_op = random.choice(CONDITIONAL_JUMPS)
    lines.append(f"    {jump_op} .label_{label_id}")

    lines.extend(generate_arithmetic_block(random.randint(1, 2)))

    if random.random() < 0.5 and function_names:
        lines.append(f"    call {random.choice(function_names)}")
    else:
        lines.append(f"    jmp .end_{label_id}")

    lines.append(f".label_{label_id}:")
    lines.extend(generate_data_block(1))
    lines.append(f".end_{label_id}:")
    return lines


_block_generators = [
    generate_arithmetic_block,
    generate_stack_block,
    generate_data_block,
    generate_bitwise_block,
]


# --- Main Generation Logic ---


def _generate_one(args: tuple[str, int, int, str, int | None]) -> None:
    """Worker: generate and write a single function file.

    Pure function (no shared state) so it can run in a process pool.  With a
    fixed seed, the global RNG is re-seeded per file (``seed + index``), so
    the output is deterministic regardless of pool scheduling.
    """
    name, i, num_files, data_dir, seed = args
    if seed is not None:
        random.seed(seed + i)
    function_names_sample = [f"generated_func_{random.randrange(num_files):04d}" for _ in range(20)]

    # --- Build the function body ---
    body = []
    append = body.append
    extend = body.extend
    choice = random.choice
    num_blocks = random.randint(3, 8)

    for j in range(num_blocks):
        if random.random() < 0.3:  # 30% chance of a control flow block
            extend(generate_control_flow_block(f"{i}_{j}", function_names_sample))
        else:
            generator = choice(_block_generators)
            extend(generator(random.randint(1, 3)))
        append("")

    # --- Assemble the final file content ---
    content = [
        f"; Function: {name}",
        "; Description: A highly randomized, auto-generated function.",
        "section .text",
        f"global {name}",
        f"{name}:",
        "    push    ebp",
        "    mov     ebp, esp",
        f"    sub     esp, {random.randint(4, 64)} ; Allocate stack space",
        *body,
        "    mov     esp, ebp",
        "    pop     ebp",
        "    ret",
    ]

    file_path = os.path.join(data_dir, f"{name}.asm")
    # ``textwrap.indent(line, "    ")`` on a line with no line-break
    # characters yields "    " + line unless the line is empty or all
    # whitespace -- the predicate ``textwrap.indent`` applies per split
    # line (``"".isspace()`` is False, so emptiness is tested separately).
    # ``content`` holds single lines only, so the per-line test is exact.
    indented = ["    " + line if line and not line.isspace() else line for line in content]
    with open(file_path, "w", encoding="utf-8") as f:
        f.write("\n".join(indented))


def generate_files(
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
    derives its randomness from ``seed + index``, so the pool order never
    matters.
    """
    import multiprocessing as _mp
    from concurrent.futures import ProcessPoolExecutor

    from resembl.core import available_cpu_count

    # Refuse before touching the filesystem: 0 files would leave callers
    # dividing/timing an empty workload (``random.choice`` over an empty
    # listing, a files/s over nothing), a negative count would only fail
    # as a misleading short-write count, and jobs < 1 can only reach the
    # pool as ``max_workers must be greater than 0``, which the fallback
    # below would silently degrade to a serial run.
    if num_files < 1:
        raise ValueError(f"num_files must be at least 1, got {num_files}")
    if jobs is not None and jobs < 1:
        raise ValueError(f"jobs must be at least 1, got {jobs}")

    if not os.path.exists(data_dir):
        os.makedirs(data_dir)

    # One listing serves both the stale-file sweep and the foreign-file
    # check below: at 50k+ files a second ``listdir`` re-walks the whole
    # directory before generation (the timed work) even starts.
    listing = os.listdir(data_dir)
    for filename in listing:
        if filename.startswith("generated_func_"):
            os.remove(os.path.join(data_dir, filename))
    # Any other file left in the directory is imported (and timed) too, but
    # the caller divides by num_files: refuse rather than report a files/s
    # for a workload larger than the one named.
    foreign = [f for f in listing if f.endswith(".asm") and not f.startswith("generated_func_")]
    if foreign:
        raise ValueError(
            f"{data_dir} already holds {len(foreign)} .asm file(s) (e.g. {min(foreign)}); "
            "generation writes exactly num_files files, so name an empty directory"
        )

    function_names = [f"generated_func_{i:04d}" for i in range(num_files)]

    # Generation is now O(n); the process pool only pays off for large runs
    # (spawning workers costs a couple of seconds regardless of size).
    # ``available_cpu_count``, not ``os.cpu_count()``: a pinned process
    # (``taskset``/cgroup) must not spawn one worker per machine CPU.
    if jobs is None:
        jobs = available_cpu_count() if num_files > 50_000 else 1
    jobs = min(jobs, max(1, num_files))

    args = [(name, i, num_files, data_dir, seed) for i, name in enumerate(function_names)]

    if jobs == 1:
        for a in args:
            _generate_one(a)
    else:
        # A pool failure must not fail a run whose serial equivalent is
        # trivially available -- but it must never be silent either (see
        # the warning below).  ``_generate_one`` is deterministic per file,
        # so redoing jobs a failed pool already wrote overwrites identical
        # content; the file-count check below guards a short write.
        ctx = _mp.get_context("spawn")
        try:
            with ProcessPoolExecutor(max_workers=jobs, mp_context=ctx) as executor:
                list(executor.map(_generate_one, args))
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

    # A generation that wrote fewer files than named (a worker died while
    # its siblings succeeded) would time the import of a smaller corpus
    # under this one's name; refuse it here, before any timing starts.
    written = len(os.listdir(data_dir))
    if written != num_files:
        raise RuntimeError(
            f"generation wrote {written} files into {data_dir}, expected {num_files}"
        )
    print(f"Successfully generated {num_files} new, more random assembly files in '{data_dir}/'")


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
    args = parser.parse_args()
    if args.num_files < 1:
        parser.error(f"--num-files must be at least 1, got {args.num_files}")
    generate_files(data_dir=args.data_dir, num_files=args.num_files)
