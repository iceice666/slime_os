# Component authoring and communication

This plan owns the design that gives a component author named ports and typed protocols in place of capability slots.
It also owns the scope of the first Suyu release. No port, session, connection or Suyu compiler is implemented.
The [order of work](#order-of-work) names the work items that exist. The counts are from commit `52611ed84` on
2027-01-01. Measure again before you write a work item from this page.

## Conclusion

A component author writes ports, protocols and resource needs. An integrator connects ports. The tools derive grants,
slots and boot records.

Zutai owns every contract. An ELF from any language can implement a component. Suyu adds the most compile-time checks
and the least text for the author. It adds no authority.

Two words on this page are not in the [glossary](../glossary.md):

- A **port** is a name that a component gives to one of its own connections. Its scope is the component.
- A **session** is one attachment between two components, from attach to teardown, with a declared message order.

## What an author faces today

| Problem | Observation |
|---|---|
| Slots are in source code | 78 files under `components/` declare 207 slot constants. |
| Slots are in compositions | 91 system specs hold 955 slot pins. 435 of them state `componentAbi` as the reason. |
| A binary names one composition's grant | `zenoh-holder-publisher` resolves `alpha-zenoh-control`. Another holder name needs another binary. |
| A component spec states no real need | The same component declares `requires = [ "endpoint"; ]`. It does not say which service or protocol. |
| Two services define one session | `network-service/v1` and `zenoh-service-client/v3` declare loan records with equal fields and widths. Both also declare attach, abort and teardown. |
| An author writes for one carrier | A fabric participant and a Zenoh holder use different handshakes and libraries for the same job. |
| Two schemas repeat fields | 192 of the 221 field names in `system-spec/v1` also occur in `generation-manifest/v1`. |

`scripts/lib/system_spec.py` records the cause of the fourth row. A component spec states what one generation grants,
so no check against another composition can use it.

## Four layers of contracts

Each contract has one reader. A component author reads the first two layers and no other.

| Layer | Author | Content |
|---|---|---|
| Interface | the owner of a protocol | message types, message order, use counts |
| Component | the component author | ports, resources, lifecycle |
| System | the integrator | connections, rights, QoS, budgets |
| Platform | the operating system developer | boot formats, root ABI, slots |

The tools derive platform records from the other layers where they can. A person authors a platform schema, and never a
platform record of one composition.

Eleven contract families serve exams and no component. They are `exam-replay`, `listen-record`,
`zenoh-digest-receipt`, `zenoh-external-receipt`, `zenoh-rmw-data`, `zenoh-rmw-graph`, `zenoh-rmw-session`,
`zenoh-stock-fixtures`, `zenoh-stock-queries`, `zenoh-stock-undeclare` and `zenoh-wildcard`. They keep their
directories and stay versioned Zutai schemas. A move would change the graders of about 142 of 189 bound targets and the
paths that at least four landed promises name.

The SDK export counts six of the eleven, because their bindings are test fixtures in an exported crate. The item
`sdk-test-contracts` will take out each contract that only a test build compiles. The export will derive them from the
module declarations, so no list names them. The contract bound stays an open decision of the
[out-of-tree plan](out-of-tree-components.md#open-decisions).

## Ports

A component spec declares its ports. A port has a name, a role and an interface. The role is `client`, `server`,
`publisher` or `subscriber`.

A system spec connects a client port to a server port. The interface states which endpoints and notifications a
connection needs. The compiler expands the connection into grants with exact rights.

Three rules keep authority visible:

- The committed system spec output lists every expanded grant. A reviewer reads grants, not only connections.
- A connection expands to the grants its interface declares, and to nothing else.
- A port that no connection names is an error, unless the component spec marks it optional.

[Entry 35](../directions/35-choreography-quantitative-description.md#path-to-replacing-composition-authoring) states
that a description names every grant. The first rule keeps that property in the derived output and changes it in the
authored text. The work item for system specs must record this change.

### Resolution at run time

`RESOLVE_BINDING` already maps a name to a slot of the caller. It has separate name spaces, for example
`notification:` and `minted:`. A `port:` name space joins them.

The root resolves `port:<name>` to the grant `<instance>-<name>` among the bindings of the authenticated caller. For the
instance `alpha`, `port:zenoh-control` is the grant `alpha-zenoh-control`. 240 of the 406 endpoint grants in the system
specs already start with the instance name of one of their two holders. The rule needs no new boot format.

The `kind:` name space already finds a capability without a grant name. It cannot tell two endpoints with equal rights
apart, so it does not replace ports.

The rule has one limit. A server port with many clients has one grant for each client, and each grant starts with the
name of the client. The server keeps its current roster until step 5. If step 5 needs a table of holders, ports and
grants, that table can answer the same `port:` name, and no component changes.

## Sessions

`interface-schema` keeps two kinds: `stream` and `session`. The kinds `call` and `operation` become forms of a
session. This answers open question 1 of entry 35. It needs a new version of the contract.

One shared contract owns the parts that the two services repeat:

1. The client attaches on a control endpoint.
2. The server delegates a ring loan and then a data loan.
3. The client sends requests and receives completions.
4. The client returns both loans and then asks for teardown.
5. A missing or malformed completion poisons the session.
6. When a peer dies, the other side reclaims its own resources.

A service contract keeps its operations, statuses and payload records. The network service and the Zenoh service are
the first two users.

The protocol core is the one of entry 35: `end`, `send`, a labeled `choice` and a bounded `repeat`. Each message states
a use count for the loans it carries. A generator emits one binding for each language.

### Calls and operations

| Form | Messages |
|---|---|
| Call | one request, then one reply, refusal, cancellation or timeout |
| Operation | one goal, then a bounded count of feedback messages, then one result, cancellation or peer loss |

The session contract supplies both forms, so an interface names the form and its message types. Two rules of the current
brokers stay true:

- Each request has an identity, and it settles exactly once.
- A cancellation reaches a single-threaded server only when that server receives again. A blocking send to a server
  that still executes the call would deadlock.

`call_broker.rs` and `operation_broker.rs` retire when the forms pass the exams that hold those brokers today. The
session contract must state how a deadline, visibility and interposition apply to a call before that point.

## Three communication paths

| Path | Use | Needs a network |
|---|---|---|
| Session | one client and one server on one machine | no |
| Fabric stream | many publishers or subscribers on one machine | no |
| Zenoh | a publisher or a subscriber on another machine | yes |

The fabric stays the local carrier of streams. No composition with a fabric graph contains a network component. The
[Zenoh service](../decisions/zenoh-service.md) connects to its peer over TCP before it serves a holder, and it refuses a
publication while its link is not open. A robot must keep its local streams when its network fails.

The fabric keeps delivery with credits, timed QoS events, visibility, interposition and recording. It loses calls and
operations, which become sessions.

### The integrator chooses the carrier

A component declares a `publisher` or `subscriber` port and the delivery it needs. It does not name the fabric or
Zenoh. The connection in the system spec names the carrier.

The compiler refuses a carrier that cannot give the declared delivery. For example, the Zenoh service gives best-effort
delivery with counted loss, so a port that needs reliable delivery cannot use it.

One generated stream binding serves both carriers. The author then changes no source when a stream moves to another
machine.

## One component before and after

`zenoh-holder-publisher` is the first component to change. It is small, and a booted gate observes it.

Today its source names two grants of one composition and two virtual addresses:

```rust
const RING_BASE: u64 = 0x0000_001e_0000_0000;
const DATA_BASE: u64 = RING_BASE + 4096;

let mut io = unsafe {
    ClientIo::attach(
        binding(b"alpha-zenoh-control"),
        binding(b"alpha-zenoh-provision"),
        RING_BASE,
        DATA_BASE,
    )
};
```

The proposed component spec declares one port. This is a sketch and not a schema:

```zt
ports = {
  { name = "zenoh"; role = "client"; interface = "ZenohHolder"; optional = false; };
};
```

The interface has two endpoints, `control` and `provision`. For the instance `alpha`, the connection expands to the grants
`alpha-zenoh-control` and `alpha-zenoh-provision`, which exist today. This spec is the form after step 5. In step 2 no port
record exists, and the source resolves `port:zenoh-control` and `port:zenoh-provision`.

The proposed Rust source names the port. The runtime chooses the addresses, so the call is safe:

```rust
let session = ports::zenoh().attach()?;
let session = session.publish(row, sequence, &payload)?;
session.finish()?;
```

`publish` and `finish` consume the session value. A call after `finish` does not compile. Rust still permits the author
to drop `session` without `finish`, and the service then reclaims the session as it does today.

The proposed system spec connects the port:

```zt
connections = {
  { client = "alpha"; port = "zenoh"; server = "zenoh-service"; serves = "holders"; };
};
```

A second holder uses the same ELF and adds one connection.

## Suyu

Suyu is optional for a component author. This section states what it must add to justify its use.
The [language design](suyu-language.md) owns the source form, the type rules and the compiler.

| Property | Any ELF | Rust with generated bindings | Suyu |
|---|---|---|---|
| Authority | the root enforces grants | the same | the same, and the compiler refuses an undeclared effect |
| Message order | the peer checks it at run time | the compiler checks it | the compiler checks it |
| A loan without a return | reclaimed at run time | reclaimed at run time | the compiler refuses it |
| Component spec | the author writes it | the author writes it | the compiler emits it |

### Scope of the first release

- records, tagged unions, pattern matching and modules
- linear values for loans, sessions and one-shot replies
- explicit allocators, and no global heap
- session types from the generated interface bindings
- effects that name a port or a declared resource
- units for time and for joint quantities
- errors that name the port and the protocol state, not a slot or an ABI number
- output of one ELF and one component spec

### Outside the first release

- a wire schema language, because [Zutai is the only one](native-development.md#boundaries)
- dependent types and general refinement types
- choreographies inside the language, because Zutai owns them and every language uses the projection
- drivers with direct register access
- a compiler that runs inside Slime OS

### Rules

- **A guarantee covers one side.** A peer can be any ELF. A receiver checks each message whatever language it uses.
- **An emitted component spec is a request.** Admission judges it like one that a person wrote. The system spec still
  grants each capability.
- **Each Suyu feature has an escape.** A component that Suyu cannot express is written in another language against the
  same contracts.

### Output format

The first release emits an ELF. The external component path already admits an ELF that a component spec binds by
SHA-256. [D2](native-development.md#d2--producer-neutral-image-contract-and-direct-language-backend) requires direct
`SLIMECME` output. That output stays in D2 and does not block the first release.

A component in this repository cannot use a committed digest, because each compiler change would change it. Component
spec version 2 adds an implementation provider for Suyu source. The closure of a composition that uses it names the
source and the compiler tree as inputs.

### Location

The compiler lives in this repository, in `suyu/`. It is a host program with its own Cargo workspace and lock file, as
`scripts/tools/system-spec-source` is. The root `Cargo.toml` and `Cargo.lock` are inputs of every closure, so a compiler
dependency must not enter them. A compiler change then leaves each composition without a Suyu component unchanged.

The compiler gets its own area under `specs/`.

## Order of work

| Step | Change | Exit condition |
|---|---|---|
| 1 | Stop new slot pins with reason `componentAbi`, new brokers and new attach protocols. Take the contracts that only tests use out of the SDK. | A composition that adds such a pin is refused. The SDK contract set holds no contract that only tests use. |
| 2 | Add `port:` resolution and convert `zenoh-holder-publisher`. | Two instances of one ELF attach under two holder names in one boot. A port of another instance does not resolve. |
| 3 | Add the session kind and the shared session contract. Convert the Zenoh client, then the network client. | One generated binding serves both clients. Each exam of the two clients passes. |
| 4 | Add the call and operation forms, and convert the compositions that use the two brokers. | The call and operation exams pass with no broker in the composition. |
| 5 | Add component spec version 2 with ports, and connections with a carrier in the system spec. | The derived version 1 system spec of a converted composition equals the committed bytes. One ELF publishes over the fabric in one composition and over Zenoh in another. |
| 6 | Write the first Suyu release and the same holder in Suyu. | The Suyu ELF replaces the Rust ELF with no change to the composition except the component it names. |
| 7 | Describe one robot leg: three joints, one sensor, a stop and a lost device. | The host check refuses a second owner of a joint, and a start before the leg is ready. |

Three work items exist. The item `component-abi-pins-frozen` is done and holds the slot pins of step 1. The item
`sdk-test-contracts` holds the contracts of step 1. The item `port-names` holds step 2. The other steps have none.

Steps 1 to 5 need no Suyu. The parts of Suyu that use no session can start at any time. The session checker starts after
step 3 fixes the session form. Step 7 supplies the composition that open question 7 of entry 35 asks for.

If step 5 cannot reproduce an existing composition, stop and record the field that blocks it. That field shows which
part of the current format needs a new version.

## Cost and risk

- **Frozen exams.** A contract that changes needs a planning PR, and its item supersedes each promise it makes false.
  Steps 3 to 5 carry most of this cost.
- **Zenoh work in progress.** `zenoh-service-client/v3` has open items. Step 3 starts after they land, or the two
  changes conflict in one adapter.
- **The naming rule is implicit in step 2.** No check relates a port to a grant name until step 5 derives the grants. A
  port with no grant fails when the component starts.
- **Two forms exist for a time.** Unconverted components keep slots and grant names. A converted composition must not
  mix both forms for one connection.

## Decisions

The owner made these choices on 2027-01-01:

1. The fabric stays for local streams, because it works without TCP.
2. The first Suyu release emits an ELF.
3. Suyu lives in this repository.
4. Calls and operations become forms of a session.
5. The root resolves a port by the naming rule, and the generation gets no port table in step 2.

## Open decision

**A stream with local and remote subscribers.** The [Zenoh service decision](../decisions/zenoh-service.md) plans no
bridge, because the service must not depend on the fabric. Two designs respect that rule:

- **A gateway component.** It subscribes to the fabric and publishes as a Zenoh holder. Neither service knows the other.
  It costs one component and one more copy of each sample.
- **Two connections on one port.** The publisher sends each sample to both carriers. It needs no new component, but a
  slow or lost network then reaches into the publisher.

This plan recommends the gateway. Step 5 needs the answer.
