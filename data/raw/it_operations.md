# IT Operations Runbook

## Incident Severity

SEV1 incidents mean production service is unavailable or customer data integrity is at risk. The on-call engineer must acknowledge within 10 minutes, create an incident channel, and notify the incident commander.

SEV2 incidents mean important features are degraded but a workaround exists. The on-call engineer must acknowledge within 30 minutes and publish an internal status update every hour.

## Backup and Recovery

Core databases are backed up every six hours. The recovery point objective, RPO, is six hours. The recovery time objective, RTO, is four hours for core services.

## Deployment Rollback

If error rate exceeds 2% for five consecutive minutes after deployment, the release owner must pause rollout and run the rollback workflow. Rollback requires recording the failed version, reason, and verification result.

## Monitoring

Critical alerts include API error rate, p95 latency, queue backlog, disk usage, and database replication lag. Alert noise should be reviewed every sprint.
