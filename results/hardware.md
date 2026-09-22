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

- GPU: NVIDIA GeForce RTX 3060 12 GB
- RAM: 16 GB DDR4
- CPU: Intel Core i3-12100F
- Operating system: Windows
- Python: 3.12.1
- Ollama CLI: 0.4.0
- Ollama Python package: 0.6.2

## Benchmark Settings

- Benchmark date: 2026-09-22
- Temperature: 0
- Visible output-token limit: 32
- Requests: sequential
- Development items: 10
- Official test items: 50
- Measured calls per model: 50
- Prompt: identical across models
- Output format: VALUE|UNIT
- Parser: identical across models
- Scoring: automatic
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