# 11. IPC flight recorder and deterministic replay

| | |
| --- | --- |
| Route | verification |
| Current owner | [Recording and determinism](../architecture/runtime-authority.md#recording-and-determinism) |
| Related plan | [D3 deterministic-component authority](../plans/native-development.md#deterministic-component-authority) |
| Enables | [entry 26](26-hermetic-testing.md); a failure report that holds a generation identity and a recording |

## Motivation

[`contracts/recording-policy/v1/`](../../contracts/recording-policy/v1/schema.zt)
declares which instances record and which replay. A recording is a stream of
[`fabric-trace/v1`](../../contracts/fabric-trace/v1/schema.zt) records. Clock
reads, timer expiries, lifecycle transitions, outputs, and fabric traffic share
one order in it. Admission refuses a determinism claim for an instance that
holds an unrecorded authority. Replay compares typed outputs field by field.
`just replay_check` owns that evidence.

The contract bounds one recording at 64 records of 64 bytes, which is one page.
A run of a robot produces more records than that.

This entry keeps the flight recorder. A robot keeps that recording while it
runs, and a person reads it after a failure.

## Open questions

- Does a flight recorder keep a ring that overwrites its oldest record, or a
  sequence of sealed pages?
- A record is 64 bytes. How does a recording carry a larger sample, such as a
  lidar scan? A reference to a stored object is one candidate.
- Which component keeps the recording when the recorded instance faults, and
  when the robot reboots?
- How does a recording leave the robot? A failure report needs the generation
  identity and the recording in one object.
- Who may read a recording? It holds every input of an instance.
- The contract admits a recorder that claims no determinism. Does a failure
  report accept such a recording when replay is refused?
- `just replay_check` replays inside one QEMU composition. Where does a
  developer replay a recording from a robot: on a host, on QEMU, or on a second
  robot?
- ROS tools read bag files. Does an exporter convert a recording to a bag, and
  which component owns that conversion?
- Does the recorder of a route become a generated hop of
  [entry 7](07-schema-interposition.md)?
