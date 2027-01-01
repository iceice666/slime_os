# 35. Choreographies and quantitative types as a system description

| | |
| --- | --- |
| Route | composition |
| Depends on | a typed contract for native endpoint messages (open question 1), which the [component authoring plan](../plans/component-authoring.md#sessions) proposes |
| Enables | one authored form for a composition, in-tree or out-of-tree; generated protocol bindings in the component SDK; a protocol model that [entry 7](07-schema-interposition.md) can check a trace against |

## Motivation

A system spec declares which instances exist and which grants connect them.
It does not declare the order of messages on a grant. It does not declare how
many times a holder may use a capability that a message carries. Both facts
live in component code and in prose today. The client attach in the
[Zenoh service decision](../decisions/zenoh-service.md) is one example.

Two formalisms cover the two facts:

- A **choreography** is one global description of the messages that all roles
  exchange. **Endpoint projection** derives the local protocol of each role
  from it.
- A **grade**, from quantitative type theory (QTT), is the permitted use count
  of a value: zero, exactly one, at most one, or unrestricted.

One description then serves two readers. A component author receives a
generated binding that admits only the projected order. An integrator receives
a host check that the grants of a composition can carry the protocol.

The description may also replace the system spec as the authored form of a
composition. An integrator then writes roles, protocols, grants, and resource
bounds in one record, and the system spec becomes a derived output.

## Design sketch

The description is a host-only Zutai record. It names roles, binds each role
to an instance, and names the grant that each message uses.

The protocol core has four forms: `end`, `send`, a labeled `choice` that one
role owns, and a `repeat` with a constant bound. The checker projects each
role and refuses a protocol whose projection is undefined. It inserts no
message and assumes no coordinator.

A grade is an interval `[lo, hi]` of uses. A sequence adds intervals, a
bounded `repeat` multiplies them, and a `choice` joins them. The checker
applies grades to the capabilities and loans that messages carry. A grade
states how many times a holder uses a value.
[Entry 25](25-resource-accounts.md) states how much of a resource a holder may
hold. The two do not replace each other.

The generated binding is a `no_std` Rust typestate module. Each transition
consumes the current state value and returns the next one. The
[component SDK](../architecture/component-system-image.md) carries the
binding, so an
[out-of-tree component](../plans/out-of-tree-components.md) receives the same
protocol as an in-tree one. The
[native development plan](../plans/native-development.md) lets its language
import generated protocol bindings. That language is Suyu. Suyu consumes the
same projection and needs no second wire format.

Every obligation reports one assurance class. A required class is never
satisfied by a weaker one.

| Class | Meaning |
| --- | --- |
| `static` | The host checker proves it from the normalized description. |
| `admitted` | An existing admission or resource mechanism enforces it on the target. |
| `monitor` | A runtime observer detects a violation and does not prevent it. |
| `assumed` | The author declares it, and nothing establishes it. |
| `unsupported` | The selected target cannot honor it, and the check refuses. |

A first protocol with both order and a linear resource is the Zenoh service
client attach. It has a control endpoint, two loans, one outstanding request,
and a session that the adapter poisons when a completion is missing.
[`zenoh-service-client`](../../contracts/zenoh-service-client/) defines its
wire records.

## Path to replacing composition authoring

The description replaces the authored system spec in three stages. Each stage
is usable without the next.

1. **Check.** The description refers to an authored system spec and names its
   grants. It declares no grant.
2. **Derive.** The description becomes a computed source. `COMPUTED_SYSTEM_SOURCES`
   in `scripts/lib/system_spec.py` already maps a `.zt` source to a derived
   `.zti` and refuses a competing source. The derived system spec of an
   existing composition must equal the committed one byte for byte.
3. **Replace.** An integrator authors a new composition only as a description.
   An external repository authors the same record, which the
   [out-of-tree plan](../plans/out-of-tree-components.md) needs.

Three rules hold in every stage:

- The system spec record and every boot format keep their shape. The
  system-spec checker and admission judge the derived output as they do today.
- The description states every grant. A protocol step never creates a grant,
  as [system-spec helpers](../../contracts/system-spec/README.md) infer none
  today.
- The derivation refuses a description that cannot express a field the system
  spec requires. It never drops or defaults that field.

## Boundaries with other entries

- [Entry 1](01-authority-diff-gate.md) and
  [entry 9](09-grant-graph-introspection.md) own the authority diff and
  grant-graph queries. This entry adds neither.
- [Entry 8](08-declarative-supervision.md) owns restart policy. A protocol
  names the policy that applies when a session ends early and defines none.
- The [MCS proposal](../decisions/mcs-cpu-budgets.md) owns CPU budgets. A CPU
  time obligation is `unsupported` while every pinned kernel has
  `KernelIsMCS OFF`.
- Ordered sessions over Zenoh, descriptions that span several generations,
  and stream traffic envelopes are outside this entry.

## Open questions

1. Which contract names the type of a native endpoint message?
   [`interface-schema/v1`](../../contracts/interface-schema/v1/schema.zt)
   has three kinds: `stream`, `call`, and `operation`. Each service defines
   its native records in its own contract. No work on this entry starts
   before this question has an answer.
2. How does the description state the parts of a system spec that are not
   protocol facts? Slot pins, notification bindings, lifecycle policy, clock
   authority, network destinations, and state bindings are examples.
3. Does a composition with no ordered protocol move to the description, or
   does it stay an authored `.zti`?
4. Which merge rule applies at a `choice` for a role that receives no label?
   Structural equality of the continuations is the conservative rule.
5. Which deadlock claim holds for blocking rendezvous when an instance takes
   part in two protocols at once?
6. What does the binding claim when Rust drops a state value or panics? A
   linear obligation then ends without its required use.
7. Which composition shows a defect class that the check refuses and review
   does not find? A two-message handshake does not answer this.

## References

- Atkey, [The Syntax and Semantics of Quantitative Type Theory](https://bentnib.org/quantitative-type-theory.html),
  LICS 2018, defines the graded usage discipline this entry borrows.
- Das, Hoffmann, and Pfenning, [Work Analysis with Resource-Aware Session Types](https://arxiv.org/abs/1712.08310),
  combine session protocols with resource bounds.
- Das and Pfenning, [Rast: A Language for Resource-Aware Session Types](https://arxiv.org/abs/2012.13129),
  add arithmetic refinements. The interval algebra above is a smaller subset
  and implements neither calculus.
- Hou, Lagaillardie, and Yoshida, [Fearless Asynchronous Communications with Timed Multiparty Session Protocols](https://arxiv.org/abs/2406.19541),
  treat timeouts and failures, which this entry leaves out.
