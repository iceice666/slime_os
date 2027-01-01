# 39. Proofs that a small checker accepts

| | |
| --- | --- |
| Route | verification |
| Depends on | the first release of [Suyu](../plans/suyu-language.md), and its [justifications](../plans/suyu-language.md#justifications) in core |
| Enables | a component that states a property of its own behavior and shows it at compile time; [entry 36](36-safety-envelope.md)'s limits as types in controller source |

## Motivation

The first release of Suyu proves comparisons between integers, such as
`i != j`. It adds a check at run time for a condition that it cannot prove.

A controller has stronger conditions. A command stays inside the limits of its
joint. A lost command leads to an `idle` request. A test shows such a property
for the inputs that it runs. A proof shows it for each input that the stated
assumptions permit.

A strong prover has a cost. Its result can change with its version, its time
limit, or its random seed. A build that depends on such a result is not
deterministic.

## Design sketch

### Find and check are two steps

| Step | Who does it | Trusted |
| --- | --- | --- |
| Find a proof | built-in rules, an SMT solver, a person, or an agent | no |
| Check the proof | one small checker in the compiler | yes |

Any method may find a proof. The proof is a block in the Suyu source, so a
solver, a person and an agent write the same form.
A build runs the checker and never runs a search. The same source and proof
then give the same result on each machine.

If the source changes and the proof no longer fits, the checker refuses it. The
author then searches again.

### The language form

The [plan for later releases of Suyu](../plans/suyu-later-releases.md) owns the
syntax. Release 3 adds conditions in types, loop invariants, and properties of
behavior. Release 4 adds the proofs of this entry. Release 3 is usable without
release 4, because each of its conditions can be a check at run time.

### Proof values have grade zero

A proof exists only at compile time. In the terms of
[entry 35](35-choreography-quantitative-description.md), its grade is zero: the
program never uses it at run time. The compiler erases it, so a proof adds no
byte to the ELF.

### An assurance class for each condition

The report of the compiler uses the classes of
[entry 35](35-choreography-quantitative-description.md#design-sketch). A proved
condition is `static`. A condition with a check at run time is `monitor`, and
that check stops the component. A condition that the author declares without a
proof is `assumed`, and the report lists each one.

## What a proof does not show

- **The peer.** A peer can be any ELF. Each received message still needs a check
  at run time.
- **The hardware.** A proof can show that the component sent a stop request. It
  cannot show that the motor stopped.
- **Time.** No pinned kernel reserves CPU time, so a proof makes no claim about a
  deadline. The [MCS proposal](../decisions/mcs-cpu-budgets.md) owns that limit.
- **The statement.** A proof shows that the program meets the condition that the
  author wrote. A wrong condition stays wrong.
- **The translation.** The checker judges core. The step from core to LLVM IR,
  clang, and the runtime library stay trusted for the behavior of the component.

A proof grants no authority. `slime-root` admits a proved ELF by the same rules as
any other ELF.

## Boundaries with other entries

- [Entry 35](35-choreography-quantitative-description.md) owns message order
  between components. This entry covers the code inside one component.
- [Entry 36](36-safety-envelope.md) owns the enforcement of actuator limits. A
  proof in a controller does not replace that enforcement.
- [Entry 26](26-hermetic-testing.md) owns tests of a composition. A proof does
  not replace a test of the real peer.

## Open questions

1. How often does the translation from a solver answer to a proof block fail?
2. How large is a proof for one real controller, and how long does its check
   take?
3. How does the checker get its own assurance? A second implementation and a
   corpus of invalid proofs are two options.
4. Which condition in a real component do the built-in rules fail to prove, while
   a check at run time is not acceptable? Work on this entry starts with that
   example.

5. Can a proof about a simple form of data carry over to a faster form? An example is
   arithmetic on unary numbers and on binary numbers. Cubical type theory gives
   this as a theorem inside the language. A lemma that maps one form to the other
   gives part of it with no new theory. This question has no planned release.

## References

- [Proof production in cvc5](https://cvc5.github.io/docs/latest/proofs/proofs.html)
  describes a solver that emits a proof object for a separate checker.
- [Sledgehammer](https://isabelle.in.tum.de/doc/sledgehammer.pdf) asks external
  provers and returns a proof text that Isabelle checks.
- [Verus](https://arxiv.org/abs/2303.05491) verifies Rust programs with an SMT
  solver. It uses linear types together with proof values that do not run.
- [Internalizing representation independence with univalence](https://arxiv.org/abs/2009.05547)
  transfers correctness theorems from simple implementations to complex ones in
  cubical type theory.
- [Quantitative type theory](https://bentnib.org/quantitative-type-theory.html)
  defines the grade zero that this entry uses for proof values.
