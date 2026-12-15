"""Load test where every virtual user is a persona: impatient people click fast, patient people linger.
Runs the Locust engine headless. Only test sites you own or are authorised to test."""
import json, os, subprocess, sys, tempfile

LOCUSTFILE = '''
import random
from locust import HttpUser, task, between
from allora_testers.personas import make_persona

PATHS = {paths!r}

class PersonaUser(HttpUser):
    def on_start(self):
        self.persona = make_persona(random.randrange(10**9), {seed!r})
        self.headers = {{"User-Agent": f"ALLORA-Tester ({{self.persona.device}})",
                        "Accept-Language": self.persona.language}}

    def wait_time(self):
        p = self.persona.patience_seconds
        return random.uniform(p * 0.5, p * 1.5)

    @task
    def browse(self):
        path = random.choice(PATHS)
        with self.client.get(path, headers=self.headers, name=path, catch_response=True) as r:
            if r.status_code >= 400:
                r.failure(f"HTTP {{r.status_code}}")
'''

def run(host: str, users: int, spawn_rate: int = 50, duration: str = "1m", paths=("/",), seed="allora", out_prefix="allora_load"):
    f = tempfile.NamedTemporaryFile("w", suffix="_locustfile.py", delete=False)
    f.write(LOCUSTFILE.format(paths=list(paths), seed=seed)); f.close()
    env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    cmd = [sys.executable, "-m", "locust", "-f", f.name, "--headless", "-H", host, "-u", str(users), "-r", str(spawn_rate),
           "-t", duration, "--csv", out_prefix, "--only-summary"]
    subprocess.run(cmd, env=env, check=False)
    return f"{out_prefix}_stats.csv"
