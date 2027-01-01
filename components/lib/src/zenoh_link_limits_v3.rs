//! The configuration of a Zenoh Profile 0 link under `contracts/zenoh-link-limits/v3`: a version 1 configuration, the runs of
//! version 2 and the subscriptions this side of the session declares. This module is that arithmetic in Rust, and the one
//! configuration the Zenoh service builds its session from.
//!
//! [`LinkLimits`] wraps a [`LaneLimits`], so the runs keep the figures of version 2. Each local subscription beyond the first adds
//! one key slot to the stack. `scripts/lib/zenoh_link_v3_reader_exam.py` judges what the test prints against the contract.

use crate::zenoh_profile0::lane_limits::{self, LaneLimits};
use crate::zenoh_profile0::limits::{DEMO, Limits, LimitsError, Mode, SLOT_OVERHEAD_BYTES};
use crate::zenoh_profile0::session::Params;

/// The most local subscriptions a link may declare: the width of a subscriber id's low half.
pub const MAX_LOCAL_SUBSCRIPTIONS: usize = 65_535;

/// A link configuration, the runs its heap holds and the subscriptions this side declares.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct LinkLimits {
    pub lanes: LaneLimits,
    /// 1 to [`MAX_LOCAL_SUBSCRIPTIONS`] for both modes.
    pub local_subscriptions: usize,
}

impl LinkLimits {
    /// The stack the local subscriptions beyond the first add: one key slot for each.
    pub const fn local_bytes(&self) -> u64 {
        let extra = self.local_subscriptions.saturating_sub(1) as u64;
        extra * (self.lanes.limits.key_bytes as u64 + SLOT_OVERHEAD_BYTES)
    }

    /// The memory the owning component declares for the link's fixed storage.
    pub const fn required_stack(&self) -> u64 {
        self.lanes.required_stack() + self.local_bytes()
    }

    /// Whether the declaration is consistent with the memory it also declares. This is the version 3 contract's `configOk`,
    /// written again. The subscription count is judged before any sum is made from it.
    pub fn check(&self) -> Result<(), LimitsError> {
        if self.local_subscriptions < 1 || self.local_subscriptions > MAX_LOCAL_SUBSCRIPTIONS {
            return Err(LimitsError::Count);
        }
        // The lanes check reads the stack of the lanes alone, so it runs on a configuration that declares the stack it needs
        // beyond the local subscriptions, and the stack is judged here against the full figure.
        let mut lanes = self.lanes;
        lanes.limits.stack_bytes = lanes.limits.stack_bytes.saturating_sub(self.local_bytes());
        lanes.check()?;
        if self.lanes.limits.stack_bytes < self.required_stack() {
            return Err(LimitsError::Stack);
        }
        Ok(())
    }

    /// The session parameters the configuration describes.
    pub fn params(&self) -> Params {
        Params {
            local: self.local_subscriptions,
            ..Params::from_limits(&self.lanes.limits)
        }
    }
}

/// The figures of the service's link that a generation may declare beside the sample size: the batch the link announces, the
/// keys and the subscribers of the peer its session holds, and how long a message being joined waits for its next fragment.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct LinkFigures {
    pub batch_bytes: usize,
    pub max_keys: usize,
    pub max_subscribers: usize,
    pub reassembly_timeout_ms: u64,
}

/// The figures a service built without a declaration uses.
pub const DEFAULT_FIGURES: LinkFigures = LinkFigures {
    batch_bytes: 2048,
    max_keys: 2,
    max_subscribers: 2,
    reassembly_timeout_ms: 5000,
};

/// The configuration the Zenoh service builds its link and its session from, for a sample of `payload_bytes` and the default
/// figures: a heap link of a batch of 2048 bytes that joins the fragments of a sample, 2 keys, 2 subscribers of the peer, 3
/// subscriptions of its own and one run. The heap is the one the arithmetic requires for that payload: two notices for each of
/// the 4 samples the owner may hold, and one message in progress.
pub const fn service(payload_bytes: u64) -> LinkLimits {
    service_with(payload_bytes, DEFAULT_FIGURES)
}

/// The configuration of [`service`] for the link figures a generation declares.
pub const fn service_with(payload_bytes: u64, figures: LinkFigures) -> LinkLimits {
    let limits = Limits {
        name: "service",
        mode: Mode::Heap,
        batch_bytes: figures.batch_bytes,
        payload_bytes,
        max_keys: figures.max_keys,
        max_subscribers: figures.max_subscribers,
        outstanding_samples: 4,
        reassembly_timeout_ms: figures.reassembly_timeout_ms,
        heap_bytes: 0,
        stack_bytes: 65_536,
        ..DEMO
    };
    // The heap is the one the arithmetic requires for this payload, so a payload that follows the manifest has a heap that follows it.
    let heap_bytes = limits.heap_needed();
    LinkLimits {
        lanes: lane_limits::heap(
            Limits {
                heap_bytes,
                ..limits
            },
            1,
        ),
        local_subscriptions: 3,
    }
}

/// The configuration for a sample of 8176 bytes, which the service is built for when no build gives it another.
pub const SERVICE: LinkLimits = service(8176);

// The exam's test sits at the top of this module, so its name is `zenoh_link_limits_v3::the_reader_exam`, the one the judge pins.
#[cfg(test)]
include!("zenoh_link_limits_v3_tests.rs");
