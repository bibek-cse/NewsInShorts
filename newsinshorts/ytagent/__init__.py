"""Hook scorer and title linter from the YouTube agent skill pack
(https://github.com/Jakeschincariol/youtube-agent-skill, MIT licence, see LICENSE in this folder).

Used here only to choose between options the writer already fact-checked. A high score is not a promise:
the authors calibrated it on 74 real hooks and say it separates bad hooks from real ones, not hits from misses."""
from .hookscore import score as _hook
from .title import check as _title


def hook_score(line):
    """0-100 verdict for a spoken first line."""
    return _hook(line)[1]


def best_hook(options):
    """The highest-scoring hook, ties going to the earlier (the writer's own pick)."""
    options = [o for o in options if o and o.strip()]
    return max(options, key=lambda o: (hook_score(o), -options.index(o))) if options else None


def title_score(title, thumb=None):
    return _title(title, thumb)["score"]
