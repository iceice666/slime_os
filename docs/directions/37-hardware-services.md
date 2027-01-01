# 37. Hardware services and device binding

| | |
| --- | --- |
| Route | devices |
| Depends on | a first physical target with a sensor or an actuator; its owning I/O or hardware slice qualifies the device |
| Enables | a controller that names a device class, not a driver; [entry 36](36-safety-envelope.md)'s enforcement point; sensor data that [entry 38](38-lifecycle-qos-contracts.md)'s QoS covers |

## Motivation

The sensors and actuators of a robot differ for each model. A controller must
name what it needs, for example a servo channel or a range scan. It must not
name the chip that provides it.

A hardware service is a driver component that owns one device and serves it to
other components through a class contract. A class contract is a Zutai
contract for one device class.

Today a composition names a concrete driver component, and the generation
declares the driver's device as an ordinal. That model fits a fixed board. It
leaves three things open for a robot:

- Class contracts for robot devices.
- The identity of one physical device among several of one model.
- A device that a bus enumerates at runtime.

## Current state

- **Device authority is static.** [`contracts/io-resource/v3`](../../contracts/io-resource/v3/schema.zt)
  keys a budget by driver instance. The budget names a device ordinal, and
  optionally a PCI function or an MMIO kind. The root source pins addresses
  and interrupt routes for each platform.
- **The root discovers almost nothing.** It probes which virtio-mmio slots are
  occupied. It scans no PCI bus, walks no device tree, and parses no ACPI
  table. One boot holds at most two inventory devices and one PCI function.
- **A client binds through a static endpoint grant.** A component cannot
  discover or create a peer edge at runtime
  ([IPC and capabilities](../architecture/ipc-and-capabilities.md)).
- **Four class contracts exist.** They are `block/v2`, `serial-device/v2`,
  `link-device/v1`, and `pwm-servo/v1`. Two drivers serve `block/v2`, and two
  serve `serial-device`. One unchanged block client runs over both block
  drivers.
- **USB enumeration is private to `xhci-driver`.** No capability names one
  enumerated device, and no stage handles hotplug
  ([xHCI driver](../architecture/io-substrate.md#xhci-driver)).
- **No robot device is driven.** `pwm-servo-driver` and `uart16550-driver`
  hold no register model in this tree, and their gates assert the `no-device`
  refusal. `lidar-publisher` reads recorded frames from a data volume.
  `robot-sensor` and `robot-actuator` are synthetic.
- **No driver has physical evidence**, and no target contains DMA
  ([I/O substrate](../architecture/io-substrate.md#hardware-authority-and-drivers)).

The I/O substrate shares lifetime and accounting mechanisms, not one device
protocol. Each device class keeps its own schema. This entry keeps that rule.

## Design sketch

### Class contracts in the units of the domain

`pwm-servo/v1` carries a pulse width. A controller reasons in joint position
or velocity. A robot class contract states the domain unit, and the hardware
service converts it to the register value.

Candidate classes are a joint command, a range scan, an inertial sample, and an
image frame. Each is a separate contract. Each shares the queue, loan, and
epoch mechanisms of the I/O substrate.

### A hardware service takes part in the fabric

No driver uses a fabric route today. Each driver's component spec declares no
interface. A sensor class is a `Stream` publisher, and an actuator class is a
`Call` server. A hardware service that joins the fabric graph then receives
declared QoS, recording, and interposition without new mechanism.

### The composition names the class

A composition names a required class and a target. A host step selects the
driver component whose component spec provides that class for that target. The
step writes the concrete system spec.

Authority stays static. The resolved generation names one driver instance and
one device, as it does today. Resolution adds no runtime lookup and no service
registry.

### Device identity is generation data

An ordinal selects a transport slot. A robot with two cameras of one model
needs a stable identity for each, for example a bus path or a serial number.
The budget record can state only a PCI vendor and device identifier today.

The binding record gains an identity predicate. The component that can read
the identity checks it before the hardware service serves. A mismatch is a
refusal. It is never a fallback to another device.

### A bus driver serves only declared devices

The generation declares each expected device on a bus: its port path, its
class, and the hardware service instance that receives it. The bus driver
enumerates. It hands a device only to the instance the generation names.

An undeclared device receives no driver. The generation stays the whole
statement of authority. A declared device that detaches and attaches again is
a lifecycle event of its hardware service
([entry 38](38-lifecycle-qos-contracts.md)).

### Calibration and mounting are state

A calibration table and a mounting position belong to one physical device, not
to a driver binary. They are parameters or a state binding of the hardware
service instance. A generation rollback then restores them with the rest of
the system.

## Qualification boundary

A class contract that passes under QEMU qualifies no device. A hardware
service claims a device only after an observed run on that device. The owning
I/O or hardware slice judges that run
([Framework hardware](../plans/framework-hardware.md#slice-acceptance),
[RPi5 ROS 2 demo](../plans/rpi5-ros2-demo.md)).

## Open questions

- Does a hardware service publish on the fabric itself? The alternative is a
  separate adapter that turns a class contract into a `Stream`. The first adds
  fabric code to a driver. The second adds a copy and a component.
- `pwm-servo-driver` restricts channels by policy, so any holder of its
  endpoint commands any channel. Does one endpoint for each channel give the
  generation authority over a single joint?
- Where do the device addresses of a new board come from? The root source pins
  them today. A device tree that the builder reads is the alternative.
- Which component reads a device identity? The root parses no device register,
  so a bus driver must, and the generation then trusts that bus driver.
- Which physical target and which device come first?
- One boot holds two devices and one PCI function. Which ceiling must rise for
  the first robot composition?
- In the product graph `init` exits when a resident service ends. Which
  supervisor restarts a hardware service, and which component resets its
  device? The root's reclaim resets none.
- A USB camera needs a controller that can write DMA. Which containment must
  exist before a hardware service accepts an untrusted device?

## References

- [seL4 Device Driver Framework](https://github.com/au-ts/sddf) defines
  interfaces for device classes that user-level seL4 drivers serve. This entry
  borrows the class-interface idea and adopts no code.
