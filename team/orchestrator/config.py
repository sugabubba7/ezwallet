"""The `team:` block of config.yaml. Policy lives in the file, never in the model or in a worker's answer."""
from dataclasses import dataclass
from pathlib import Path

import yaml

RESOURCES = ("max_steps", "max_fetches", "max_tokens")


@dataclass(frozen=True)
class WorkerCfg:
    name: str
    url: str
    token: str
    time_budget_ms: int


@dataclass(frozen=True)
class Network:
    margin_ms: int
    wake_max_seconds: float
    wake_poll_seconds: float
    max_attempts: int
    base_delay_seconds: float
    max_delay_seconds: float
    max_retry_after_seconds: float


@dataclass(frozen=True)
class TeamCfg:
    total: dict  # max_steps, max_fetches, max_tokens for the whole run
    researcher_share: dict  # fractions of each resource; the verifier gets the remainder
    researcher: WorkerCfg
    verifier: WorkerCfg
    network: Network

    def split(self) -> tuple[dict, dict]:
        """(researcher share, verifier share). Whole numbers that add up to exactly the total."""
        r = {k: int(self.total[k] * self.researcher_share[k]) for k in RESOURCES}
        v = {k: self.total[k] - r[k] for k in RESOURCES}
        return r, v


def load_team(path: Path, env: dict) -> TeamCfg:
    raw = yaml.safe_load(Path(path).read_text())["team"]

    def worker(name: str) -> WorkerCfg:
        w = raw[name]
        url = env.get(w["url_env"], "").strip().rstrip("/")
        token = env.get(w["token_env"], "").strip()
        if not url or not token:
            raise ValueError(f"{w['url_env']} and {w['token_env']} must be set (see .env.example)")
        return WorkerCfg(name, url, token, int(w["time_budget_ms"]))

    share = raw["researcher_share"]
    if not all(0 < share[k] < 1 for k in RESOURCES):
        raise ValueError("config.yaml team.researcher_share: each fraction must be between 0 and 1")
    return TeamCfg(total={k: int(raw["budget"][k]) for k in RESOURCES}, researcher_share={k: float(share[k]) for k in RESOURCES},
                   researcher=worker("researcher"), verifier=worker("verifier"), network=Network(**raw["network"]))
