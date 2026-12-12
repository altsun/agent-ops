"""Bounded exhaustive policy and publication model. Not a Win32 execution."""
import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from agentops.windows_private_export import (  # noqa: E402
    ADMIN, FULL, PROTECTED, SYSTEM, check_path, directory_policy, file_policy,
)

USER = 'S-1-5-21-100-200-300-1001'
OTHER = 'S-1-5-21-100-200-300-1002'
WORLD = 'S-1-1-0'
# Independent bit-by-bit reference, rather than importing implementation mask.
MUTATION_RIGHTS = {0x10, 0x40, 0x100, 0x10000, 0x40000, 0x80000,
                   0x10000000, 0x40000000, 0x02000000}
TRUSTED = {USER, ADMIN, SYSTEM,
           'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'}


def oracle(owner, entries, leaf):
    if owner not in TRUSTED:
        return False
    for kind, flags, mask, sid in entries:
        if kind not in [0, 1]:
            return False
        if kind != 0 or flags & 8 or sid in TRUSTED:
            continue
        if leaf and mask:
            return False
        if any(mask & right for right in MUTATION_RIGHTS):
            return False
    return True


def verify_directory(policy):
    cases = 0
    masks = [0, 1, 2, 4, 0x20, 0x80, 0x1200a9, FULL, *sorted(MUTATION_RIGHTS)]
    for owner, kind, flags, mask, sid, leaf in itertools.product(
        [USER, SYSTEM, OTHER], [0, 1, 5, 9], [0, 8, 16, 24], masks,
        [USER, SYSTEM, OTHER, WORLD], [False, True],
    ):
        entries = [(kind, flags, mask, sid)]
        assert policy(owner, entries, USER, leaf) == oracle(owner, entries, leaf)
        cases += 1
    return cases


def verify_file(policy):
    cases = 0
    good = (0, 0, FULL, USER)
    for owner, control, entries in itertools.product(
        [USER, ADMIN, OTHER], [0, PROTECTED, PROTECTED | 0x400],
        [[], [good], [good, (0, 0, 1, WORLD)], [(0, 16, FULL, USER)],
         [(1, 0, FULL, USER)], [(0, 0, FULL, OTHER)], [(0, 0, 1, USER)]],
    ):
        expected = owner == USER and bool(control & 0x1000) and entries == [good]
        assert policy(owner, control, entries, USER) == expected
        cases += 1
    return cases


def model(case, mutation=''):
    """A bounded abstract transition system, independent of filesystem execution."""
    directory, acl, reparse, links, flush, commit, collision, fault = case
    stage = directory and not reparse and (acl or mutation == 'late_acl')
    writes = stage and (acl or mutation == 'late_acl') and links == 1
    ready = writes and flush and (commit or mutation == 'eof_commit') and not fault
    publish = ready and (not collision or mutation == 'replace')
    if mutation == 'hardlink':
        writes = stage
        publish = writes and flush and commit and not fault and not collision
    return writes, publish


def verify_model(mutation=''):
    cases = 0
    for case in itertools.product([False, True], [False, True], [False, True],
                                  [1, 2], *([[False, True]] * 4)):
        directory, acl, reparse, links, flush, commit, collision, fault = case
        writes, publish = model(case, mutation)
        assert not writes or (directory and acl and not reparse and links == 1)
        assert not publish or (writes and flush and commit and not collision and not fault)
        assert publish == (directory and acl and not reparse and links == 1 and flush
                           and commit and not collision and not fault)
        cases += 1
    return cases


def rejected(callback):
    try:
        callback()
    except AssertionError:
        return
    raise AssertionError('negative control escaped')


if __name__ == '__main__':
    dirs = verify_directory(directory_policy)
    files = verify_file(file_policy)
    paths = [r'C:\private\events.jsonl', r'C:\private\a b.jsonl',
             r'\\server\share\x', r'\\?\C:\private\x', r'C:relative',
             r'C:\private\x:stream', r'C:\private\..\x', r'C:\private\NUL.jsonl',
             r'C:\private\x. ', r'C:\private\COM1', r'C:\private\LPT1.txt']
    for i, name in enumerate(paths):
        try:
            check_path(name)
        except ValueError:
            assert i >= 2, name
        else:
            assert i < 2, name
    states = verify_model()
    rejected(lambda: verify_directory(lambda o, a, u, l: True))
    rejected(lambda: verify_file(lambda o, c, a, u: file_policy(o, c | PROTECTED, a, u)))
    for mutation in ['late_acl', 'eof_commit', 'replace', 'hardlink']:
        rejected(lambda: verify_model(mutation))
    print(f'FIXTURE_ONLY PASS: {dirs} directory policy, {files} file policy, '
          f'{len(paths)} path cases, {states} abstract states; 6 negative controls rejected.')
