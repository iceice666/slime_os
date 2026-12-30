#![no_std]
#![no_main]

//! A holder of the Zenoh service that publishes one sample of 8176 bytes in two chunks on the key its grant allows, then
//! detaches. It prints the length and the SHA-256 of the payload it sent, so a reader of the transcript can compare them with
//! what the subscriber and the peer saw.

use boot_contracts::sha256::digest;
use slime_components::tick_clock::TickClock;
use slime_components::zenoh_service_client_v2::{ClientIo, MAX_PAYLOAD_BYTES};
use slime_proto::zenoh_service_client_v2 as wire;
use slime_rt::console_line::Line;
use slime_rt::{exit, monotonic_frequency, monotonic_read, resolve_binding, yield_now};

slime_rt::entry!(main);

const NAME: &[u8] = b"alpha";
const RING_BASE: u64 = 0x0000_001e_0000_0000;
const DATA_BASE: u64 = RING_BASE + 4096;
const SEQUENCE: i64 = 7;
const SEED: usize = 7;
/// How long a publication may be refused because the service's link is not open yet.
const OPEN_DEADLINE_MS: i64 = 12_000;
/// The publisher waits for the subscriber's session before it sends, so the sample reaches a holder that can take it.
const SETTLE_MS: i64 = 1_500;

/// The payload of the sample: no two seeds share a prefix. The judge writes the same bytes from the same rule.
fn byte(index: usize) -> u8 {
    ((SEED * 37 + index * 11) % 251) as u8
}

fn main(_: u32) {
    let rate = monotonic_frequency().unwrap_or_else(|_| fail(b"clock rate"));
    let base = monotonic_read().unwrap_or_else(|_| fail(b"clock read"));
    let clock = TickClock::new(rate, base).unwrap_or_else(|_| fail(b"clock rate too slow"));
    // SAFETY: these distinct page-aligned regions are reserved solely for this adapter, and the two declared
    // endpoints belong to the Zenoh service.
    let mut io = unsafe {
        ClientIo::attach(
            binding(b"alpha-zenoh-control"),
            binding(b"alpha-zenoh-provision"),
            RING_BASE,
            DATA_BASE,
        )
    }
    .unwrap_or_else(|_| fail(b"attach"));
    if io.rows() != 1 {
        fail(b"rows");
    }
    let mut payload = [0u8; MAX_PAYLOAD_BYTES];
    for (index, slot) in payload.iter_mut().enumerate() {
        *slot = byte(index);
    }
    wait(&clock, SETTLE_MS);
    // A refusal for a link that is not open sent nothing, so the same publication is offered again.
    let reply = loop {
        let reply = io
            .publish(0, SEQUENCE, &payload)
            .unwrap_or_else(|_| fail(b"publish"));
        if reply.status != wire::STATUS_LINK_CLOSED as i32 {
            break reply;
        }
        if now(&clock) >= OPEN_DEADLINE_MS {
            fail(b"link not open");
        }
        yield_now();
    };
    if reply.status != wire::STATUS_SUCCESS as i32 {
        fail(b"publication result");
    }
    Line::<192>::new()
        .bytes(b"[alpha] published sequence=")
        .signed(SEQUENCE)
        .bytes(b" len=")
        .decimal(payload.len() as u64)
        .bytes(b" sha256=")
        .hex_bytes(&digest(&payload))
        .bytes(b" reached=")
        .decimal(u64::from(reply.reached))
        .bytes(b" peer=")
        .bytes(if reply.peer_sent { b"sent" } else { b"none" })
        .bytes(b"\n")
        .emit();
    io.finish().unwrap_or_else(|_| fail(b"detach"));
    exit(0)
}

fn now(clock: &TickClock) -> i64 {
    clock.millis(monotonic_read().unwrap_or_else(|_| fail(b"clock read")))
}

fn wait(clock: &TickClock, milliseconds: i64) {
    let start = now(clock);
    while now(clock) - start < milliseconds {
        yield_now();
    }
}

fn binding(name: &[u8]) -> u32 {
    resolve_binding(name).unwrap_or_else(|_| fail(b"binding"))
}

fn fail(reason: &[u8]) -> ! {
    Line::<128>::new()
        .bytes(b"[")
        .bytes(NAME)
        .bytes(b"] fail: ")
        .bytes(reason)
        .bytes(b"\n")
        .emit();
    exit(1)
}
