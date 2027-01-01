# 18. Per-destination network authority

| | |
| --- | --- |
| Route | safety |
| Current owner | [Network service](../architecture/network-service.md#boundary) |
| Enables | an audit of every remote that a robot component can reach |

## Motivation

[`contracts/network-destination/v1/`](../../contracts/network-destination/v1/schema.zt)
gives each holder exact destinations. An entry names one transport, one address
or bounded DNS name, and one port. It carries four independent rights: connect,
send, receive, and listen. The format cannot represent a wildcard. Each entry
also carries its budgets. `network-application/v5` declares listener rows, and
the service resolves names under a separate resolver authority.

That contract answers the four questions this entry once asked: wildcards, DNS,
inbound authority, and budgets.

A robot puts new pressure on the exact form. Its peers are an operator station,
a ROS 2 graph, and a fleet service. This entry keeps the questions that those
peers raise.

## Open questions

- An exact row needs the address of the peer at build time. An operator station
  on a DHCP network has no fixed address. Does each address need a new
  generation, or does a bounded pattern return?
- Zenoh scouting uses a UDP multicast group, and the service refuses it
  ([scouting](../architecture/zenoh-transport.md#scouting)). Does discovery get
  a destination form, or does a generation name every peer?
- A destination row bounds the first TCP peer. A Zenoh router forwards beyond
  that peer. What bounds the parties that receive a sample past the router?
- A row names an address. Which mechanism authenticates the peer at that
  address? [A5](../plans/authority-and-trust.md#a5-acceptance) plans remote
  typed endpoints.
- [Entry 36](36-safety-envelope.md) gives an operator stop authority. Which
  declaration states that a network peer carries it?
- Do destination rows appear in the authority diff of
  [entry 1](01-authority-diff-gate.md) and the reachability query of
  [entry 9](09-grant-graph-introspection.md)?
- The budgets of an entry bound counts and bytes. None is a rate. Does a
  teleoperation link need a rate, and does [entry 25](25-resource-accounts.md)
  own it?
