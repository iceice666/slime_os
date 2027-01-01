// The reader exam, included into `zenoh_link_limits_v3`. Each `[zenoh-exam] linkv3` line is printed after the assertions of its scenario held, and
// `scripts/lib/zenoh_link_v3_reader_exam.py` judges them.

use std::string::String;

fn line(text: &str) {
    println!("[zenoh-exam] linkv3 {text}");
}

fn changed(edit: impl FnOnce(&mut LinkLimits)) -> LinkLimits {
    let mut limits = SERVICE;
    edit(&mut limits);
    limits
}

fn name(result: Result<(), LimitsError>) -> &'static str {
    match result {
        Ok(()) => "ok",
        Err(LimitsError::Stack) => "stack",
        Err(LimitsError::Count) => "count",
        Err(LimitsError::Fixed) => "fixed",
        Err(LimitsError::Heap) => "heap",
        Err(LimitsError::Batch) => "batch",
        Err(LimitsError::Size) => "size",
        Err(LimitsError::Name) => "name",
    }
}

#[test]
fn the_reader_exam() {
    let service = SERVICE;
    let limits = service.lanes.limits;
    let mut config = String::from("config ");
    config.push_str(limits.name);
    config.push_str(match limits.mode {
        Mode::Fixed => " fixed",
        Mode::Heap => " heap",
    });
    for value in [
        limits.batch_bytes as u64,
        limits.payload_bytes,
        limits.key_bytes as u64,
        limits.attachment_bytes as u64,
        limits.max_keys as u64,
        limits.max_subscribers as u64,
        service.local_subscriptions as u64,
        service.lanes.max_runs as u64,
        limits.outstanding_samples as u64,
        limits.stack_bytes,
        limits.reassembly_timeout_ms,
        limits.heap_bytes,
    ] {
        config.push(' ');
        config.push_str(&value.to_string());
    }
    line(&config);
    line(&format!(
        "required {} {}",
        limits.name,
        service.required_stack()
    ));

    let params = service.params();
    line(&format!(
        "params {} {} {} {} {} {} {} {} {}",
        limits.name,
        params.bounds.batch,
        params.announced,
        params.aliases,
        params.per_side,
        params.local,
        params.events,
        params.samples,
        if params.fragments { "heap" } else { "fixed" },
    ));

    let cases: [(&str, LinkLimits); 6] = [
        ("exact", service),
        (
            "stack-under",
            changed(|l| l.lanes.limits.stack_bytes = service.required_stack() - 1),
        ),
        ("zero-local", changed(|l| l.local_subscriptions = 0)),
        ("local-65536", changed(|l| l.local_subscriptions = 65_536)),
        (
            "subscribers-over-keys",
            changed(|l| l.lanes.limits.max_subscribers = 3),
        ),
        // The last case is the one a link of the other mode refuses: a fixed link with a run, or a heap link with none.
        match limits.mode {
            Mode::Fixed => ("fixed-with-runs", changed(|l| l.lanes.max_runs = 1)),
            Mode::Heap => ("heap-with-no-runs", changed(|l| l.lanes.max_runs = 0)),
        },
    ];
    for (label, candidate) in cases {
        line(&format!("case {label} {}", name(candidate.check())));
    }
}

// The lines of this test carry their own marker, `payload`, so the reader exam, which keeps every `linkv3` line of the module, does
// not see them.
fn payload_line(text: &str) {
    println!("[zenoh-exam] payload {text}");
}

#[test]
fn the_service_follows_its_payload() {
    // The configuration of the service for each payload: the payload it is given, and the heap its lane arithmetic requires.
    for payload in [12u64, 8176, 65_536, 4_194_304] {
        let limits = service(payload).lanes.limits;
        payload_line(&format!(
            "follows {payload} {} {} {}",
            limits.payload_bytes,
            limits.heap_bytes,
            limits.heap_needed()
        ));
    }
}

// The lines of this test carry the marker `figures`, so neither the reader exam nor the payload exam sees them.
fn figures_line(text: &str) {
    println!("[zenoh-exam] figures {text}");
}

#[test]
fn the_service_follows_its_figures() {
    // The configuration of the service for each set of link figures: the figures it holds, the figures the session it describes
    // holds, and the heap, which the figures do not change.
    for (batch_bytes, max_keys, max_subscribers, reassembly_timeout_ms) in
        [(2048usize, 2usize, 2usize, 5000u64), (1024, 1, 1, 100), (4096, 8, 4, 60000)]
    {
        let built = service_with(
            8176,
            LinkFigures {
                batch_bytes,
                max_keys,
                max_subscribers,
                reassembly_timeout_ms,
            },
        );
        let limits = built.lanes.limits;
        let params = built.params();
        figures_line(&format!(
            "follows {} {} {} {} {} {} {} {} {}",
            limits.batch_bytes,
            limits.max_keys,
            limits.max_subscribers,
            limits.reassembly_timeout_ms,
            usize::from(params.announced),
            params.aliases,
            params.per_side,
            params.timeout_ms,
            limits.heap_bytes
        ));
    }
}
