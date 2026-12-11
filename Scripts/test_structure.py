"""Source-only test classification and execution-stage selection.

Every test source under the roots in ``test-structure.json`` declares exactly one
``TestStage`` (smoke, regression or extended). ``--check`` validates them before any
test is imported, as the build manager's ``test-structure`` phase requires. The
portable runner uses :func:`staged_suite` to run a profile (smoke, daily, full) with
the smoke stage first.
"""

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
DECLARATION = ROOT / 'test-structure.json'
# Same module name as tests/support/stages.py, so both share one TestStage class.
_STAGES_NAME = 'bluehole_commonutils_testing_stages'


def stages():
    module = sys.modules.get(_STAGES_NAME)
    if module is None:
        spec = importlib.util.spec_from_file_location(_STAGES_NAME, ROOT / 'Lib/commonUtils/testing/stages.py')
        module = importlib.util.module_from_spec(spec)
        sys.modules[_STAGES_NAME] = module
        spec.loader.exec_module(module)
    return module


def declared_sources(root=ROOT):
    """Return {path: owner} for every test source the declaration covers."""
    root = Path(root).resolve()
    declaration = json.loads((root / DECLARATION.name).read_text(encoding='utf-8'))
    if not isinstance(declaration, dict) or declaration.get('schema') != 1 or not declaration.get('roots'):
        raise ValueError('Expected test-structure.json schema 1 with nonempty roots')
    owners = {}
    for row in declaration['roots']:
        if (not isinstance(row, dict) or set(row) != {'owner', 'directory', 'patterns'}
                or Path(row['directory']).is_absolute() or not row['patterns']
                or any('/' in pattern or '\\' in pattern for pattern in row['patterns'])):
            raise ValueError('Each test root requires an owner, a relative directory and filename patterns')
        directory = root / row['directory']
        if not directory.is_dir() or not directory.resolve().is_relative_to(root):
            raise ValueError('Missing or escaping test root: ' + row['directory'])
        selected = sorted({path for pattern in row['patterns'] for path in directory.rglob(pattern)
                           if path.is_file() and '__pycache__' not in path.parts})
        if not selected:
            raise ValueError('Empty declared test root: ' + row['directory'])
        for path in selected:
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise ValueError('Linked or escaping test source: ' + str(path))
            if path in owners:
                raise ValueError('Test source covered by two roots: ' + str(path.relative_to(root)))
            owners[path] = row['owner']
    return owners


def inventory(root=ROOT):
    """Classify every declared source; report all problems together."""
    root = Path(root).resolve()
    owners = declared_sources(root)
    rows = stages().validate(owners)
    return [dict(path=row.path.relative_to(root).as_posix(), owner=owners[row.path],
                 stage=row.default.value, cases=row.inventory()) for row in rows]


def classifications(root=ROOT):
    """Map portable test module names (as unittest discovery imports them) to classifications."""
    root = Path(root).resolve()
    tests = root / 'tests'
    result = {}
    for path, owner in declared_sources(root).items():
        if owner == 'portable':
            name = '.'.join(path.relative_to(tests).with_suffix('').parts)
            result[name] = stages().classify(path)
    return result


def _flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _flatten(test)
        else:
            yield test


class StagedSuite(unittest.TestSuite):
    """Run the selected stages in order; optionally stop after a failed smoke stage."""

    def __init__(self, groups, *, mode='diagnostic', fail_fast=False, excluded=0):
        super().__init__([test for _, tests in groups for test in tests])
        self.groups, self.mode, self.fail_fast, self.excluded = groups, mode, fail_fast, excluded
        self.not_run = 0

    def run(self, result, debug=False):
        if self.fail_fast:
            result.failfast = True
        smoke = stages().TestStage.SMOKE
        for index, (level, tests) in enumerate(self.groups):
            unittest.TestSuite(tests).run(result)
            stop = result.shouldStop or (self.mode == 'fast' and level is smoke and not result.wasSuccessful())
            if stop:
                self.not_run = sum(len(rest) for _, rest in self.groups[index + 1:])
                if self.not_run:
                    print(f'{self.not_run} tests in later stages not run after the {level.value} stage failed.')
                break
        return result


def staged_suite(suite, profile='full', *, mode='diagnostic', fail_fast=False, root=ROOT):
    """Select a profile's cases from a discovered suite, smoke stage first.

    Cases whose module has no classification (for example a discovery import
    failure) run in the first stage, so they can never be silently excluded.
    """
    module = stages()
    selected = module.PROFILES[profile]
    by_module = classifications(root)
    groups = {level: [] for level in module.STAGE_ORDER}
    excluded = 0
    for test in _flatten(suite):
        classification = by_module.get(type(test).__module__)
        level = classification.resolve(test) if classification else module.TestStage.SMOKE
        if level in selected:
            groups[level].append(test)
        else:
            excluded += 1
    ordered = [(level, groups[level]) for level in module.STAGE_ORDER if level in selected and groups[level]]
    return StagedSuite(ordered, mode=mode, fail_fast=fail_fast, excluded=excluded)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Validate every declared test source (default)')
    parser.add_argument('--inventory', action='store_true', help='Print every source, its stage and cases as JSON')
    args = parser.parse_args(argv)
    try:
        rows = inventory()
    except (ValueError, OSError, SyntaxError) as error:
        print(str(error), file=sys.stderr)
        return 2
    if args.inventory:
        print(json.dumps(dict(schema=1, files=rows), indent=2))
    else:
        counts = Counter(row['stage'] for row in rows)
        print(f'Test structure valid: {len(rows)} files; {dict(sorted(counts.items()))}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
