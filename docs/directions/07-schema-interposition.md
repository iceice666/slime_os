# 7. Schema-driven interposition toolchain

| | |
| --- | --- |
| Route | composition; secondary: verification |
| Current owner | [Typed data fabric](../architecture/typed-data-fabric.md#time-qos-visibility-and-recording) |
| Enables | recording hops for [entry 11](11-flight-recorder-replay.md); simulated devices for [entry 26](26-hermetic-testing.md); the agent dry runs of the [root README's agentic direction](../../README.md#agentic-direction) |

## Motivation

A generation declares interposition. A participant row of a system spec names a
chain of hop components. A hop is an ordinary component. It holds only the
roles that the generation mints for it, and its view of the graph is empty.
`just sel4_visibility_check` owns that evidence. `just sel4_fault_check` boots a
plane whose hop dies.

Every chain in the system specs names a test component that a person wrote.
[`fabric-proxy`](../../components/testkit/fabric-proxy/src/main.rs) relays one
stream route. No tool produces a hop from an interface schema.

This entry keeps that toolchain. Every route has an interface identity with
generated bindings, so a tool can emit the hop for a route. A robot uses a hop
for four jobs:

- It records a route.
- It injects a declared fault.
- It replaces a device with a recorded source.
- It previews a command without driving the actuator.

## Open questions

- Does a tool emit one hop per interface, or does one generic hop relay any
  stream without decoding it? Recording and throttling read no field. A rule
  over a field needs the schema.
- Where does the policy of a hop live? The system spec names the chain and
  carries no policy for a hop.
- What must a hop on a call or an operation preserve? The call broker owns
  deadlines, cancellation, and held requests, and a hop must not change them.
- How does an author state a rule over a field, such as a range? A constraint
  language keeps the hop generated. A filter written by hand does not.
- What does a dry-run hop answer to its caller? A hop that answers for an
  actuator must state that no device moved.
- What does a hop cost on a control route? Each hop adds one relay step, and a
  deadline of [entry 38](38-lifecycle-qos-contracts.md) must include it.
- What proves a generated hop? One candidate is the `fabric-proxy` evidence,
  reproduced by a generated hop on the same route.
