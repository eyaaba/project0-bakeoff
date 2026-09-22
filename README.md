# Project 0 — Bake-Off

CS496 AI Engineering  
Mediterranean Institute of Technology  
Fall 2026

## Overview

This project compares three language-model deployment approaches on a deterministic unit-conversion task.

The benchmark measures:

- Accuracy
- Parse errors
- Refusals
- Timeouts
- p50 latency
- p95 latency
- Token usage
- Local generation speed
- Estimated cost per 1,000 requests
- Estimated cost at 100x traffic

The evaluation harness is the main deliverable.

## Task

Each model solves unit-conversion word problems and must return exactly:

```text
VALUE|UNIT