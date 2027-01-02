// The exam of the identity parsers, included into `zenoh_identity`. Each `[zenoh-exam] identity` line is printed after the assertion
// that `scripts/lib/zenoh_identity_exam.py` judges.

use std::format;
use std::string::String;

fn line(text: &str) {
    println!("[zenoh-exam] identity {text}");
}

fn hex(bytes: &[u8]) -> String {
    let mut text = String::new();
    for byte in bytes {
        text.push_str(&format!("{byte:02x}"));
    }
    text
}

#[test]
fn the_identity_parsers_read_their_text() {
    // The default id, and the ids that lowercase hex texts of several lengths name.
    assert_eq!(DEFAULT_ZID.as_slice(), &[0xb2; 8]);
    line(&format!("default {}", hex(DEFAULT_ZID.as_slice())));
    for text in ["b2", "00ff10", "0123456789abcdef", "0123456789abcdef0123456789abcdef"] {
        let parsed = zid(text);
        line(&format!("zid {text} {} {}", parsed.len, hex(parsed.as_slice())));
    }
    // The addresses that dotted-decimal texts name.
    for text in ["127.0.0.1", "10.0.2.15", "0.0.0.0", "255.255.255.255"] {
        let parsed = ipv4(text);
        line(&format!(
            "ipv4 {text} {}.{}.{}.{}",
            parsed[0], parsed[1], parsed[2], parsed[3]
        ));
    }
}
