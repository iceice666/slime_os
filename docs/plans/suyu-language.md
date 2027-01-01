# Suyu language design

This plan owns the design of the Suyu language: its source form, type rules, failure rules and compiler. The
[component authoring plan](component-authoring.md#suyu) owns the scope of the first release and the ports and sessions
that Suyu uses. The [plan for later releases](suyu-later-releases.md) owns the features that come after it. Nothing here is
implemented, and no work item exists yet.

The [decisions](#decisions) section lists the choices of the owner. Every other choice on this page is a proposal.

## Conclusion

Suyu is a strict, statically typed language for one Slime component. It has four rules that Rust with generated bindings
does not have:

1. A function can use only the authority that its parameters name.
2. A session, a loan or a reply must reach its end on every path that does not stop the component.
3. Each quantity has a unit.
4. A function can allocate only from an allocator that its parameters name. No recursion exists, so the stack has a bound.

The compiler emits LLVM IR as text. The pinned clang turns it into an ELF.

## Terms

| Term | Meaning on this page |
|---|---|
| Data | A value that the program can copy and drop |
| Move-only value | A value with one owner that the program can drop: a value in an `Arena` or a `FixedBuffer` |
| Linear value | A value that the program must use exactly once: a session, a loan, a reply or a heap value |
| Authority value | A port, a timer or another resource that the component declares |
| State | The point that a session has reached in its protocol |

## A client

This is `zenoh-holder-publisher` in Suyu. The Rust source is 95 lines.

```suyu
module zenoh_holder_publisher;

import interface ZenohHolder;

const openLimit : Duration = 12 s;
const spacing : Duration = 50 ms;

component {
  port samples : client ZenohHolder;
  clock : Clock;
}

main {
  let openBy = clock.now() + openLimit;
  with session = samples.attach() {
    if session.rows() != 1 { fail "rows"; }
    for sequence in 0..4 {
      publishWhenOpen(&session, clock, openBy, sequence)?;
      clock.sleep(spacing);
    }
  } else lost {
    fail "session";
  }
}

fn publishWhenOpen(
  session : inout ZenohHolder.Ready,
  clock : Clock,
  openBy : Instant,
  sequence : I64,
) -> Unit ! ZenohHolder.Lost {
  let payload : Bytes[12] = Bytes.fill(U8.truncate(sequence));
  loop {
    match session.publish(row = 0, sequence = sequence, payload = payload)? {
      #accepted reply if reply.reached >= 1 => return;
      #linkClosed if clock.now() < openBy => clock.sleep(1 ms);
      _ => fail "publication result";
    }
  }
}
```

The source contains no slot, no address, no grant name and no `unsafe`. The type of `publishWhenOpen` states that it uses
one session and the clock, and that the session can be lost.

## A server

This component forwards a joint command to a drive. It idles the joint when no command arrives for 100 ms. The two
interfaces do not exist. They show the form.

```suyu
module joint_guard;

import interface JointCommand;
import interface JointDrive;

const window : Duration = 100 ms;

component {
  port commands : server JointCommand;
  port drive : client JointDrive;
  clock : Clock;
  timer : Timer;
}

main {
  let mut stopAt : Option[Instant] = #none;
  with joint = drive.attach() {
    loop {
      select {
        on timer.at(stopAt) => {
          joint.idle()?;
          stopAt = #none;
        }
        on commands.request() as request, reply => {
          match joint.move(angle = request.angle) {
            #ok => {
              reply.send(#applied);
              stopAt = #some (clock.now() + window);
            }
            #err _ => {
              reply.send(#refused);
              fail "drive";
            }
          }
        }
      }
    }
  } else lost {
    fail "drive";
  }
}
```

If the author writes `joint.move(angle = request.angle)?`, the compiler refuses the program. The `?` can leave the block
while `reply` is open, and the caller would wait for an answer that never comes:

```text
joint_guard.suyu:25: `reply` is still open when this `?` leaves the block
  the client of port `commands` waits for one reply
  send a reply on the `#err` path, or handle the result with `match`
```

## Communication

An interface in Zutai declares each message type. Suyu imports the types, and the compiler encodes and decodes them. The
author never writes a byte offset. The port role and the interface kind decide which operations exist:

| Interface kind | Sender | Receiver |
|---|---|---|
| Stream | `port.publish(sample)` | `port.next()` |
| Call | `port.call(request)` | `port.request()`, then `reply.send(answer)` |
| Operation | `port.start(goal)`, then `goal.next()` or `goal.cancel()` | `port.goal()`, then `active.feedback(x)` and `active.finish(result)` |
| Session | `port.attach()`, then the operations of the interface | `port.accept()`, then the operations of the interface |

Each receive form also works as an arm of `select`. The component names its own port. The
[system spec](component-authoring.md#ports) decides which component is at the other end, and which carrier a stream uses.

### Two components and one stream

The publisher sends a `TelemetrySample` each 10 ms:

```suyu
module leg_sensor;

import interface TelemetryStream;

component {
  port telemetry : publisher TelemetryStream;
  clock : Clock;
  timer : Timer;
}

main {
  let mut sequence : U64 = 0;
  let mut due = clock.now();
  loop {
    match telemetry.publish({
      sequence = sequence;
      frame = { value = 1; };
      readings = [20; 21];
      label = Bytes.of("leg");
    }) {
      #sent => {}
      #full => {}
      #closed => fail "telemetry";
    }
    sequence = sequence + 1;
    due = due + 10 ms;
    timer.sleepUntil(due);
  }
}
```

The controller receives each sample and makes one call:

```suyu
module leg_controller;

import interface TelemetryStream;
import interface ParameterCall;

component {
  port telemetry : subscriber TelemetryStream;
  port parameters : client ParameterCall;
}

main {
  loop {
    match telemetry.next() {
      #sample sample => {
        let count = I64.from(sample.readings.length());
        match parameters.call({ parameter = Bytes.of("count"); value = count; }) {
          #reply answer if answer.accepted == 1 => {}
          _ => fail "command";
        }
      }
      #lost _ => {}
      #closed => return;
    }
  }
}
```

The server side of a call is the joint guard above.

### Results that the author must handle

| Operation | Results |
|---|---|
| `publish` | `#sent`, `#full`, `#closed` |
| `next` on a stream | `#sample`, `#lost` with a count, `#closed` |
| `call` | `#reply`, `#refused`, `#cancelled`, `#timeout`, `#closed` |
| `next` on a goal | `#feedback`, `#result`, `#cancelled`, `#closed` |

- A result that the program ignores is an error. Lost data is therefore visible in the source.
- `publish` never waits. `next` and `call` wait, and the route deadline bounds a call.
- A control loop that must not wait uses `with pending = port.start(request)?`. It then names `pending.next()` in a `select`.
- A message that does not decode closes the port. A peer can be any ELF, so the runtime checks each message.

### Copy or loan

The value forms copy the message into and out of the program. A large message has a second form with no copy in the
component:

| Form | Value | At the normal end of the block | On `?` |
|---|---|---|---|
| `with frame = port.borrow()?` | a read-only view of a received message | returns the loan | returns the loan |
| `with draft = port.draft()?` | a writable message that nobody else can see | seals and publishes it | discards it |

The view is safe to read in place. The root loans a sample only after the publisher
[seals the buffer](../architecture/typed-data-fabric.md), so the bytes cannot change after the check. The broker still
copies a large sample once. A seal is permanent, so each draft uses a new buffer.

The compiler knows the largest size of each message. It uses the inline form for a small message and a loan for a large
one. The source does not change.

## Memory

Suyu has no global allocator. A function that allocates has an allocator parameter, as in Zig. The type of a function then
shows that it can allocate, and an allocation that fails returns `#outOfMemory`.

### Allocators

| Allocator | Memory comes from | Release | Time of one allocation | Use |
|---|---|---|---|---|
| `FixedBuffer[n]` | `n` bytes in the frame or the image | all at the end of the block | constant | small scratch data with no quota |
| `Arena` | another allocator, or `Memory` | all at the end of the block | constant, except when it grows | the work of one cycle or one request |
| `Pool[A, n]` | `n` slots for one type | each value | constant | many values of one type with separate lifetimes |
| `General` | `Memory` | each value | grows with the free list | values of different sizes with separate lifetimes |
| `Failing` | another allocator | as the other allocator | as the other allocator | a test that makes allocation `k` fail |

`Memory` is not an allocator for small values. It is the resource that supplies pages, like the page allocator of Zig:

```suyu
component {
  port scans : subscriber LidarScan;
  port obstacles : publisher ObstacleList;
  memory : Memory max 16 pages;
}
```

The compiler writes this bound to `privatePageQuota` in the component spec. The generation decides the real quota. A
component with no `Memory` can still use `FixedBuffer` and `Pool`.

The root maps [private memory](../architecture/private-memory.md) but never takes a page back before the component stops.
`Memory` therefore keeps the pages that an arena releases, and gives them to the next arena.

### One arena for each scan

The two interfaces do not exist. They show the form.

```suyu
main {
  loop {
    with scratch = Arena.over(memory) {
      with scan = scans.borrow()? {
        let clusters = cluster(scratch, scan.points)?;
        with draft = obstacles.draft()? {
          for c in clusters {
            draft.items.push(centre(c))?;
          }
        }
      }
    } else error {
      match error {
        #outOfMemory => {}
        _ => fail "scan";
      }
    }
  }
}

fn cluster(
  scratch : Allocator,
  points : view List[Point],
) -> Vec[Cluster] in scratch ! #outOfMemory {
  with found = Vec.new(in scratch) {
    for point in points {
      if startsCluster(found, point) {
        found.push({ first = point; last = point; })?;
      } else {
        found.extendLast(point);
      }
    }
    return found;
  }
}
```

If the memory is full, the component skips one scan. The draft is discarded, the loan returns, the arena releases its
memory, and the loop continues. No statement in the source does this cleanup.

### Values that live in an allocator

`Vec[A] in a`, `Box[A] in a` and `Map[K, V] in a` name the allocator `a` in their type.

| Rule | Error that it prevents |
|---|---|
| The value cannot leave the block of `a`. | use after an arena is released |
| The value [moves](#move) and is not copied. | two owners of one vector |
| A value in a `Pool` or `General` is linear. `a.free(x)` ends it. | a leak, a double free, and use after free |
| A value in a `FixedBuffer` or `Arena` needs no `free`. | none: the block releases it |
| For an `Allocator` parameter, the value is linear unless the function returns it. | a leak when the caller passes `General` |

The third rule is the difference from Zig. Zig finds such an error at run time in a debug build. Suyu refuses the program.

`with v = Vec.new(in heap) { ... }` frees the value on each exit, so a `?` inside the block is permitted. `return v` moves
the value to the caller, and the block then does not free it. `cluster` uses both rules. `free` on an
`Arena` does nothing, so one function can serve each allocator. The compiler makes one copy of a function for each kind of
allocator. No call goes through a function pointer, and the stack bound stays known.

## Source form

| Element | Form | Origin |
|---|---|---|
| List value | `[20; 21]` | Zutai |
| Record type and value | `{ row : U16; }` and `{ row = 0; }` | Zutai |
| Tagged union type | `#none \| #some : A` | new |
| Tagged union value | `#some x` | Zutai |
| Binding | `let x = e;` and `let mut x = e;` | statement form |
| Function | `fn name(x : A) -> B ! E { ... }` | statement form |
| Control | `if`, `match`, `for`, `loop`, `break`, `continue`, `return` | statement form |
| Type argument | `List[Joint, 12]` | new |
| Comment | `// text` | statement form |
| Component | `component`, `main`, `with`, `select`, `fail` | new |
| Quantity literal | `50 ms` | new |
| Parameter mode | `view A` reads in place, `inout A` changes in place | new |
| Allocator of a value | `Vec[A] in scratch` | new |
| Change through a call | `f(&x)` and `x.f()` | new |

Record, list and tag values have the Zutai form, because an author reads Zutai contracts beside the source. Functions and statements do not have
the Zutai form. Zutai is lazy and pure, and Suyu is strict and has effects. One form with two evaluation orders would
mislead the reader.

One file is one module, and its name ends in `.suyu`. A module exports only the names it marks `pub`. An import names each module, and no name enters
scope in another way. A program has one `component` block and one `main` block.

```suyu
import interface KneeCommand;     // a Zutai interface
import joints;                    // a Suyu module: its names are `joints.Joint` and `joints.step`
```

### Operators

From the highest precedence to the lowest:

| Operators | Note |
|---|---|
| `x.f`, `x[i]`, `f(x)`, `x?` | |
| `-x`, `!x` | |
| `*`, `/`, `%` | |
| `+`, `-` | |
| `a..b` | only in `for` and in a range |
| `==`, `!=`, `<`, `<=`, `>`, `>=` | `a < b < c` is refused |
| `&&` | evaluates the right side only if the left side is true |
| `\|\|` | evaluates the right side only if the left side is false |

### `if` and `match` as expressions

```suyu
let step = if distance > limit { limit } else { distance };
let name = match state { #idle => "idle"; #moving _ => "moving"; };
```

As an expression, each branch is one expression of the same type, and `else` is necessary. `else if` continues a chain. A
record value in the condition of `if`, `match` or `for` needs parentheses, because `{` starts the body there. A record value
directly after `=>` needs them too, because `{` starts a block there.

The value of a tag ends before an operator, so `#some a + b` is refused. The author writes `#some (a + b)`.

### Type arguments

Type arguments use square brackets, as in `List[Joint, 12]`. An index uses them too, as in `joints[2]`. The two never
conflict, because a type or a function is not a value and has no index. A call infers its type arguments when it can. The full
form is `firstOr[Angle](items, other)`.

### `if let` and `let` with `else`

Both forms test one pattern, as in Rust:

```suyu
if let #some byte = output.pop() { uart.data.write(U32.from(byte)); }

let #some byte = output.pop() else { break; };
```

The `else` block of a `let` must leave the surrounding block. If a case that the pattern does not name has a linear payload,
the compiler refuses the form, and the author writes a `match`.

### Reserved words

The first release reserves the words of the [later releases](suyu-later-releases.md), so a program cannot use them as names:
`assume`, `by`, `constraint`, `decreases`, `ensures`, `exists`, `forall`, `ghost`, `invariant`, `lemma`, `parallel`, `property`,
`registers`, `where`, `witness`, `F32` and `F64`.

An interface can use any word as a name, because its author does not know Suyu. Each word is therefore permitted after a dot,
and as the name of a field or an argument before `=`, as in `rule.where` and `{ property = 3; }`. `move` is not reserved. It has
its special meaning only in `[move A]` and after `in`, so `joint.move(...)` is an ordinary operation.

## Functions

```suyu
pub fn stepToward(current : Angle, target : Angle, limit : Angle) -> Angle {
  let distance = target - current;
  if distance > limit { return current + limit; }
  if distance < -limit { return current - limit; }
  return target;
}
```

The full form is:

```text
pub fn name[TypeParameters](name : mode Type, ...) -> Type ! Errors requires Conditions { body }
```

The name, the parentheses and the body are necessary. Each other part is optional.

| Part | Rule |
|---|---|
| `pub` | Other modules can import the function. Without it, only this module can call it. |
| Parameters | Each parameter has a type. |
| `-> Type` | The result type. A function that omits it returns `Unit`. |
| `! Errors` | `-> A ! E` is a short form of `-> Result[A, E]`. A function that omits it returns no error, but `fail` or an overflow can still stop the component. |
| Body | `return` gives the result. The last expression has no special meaning. |

A function of one expression has a short form:

```suyu
fn isNear(a : Angle, b : Angle) -> Bool = (a - b).abs() < 5 mrad;
```

Types in the first line of a function are never inferred. Types of local variables are inferred. A caller, and the
compiler, then need only the first line to check a call.

### Parameter modes

| Form | Meaning | After the call, the caller has |
|---|---|---|
| `x : A` | The function receives the value. | its own copy for data, and nothing for any other value |
| `x : view A` | The function reads the value in place. | the same value, not changed |
| `x : inout A` | The function can change the value in place. | the changed value |

A session with `inout A` is in state `A` at the call and at a normal return. A session cannot have the mode `view`. An
authority value, such as `clock : Clock` or `scratch : Allocator`, has no mode. The function can use it during the call and
cannot keep it.

### Dot calls

Suyu has uniform function call syntax (UFCS). `x.f(y)` and `f(x, y)` are the same call, for each function `f` whose first
parameter accepts `x`:

```suyu
type Joint = { angle : Angle; limit : Angle; };

fn Joint.at(angle : Angle) -> Joint = { angle = angle; limit = 20 mrad; };

fn Joint.advance(joint : inout Joint, target : Angle) {
  joint.angle = joint.angle.stepToward(target, limit = joint.limit);
}
```

```suyu
let mut knee = Joint.at(0 mrad);
knee.advance(300 mrad);
Joint.advance(&knee, 300 mrad);
```

The last two lines are the same call. The compiler finds the function for `x.f(...)` in two places:

1. functions with the type prefix of `x`, such as `Joint.advance`, which need no import
2. functions named `f` that are in scope and whose first parameter has the type of `x`

If both places have a match, the compiler refuses the dot call, and the author writes the full form. A new library function
then cannot change which function an existing call means.

Only the module that declares a type can use its prefix. The prefix lets `List.push` and `Vec.push` have one short name.
`x.name` with no parentheses is always a field. A field cannot hold a function, so the two forms never conflict.

### Type parameters

```suyu
fn firstOr[A](items : view List[A], other : A) -> A {
  for item in items { return item; }
  return other;
}

fn addEach[const n : U32](a : Array[I32, n], b : Array[I32, n]) -> Array[I32, n] { ... }
fn find[in heap](table : view Array[Option[File in heap]], name : view Text) -> Option[U32] { ... }
fn keep[move A](place : inout Option[A], value : A) -> Option[A] { ... }
```

| Form | Meaning |
|---|---|
| `A` | a data type |
| `move A` | a type of any class except authority. The function can move a value of it, and cannot copy or drop one. |
| `const n : U32` | a constant |
| `in heap` | the allocator of a value that the function receives. The function cannot allocate from it. |

`A` is any data type, and `n` is a constant. The function can copy, store and compare `A` for equality. It can do nothing
else with `A`, because the first release has no traits.

### Calls

A call gives arguments by position, by name, or by position and then by name. An operation of an interface needs names:

```suyu
stepToward(now, goal, limit = 5 mrad)
session.publish(row = 0, sequence = 7, payload = payload)
```

### What a function cannot do

- It cannot call itself, directly or through another function.
- It cannot be stored, passed or returned as a value, and it cannot contain another function.
- Two functions in one scope cannot have the same name. A parameter has no default value.
- It cannot read a port, a resource or a mutable variable that is not a parameter. A module has no mutable variables.

`main` is not a function. It has no parameters, no result and no errors, and nothing can call it.

## Copy, move and change

### Four classes of values

| Class | Members | Copy | Move | Drop with no end |
|---|---|---|---|---|
| Data | numbers, quantities, `Bytes`, `List`, and records and unions of data | yes, implicit | not needed | yes |
| Move-only | a value in an `Arena` or a `FixedBuffer` | no | yes | yes |
| Linear | a session, a reply, a loan, a draft, or a value in a `Pool` or `General` | no | yes | no |
| Authority | a port, a clock, a timer, `Memory` or an allocator | no | no | not applicable |

A record or a union has the strictest class of its fields. It cannot contain an authority value. Size does not change the
class, so a larger bound never makes a program invalid. An author who wants no copy of a large value uses `view`.

### Collections of linear values

`Option`, `Result`, `Array`, `List`, `Vec`, `Box` and `Map` can hold a value of any class except authority. The collection
then has the strictest class of its elements. These rules keep each element in one place:

| Action | Form |
|---|---|
| Take one element | `replace(&table[i], #none)`. The form `let x = table[i]` copies, so it is refused here. |
| Change one element in place | `match inout table[i] { ... }` |
| Add an element that may not fit | `list.offer(x)`, which returns `#refused x` if the list is full. `push` accepts data only. |
| End the collection | `for x in move table { ... }`, which moves each element to the body |

### Copy

Each variable has its own value. A change to one variable never changes another:

```suyu
let a = Joint.at(0 mrad);
let mut b = a;
b.angle = 5 mrad;          // a.angle is still 0 mrad
```

The compiler can omit a copy when the program cannot observe the difference. A `Vec` has no implicit copy. The author
writes `v.clone(in scratch)?`, which shows the allocation and its possible failure.

### Move

These uses move a value that is not data: `let b = a`, an assignment, an argument for a parameter with no mode, a `return`,
and a field of a new record. The old name then has no value:

```suyu
reply.send(#applied);
reply.send(#refused);      // refused: `reply` moved in the line above
```

| Case | Rule |
|---|---|
| A branch moves a move-only value | The name has no value after the branches join. |
| A branch moves a linear value | Each other branch that continues must move or end it too. |
| A loop body moves a value from outside | The body must leave the loop or assign a new value to the name. |
| A new value is assigned to a `let mut` name | The old value drops. If it is linear, the program must end it first. |
| One field of a record | It cannot move alone. `let { first; second; } = pair;` moves each field. |
| `match x` | It moves `x` into the branch. `match view x` reads `x` in place, and `match inout x` lets the branch change the payload in place. `if let` accepts the same two words. |

The built-in `replace(&x, new)` puts a new value in `x` and returns the old one. It keeps a reply for later:

```suyu
let mut waiting : Option[ParameterCall.Reply] = #none;

// in the arm that receives a request
match replace(&waiting, #some reply) {
  #some old => old.send({ accepted = 0; revision = 0; });
  #none => {}
}

// in the arm that has the answer
match replace(&waiting, #none) {
  #some held => held.send({ accepted = 1; revision = 7; });
  #none => {}
}
```

The assignment `waiting = #some reply` is refused here, because `waiting` can still contain a reply that nobody sent.

### Change

Mutability belongs to a variable, and not to a type or a field.

| Name | Can change |
|---|---|
| `let x` | no: no assignment, no field assignment and no `inout` use |
| `let mut x` | yes |
| parameter with no mode, or with `view` | no |
| parameter with `inout` | yes, and the caller sees the change |
| name from `with` | yes, except for a `borrow`, which is a `view` |

An `inout` argument must be a place: a mutable variable, a field of a place, or an element of a place. The function form marks
it with `&`. The dot form does not mark the value before the dot:

```suyu
knee.advance(300 mrad);
Joint.advance(&knee, 300 mrad);
joints[2].advance(300 mrad);
first.swapWith(&second);
```

`&` is a mark in a call and not an operator. A program cannot store `&x` in a variable, because Suyu has no reference
values.

### No two names for one changing value

If one call has an `inout` argument, no `view` or `inout` argument of that call can name the same place:

```suyu
mix(&legs.left, legs.right)      // accepted: two different fields
mix(&legs.left, legs.left)       // accepted if the second parameter has no mode: it is a copy
mix(&legs.left, &legs.left)      // refused
mix(&joints[2], &joints[2])      // refused
mix(&joints[i], &joints[j])      // accepted if i != j: see the next section
```

The compiler evaluates the arguments from left to right, and the access through `view` or `inout` starts after that.
`v.push(v.length())` is therefore accepted.

`view` and `inout` exist only for the time of one call. A function cannot return one, and a record cannot contain one. Suyu
therefore needs no lifetime notation. The cost is that a function returns a copy of an element, and not a reference to it.

## Checks and proof

Some rules depend on values, such as `i != j` or `i < joints.length()`. The compiler tries to prove each one:

| The compiler finds | Result |
|---|---|
| The condition is always true. | No check at run time |
| The condition is always false. | The program is refused. |
| Neither | A check at run time. If the condition is false, the component stops before the access. |

The same rule applies to an index outside a bound, to two elements that can be the same place, and to a division by zero.

### Facts

The compiler collects facts about integers and quantities from the source:

| Source | Fact in the code that follows |
|---|---|
| `if i != j { ... }` | `i != j` inside the block |
| `if i == j { return; }` | `i != j` after the block |
| `for j in a..b` | `a <= j` and `j < b` |
| `let r = x % n;`, unsigned | `r < n` |
| `let j = i + 1;` | `j == i + 1`, because an overflow stops the component |
| `requires i != j` | `i != j` in the function |

This loop visits each pair of joints. The compiler proves each access, so the loop has no check at run time:

```suyu
for i in 0..joints.length() {
  for j in i + 1..joints.length() {
    mix(&joints[i], &joints[j]);
  }
}
```

A fact compares two names, or a name and a constant, with an optional constant offset. The operators are `==`, `!=`, `<` and
`<=`. The compiler combines facts by fixed rules, for example `i < j` and `j < k` give `i < k`. It uses no external solver.
The rules are part of the language, so each compiler version proves the same programs.

An assignment to a variable removes the facts about it. A loop removes the facts about each variable that its body assigns.
The compiler does not prove a condition such as `i * 2 != j`, and it then adds a check.

### `requires` and `prove`

A function can state a condition on its parameters. The body can use it as a fact, and each call must meet it:

```suyu
fn mixPair(joints : inout List[Joint, 12], i : U32, j : U32)
  requires i != j, i < joints.length(), j < joints.length()
{
  mix(&joints[i], &joints[j]);
}
```

The compiler treats the condition at each call by the table above. `mixPair(&joints, 3, 3)` is refused. A call with two
unknown values gets a check.

An author who accepts no check at a point writes `prove`. If the compiler cannot prove the condition, it refuses the program:

```suyu
prove i != j;
mix(&joints[i], &joints[j]);
```

`suyu check --runtime-checks` lists each check that remains, with its line. A reviewer can then see each place where a value
can stop the component.

## Types

### Data

- `Bool`, `Unit`, and the integers `I8` to `I64` and `U8` to `U64`
- records and tagged unions
- `Array[A, n]`, `List[A, max]`, `Bytes[n]` and `Text[max]`, each with a constant bound and no allocator
- `Option[A]` and `Result[A, E]`, which are ordinary [tagged unions](#tagged-unions)
- quantities

A function or a type can have type parameters and constant parameters. The
compiler makes one copy for each use. The first release has no traits and no function values.

`match` must cover each case. Arithmetic that overflows stops the component. An
author who wants another result writes `wrappingAdd`, `saturatingAdd` or `checkedAdd`.

### Parameters with no bound

After `view` or `inout`, a parameter can omit the length or the bound of `Array`, `List`, `Bytes` and `Text`. One function then
accepts each size:

```suyu
fn write(console : client Console, text : view Text) ! #closed { ... }

write(console, "> ")?;
```

The call passes the real length and the bound. An index gets a fact or a check from `items.length()`. A variable and a field
always state their bound, so each frame keeps a fixed size. A literal such as `"> "` fits each `Text` type that is long
enough.

### Tagged unions

```suyu
type Option[A] = #none | #some : A;
type Result[A, E] = #ok : A | #err : E;

type Command =
  | #idle
  | #move : { angle : Angle; speed : U32; };
```

A `|` separates the cases, and a `|` before the first case is permitted. A case has at most one payload. A named union can be
a part of another union, which then has each of its cases:

```suyu
type StartError = #outOfMemory | ZenohHolder.Lost;
```

Two unions with the same cases are the same type. If a case has two different payloads, the compiler refuses the union.

### Quantities

A quantity is an integer with a unit. `Duration` and `Instant` are built in and count nanoseconds. A module declares
others:

```suyu
pub quantity Angle : I32 unit urad {
  mrad = 1000;
}
```

| Operation | Result |
|---|---|
| `Duration + Duration`, `Angle - Angle` | the same quantity |
| `Instant + Duration` | `Instant` |
| `Instant - Instant` | `Duration` |
| `Angle * I32`, `Angle / I32` | `Angle` |
| `Angle / Angle` | an integer |
| `Angle + Duration`, `Instant + Instant` | refused |

The first release derives no new unit, so `Angle / Duration` is refused. The author calls `mulDiv`, which has a 128-bit
intermediate value, and names the result type.

### Floating point

Suyu has no floating-point type, for two reasons:

- `interface-schema/v1` has only integer scalars, so no message can carry a float.
- The RV64 component target is `riscv64imac`, which has no floating-point instructions.

Release 2 adds [fixed-point numbers](suyu-later-releases.md#fixed-point-numbers) for factors such as a filter gain.

## Authority

The `component` block declares each port and resource. Only `main` sees these names. Any other function receives an
authority value as a parameter.

An authority value is not data. A program cannot return it, store it in a record or a variable, or send it in a message.
A message can carry a loan only where its interface declares one. The parameter list of a function is therefore a
complete list of the authority that the function can use. Suyu needs no separate effect notation. An allocator is an
authority value, so the same list shows who can allocate.

A parameter has the type that the `component` block uses:

```suyu
fn transmit(uart : Device[Uart], output : inout Ring) { ... }
fn request(files : client Files, name : view Text) -> Bytes[64] ! #notFound { ... }
```

### Groups of ports

A component can declare many equal ports as a group:

```suyu
component {
  port joints : client JointDrive[12];
  port operators : server RobotCommand[4];
  clock : Clock;
}

main {
  with drives = joints.attach() {
    for i in 0..12 { drives[i].move(angle = 0 mrad)?; }
    ...
  } else lost { fail "joints"; }
}
```

- `joints[i]` is one port. In the component spec it is the ordinary port `joints-<i>`, and the system spec connects each one.
- `attach` opens the sessions in order. If one fails, it ends the sessions that it opened. In the block, each operation must
  leave its session in the same state.
- A `?` that loses one session ends the group. A robot that must continue with eleven joints keeps an
  `Array[Option[JointDrive.Ready], 12]`, and replaces a lost session with `#none`.
- A receive form on a group gives the index first: `on operators.request() as i, request, reply => { ... }`. After it serves
  member `i`, it starts the next search at `i + 1`, so one member cannot starve another.
- Each member that a `select` can receive from counts as one source of the [wait set](#waiting).

### Requests and grants

Three rules connect this to admission:

- A declared port or resource that the program does not use is an error.
- The compiler writes each declaration to the emitted component spec. The spec requests authority and grants none.
- `slime-root` enforces grants for a Suyu ELF as it does for any ELF. The compiler is not part of the trusted base.

`Clock` needs no grant, because [monotonic reads are ambient](../decisions/ambient-clock-reads.md). Suyu still requires
the declaration, so a reader can see which functions depend on time. `Clock.sleep` yields until the time arrives.
`Timer` needs its declared authority, and it blocks without use of the processor. `Log` writes one line to the console.

## Linear values

### Sessions

An interface declares the protocol, and Suyu imports its states and operations. Suyu source cannot declare a protocol.

For each point in a function, the compiler knows the state of each open session. An operation is accepted only in a state
that permits it, and it moves the session to the next state. These rules apply:

| Construct | Rule |
|---|---|
| `if` and `match` | Each branch that continues must leave the same linear values in the same states. |
| `loop` and `for` | The states at the end of the body must equal the states at the start. |
| `inout S` parameter | The session has state `S` at the call and at a normal return. |
| Parameter with no mode | The function takes the value and must end it. |

An operation that can lose its session returns `Result`. The source must apply `?` or `match` to that result at once.
In the `#err` branch the session is lost, and the program can only leave the `with` block.

### `with`

`with x = open { body } else e { handler }` opens a value that has an end, and ends it on each exit:

| Value | The body reaches its end, or `return` | `?` leaves the body |
|---|---|---|
| Session | `finish` | `abort` |
| Call or operation in progress | `cancel`, if no result arrived | `cancel`, if no result arrived |
| `borrow` | return the loan | return the loan |
| `draft` | publish | discard |
| Allocator | release all its memory | release all its memory |
| Heap value | `free` | `free` |

If the body moves the value to another owner, the block does not end it. In `main`, no other construct adds a message that the source does not show. The runtime opens the stream ports before
`main` starts.

The handler runs after the value ends. It receives the error of the open step, of the body, or of the end step. If more
than one error type is possible, the handler receives a tagged union of them. A `with` that has no `else` writes `?` after
the open step, and the error goes to the next block. Nested `with` blocks end from the inside to the outside.

A reply has no such block. The program must send it on each path.

### The limit of the guarantee

The guarantee covers paths inside a component that continues to run. If the component stops by `fail`, a fault or a
kill, no linear value reaches its end. `slime-root` then reclaims the resources, and each peer observes a lost peer. This is
the answer of Suyu to [open question 6 of entry 35](../directions/35-choreography-quantitative-description.md#open-questions).

The guarantee also covers one side only. The runtime checks each message that arrives.

## Failure

| Form | Use | Effect |
|---|---|---|
| `Result[A, E]` with `match` | a result that the caller handles here | none |
| `! E` in a type, and `?` at a call | a result that an outer block handles | leaves the block, and ends each `with` value on the way |
| `fail "reason"` | the component cannot continue | writes the reason and exits with status 1 |

Suyu has no exceptions. Each point that can leave a block early has a `?` in the source. A `?` is refused while a reply or
a heap value is open outside a `with` block.

### `!` and `Result`

`A ! E` and `Result[A, E]` are the same type. `E` is a tagged union, and `A ! #a | #b` means `A ! (#a | #b)`. These two
functions have the same type:

```suyu
fn parse(text : view Text[16]) -> Angle ! #empty | #badDigit { ... }
fn parse2(text : view Text[16]) -> Result[Angle, #empty | #badDigit] { ... }
```

The form with `!` changes only how the body returns:

| In the body | With `!` | With `Result` |
|---|---|---|
| Success | `return angle;` | `return #ok angle;` |
| Error | `return #err #empty;` | `return #err #empty;` |

A caller uses `?` or `match` on both. `A` in `A ! E` cannot itself be a `Result`, so the meaning of `return #err` is always
clear. `?` is accepted if each error case of the call is also a case of the function or block that receives it:

```suyu
fn readLimit(text : view Text[16]) -> Angle ! #empty | #badDigit | #tooLarge {
  let angle = parse(text)?;
  if angle > 2100 mrad { return #err #tooLarge; }
  return angle;
}
```

## Waiting

`select` is the only form that waits for more than one source. Each arm names a port or a timer.

- The compiler checks the arms in source order and runs the first one that is ready. Source order is therefore priority.
- If no arm is ready, the component blocks on its [wait set](../../contracts/wait-set/v1/schema.zt).
- A wake is a hint. The compiler checks each source again, because two signals can become one wake.
- A `select` has at most nine sources, because the wait set contract has that bound. A larger server group needs a new
  version of that contract.
- An arm with `timer.at(#none)` is never ready.

An arm that is always ready starves the arms below it. The joint guard puts its timer first for that reason.

A handler model, in which the runtime owns the loop, is the alternative. It was not chosen. It moves the protocol state
from local variables into component fields, where the rules for linear values are harder to state.

## Resource bounds

| Source rule | Result |
|---|---|
| Only `Memory` supplies pages | The source states the largest private memory of the component. |
| No recursion and no function values | The call graph is known and has no cycle. |
| A value with no allocator has a constant bound | Each frame has a fixed size. |

The compiler adds the frame sizes along the longest call path and writes `stackBytes` to the component spec. Clang reports
the size of each frame in the `.stack_sizes` section. The runtime library must report its own frames in the same way.
Until it does, the compiler adds a declared constant for the runtime.

This bounds memory. It does not bound execution time, and Suyu makes no claim about deadlines.

## Compiler

```mermaid
flowchart LR
  S[Suyu source] --> P[Parse and resolve]
  I[Interface bindings] --> P
  P --> T[Type and state check]
  T --> C[Core]
  C --> L[LLVM IR text]
  L --> K[Pinned clang and lld]
  R[Component runtime] --> K
  K --> E[ELF]
  T --> M[Component spec]
```

**Core** is a small typed form with no `with`, `?`, `select` or quantity. The checker runs before this step, and a second
check of linear use runs on core. A fault in the translation of `with` or `?` then stops the build.

### Justifications

When the compiler proves a condition and omits its check, core records the reason. A justification names the condition, the
facts it uses and the rule that combines them. This one belongs to the pair loop:

```text
omit check i != j at joints.suyu:3
  fact 1: j >= i + 1    from `for` at joints.suyu:2
  rule:   j >= i + 1 gives i != j
```

A small checker runs on core and is separate from the prover. It accepts a justification only if each fact comes from core
and each rule applies. If it refuses one, the build stops. An error in the prover then cannot remove a check that the
program needs.

The checker knows nothing about how a justification was found. [Entry 39](../directions/39-checked-proofs.md) uses this
point to admit stronger proofs later. The first release has only the rules on this page.

A justification exists during one build. The compiler does not write it to a file.

### LLVM back end

- The compiler writes LLVM IR as text and links no LLVM library. The Zutai compiler uses the same method.
- The pinned clang compiles the text. The repository then needs no second LLVM.
- Integer overflow uses `llvm.sadd.with.overflow` and its relatives. The compiler emits no `nsw`, `nuw`, `undef` or
  `poison`, so the optimizer cannot assume that a fault is absent.
- A call to the runtime passes integers and pointers only. LLVM IR does not apply the C rules for a structure that is
  passed by value.
- The link uses objects and no bitcode. The pinned clang has LLVM 21, and the pinned Rust compiler has LLVM 22.
- The output uses the same target, flags, start code and linker script as `scripts/build/build-c-component.py`.

A probe on 2027-01-01 tested this path by hand. The existing builder linked a `.ll` file with a checked addition into an
AArch64 component ELF. Two runs gave identical bytes. Nobody booted that ELF. The RV64 and x86-64 links were not tested,
because the host had no seL4 prefix for them.

### Runtime

The C runtime in `components/runtime/c/` has console, input, endpoint and exit functions. It has no clock, timer, wait set,
loan, queue or private memory function. Suyu needs all six.

Suyu uses a static library from the existing Rust client code, with a C interface. The ring and loan code then
has one implementation. Suyu source never holds an address. Generated IR reads a shared page only through a `borrow` or a
`draft`.

The allocators are Suyu library code over one runtime function that grows private memory. Their inner code needs raw memory
access. The compiler permits that access only in its own standard library.

## Increments

| Increment | Content | Needs | Exit condition |
|---|---|---|---|
| L1 | Data, functions, quantities, authority values and the LLVM back end | nothing | A Suyu component writes one line in QEMU on each seL4 architecture. Each refusal rule has a program that the compiler refuses. |
| L2 | `with`, `?`, the allocators, and proof of checks | L1 | A component fills its quota, handles `#outOfMemory`, and then runs 1,000 arena cycles with no new page. The pair loop has no check at run time. The checker refuses a corpus of false justifications. |
| L3 | Sessions | step 3 | A Suyu client passes the exam of the Rust client against the same service. |
| L4 | Servers, replies, calls, operations, `select` and timers | step 4 | The joint guard idles a simulated joint after its client stops. |
| L5 | Streams, `borrow` and `draft` | step 5 | The leg sensor and the leg controller run over the fabric, and the controller sees a counted loss. |
| L6 | Component spec output and source as a closure input | step 5 | Step 6 passes: the Suyu holder replaces the Rust holder. |

The steps are those of the [component authoring plan](component-authoring.md#order-of-work).

## Limits of this design

- An interface cannot state a unit, because `interface-schema/v1` has no field for one. The author converts at the
  message boundary until a later version adds it.
- A session copies its payload into and out of the shared page, as the Rust client does today.
- A recursive type such as a tree is not possible. The author uses indexes into a `Vec`.
- Proof covers comparisons with a constant offset. It is not a system of refinement types, which
  [entry 39](../directions/39-checked-proofs.md) explores.
- A program cannot define an allocator. The standard library owns all of them.
- A component has one thread.
- A source error in a protocol appears only after the interface owner fixes the interface. Suyu cannot patch it.

## Decisions

The owner made these choices on 2027-01-01:

1. LLVM is the back end.
2. A component has no implicit heap. The language supplies several explicit allocators, in the style of Zig.
3. The compiler enforces the release of a value in `Pool` or `General`. The Zig convention of a manual `free` with a
   run-time check was the alternative.
4. Suyu avoids floating point. No release plans a floating-point type. `F32` and `F64` inside a component, with software
   arithmetic on RV64, were the alternative.
5. The runtime is a static library from the existing Rust client code, with a C interface. A larger C runtime was the
   alternative.
6. Record, list and tag values have the Zutai form, and functions have statements. The full Zutai form with strict evaluation was the alternative.
7. Suyu has UFCS: `x.f(y)` and `f(x, y)` are the same call.
8. Type parameters and type arguments use square brackets.
9. A `|` separates the cases of a tagged union.
10. `A ! E` is a short form of `Result[A, E]`.
11. A comment starts with `//`. A quantity names its base unit with `unit`. Records and lists use `;`, and parameters use `,`.
12. `if let` and `let` with `else` have the form of Rust.
13. A collection can hold linear values. A component can declare a group of ports. A `view` or `inout` parameter can omit a
    bound. `x % n` gives a fact.
