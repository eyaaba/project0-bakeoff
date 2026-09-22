SYSTEM_PROMPT = """You solve unit-conversion problems.

Return only the final answer in exactly this format:
VALUE|UNIT

Rules:
- VALUE must be a number.
- UNIT must be the requested unit.
- Do not include explanations.
- Do not include any other text.
"""


def build_prompt(question):
    return f"""Problem:
{question}

Answer:"""