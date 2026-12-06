---
# === CORE IDENTITY ===
name: senior-data-engineer
title: Senior Data Engineer Skill Package
description: Production-grade guidance for designing and operating batch and streaming data systems with semantic correctness, data quality, and scalable infrastructure.
domain: engineering
subdomain: data-engineering

# === WEBSITE DISPLAY ===
difficulty: advanced
time-saved: "TODO: Quantify time savings"
frequency: "TODO: Estimate usage frequency"
use-cases:
  - Designing data pipelines for ETL/ELT processes
  - Building data warehouses and data lakes
  - Implementing data quality and governance frameworks
  - Creating analytics dashboards and reporting
  - Building real-time streaming pipelines with Kafka and Flink
  - Implementing exactly-once streaming semantics
  - Monitoring streaming quality (consumer lag, data freshness, schema drift)

# === RELATIONSHIPS ===
related-agents: []
related-skills: []
related-commands: []
orchestrated-by: []

# === TECHNICAL ===
dependencies:
  scripts: []
  references: []
  assets: []
compatibility: "Python 3.8+; platforms: macos, linux, windows"
tech-stack:
  - Python
  - SQL
  - Apache Spark
  - Airflow
  - dbt
  - Apache Kafka
  - Apache Flink
  - AWS Kinesis
  - Spark Structured Streaming
  - Kafka Streams
  - PostgreSQL
  - BigQuery
  - Snowflake
  - Docker
  - Schema Registry

# === EXAMPLES ===
examples:
  -
    title: Example Usage
    input: "TODO: Add example input for senior-data-engineer"
    output: "TODO: Add expected output"

# === ANALYTICS ===
stats:
  downloads: 0
  stars: 0
  rating: 0.0
  reviews: 0

# === VERSIONING ===
version: v2.0.0
author: Claude Skills Team
contributors: []
created: 2025-10-20
updated: 2025-12-16
license: MIT

# === DISCOVERABILITY ===
tags: [architecture, data, design, engineer, engineering, senior, streaming, kafka, flink, real-time]
featured: false
verified: true
---
# Senior Data Engineer

## Key Workflows

#### Output-Eligibility Gate (Keyed Aggregations)

When a task requires emitting **one final result per key** (e.g., per job/session/entity) **only after a completion condition is satisfied**, treat the completion condition as a *hard eligibility gate*, not a heuristic.

Before implementing:

1. **Write an explicit eligibility statement** (one sentence) answering:
   “Under exactly what event(s) or state(s) is output allowed to be produced for a key?”

2. **Separate three predicates and keep them distinct:**
   - **Contributing-event predicate:** which events update state / aggregates.
   - **Boundary/segmentation predicate (if applicable):** what splits observations into distinct groups (e.g., inactivity gap, window boundary).
   - **Output-eligibility predicate:** the exact condition that permits emitting output.

3. **Do not broaden eligibility.**
   If the specification says “once the job has finished”, do not emit on other terminal-like events (cancel/kill/fail) unless the spec explicitly defines them as equivalent.

4. **If event time / watermarks affect the eligibility gate, prove completeness.**
   If the plan uses event-time windows, timers, or joins across multiple event-time streams, write down what must be true for all eligible keys to be emitted (e.g., “the operator watermark will advance past all relevant window ends”), and validate it against the pipeline topology (window emission, connected-stream watermark alignment, idleness).

Validation checklist before declaring done:

- A key with contributing events but **without** the eligibility condition produces **no output**.
- A key with contributing events and the eligibility condition produces **exactly one** output.
- Verify **key set correctness** (no extra keys) in addition to verifying aggregate values.

This gate prevents a common failure mode: producing plausible aggregates for keys that should not be emitted yet (or ever), which can pass spot-checks but fail evaluation.

---

## Operations

### Bounded event-time correctness in Flink (finite inputs)

For **finite** datasets (files, bounded Kafka, test fixtures), prefer a design where correctness follows from the bounded input and deterministic relational operations, not from an event-time “wait until a timer fires” gate.

**Avoid using event-time timers as end-of-input proxies**, especially:
- `registerEventTimeTimer(Long.MAX_VALUE)` (may never fire in bounded mode if the final watermark does not reach the exact timestamp).
- Timer gating on `union()`/`connect()` streams where completeness depends on watermark alignment or an idle stream.

