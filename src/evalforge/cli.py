import argparse
from pathlib import Path

from .models import Config, Gates, Prompt
from .seed import seed
from .store import Store


def demo(db, progress=None):
    d = seed()
    if not db.query("select id from datasets where id=?", d.fingerprint):
        db.add_dataset(d)
    ids = []
    for i, profile in enumerate(("baseline", "improved", "regressed")):
        name = "Dispatch simulation"
        version = str(i + 1)
        found = db.query("select id from prompts where name=? and version=?", name, version)
        p = (
            found[0]["id"]
            if found
            else db.add_prompt(
                Prompt(
                    name=name,
                    version=version,
                    model="simulator",
                    instruction=[
                        "Answer the task.",
                        "Check all constraints before answering.",
                        "Give a short answer.",
                    ][i],
                    description=profile + " simulation",
                )
            )
        )
        ids.append(db.execute(Config(dataset=d.fingerprint, prompt=p, profile=profile), progress))
    db.select(ids[0])
    for b in ids[1:]:
        db.assessment(ids[0], b, Gates())
    return ids


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["demo", "api", "ui", "init"])
    args = parser.parse_args()
    db = Store()
    db.init()
    if args.action == "demo":
        print("Simulated runs", demo(db))
    if args.action == "api":
        import uvicorn

        uvicorn.run("evalforge.api:app", host="127.0.0.1")
    if args.action == "ui":
        import sys

        from streamlit.web import cli

        sys.argv = [
            "streamlit",
            "run",
            str(Path(__file__).with_name("dashboard.py")),
            "--server.address=127.0.0.1",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
            "--theme.base=light",
            "--theme.primaryColor=#713ac0",
            "--theme.backgroundColor=#faf9f5",
            "--theme.secondaryBackgroundColor=#efede8",
            "--theme.textColor=#291d35",
        ]
        cli.main()
