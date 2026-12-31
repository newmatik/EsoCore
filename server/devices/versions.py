"""Order firmware versions such as ``1.10.0`` and ``1.4.0-beta.1``."""

import re

_VERSION = re.compile(r"v?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?(?:\+.*)?", re.ASCII)


def version_key(version):
    """
    Return a sort key that follows semantic versioning.

    Numbers compare as numbers, a pre-release comes before its release and
    build metadata is ignored. A version that is empty or not a version number
    sorts before every real one.
    """
    match = _VERSION.fullmatch(version.strip())
    if match is None:
        return ((), 0, (), version)
    numbers = [int(part) for part in match[1].split(".")]
    while numbers and numbers[-1] == 0:
        numbers.pop()
    # The leading 1 keeps 0.0.0 after everything that is no version number.
    release = (1, *numbers)
    if match[2] is None:
        return (release, 1, (), "")
    # Numeric identifiers come before textual ones (semver.org, rule 11).
    prerelease = tuple(
        (0, int(part), "") if part.isdigit() else (1, 0, part)
        for part in match[2].split(".")
    )
    return (release, 0, prerelease, "")
