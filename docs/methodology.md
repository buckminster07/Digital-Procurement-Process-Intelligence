# Methodology

## Scope

The unit of analysis is a purchase-order item. An activity is a recorded event type. Sorting its events reconstructs an observed trace. The source order within each trace breaks equal-timestamp ties; it does not establish physical precedence for simultaneous events.

## Cleaning

Essential fields are case ID, activity and timestamp. IDs and activity labels are trimmed. Timestamps are parsed in UTC. The allowed calendar years default to 2018–2020, an analysis assumption which can be changed with `--start-year` and `--end-year`. A bad event causes its whole identified case to be excluded, preserving the integrity of retained traces. Missing case IDs cannot be grouped and those rows are excluded. Duplicate-looking records remain in the table and are counted in the audit. No checksum or data-identity match is inferred from source counts alone.

## Descriptive measures

Waiting time is the timestamp gap between adjacent events. It can include working time, queues, payment terms and unrecorded work. Excess wait is the nonnegative amount above the full-log median for the same directed activity pair. Shares are computed from the total excess across all measured handoffs. Aggregating these values by complete observed trace ranks workflows; open traces can grow later. These retrospective benchmarks never enter model features.

Rework is a declared proxy based on price changes, quantity changes and payment-block removal. A repeated goods receipt can be a valid partial delivery. The pipeline does not infer fraud, avoidable cost, or an actual SLA breach from these indicators.

## Prediction target

At each event strictly before the first `Clear Invoice`, predict the time to that clearance in days. Later invoice clearances are outside this target. An item with no observed clearance provides no target and is excluded from supervised training. Consignment, deleted items, partially settled items and permanently open cases can have different endpoints. This creates a completed-case selection bias; evaluation does not establish accuracy for all open flows.

## Features and evaluation

Inputs are current activity, number of recorded steps, time since the first observed event, last event gap, and cumulative rework proxy count. No final case duration, final event count, clearance timestamp or future event enters the feature matrix. Missing/unknown test activities use LightGBM's missing-category handling.

The cutoff is the 80th percentile of case start timestamps. Training contains cleared cases whose first clearance was before the cutoff. Test cases start at or after the cutoff. Training and test case IDs are disjoint. Cases spanning the cutoff are not used in this evaluation. Hyperparameters are fixed in advance; no test-set tuning or early stopping occurs. For iterative model selection, add a separate earlier validation window and retain an untouched final test window.

The baseline predicts the training median remaining time per activity, with a global training median fallback. MAE is measured in days. Prediction-point MAE gives long traces more weight. Case-weighted MAE averages errors within each item before averaging across items. Uncertainty intervals, drift monitoring and survival modeling are future extensions.

## Historical review queue

The queue uses events recorded on or before the cutoff. Cases with an observed clearance or deletion at that date are removed. Each remaining item has its latest observed activity, age and time since last activity. Predictions are anchored to the latest event timestamp, not regenerated as though inactivity itself were a newly observed event. An estimated date already in the past is flagged. Candidate-open status requires business review because some item categories have other settlement mechanisms.

## Reproducibility

Demo random seed is 42. Source labels, quality counts, target, feature list, category mapping and evaluation date are saved in `summary.json`. Raw data is not committed. Record the Git commit and Python package versions with any real-data results you publish. Verify dataset terms at the linked source before redistribution.
