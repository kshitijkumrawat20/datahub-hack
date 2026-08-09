# DataHub Incident Postmortem: Freshness & Schema Failure in `nyc-taxi` Pipeline

**Incident Date:** 2026-08-09  
**Status:** Resolved & Written to DataHub Context Graph  
**Target Asset URN:** `urn:li:dataset:(urn:li:dataPlatform:bigquery,nyc-taxi.raw.yellow_trips,PROD)`  
**Investigated By:** DataHub Incident Copilot (Autonomous Lineage Agent)

---

## 1. Executive Summary

A critical pipeline stall was detected in the 3-stage `nyc-taxi` data processing pipeline. The downstream reporting table `nyc-taxi.analytics.monthly_revenue_summary` stopped updating due to an unannounced upstream column schema shift and freshness lag in the raw ingestion layer (`nyc-taxi.raw.yellow_trips`).

The DataHub Incident Copilot traversed the 3-hop lineage graph, identified the exact root cause table and schema anomaly, updated the asset metadata, attached incident tags in DataHub, filed a formal incident document, and emitted a preventive dbt source freshness check.

---

## 2. Root Cause Analysis

- **Root Cause Entity:** `nyc-taxi.raw.yellow_trips`
- **Failure Mechanism:** 
  1. The ingestion job stopped streaming new records at `2026-08-08 14:00:00 UTC` (stale by 26+ hours).
  2. An upstream schema change renamed `dropoff_datetime` to `tpep_dropoff_datetime` without updating downstream transformation queries in `nyc-taxi.staging.stg_yellow_trips`.
- **Lineage Depth:** 3 hops (`raw.yellow_trips` → `staging.stg_yellow_trips` → `analytics.monthly_revenue_summary`)

---

## 3. Blast Radius Assessment

The failure impacted the following downstream graph nodes:
- `urn:li:dataset:(urn:li:dataPlatform:bigquery,nyc-taxi.staging.stg_yellow_trips,PROD)` (Stale / Failed transform)
- `urn:li:dataset:(urn:li:dataPlatform:bigquery,nyc-taxi.analytics.monthly_revenue_summary,PROD)` (Stale reporting table)
- `urn:li:corpuser:finance-team` (Owner / Primary Consumer)

---

## 4. DataHub Graph Write-Back Execution

To ensure all team members and future AI agents inherit this context, the following actions were committed back to DataHub:

1. **Tags Applied:**
   - `incident`
   - `stale_upstream`
   - `schema_mismatch`
2. **Asset Description Updated:**
   - Added banner: `[INCIDENT 2026-08-09] Freshness stall & schema shift detected in yellow_trips. Downstream monthly_revenue_summary impacted.`
3. **Saved Document:**
   - Filed incident postmortem document under DataHub Shared Documents (ID: `doc-inc-nyc-taxi-20260809`).

---

## 5. Preventive Safeguard (dbt Freshness Test)

A preventive dbt source freshness test was auto-generated to catch this failure mode within 12 hours:

```yaml
version: 2

sources:
  - name: nyc_taxi_raw
    database: nyc-taxi
    schema: raw
    tables:
      - name: yellow_trips
        loaded_at_field: tpep_dropoff_datetime
        freshness:
          warn_after: {count: 6, period: hour}
          error_after: {count: 12, period: hour}
        columns:
          - name: tpep_pickup_datetime
            tests:
              - not_null
          - name: tpep_dropoff_datetime
            tests:
              - not_null
          - name: trip_distance
            tests:
              - not_null
```