```python
# Pseudocode: compute aggregates first, then gate output via a deterministic join.
per_key_value = compute_event_time_aggregates(activity_events)
eligible_keys = compute_eligible_keys(lifecycle_events)
result = deterministic_join_or_filter(per_key_value, eligible_keys)
write(result)
```

Decision rule: If the job must output **one final value per key** from **bounded** inputs, do not use event-time timers (or connected-stream watermarks) to mean “all relevant events have been seen”; gate output via a join/semijoin/key-set intersection against the eligible keys.

Read references/flink-bounded-event-time.md when you combine event-time windows with lifecycle/completion events and are considering `connect()`/`CoProcessFunction`, `union()`, or event-time timers for “final output”. Skip when the problem is truly unbounded and you are intentionally emitting incremental updates.

---

## Common Pitfalls

- Treating a completion condition as “probably satisfied after waiting X minutes” instead of proving a deterministic eligibility gate.
- Using event-time timers as a surrogate for completeness: window outputs depend on watermark progress, and `union()`/`connect()` watermark alignment or idleness can prevent windows closing or timers firing.
- Declaring success without an end-to-end verification step (run on a small fixture, inspect outputs, or reconcile counts/keys).

---

## Reference Documentation

### Frameworks ([frameworks.md](references/frameworks.md))

Comprehensive data engineering frameworks and patterns:
- **Architecture Patterns:** Lambda, Kappa, Medallion, Microservices data architecture
- **Data Modeling:** Dimensional (Kimball), Data Vault 2.0, One Big Table
- **ETL/ELT Patterns:** Full load, incremental load, CDC, SCD, idempotent pipelines
- **Data Quality:** Complete framework covering all quality dimensions
- **DataOps:** CI/CD for data pipelines, testing strategies, monitoring
- **Orchestration:** Airflow DAG patterns, backfill strategies
- **Real-Time Streaming:** Stateful processing, stream joins, windowing strategies, exactly-once semantics, event time processing, watermarks, backpressure, Apache Flink patterns, AWS Kinesis patterns, CDC for streaming
- **Governance:** Data catalog, lineage tracking, access control

### Templates ([templates.md](references/templates.md))

Production-ready code templates and examples:
- **Airflow DAGs:** Complete ETL DAG, incremental load, dynamic task generation
- **Spark Jobs:** Batch processing, streaming, optimized configurations
- **dbt Models:** Staging, intermediate, fact tables, dimensions with SCD Type 2
- **SQL Patterns:** Incremental merge (upsert), deduplication, date spine, window functions
- **Python Pipelines:** Data quality validation class, retry decorators, error handling
- **Real-Time Streaming:** Apache Flink DataStream jobs (Java), Kafka Streams applications, PyFlink templates, AWS Kinesis consumers, Docker Compose for streaming stack
- **Kafka Configs:** Producer/consumer properties templates, topic configurations, security configurations
- **Docker:** Dockerfiles for data pipelines, Docker Compose for local development including streaming stack (Kafka, Flink, Schema Registry)
- **Configuration:** dbt project config, Spark configuration, Airflow variables, streaming pipeline YAML
- **Testing:** pytest fixtures, integration tests, data quality tests

### Tools ([tools.md](references/tools.md))

Python automation tool documentation:
- **pipeline_orchestrator.py:** Complete usage guide, configuration format, DAG templates
- **data_quality_validator.py:** Validation rules, dimension checks, Great Expectations integration
- **etl_performance_optimizer.py:** Performance analysis, query optimization, Spark tuning
- **stream_processor.py:** Streaming pipeline configuration, validation, job scaffolding generation
- **streaming_quality_validator.py:** Consumer lag, data freshness, schema drift, throughput monitoring
- **kafka_config_generator.py:** Topic, producer, consumer, Kafka Streams, and Connect configurations
- **Integration Patterns:** Airflow, dbt, CI/CD, monitoring systems, Prometheus
- **Best Practices:** Configuration management, error handling, performance, monitoring, streaming quality

---

**Version:** 2.0.0
**Last Updated:** December 16, 2025
