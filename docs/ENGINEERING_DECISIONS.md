# Engineering decisions

This document explains the main design choices in RetailPulse and the trade-offs they introduce.

## 1. Synthetic source data instead of a live external API

**Decision:** generate deterministic CSV batches locally.

**Reason:** the entire pipeline can be demonstrated without credentials, rate limits, unstable third-party APIs or real customer data. A fixed logical date and batch identity make runs repeatable.

**Trade-off:** the source connector does not model every operational concern of a real retailer integration. A production extension could replace or complement the generator with an API, object-storage landing zone, CDC feed or event stream.

## 2. Bootstrap history followed by daily increments

**Decision:** the first warehouse load creates a 30-day history; subsequent daily runs create one-day batches.

**Reason:** the initial run gives the dashboard enough history for meaningful time-series analysis, while later scheduled runs demonstrate incremental ingestion.

**Trade-off:** the generator is deliberately scoped to a compact portfolio workload: 5,000 bootstrap orders and 200 new orders per daily batch.

## 3. Manifest-backed validation before loading

**Decision:** validate file hashes, sizes, headers, row counts, keys, relationships, enumerations, numeric ranges and payment reconciliation before touching warehouse tables.

**Reason:** it makes data contracts explicit and rejects malformed batches at the pipeline boundary, before transformations or reporting can hide the source issue.

**Trade-off:** strict contracts need to evolve alongside the source schema; a future production integration would need versioned contracts and an explicit schema-evolution policy.

## 4. PostgreSQL `COPY` plus a transaction

**Decision:** bulk-copy each CSV into temporary staging tables, then merge reference entities and insert transaction rows inside a database transaction.

**Reason:** `COPY` is efficient for batch ingestion, while the transaction keeps the warehouse from being left with a partially applied batch.

**Trade-off:** this implementation is optimized for a single local PostgreSQL warehouse, rather than a distributed lakehouse or streaming platform.

## 5. Airflow `LocalExecutor` for a single-machine environment

**Decision:** use the Airflow 3 API server, scheduler, DAG processor and triggerer with `LocalExecutor`.

**Reason:** this demonstrates a real orchestration lifecycle, scheduling, retries and task logs while keeping the project runnable on a developer machine.

**Trade-off:** `LocalExecutor` and the Compose deployment are not intended for horizontal production-scale task execution.

## 6. dbt layers and a three-day incremental lookback

**Decision:** separate staging, intermediate calculations, facts/dimensions and marts. The order fact is incremental and reprocesses a three-day lookback window.

**Reason:** the layers keep source cleanup, line-item economics and business metrics independently understandable. The lookback can absorb a limited amount of late-arriving or corrected source data without rebuilding the entire fact on every daily run.

**Trade-off:** records arriving later than the lookback need a targeted/full refresh strategy, and every incremental model needs a stable unique key and tested update semantics.

## 7. A report-file boundary between warehouse and dashboard

**Decision:** the report publisher writes JSON/CSV; Streamlit reads the files from a read-only mount rather than querying PostgreSQL.

**Reason:** analytics presentation is decoupled from the warehouse schema and the dashboard needs no database credentials. The same report can also be inspected, downloaded or consumed by another client.

**Trade-off:** dashboard data refreshes when the pipeline republishes the report (or the user refreshes the UI); it is not a live SQL query. The current report schema is versioned to make its contract explicit.

## 8. Local security defaults and repository hygiene

**Decision:** bind service ports to loopback, keep secrets in the Git-ignored `.env`, exclude generated batches/reports, and mount dashboard inputs read-only.

**Reason:** portfolio demos should be safe to run locally without accidentally publishing passwords or synthetic customer-level extracts.

**Trade-off:** a public deployment would need real authentication, secret management, network controls and an operational security review.

## 9. Layered testing

**Decision:** combine Python unit tests, static project validation, GitHub Actions and dbt tests in the integration pipeline.

**Reason:** no single test layer catches every failure. Unit tests cover generator/validation behavior, configuration checks catch project wiring mistakes, and dbt tests validate transformed warehouse outputs.

**Trade-off:** the CI workflow does not spin up the full Docker/Airflow/PostgreSQL stack; that end-to-end integration is exercised by running the local pipeline.
