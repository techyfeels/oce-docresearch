import sys

if "--check" in sys.argv[1:]:
    # Runs before the main CLI is imported, so it works even when packages are missing.
    from .check import run_check
    sys.exit(run_check())

from .cli import main

sys.exit(main())
