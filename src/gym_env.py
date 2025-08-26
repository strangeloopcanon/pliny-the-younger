"""Gym wrapper for GalaxyDAGEnv.

This module exposes :class:`GalaxyGymEnv` implementing the :class:`gym.Env` interface
by delegating work to :class:`env.galaxy_env.GalaxyDAGEnv`.
"""
from __future__ import annotations

from typing import Any, Dict, Tuple

import gym
from gym import spaces
import numpy as np

from env.galaxy_env import GalaxyDAGEnv


class GalaxyGymEnv(gym.Env):
    """`gym.Env` wrapper around :class:`GalaxyDAGEnv`."""

    metadata = {"render.modes": ["human"]}

    def __init__(self, dag_path: str):
        super().__init__()
        self._core = GalaxyDAGEnv(dag_path)
        self._total = len(self._core.nodes)
        self.observation_space = spaces.Dict(
            {
                "done": spaces.MultiBinary(self._total),
                "runnable": spaces.MultiBinary(self._total),
            }
        )
        self.action_space = spaces.Discrete(self._total)

    def _obs(self, state: Dict[str, Any]) -> Dict[str, np.ndarray]:
        done = np.zeros(self._total, dtype=np.int8)
        done[state["done_ids"]] = 1
        runnable = np.zeros(self._total, dtype=np.int8)
        runnable[state["runnable_ids"]] = 1
        return {"done": done, "runnable": runnable}

    def reset(
        self, *, seed: int | None = None, options: Dict[str, Any] | None = None
    ) -> Tuple[Dict[str, np.ndarray], Dict[str, Any]]:
        state = self._core.reset()
        obs = self._obs(state)
        return obs, {}

    def step(
        self, action: int
    ) -> Tuple[Dict[str, np.ndarray], float, bool, bool, Dict[str, Any]]:
        result = self._core.step(int(action))
        obs = self._obs(self._core.state())
        reward = 1.0 if result.get("ok") else -1.0
        terminated = self._core.complete()
        info = {"result": result}
        return obs, reward, terminated, False, info

    def render(self) -> Dict[str, Any]:
        """Return current state for human inspection."""
        return self._core.state()
