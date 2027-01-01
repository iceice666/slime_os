# Suyu after the first release

This plan owns the features and the syntax that Suyu adds after its [first release](suyu-language.md). Nothing here is
implemented, and no work item exists yet. The syntax is fixed early for one reason: the first release reserves these words,
so a later release breaks no program.

## Conclusion

| Release | Adds | A robot component then gains |
|---|---|---|
| 2: abstraction | function blocks, constraints, constant evaluation, derived units, fixed-point numbers, child components | one filter or sort for many types, and velocity as a type |
| 3: conditions | conditions in types, `ensures`, `invariant`, quantifiers, properties | a limit that the compiler checks along the whole path of a command |
| 4: proofs | `ghost`, `lemma`, proof blocks | conditions that the built-in rules cannot prove |
| 5: systems | recursion, recursive types, device registers, parallel blocks | drivers and planners in Suyu |

Release 3 is the center of this plan. Its features reuse the facts, the run-time checks and the session states of the first
release.

## One component with the features of release 3

This component moves a knee toward a target by a limited step. The two interfaces do not exist. They show the form.

```suyu
module knee_controller;

import interface KneeCommand;
import interface KneeDrive;

type KneeAngle = Angle where -400 mrad <= value, value <= 2100 mrad;

const maxStep : Angle = 20 mrad;
const period : Duration = 10 ms;
const window : Duration = 100 ms;

component {
  port commands : server KneeCommand;
  port drive : client KneeDrive;
  clock : Clock;
  timer : Timer;
}

property idleAfterSilence {
  after timer.at;
  require drive.idle;
  before commands.request;
}

fn step(current : KneeAngle, target : KneeAngle) -> KneeAngle
  ensures result <= current + maxStep, current - maxStep <= result
{
  if target > current + maxStep { return current + maxStep; }
  if target < current - maxStep { return current - maxStep; }
  return target;
}
```

The built-in rules prove `step`. In the first branch, `current + maxStep` is less than `target`, and `target` is at most 2100
mrad. The result is therefore a `KneeAngle`. If an author writes `current - maxStep` in the first branch by mistake, the
compiler cannot prove the lower limit. It reports the line and keeps a check at run time.

## Release 2: abstraction

### Function blocks

A function can take a block of code as a parameter:

```suyu
fn List.sortBy[A](
  items : inout List[A],
  less : fn(view A, view A) -> Bool,
)

joints.sortBy(fn(a, b) => a.angle < b.angle);
```

| Rule | Reason |
|---|---|
| A block exists only for the time of the call. It cannot be stored or returned. | It can then use local variables and authority values with no lifetime notation. |
| A variable that the block changes counts as an `inout` argument of the call. | The rule against two names for one changing value still holds. |
| The compiler makes one copy of the function for each block. | No call goes through a pointer, and the stack bound stays known. |
| A `?` in a block needs `! E` in the block type. | The first line of the function still shows each error. |

### Constraints

A constraint names operations that a type must have. A witness supplies them for one type. Both words have the meaning that
they have in Zutai.

```suyu
constraint Ordered[A] {
  fn less(a : view A, b : view A) -> Bool;
}

witness Ordered[Joint] {
  fn less(a : view Joint, b : view Joint) -> Bool = a.angle < b.angle;
}

fn largest[A : Ordered](items : view List[A]) -> Option[A] { ... }
```

A type has at most one witness for a constraint. The witness is in the module of the type or of the constraint. Inside
`largest`, a dot call also finds the operations of `Ordered`. The compiler selects each witness at compile time.

### Constant evaluation

A `const` can call a function that has no authority parameter and no error:

```suyu
const sineTable : Array[I32, 256] = buildSineTable();
```

The compiler runs the function within a fixed number of steps. If the function needs more, or stops, the compiler refuses
the program.

### Derived units

```suyu
pub quantity AngularVelocity : I32 unit urad = Angle per 1 s;
```

| Operation | Result |
|---|---|
| `Angle / Duration` | `AngularVelocity` |
| `AngularVelocity * Duration` | `Angle` |

The compiler uses a 128-bit intermediate value and rounds toward zero. A result outside `I32` stops the component. The
division is refused if the program declares no quantity for it.

### Fixed-point numbers

`Fixed[I32, 16]` is an `I32` with 16 bits after the binary point. It holds a factor that has no unit:

```suyu
const gain : Fixed[I32, 30] = 0.1;

fn smooth(state : Angle, raw : Angle) -> Angle = state + (raw - state) * gain;
```

| Rule | Detail |
|---|---|
| Literal | The compiler rounds `0.1` to the nearest value of the type. It refuses a literal outside the range. |
| Product | `Angle * Fixed` gives `Angle`. It has a 128-bit intermediate value and rounds toward zero. |
| Overflow | It stops the component, as for an integer. |
| Facts | Two values of the same type compare as integers, so facts cover them. |
| Functions | The standard library supplies `sqrt`, `sin`, `cos` and `atan2` with integer arithmetic. |

A product rounds, so `smooth` stops when the difference is 10 microradians or less. A filter that needs more keeps its
state in a smaller unit.

