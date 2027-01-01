# 8. Declarative supervision and restart policy

| | |
| --- | --- |
| Route | runtime |
| Current owner | [Lifecycle and supervised restart](../architecture/runtime-authority.md#lifecycle-and-supervised-restart) |
| Related exploration | [Lifecycle and QoS](38-lifecycle-qos-contracts.md), [resource accounts](25-resource-accounts.md), and the [safety envelope](36-safety-envelope.md) |

## Motivation

[`contracts/lifecycle-policy/v1/`](../../contracts/lifecycle-policy/v1/schema.zt)
declares restart policy as generation data. Each instance has restart causes,
an attempt bound, and a backoff. A userspace supervisor decides each restart.
The root refuses an early restart and a restart past the bound. Each restart
constructs a fresh instance, so no capability survives the old task.
`just lifecycle_restart_check` owns that evidence.

The generation therefore holds the restart budget, and a supervisor cannot
widen it. The current owner page states that mechanism.

This entry keeps the restart questions that the contract does not answer. A
robot runs for a long time, and a controller can fault while an actuator moves.

## Open questions

- `attempts` is a total, not a rate. Does a robot that runs for weeks need a
  bound per time window?
- The contract declares three causes: exit, fault, and unhealthy. It omits
  timeout and peer death because no mechanism produces them. Which cause does a
  detection of [entry 38](38-lifecycle-qos-contracts.md) record?
- What acts when an instance exhausts its bound? The contract records one
  terminal state for the graph and names no actor.
- Health dependencies gate the first spawn. Does the dependency graph also
  order restarts? Entry 38 owns the reaction of a dependent.
- Parameter values and the last terminal cause persist per instance. How does a
  composition declare other state that a restart keeps, such as a calibration
  of [entry 37](37-hardware-services.md)?
- What does a caller observe for a request in flight to an instance that
  restarts? The fabric emits `peerDead` today.
- What holds an actuator while its controller restarts? The command lease of
  [entry 36](36-safety-envelope.md) is one candidate.
- Does a restart charge an account of the supervisor?
  [Entry 25](25-resource-accounts.md) owns the account.
