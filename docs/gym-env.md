# Gym Wrapper For Galaxy DAG Env

The `GalaxyGymEnv` class adapts `GalaxyDAGEnv` to the `gym.Env` interface.
It exposes discrete actions for workflow nodes and observations for completed and runnable nodes.
Below is a minimal training loop using a random policy.

```python
from gym_env import GalaxyGymEnv

env = GalaxyGymEnv("dags/galaxy/example.json")
obs, info = env.reset()
for _ in range(100):
    action = env.action_space.sample()
    obs, reward, terminated, truncated, info = env.step(action)
    if terminated or truncated:
        break
env.render()
```
