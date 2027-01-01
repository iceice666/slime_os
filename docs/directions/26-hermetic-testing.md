# 26. Hermetic generation testing

| | |
| --- | --- |
| Route | verification |
| Current owner | [Clock and timers](../architecture/runtime-authority.md#clock-and-timers) and the [typed data fabric](../architecture/typed-data-fabric.md#time-qos-visibility-and-recording) |
| Depends on | [entry 37](37-hardware-services.md) for a simulated device; [entry 11](11-flight-recorder-replay.md) for a recorded input |
| Related plan | [D3 deterministic-component authority](../plans/native-development.md#deterministic-component-authority) |
| Enables | CI runs of a robot composition that repeat |

## Motivation

A test generation replaces time and entropy by declaration:

- [`contracts/clock-authority/v2/`](../../contracts/clock-authority/v2/schema.zt)
  declares simulated-read and simulated-advance authority per holder.
- [`contracts/fabric-time/v1/`](../../contracts/fabric-time/v1/schema.zt) lets
  one capability-routed sender advance the clock of a fabric instance.
- [`contracts/entropy-authority/v1/`](../../contracts/entropy-authority/v1/schema.zt)
  declares a seeded holder. Its stream is a function of its seed and name.

`just sel4_fabric_aggregate_check` compares semantic records per participant.
It does not compare serial bytes.

Those mechanisms answer two questions this entry once asked. A declared holder
advances time. The compared artifact is a typed record.

One limit applies. A component reads the monotonic counter without authority
([decision](../decisions/ambient-clock-reads.md)). A determinism claim rests on
the recording policy, not on a missing clock right.

This entry keeps the step from a deterministic test composition to a hermetic
run of a robot composition.

## Open questions

- Does a test generation run the same component bytes as the product
  generation? The claim needs every difference in the system spec and none in a
  component.
- A test generation needs a simulated device. Does a simulator implement the
  class contract of entry 37, or does a recorded source of entry 11 feed the
  route?
- Which component advances time when a simulator runs outside the robot? ROS 2
  publishes simulated time on `/clock`, and a node with `use_sim_time` follows
  it. Does a bridge convert `/clock` to `TimeAdvance`?
- A robot composition exchanges data with ROS 2 peers. Does a hermetic run
  replace each peer with a recorded session?
- Which health and rollback scenarios of a generation read time? A hermetic run
  must feed each one simulated time.
- Which fields of a robot run are exempt from equality? The aggregate gate
  exempts arrival ordinals and sampled high-water counters today.

## References

- [Clock and Time](https://design.ros2.org/articles/clock_and_time.html), ROS 2
  design article.
