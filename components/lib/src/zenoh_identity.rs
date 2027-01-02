//! The identity values the Zenoh service announces and the peer it dials, read at build time from text the image builder exports.
//!
//! `main.rs` of the service is a `no_std` binary that no host test runs, so the parsers of its build-time values live here, where a
//! test judges them. Each is a `const fn`: a value that does not parse fails the build, and never falls back to a default.

/// The longest zenoh id a session announces.
pub const MAX_ZID_BYTES: usize = 16;

/// A zenoh id of 1 to [`MAX_ZID_BYTES`] bytes.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Zid {
    pub bytes: [u8; MAX_ZID_BYTES],
    pub len: usize,
}

impl Zid {
    /// The bytes of the id, without the unused tail of the array.
    pub fn as_slice(&self) -> &[u8] {
        &self.bytes[..self.len]
    }
}

/// The id a service built without a declaration announces: eight bytes of `0xb2`.
pub const DEFAULT_ZID: Zid = Zid {
    bytes: [
        0xb2, 0xb2, 0xb2, 0xb2, 0xb2, 0xb2, 0xb2, 0xb2, 0, 0, 0, 0, 0, 0, 0, 0,
    ],
    len: 8,
};

const fn hex_digit(digit: u8) -> u8 {
    match digit {
        b'0'..=b'9' => digit - b'0',
        b'a'..=b'f' => digit - b'a' + 10,
        _ => panic!("not a lowercase hex digit"),
    }
}

/// The id a lowercase hex text names: an even count of digits, 2 to 32.
pub const fn zid(text: &str) -> Zid {
    let digits = text.as_bytes();
    assert!(
        digits.len() >= 2 && digits.len().is_multiple_of(2),
        "a zid is an even number of hex digits, at least 2"
    );
    assert!(
        digits.len() <= 2 * MAX_ZID_BYTES,
        "a zid is at most 16 bytes"
    );
    let mut bytes = [0u8; MAX_ZID_BYTES];
    let mut index = 0;
    while index < digits.len() / 2 {
        bytes[index] = hex_digit(digits[2 * index]) << 4 | hex_digit(digits[2 * index + 1]);
        index += 1;
    }
    Zid {
        bytes,
        len: digits.len() / 2,
    }
}

/// The address a dotted-decimal text names: four parts of 0 to 255, each of digits only.
pub const fn ipv4(text: &str) -> [u8; 4] {
    let digits = text.as_bytes();
    let mut address = [0u8; 4];
    let mut part = 0usize;
    let mut value = 0u32;
    let mut seen = 0usize;
    let mut index = 0;
    while index <= digits.len() {
        if index == digits.len() || digits[index] == b'.' {
            assert!(seen > 0, "an address part is empty");
            assert!(part < 4, "an address has four parts");
            address[part] = value as u8;
            part += 1;
            value = 0;
            seen = 0;
        } else {
            assert!(digits[index].is_ascii_digit(), "an address part is digits");
            value = value * 10 + (digits[index] - b'0') as u32;
            assert!(value <= 255, "an address part is at most 255");
            seen += 1;
        }
        index += 1;
    }
    assert!(part == 4, "an address has four parts");
    address
}

#[cfg(test)]
include!("zenoh_identity_tests.rs");
