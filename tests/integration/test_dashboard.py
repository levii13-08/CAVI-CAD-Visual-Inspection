import pytest


def test_dashboard_runs_shared_inspection(project_root):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    dashboard=AppTest.from_file(str(project_root/"app.py"),default_timeout=75).run()
    assert not dashboard.exception
    dashboard.selectbox[1].select_index(1).run()
    dashboard.button[0].click().run(timeout=75)
    assert not dashboard.exception
    assert not dashboard.error
    assert dashboard.metric[0].value=="32"
    assert len(dashboard.get("download_button"))==5
