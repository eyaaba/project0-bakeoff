# Local Model Hardware and Software

## Model

- Model: Llama 3
- Parameters: 8.0B
- Quantization: Q4_0
- Context length: 8192
- Runtime: Ollama
- Ollama model tag: llama3:latest
- Inference type: Local / self-hosted

## Hardware

- CPU: 11th Gen Intel Core i7
- Inference device: CPU only
- Dedicated GPU used for inference: None
- Approximate computer cost: 1000 TND
- Operating system: Windows
- Python: 3.12.1
- Ollama CLI: 0.4.0
- Ollama Python package: 0.6.2

## Benchmark Settings

- Benchmark date: 2026-09-22
- Temperature: 0
- Output-token limit: 256 in the final harness (same for all three models). The Llama run used 32, but its longest answer was 7 tokens, so the limit never cut an answer off and the results are the same
- Request timeout: 60 s
- Warm-up: one unrecorded request before the timed run (the first measured Llama call took 3.6 s, in line with the others, so no cold start was recorded)
- Requests: sequential
- Development items: 10
- Official test items: 50
- Measured calls per model: 50
- Prompt: identical across models
- Output format: VALUE|UNIT
- Parser: identical across models
- Numeric tolerance: 0.01
- Unit matching: exact

## Local Performance

- Accuracy: 16/50 (32.0%)
- p50 latency: 4506.07 ms
- p95 latency: 7445.13 ms
- Average generation speed: 5.33 tokens/s
- Parse errors: 1
- Timeouts: 0
- Refusals: 0