"""Error taxonomy and the fixed exit-code contract.

Only cli.py catches and renders these. No module prints a traceback or an
internal absolute path.
"""

from __future__ import annotations

EXIT_OK = 0
EXIT_DRIFT = 1
EXIT_INCONCLUSIVE = 2
EXIT_UNVERIFIED = 3
EXIT_INTEGRITY = 4
EXIT_USAGE = 5

# Highest priority first. Used by report.render to pick the single exit code.
EXIT_PRECEDENCE = (
    EXIT_USAGE,
    EXIT_INTEGRITY,
    EXIT_INCONCLUSIVE,
    EXIT_DRIFT,
    EXIT_UNVERIFIED,
    EXIT_OK,
)

EXIT_NAMES = {
    EXIT_OK: "CLEAN",
    EXIT_DRIFT: "DRIFT",
    EXIT_INCONCLUSIVE: "INCONCLUSIVE",
    EXIT_UNVERIFIED: "UNVERIFIED",
    EXIT_INTEGRITY: "INTEGRITY",
    EXIT_USAGE: "USAGE",
}


class WitnessError(Exception):
    code = "E_INTERNAL"
    exit_code = EXIT_USAGE
    remediation = "Check the command and try again."

    def __init__(self, message: str, *, remediation: str | None = None) -> None:
        # The message is deliberately short and must never contain an absolute
        # path, an environment value, or exception internals.
        self.message = message
        if remediation is not None:
            self.remediation = remediation
        super().__init__(message)

    def render(self) -> bytes:
        line = f"{self.code}: {self.message}\n{self.remediation}\n"
        return line.encode("utf-8", "replace")


class PathError(WitnessError):
    code = "E_PATH"
    exit_code = EXIT_USAGE
    remediation = "Use paths relative to --root, without '..' or symlinks."


class RootError(WitnessError):
    code = "E_ROOT"
    exit_code = EXIT_USAGE
    remediation = "Point --root at an existing directory."


class ManifestError(WitnessError):
    code = "E_MANIFEST"
    exit_code = EXIT_USAGE
    remediation = "Run 'witness init' or fix .witness/manifest.json."


class StateError(WitnessError):
    code = "E_STATE"
    exit_code = EXIT_USAGE
    remediation = "Run 'witness lock' to create fresh state."


class IntegrityError(WitnessError):
    code = "E_INTEGRITY"
    exit_code = EXIT_INTEGRITY
    remediation = "Rebuild the receipt with 'witness lock'; do not edit state by hand."


class LimitError(WitnessError):
    code = "E_LIMIT"
    exit_code = EXIT_USAGE
    remediation = "Reduce the repository size or raise the documented limit."


class IOFailure(WitnessError):
    code = "E_IO"
    exit_code = EXIT_USAGE
    remediation = "Check filesystem permissions and available space."


class UsageError(WitnessError):
    code = "E_USAGE"
    exit_code = EXIT_USAGE
    remediation = "Run 'witness --help' for the command list."


def pick_exit(candidates: list[int]) -> int:
    """Return the highest-priority exit code from the observed conditions."""
    present = set(candidates)
    for code in EXIT_PRECEDENCE:
        if code in present:
            return code
    return EXIT_OK
