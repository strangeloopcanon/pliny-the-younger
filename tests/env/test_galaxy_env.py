from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from env.galaxy_env import GalaxyDAGEnv

DAG_PATH = ROOT / "dags" / "galaxy" / "smoke-test.json"


@pytest.fixture
def env(tmp_path):
    return GalaxyDAGEnv(str(DAG_PATH), runs_root=str(tmp_path))


def test_reset(env):
    state = env.reset()
    assert state["done_ids"] == []
    assert state["runnable_ids"] == [1]
    assert Path(state["run_dir"]).exists()


def test_runnable_and_step(env):
    env.reset()
    assert env.runnable() == [1]
    # step 2 before 1 should fail
    assert not env.step(2)["ok"]
    res1 = env.step(1)
    assert res1["ok"]
    assert env.runnable() == [2]
    # created files exist
    for rel in res1["created"]:
        assert (Path(env.run_dir) / rel).exists()
    res2 = env.step(2)
    assert res2["ok"]
    assert env.complete()


def test_complete(env):
    env.reset()
    while env.runnable():
        env.step(env.runnable()[0])
    assert env.complete()
