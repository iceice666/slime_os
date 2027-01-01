# Exploratory directions register

This register owns exploratory directions: designs that follow from the vision
and are not committed work. An entry becomes work only through a canonical
work item with an observable exit condition, and design context in the owning
[`docs/plans/`](../plans/README.md) page.

## Focus: a robot operating system

The register orders its entries by their use for a robot operating system.
Here that means Slime OS as the runtime of one robot. Its components read
sensors, run controllers and planners, drive actuators, and exchange typed data
with ROS 2 peers.

The focus orders this register. It adds no claim about current behavior. These
pages own the robot work that exists or is planned:

- [ROS 2 wire compatibility](../plans/ros2-wire-compatibility.md) and the
  [RPi5 ROS 2 demo](../plans/rpi5-ros2-demo.md) own the ROS 2 requirements.
- [Zenoh Profile 0 transport](../architecture/zenoh-transport.md) owns the
  transport that exists.
- [Robot runtime outcomes](../architecture/runtime-authority.md#robot-runtime-outcomes)
  owns the `sel4-robot-runtime` plane.

Each entry names one route. A route is a reading aid, not a status. `parked` is
the exception: it marks an entry outside the focus.

An entry with a `Current owner` row extends mechanism that exists. That row
names the page that owns the mechanism. The entry keeps what that page leaves
open.

## Routes

### runtime

What keeps the components of a robot running and on time. The
[runtime reference](../architecture/runtime-authority.md) owns the current
restart, lifetime, and class mechanisms. The
[MCS proposal](../decisions/mcs-cpu-budgets.md) owns the boundary of a
conserved CPU budget. The [private-memory reference](../architecture/private-memory.md)
and the [capacity plan](../plans/memory-capacity.md) own memory bounds.

| # | Direction | Use for a robot |
| --- | --- | --- |
| 8 | [Declarative supervision and restart policy](08-declarative-supervision.md) | Recovery from a controller fault as declared policy. |
| 25 | [Resource accounts as capabilities](25-resource-accounts.md) | A perception component cannot exhaust what the control loop needs. |
| 32 | [Scheduling class and QoS authority](32-scheduling-authority.md) | Whether a control loop needs more than class ordering. |
| 34 | [Root capacity ceilings: threads and cores](34-capacity-ceilings.md) | Perception and control on several threads and cores. |
| 38 | [Lifecycle and QoS: from declared to enforced](38-lifecycle-qos-contracts.md) | A stale sensor and a missed deadline have declared consequences. |

### devices

How a sensor or an actuator becomes a component that others consume. The
[I/O substrate](../architecture/io-substrate.md) owns current hardware
authority. The hardware plans own device qualification.

| # | Direction | Use for a robot |
| --- | --- | --- |
| 37 | [Hardware services and device binding](37-hardware-services.md) | A controller names a device class, not a driver. |

### composition

What a component author and an integrator write. Entry 35 derives protocol
bindings and a composition check from one description. The
[component SDK](../architecture/component-system-image.md) carries the
bindings. The [out-of-tree plan](../plans/out-of-tree-components.md) owns where
external components live. The
[native development plan](../plans/native-development.md) owns the language
that imports the bindings. Entry 7 generates from the same contracts.

| # | Direction | Use for a robot |
| --- | --- | --- |
| 7 | [Schema-driven interposition toolchain](07-schema-interposition.md) | A generated hop records a route, injects a fault, or replaces a device. |
| 35 | [Choreographies and quantitative types as a system description](35-choreography-quantitative-description.md) | One description states message order and use counts for a composition. |

### verification

How a robot behavior is recorded, replayed, tested, and proved without a robot. The
[recording and determinism reference](../architecture/runtime-authority.md#recording-and-determinism)
owns the typed recording and replay that exist. Entry 7 has this route as its
secondary route.

| # | Direction | Use for a robot |
| --- | --- | --- |
| 11 | [IPC flight recorder and deterministic replay](11-flight-recorder-replay.md) | A failure report is a generation hash and a trace. |
| 26 | [Hermetic generation testing](26-hermetic-testing.md) | A robot composition runs on simulated time and repeats in CI. |
| 39 | [Proofs that a small checker accepts](39-checked-proofs.md) | A controller shows at compile time that a command stays inside its limits. |

### safety

What a component or an agent may reach, and what stops a robot. Entry 36 states
the envelope. Entry 9 builds the query engine over the grant graph. Entry 1 is
two graph snapshots and a sign-off gate. Entry 27 turns a graph predicate into
an invariant that the boot verifies. The
[network service](../architecture/network-service.md) owns current destination
authority.

| # | Direction | Use for a robot |
| --- | --- | --- |
| 1 | [Authority diff as a build-pipeline gate](01-authority-diff-gate.md) | A change that lets a component reach an actuator needs a sign-off. |
| 9 | [Manifest static analysis and grant-graph introspection](09-grant-graph-introspection.md) | A query answers which components can command which actuator. |
| 18 | [Per-destination network authority](18-network-authority.md) | The manifest lists every remote that a robot component can reach. |
| 27 | [Policy-carrying generations](27-policy-carrying-generations.md) | A generation that loses its stop path does not boot. |
| 36 | [Safety envelope: limits, stop, and safe state](36-safety-envelope.md) | Actuator limits, a stop authority, and a safe state as generation data. |

### deployment

How a generation reaches a robot and how an update goes back.
[Generation management](../architecture/generation-management.md#rollback-recovery-and-transfer-planes)
owns the current rollback, recovery, and transfer planes.

| # | Direction | Use for a robot |
| --- | --- | --- |
| 12 | [Generation bisect](12-generation-bisect.md) | The machine finds the update that regressed a behavior. |
| 13 | [Shadow boot](13-shadow-boot.md) | A rehearsal rejects a broken update before the robot spends a boot. |
| 14 | [Cross-machine generation sync](14-cross-machine-sync.md) | A generation moves from a build host to a robot with its grants. |
| 15 | [Zutai-defined state migrations](15-zutai-state-migrations.md) | A stateful component keeps its state across a schema change. |

## Parked entries

These entries stay in the register and are outside the focus. Each names the
condition that returns it.

| # | Direction | Why parked | Returns when |
| --- | --- | --- | --- |
| 16 | [Powerbox UI](16-powerbox.md) | It needs a display, a compositor, and a desktop user. | A robot composition needs a human grant gesture. |
| 17 | [Per-component energy accounting](17-energy-accounting.md) | Its design binds to the Framework laptop. | A battery robot target is named. |
| 19 | [MPK/PKU lightweight compartments](19-mpk-compartments.md) | Its design uses the x86-64 protection keys of the Framework CPU. | A robot target with protection keys needs an in-process boundary. |
| 29 | [Schema-declared state merge](29-schema-state-merge.md) | It merges state that diverged on two machines. | Two robots share one state binding. |

## Gaps

A robot operating system needs these topics. No entry and no plan owns them.

- **Compatibility check.** A host check compares two component specs and a
  target: interface, data type, resources, QoS, and platform. It answers
  compatible, compatible with an adapter, or incompatible, with a reason.
- **Time synchronization.** Two machines agree on a timestamp, and a
  diagnostic reports a late sample.
- **Operator observability.** One read shows the state, health, and resource
  use of every instance in a running graph.

## Research references

The resulting contracts remain specific to Slime OS. They adopt no external
system as a whole.

- [Genode Foundations](https://genode.org/documentation/genode-foundations/)
  informs entry 25's account-derived resource delegation; the Slime delta is
  carrying the account distribution as rollbackable generation data.
- [TLA+ implementation trace validation](https://arxiv.org/html/2404.16075v2)
  motivates M5.6c's finite-trace conformance check and documents its limits.
- [The Update Framework specification](https://theupdateframework.github.io/specification/latest/)
  informs M5.8's threshold trust, versioned root rotation, and replay checks.
- [Android A/B updates](https://source.android.com/docs/core/ota/ab) and
  [Verified Boot flow](https://source.android.com/docs/security/features/verifiedboot/boot-flow)
  motivate retaining a bootable fallback and advancing rollback protection
  only after the pending system is confirmed successful.
- [OSTree atomic upgrades](https://ostreedev.github.io/ostree/atomic-upgrades/),
  [OSTree deployments](https://ostreedev.github.io/ostree/deployment/), and
  [Nix GC roots](https://nix.dev/manual/nix/2.34/package-management/garbage-collector-roots)
  inform M5.6b's deployment/state pairing and explicit reachability roots.
- [seL4 capDL](https://docs.sel4.systems/projects/capdl/) informs the static
  authority questions in entries 1 and 9.
- [Quantitative type theory](https://bentnib.org/quantitative-type-theory.html)
  and [resource-aware session types](https://arxiv.org/abs/1712.08310) inform
  entry 35's grades and projected protocols.
- [Proof production in cvc5](https://cvc5.github.io/docs/latest/proofs/proofs.html)
  and [Verus](https://arxiv.org/abs/2303.05491) inform entry 39's separate
  checker and erased proof values.
- [ROS 2 managed nodes](https://design.ros2.org/articles/node_lifecycle.html)
  and [ROS QoS deadline, liveliness, and lifespan](https://design.ros2.org/articles/qos_deadline_liveliness_lifespan.html)
  inform entry 38's requested transitions and timed policies.
- [ROS 2 clock and time](https://design.ros2.org/articles/clock_and_time.html)
  informs entry 26's simulated time.
- The [seL4 Device Driver Framework](https://github.com/au-ts/sddf) informs
  entry 37's class contracts.
- The stop categories of IEC 60204-1 inform entry 36's safe state.
