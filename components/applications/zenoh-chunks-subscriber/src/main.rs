#![no_std]
#![no_main]

//! A holder of the Zenoh service that takes one sample of 8176 bytes in two chunks and detaches. It prints the sequence, the
//! length and the SHA-256 of the payload it took.

use boot_contracts::sha256::digest;
use slime_components::tick_clock::TickClock;
use slime_components::zenoh_service_client_v2::{ClientIo, Item, MAX_PAYLOAD_BYTES};
use slime_rt::console_line::Line;
use slime_rt::{exit, monotonic_frequency, monotonic_read, resolve_binding, yield_now};

slime_rt::entry!(main);

const NAME: &[u8] = b"beta";
const RING_BASE: u64 = 0x0000_001e_0000_0000;
const DATA_BASE: u64 = RING_BASE + 4096;
const DEADLINE_MS: i64 = 20_000;

fn main(_: u32) {
    let rate = monotonic_frequency().unwrap_or_else(|_| fail(b"clock rate"));
    let base = monotonic_read().unwrap_or_else(|_| fail(b"clock read"));
    let clock = TickClock::new(rate, base).unwrap_or_else(|_| fail(b"clock rate too slow"));
    // SAFETY: these distinct page-aligned regions are reserved solely for this adapter, and the two declared
    // endpoints belong to the Zenoh service.
    let mut io = unsafe {
        ClientIo::attach(
            binding(b"beta-zenoh-control"),
            binding(b"beta-zenoh-provision"),
            RING_BASE,
            DATA_BASE,
        )
    }
    .unwrap_or_else(|_| fail(b"attach"));
    if io.rows() != 1 {
        fail(b"rows");
    }
    let mut out = [0u8; MAX_PAYLOAD_BYTES];
    loop {
        let now = clock.millis(monotonic_read().unwrap_or_else(|_| fail(b"clock read")));
        if now >= DEADLINE_MS {
            fail(b"deadline");
        }
        let reply = io.take(&mut out).unwrap_or_else(|_| fail(b"take"));
        match reply.item {
            Item::Sample {
                row, sequence, len, ..
            } => {
                if row != 0 {
                    fail(b"row");
                }
                Line::<192>::new()
                    .bytes(b"[beta] took sequence=")
                    .signed(sequence)
                    .bytes(b" len=")
                    .decimal(len as u64)
                    .bytes(b" sha256=")
                    .hex_bytes(&digest(&out[..len]))
                    .bytes(b"\n")
                    .emit();
                break;
            }
            Item::None => yield_now(),
            Item::Loss { .. } => fail(b"loss"),
        }
    }
    io.finish().unwrap_or_else(|_| fail(b"detach"));
    exit(0)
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
