import json
from pathlib import Path


DATA_FILE = Path("data/items.jsonl")


def load_items():
    items = []

    with open(DATA_FILE, "r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                items.append(json.loads(line))

    return items


def main():
    items = load_items()

    print(f"Loaded {len(items)} items.")

    for item in items:
        print(f"{item['id']}: {item['question']}")


if __name__ == "__main__":
    main()