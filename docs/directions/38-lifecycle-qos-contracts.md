# 38. Lifecycle and QoS: from declared to enforced

| | |
| --- | --- |
| Route | runtime |
| Current owner | [Lifecycle and supervised restart](../architecture/runtime-authority.md#lifecycle-and-supervised-restart) and [typed data fabric](../architecture/typed-data-fabric.md#time-qos-visibility-and-recording) |
| Enables | a planner that learns its sensor is stale; a deadline whose miss has a declared consequence; [entry 36](36-safety-envelope.md)'s command lease |

## Motivation

The vocabulary exists. [`lifecycle-policy/v1`](../../contracts/lifecycle-policy/v1/schema.zt)
declares eight lifecycle states, and a route participant declares reliability,
deadline, lifespan, and lease.

A robot needs these declarations to have consequences. A component that loses
its sensor must report `Degraded`, and the planner that depends on it must
learn that. A missed deadline on a control route must cause an action.

Today most of the declarations are labels and events. This entry is the set of
steps that give each one a reader and a consequence.

## Current state

| Declared today | What consumes it |
| --- | --- |
| Eight states and an admitted transition graph | The root refuses an unadmitted edge. Its one other consumer is the dependency gate at spawn. |
| `Configure` and `Degraded` | No system spec names either state. |
| Restart causes, attempts, and backoff | A userspace supervisor decides, and the root admits or refuses. |
| Participant QoS: reliability, durability, liveliness, depths, deadline, lifespan, lease | Admission refuses an incompatible pair. At run time the fabric emits an event. |
| `queueDepth` | The fabric records it and does not consume it ([coverage limits](../architecture/typed-data-fabric.md#coverage-limits)). |
| Scheduling class | The order of threads, with no CPU budget. |
| The ROS 2 QoS profile of [`rpi5-ros2-demo/v2`](../../contracts/rpi5-ros2-demo/v2/schema.zt) | A separate record. Nothing converts it to the fabric record. |

These mechanisms do not exist:

- An operation that reads the lifecycle state of another instance.
- A request from outside that configures or stops a component.
- A positive health report, a heartbeat, or a watchdog.
- A notice to a dependent that its dependency ended or restarted.
- A priority, an ordering across publishers, or a rate on a route.

A component advances only its own state. Timed QoS consumes a clock that a
component feeds to the fabric, and the gates feed simulated time. A missed
deadline emits `deadlineMissed` and changes nothing else.

## Design sketch

### A state has readers

A holder reads the state of a subject through a declared authority. The
authority follows the parameter model: it runs from one holder to one subject,
and omission denies. A wait-set source signals the holder when the state
changes.

### QoS events produce `Degraded`

The component-spec check already ties `Degraded` to a QoS policy that can
expire. The runtime link is missing. A component that receives
`deadlineMissed`, `livelinessLost`, or `peerDead` on a route it requires
advances to `Degraded`. A declared edge returns it to `Running`.

The component makes the transition. The root keeps its rule that a component
advances only its own state. A shared library helper maps an event to a
transition, so the policy stays in userspace.

### A dependent declares its reaction

`lifecyclePolicy.dependencies` gates a start and nothing later. A dependent
declares one reaction for each dependency state: continue, degrade, or stop.
The reaction arrives as a wait-set source.

The root restarts no group. [Entry 8](08-declarative-supervision.md) owns
restart strategy, and a supervisor executes it.

### A supervisor requests a transition

A ROS 2 managed node accepts configure, activate, deactivate, and shutdown
from an external manager. Here a supervisor requests a transition, and the
component performs it and advances its own state.

The request is a right on the supervision handle. The authorized stop that the
[instance lifetime decision](../decisions/instance-lifetime.md) names is one
such request. [Entry 36](36-safety-envelope.md) uses it.

### A deadline runs on real time and has a consequence

A product graph feeds timed QoS from the monotonic clock under
[clock authority](../architecture/runtime-authority.md#clock-and-timers). Each
route declares the consequence of a miss: an event only, a degraded
subscriber, or an actuator in its safe state.

A deadline is an observation, not a guarantee. A scheduling class orders
threads and reserves no CPU time. A latency guarantee needs the
[MCS proposal](../decisions/mcs-cpu-budgets.md).

### One QoS vocabulary for the fabric and ROS 2

Fabric admission refuses an incompatible requested and offered pair. The
`rmw_zenoh` graph rule matches a pair whatever its QoS
([Zenoh transport](../architecture/zenoh-transport.md)). The two rules
disagree for one topic.

A build step maps a ROS 2 profile to the fabric participant record. It refuses
a profile that the record cannot express. The
[Zenoh service decision](../decisions/zenoh-service.md) plans no bridge to the
fabric, so this step needs that decision revisited.

## Boundaries with other entries

- [Entry 8](08-declarative-supervision.md) owns restart policy beyond the
  current causes, attempts, and backoff.
- [Entry 32](32-scheduling-authority.md) owns class and share questions.
- [Entry 35](35-choreography-quantitative-description.md) owns the order of
  messages on a route. This entry owns delivery properties.
- [Entry 36](36-safety-envelope.md) owns the stop and the safe state.

## Open questions

- A faulting `required` instance ends the graph today. A robot controller is
  required and must restart. How do health class and restart policy combine?
- Do restart attempts replenish after a period without a fault?
- Does the root or the fabric service answer a read of another instance's
  state? The root holds the state today.
- Which component feeds the clock of timed QoS in a product graph, and which
  authority lets it?
- Does a route need a priority of its own? The alternative is that the
  scheduling class of the instance stays the only priority.
- How do the four primary states of a ROS 2 managed node map to the eight
  states here?
- No shutdown order is declared. Does a robot need one, for example actuators
  before controllers?

## References

- [Managed nodes](https://design.ros2.org/articles/node_lifecycle.html)
  defines the ROS 2 lifecycle states and the externally requested transitions.
- [ROS QoS - Deadline, Liveliness, and Lifespan](https://design.ros2.org/articles/qos_deadline_liveliness_lifespan.html)
  defines the three timed policies that the participant record also carries.
