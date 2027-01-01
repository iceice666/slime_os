# 36. Safety envelope: limits, stop, and safe state

| | |
| --- | --- |
| Route | safety |
| Depends on | an authorized stop on the supervision handle, which the [instance lifetime decision](../decisions/instance-lifetime.md) names and no code provides; a real-time source for a command lease |
| Enables | a robot composition whose actuator limits and stop path are generation data; a boot-verified stop path through [entry 27](27-policy-carrying-generations.md) |

## Motivation

A robot moves mass. A command that reaches an actuator can cause harm that no
rollback reverses. The capability model states which component may send a
command. It does not state what the command may be, who may stop motion, or
what the actuator does when its controller is gone.

A safety envelope is four declared facts about one actuator:

- The **operational limit**: the range and the rate of the commands the
  actuator applies.
- The **safe state**: the output the actuator drives when no valid command is
  current.
- The **stop authority**: which holder may force the safe state.
- The **override**: the human input that holds stop authority over every
  software controller.

The four facts are generation data. A review, an authority diff, and a rollback
then cover them as they cover every other grant.

This entry describes software containment. It claims no certified safety
function. A circuit that removes actuator power stays outside the operating
system.

## Current state

No emergency stop, safe state, interlock, or human override exists in the
code, the contracts, or the documentation. These mechanisms are the starting
point:

- [`robot-actuator`](../../components/applications/robot-actuator/src/main.rs)
  refuses a command above `MAX_COMMAND`, a constant in the component. The
  system spec holds no range field. The component has no lower bound and no
  rate limit, and it drives no device.
- [`contracts/pwm-servo/v1`](../../contracts/pwm-servo/v1/schema.zt) fixes one
  pulse range and one period range for every client. Its `failsafeNs` is a
  10 s silence window: the driver returns a silent channel to the idle width.
  The driver binds no device in this tree
  ([entry 37](37-hardware-services.md)).
- No operation stops a live instance. A supervisor restarts an instance only
  after it has ended ([runtime reference](../architecture/runtime-authority.md#lifecycle-and-supervised-restart)).
- A granted capability stays held until its holder dies
  ([trust model](../architecture/trust-model.md)).
  [A1](../plans/authority-and-trust.md#revocation-and-leases) plans revocation
  and has no implementation.
- The call deadline of the `sel4-robot-runtime` plane runs on simulated time
  that [`robot-clock`](../../components/applications/robot-clock/src/main.rs)
  advances. At expiry the [call broker](../../components/lib/src/call_broker.rs) settles
  the client. It does not tell the server, and it rejects a late reply as
  stale.
- The broker forwards a cancellation only when the server receives again
  ([typed data fabric](../architecture/typed-data-fabric.md#streams-calls-and-operations)).
  A cancellation does not interrupt a server that executes a command.
- Supervision reports exit, fault, and declared unhealthiness. It does not
  report a component that hangs.

## Design sketch

### Limits are data on the actuator's grant

The system spec declares one limit record for each actuator: a minimum, a
maximum, and a maximum change in one period. The hardware service enforces the
record. A hardware service is the component that owns a device and serves it
to other components ([entry 37](37-hardware-services.md)).

The hardware service is the last component before the device, so a limit there
holds for every controller, including an agent. It refuses a command outside
the record. It does not clamp, as `robot-actuator` and `pwm-servo-driver` do
not clamp today.

### A command carries a lease

A command is valid for a declared time. When the lease ends with no newer
command, the hardware service drives the safe state. This generalizes the
`pwm-servo/v1` silence window: the window becomes a declared value for each
route, not one constant of the protocol.

A lease covers a controller that faults, exits, or hangs. The hardware service
needs no report from a supervisor. A supervisor that holds stop authority may
also assert a stop when it observes a fault, which is faster than the lease.

### The safe state belongs to the device owner

The hardware service declares one safe output for each channel: disabled, idle,
or hold. The declaration names the stop category it implements. IEC 60204-1
separates three stop categories. Category 0 removes actuator power at once.
Category 1 removes it after a controlled stop. Category 2 stops and keeps
power.

### Stop is an authority separate from command

The actuator service has three rights: `command`, `stop`, and `reset`. A holder
of `stop` forces the safe state and latches it. A latched service refuses every
command until a holder of `reset` clears the latch.

The stop path does not use the command route. A stalled call server receives
no cancellation, so a stop sent as a call waits behind the command it must
stop. A notification reaches the hardware service without a rendezvous. The
service reads the latch before it applies each command and on every wake.

### The override holds stop over every actuator

One hardware service owns the human input, for example a button on a GPIO
line. The generation grants that service `stop` on every actuator. It grants
`reset` to no component that also holds `command`.

[Entry 9](09-grant-graph-introspection.md) states these grants as queries.
[Entry 27](27-policy-carrying-generations.md) carries them as predicates, so a
generation that loses its stop path does not boot.

## Open questions

- Which record holds the limit: the grant in the system spec, the interface
  schema, or the contract of the device class? Which tool bounds it against
  the physical limit of the device?
- Is a latch inside the hardware service enough, or must `stop` cut the
  controller's route through [A1](../plans/authority-and-trust.md#revocation-and-leases)
  revocation? A latch needs no new mechanism and trusts the hardware service.
- Which component drives the safe output when the hardware service faults?
  Candidates are a second component that holds only the disable register, and
  a hardware watchdog.
- Which scheduling class must the hardware service hold so that a controller
  cannot delay a lease check? A class orders threads and reserves no CPU time.
- A rate limit needs the last applied command. What does a restarted hardware
  service assume about it?
- Two controllers may command one actuator, for example teleoperation and
  autonomy. Which component arbitrates, and does arbitration belong in this
  envelope?
- QEMU timing does not represent a target. Simulated time proves the order of
  a stop and a command, not a latency. Which observation bounds the stop
  latency on a physical robot?

## References

- Schneider Electric, [What are the 3 stop categories according to EN60204-1?](https://www.se.com/us/en/faqs/FA122781/),
  a secondary summary of the stop categories in IEC 60204-1.
