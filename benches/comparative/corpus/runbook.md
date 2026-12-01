# API runbook

## Purpose

This runbook covers the checkout API rollback procedure. Read it before
changing production configuration.

## Rollback

ROLLBACK COMMAND: kubectl rollout undo deployment/api

Verify with `kubectl rollout status deployment/api` and confirm that the
error rate returns below 1%.

## Notes

The rollback window is five minutes. Escalate to the on-call engineer if
the error rate stays above 1% after the rollback completes.

## Reference

```bash
kubectl get deploy api -o jsonpath='{.status.replicas}'
```
