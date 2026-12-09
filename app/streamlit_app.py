"""Convenience launcher for the Streamlit review UI.

    streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from maskmydocs.ui.streamlit_app import main  # noqa: E402

main()
