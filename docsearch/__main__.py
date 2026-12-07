import sys

# Never crash on a character the console cannot show (e.g. output redirected on Windows).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

if "--check" in sys.argv[1:]:
    # Runs before the main CLI is imported, so it works even when packages are missing.
    from .check import run_check
    sys.exit(run_check())

from .cli import main

sys.exit(main())
