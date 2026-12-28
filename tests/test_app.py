from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not (ROOT / "data" / "weather.duckdb").exists(),
                    reason="needs a locally built database")
def test_dashboard_renders_without_errors():
    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    assert not app.exception
    app.multiselect[0].unselect("London").run()
    assert not app.exception
    app.multiselect[0].set_value([]).run()
    assert not app.exception
