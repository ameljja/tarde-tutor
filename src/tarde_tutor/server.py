"""The app for Vercel, which looks for a ready `app` (see [tool.vercel] in pyproject.toml).

It is open to the whole internet, so it does not start without the settings that protect it.
"""

import os

from tarde_tutor.api import create_app

if missing := [name for name in ("TUTOR_SECRET", "TUTOR_DB") if not os.environ.get(name)]:
    raise RuntimeError(f"Missing settings: {', '.join(missing)}")

app = create_app()
