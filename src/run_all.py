"""
Run the whole benchmark with one command:

    python src/run_all.py

Calls the three models on the 50 test items, then
builds the summary and the cost table.
"""

import subprocess
import sys


STEPS = [
    ["src/run.py", "--provider", "ollama"],
    ["src/run.py", "--provider", "groq"],
    # Resumable: if the free-tier quota runs out,
    # progress is saved and this command can be
    # run again later.
    ["src/run.py", "--provider", "gemini"],
    ["src/score.py"],
    ["src/cost.py"],
]


def main():
    for step in STEPS:
        print()
        print(">>> python " + " ".join(step))

        subprocess.run(
            [sys.executable, *step],
            check=True,
        )


if __name__ == "__main__":
    main()