Each target gives the same result to the last bit. No release plans `F32` or `F64`. The words stay reserved. A component that
needs them is written in another language, or gives a reason to change this decision.

### Child components

A component with spawn authority can start and watch other components:

```suyu
component {
  services : Child[3];
  clock : Clock;
  timer : Timer;
}

main {
  for i in 0..3 { services[i].start(); }
  loop {
    select {
      on services.ended() as i, cause => { services[i].start(); }
    }
  }
}
```

`Child` names no executable. The system spec binds each child to an instance, so the same supervisor serves another
composition. `start` passes only the grants that the system spec lists. Restart limits and backoff are ordinary Suyu code, and
[entry 8](../directions/08-declarative-supervision.md) owns the declared form of that policy.

## Release 3: conditions

### One rule for each condition

Each condition in this release follows the [table of the first release](suyu-language.md#checks-and-proof). The compiler
proves it, refuses the program, or adds a check at run time. `prove` still demands a proof. The author therefore learns no
second system.

### Conditions in types

```suyu
type KneeAngle = Angle where -400 mrad <= value, value <= 2100 mrad;
```

`value` names the value itself. A `KneeAngle` can be used as an `Angle` with no check. The other direction has two forms:

| Form | If the condition is false |
|---|---|
| `let knee : KneeAngle = angle;` | the component stops |
| `KneeAngle.from(angle)` | the result is `#none`, and the program handles it |

An author uses the second form for a value that comes from a message. A wrong message from a peer must not stop a controller.

### Conditions on functions and loops

| Word | Place | Meaning |
|---|---|---|
| `requires` | function | true at the call, as in the first release |
| `ensures` | function | true at each `return`; `result` names the result, and `old(x)` is the earlier value of an `inout` parameter |
| `invariant` | loop | true before the loop and after each turn |

```suyu
let mut high : U32 = 0;
for i in 0..readings.length()
  invariant high <= i
{
  if readings[i] > threshold { high = high + 1; }
}
```

The built-in rules prove this invariant. After the loop, `high <= readings.length()` is a fact. An invariant such as
`total <= 1000 * i` has a product, so it stays a check at run time until release 4.

A caller uses `ensures` as a fact and does not read the body. In a function with `! E`, `result` is the value of `#ok`, and
`ensures` says nothing about an error.

### Quantifiers

`forall` and `exists` cover a range of integers:

```suyu
fn isSorted(items : view List[Angle]) -> Bool =
  forall i in 1..items.length() : items[i - 1] <= items[i];
```

A range always has an end, so a quantifier can also run as a loop. Each condition of this release can therefore be a check at
run time. `suyu check --runtime-checks` shows the cost of each one that remains.

### Properties

A property states a rule about the order of operations of one component. It has two forms:

```suyu
property idleAfterSilence {
  after timer.at;
  require drive.idle;
  before commands.request;
}

property noFastMove {
  never drive.move(angle, speed) where speed > maxSpeed;
}
```

- An event is an operation on a port, or an arm of `select`. The name uses the port and not the local session name.
- The first form says: between the first event and the last event, the middle event must occur.
- The compiler turns a property into a small state machine. It follows the states through the program, as it does for the
  states of a session.
- If a path can break the property, the compiler names that path and adds the state machine as a check at run time. With
  `prove` before `property`, it refuses the program.

A property says that something wrong never happens. It cannot say that something happens in the end, because that is a claim
about time. A component that stops has broken no property.

## Release 4: proofs

[Entry 39](../directions/39-checked-proofs.md) gives the reason for this design: any method may find a proof, and only a small
checker is trusted.

### Ghost code

`ghost` marks a value, a parameter or a function that exists only at compile time. The compiler erases it. Code that runs
cannot read a ghost value. A condition that uses one can have no check at run time, so the program must prove it.

```suyu
ghost let before = items;
items.sortBy(fn(a, b) => a < b);
prove isPermutation(before, items);
```

This proof needs `sortBy` to state the same condition in its `ensures`.

### Proof blocks

A proof is part of the source. `by { ... }` after a `prove` statement contains the steps:

```suyu
prove items[0] <= items[k] by {
  prove items[k - 1] <= items[k] by isSorted(items) at k;
  headIsLeast(items, k - 1);
}
```

A proof block has five kinds of steps:

| Step | Meaning |
|---|---|
| `prove c;` | The built-in rules prove `c`, and `c` is a fact after this step. |
| `prove c by q at k;` | `c` is the case `k` of the `forall` in `q`. |
| `prove c by linear(f, 2 * g);` | `c` follows from the sum of the facts `f` and `g`, with these factors. |
| a call of a lemma | Its `requires` must hold, and its `ensures` is a fact after this step. |
| `if` or `match` | Each branch proves the condition for one case. |

The checker verifies each step and searches for nothing. The compiler then erases the block.

### Lemmas

A lemma is a proof with a name and parameters. Its body is a proof block:

```suyu
lemma headIsLeast(items : view List[Angle], k : U32)
  requires isSorted(items), k < items.length()
  ensures items[0] <= items[k]
  decreases k
{
  if k > 0 {
    prove items[k - 1] <= items[k] by isSorted(items) at k;
    headIsLeast(items, k - 1);
  }
}
```

A lemma can call itself. `decreases` names a value that gets smaller at each call and is never negative. A module can contain
only lemmas, so a long proof does not have to stand beside the code that runs.

### Solvers write proof blocks

```text
suyu prove --solver cvc5 knee_controller.suyu    adds a proof block at each `prove` that has no proof
suyu check knee_controller.suyu                  checks the blocks, and runs no solver
```

- The tool asks the solver, and then writes a proof block in Suyu. An author can read, shorten and edit it.
- The checker does not know who wrote a block. A person, a solver and an agent use the same steps.
- A build needs no solver, and no second file or format exists.
- If the code changes and a step no longer holds, the compiler names that step.

The tool must translate the answer of the solver to these steps. It fails for some answers. The author then adds a smaller
`prove` statement as a hint, or writes the proof.

### Assumptions

`assume c;` states a fact with no proof. The report lists each one. An assumption never removes a check that protects memory,
such as an index check. A false assumption can give a wrong result, but it cannot give access to another value.

## Release 5: systems

### Recursion and recursive types

A function can call itself if the compiler can prove a constant limit for the depth:

```suyu
type Tree in a =
  | #leaf
  | #branch : { value : I32; left : Box[Tree in a] in a; right : Box[Tree in a] in a; };

fn sum(tree : view Tree in a, depth : U32) -> I32
  requires depth <= 16
  decreases depth
{
  match view tree {
    #leaf => return 0;
    #branch node => {
      if depth == 0 { fail "tree too deep"; }
      return node.value + sum(node.left, depth - 1) + sum(node.right, depth - 1);
    }
  }
}
```

The stack bound is the frame size multiplied by the limit. For recursion, `requires` and `decreases` must be proved. A check at
run time is not enough here, because `stackBytes` must be known before the component starts.

### Device registers

```suyu
registers PwmChannel {
  control : U32 at 0x00 { enable : bit 0; mode : bits 1..3; };
  period  : U32 at 0x04;
  status  : U32 at 0x08 readonly;
}

component {
  pwm : Device[PwmChannel];
  done : Interrupt;
}

main {
  pwm.period.write(20000);
  pwm.control.write({ enable = true; mode = 1; });
  ...
}
```

- `1..3` names bits 1 and 2, as a range does elsewhere in Suyu.
- Each `read` and `write` is one access. The compiler does not remove, join or reorder them.
- The author names no address. The root grants the device and the runtime maps it.
- An interrupt is an arm of `select`.
- A device vendor owns a register layout, and Slime does not. The rule that Zutai owns each Slime format therefore does not
  apply to it.

### Parallel blocks

```suyu
parallel {
  left.solve();
  right.solve();
}
```

Each statement can run on its own thread, and the block ends when all of them end. Two statements cannot use the same place
if one of them changes it. A session or a port belongs to at most one statement.

The component runtime permits two threads today, and each kernel uses one core.
[Entry 34](../directions/34-capacity-ceilings.md) owns both limits. This feature starts only after that entry has a target with
more than one core.

## Work inside Slime OS

These steps change the tools and not the language. The [native development plan](native-development.md) owns them.

| Step | Effect on Suyu |
|---|---|
| D2 | The compiler can write a `SLIMECME` image with no separate ELF step. |
| D3 | The compiler runs as a component and builds inside Slime OS. |
| D7 | The Suyu toolchain is part of a full reproduction of a generation. |

The compiler uses clang, and clang does not run on Slime OS. D3 must therefore choose between a port of LLVM, a
[foreign workload](foreign-workloads.md), and a small second back end. That choice waits until D3 starts.

## What Suyu never adds

| Excluded | Use instead |
|---|---|
| A way to declare a wire format | a Zutai contract |
| A choreography or a composition in the source | the [description of entry 35](../directions/35-choreography-quantitative-description.md) |
| `unsafe` code in a component | another language against the same contracts |
| A global allocator, a garbage collector or exceptions | allocators, `with` and `?` |
| Floating point | fixed-point numbers, or another language against the same contracts |
| Macros and reflection at run time | constant evaluation and constraints |
| A proof that gives authority | a grant in the system spec |

## Exit conditions

A release starts only when a real component needs it. Each row names the component that decides.

| Release | Exit condition |
|---|---|
| 2 | One `sortBy` sorts two types in a booted component. The IR has no indirect call. |
| 3 | The knee controller has no check at run time in `step`. A wrong sign in any of its branches removes that proof. |
| 4 | A build with no solver accepts a proof block that the tool wrote. It refuses the same block after a change to one step. |
| 5 | A Suyu driver replaces `pwm-servo-driver` and passes its exam. |

## Decisions

The owner made these choices on 2027-01-01:

1. Suyu avoids floating point, and uses integer quantities and fixed-point numbers.
2. A proof is a block in the `.suyu` source. A separate proof file was the alternative. It needs its own Zutai contract, and
   a reviewer does not see it beside the code.
3. The choice of a compiler back end inside Slime OS waits until D3 starts.
