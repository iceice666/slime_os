"""The slot pins with reason `componentAbi` that exist, and the rule that no other one enters.

Such a pin says that the source of a component compiles the slot number. A component that finds its grants by name needs none,
so the set may only lose members. `FROZEN` names each pin by manifest, holder and grant. A manifest that drops a pin needs no
change here. The reason of a pin is the one its manifest implies, and `contracts_check` refuses another label.
"""

from __future__ import annotations

REASON = "componentAbi"

FROZEN: dict[str, dict[str, tuple[str, ...]]] = {
    "valid": {
        "dango": ("console-input", "console-output"),
        "directory-probe": ("filesystem-root", "filesystem-rpc"),
        "generation-manager": ("generation-management-rpc-generation-inspect",),
        "powerbox-chooser": ("powerbox-rpc",),
        "sample-lender": ("sample-lender-shared-buffer-factory", "sample-plane-channel"),
    },
    "sel4-boot": {
        "fabric-call-client": ("fabric-call-client-control",),
        "fabric-call-client-b": ("fabric-call-client-b-control",),
        "fabric-call-server": ("fabric-call-server-control",),
        "fabric-call-time": ("fabric-call-time-control",),
        "fabric-observer": ("fabric-observer-control",),
        "fabric-op-client": ("fabric-op-client-backup", "fabric-op-client-control"),
        "fabric-op-client-b": ("fabric-op-client-b-control",),
        "fabric-op-client-b-restart": ("fabric-op-client-b-restart-control",),
        "fabric-op-server": ("fabric-op-server-control",),
        "fabric-op-time": ("fabric-op-time-control",),
        "fabric-probe": ("fabric-probe-control",),
        "fabric-proxy": ("fabric-proxy-control",),
        "fabric-publisher": ("fabric-publisher-control",),
        "fabric-publisher-b": ("fabric-publisher-b-control",),
        "fabric-subscriber": ("fabric-subscriber-control",),
        "fabric-subscriber-b": ("fabric-subscriber-b-control",),
    },
    "sel4-call": {
        "fabric-call-client": ("fabric-call-client-control",),
        "fabric-call-client-b": ("fabric-call-client-b-control", "fabric-call-client-b-phase"),
        "fabric-call-server": ("fabric-call-server-control",),
        "fabric-call-time": ("fabric-call-client-time-phase", "fabric-call-time-control"),
    },
    "sel4-crossing": {
        "crossing-peer": ("crossing-carrier", "crossing-gate"),
    },
    "sel4-data-volume": {
        "virtio-blk-driver": (
            "data-volume-block-device", "data-volume-block-dma", "data-volume-block-interrupt", "data-volume-block-mmio",
            "data-volume-block-peer",
        ),
    },
    "sel4-demo": {
        "console": ("console-output",),
        "echo-agent": ("spawn-service-echo-context",),
        "sample-lender": ("demo-sample-channel", "sample-lender-shared-buffer-factory"),
        "sample-receiver": ("demo-sample-channel",),
        "sysinfo": ("spawn-service-sysinfo-context",),
    },
    "sel4-directory": {
        "sel4-directory-probe": ("directory-probe-root", "sel4-directory-probe-run-token"),
        "sel4-directory-probe-idle": ("directory-probe-root-idle", "sel4-directory-probe-idle-token"),
    },
    "sel4-entropy": {
        "virtio-rng-driver": (
            "entropy-source", "virtio-rng-device", "virtio-rng-dma", "virtio-rng-interrupt", "virtio-rng-mmio",
        ),
    },
    "sel4-filesystem": {
        "directory-probe": ("directory-probe-namespace", "filesystem-rpc"),
        "sel4-filesystem-service": ("filesystem-rpc", "filesystem-service-a-namespace"),
        "virtio-blk-driver": (
            "filesystem-block-device", "filesystem-block-dma", "filesystem-block-interrupt", "filesystem-block-mmio",
            "filesystem-block-peer",
        ),
    },
    "sel4-generation": {
        "sel4-generation-client": ("generation-client-run-token", "generation-rpc"),
        "sel4-generation-manager": ("generation-rpc",),
        "virtio-blk-driver": (
            "generation-block-device", "generation-block-dma", "generation-block-interrupt", "generation-block-mmio",
            "generation-block-peer",
        ),
    },
    "sel4-http-public": {
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-http": {
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-input": {
        "sel4-input-probe": ("input-probe-source", "sel4-input-probe-run-token"),
        "sel4-input-probe-idle": ("input-probe-idle-source", "sel4-input-probe-idle-token"),
    },
    "sel4-io-block": {
        "io-block-probe": ("io-block-buffer-factory", "io-block-peer"),
        "virtio-blk-driver": ("io-block-device", "io-block-dma", "io-block-interrupt", "io-block-mmio", "io-block-peer"),
        "virtio-blk-readonly-driver": (
            "io-block-readonly-device", "io-block-readonly-dma", "io-block-readonly-interrupt", "io-block-readonly-mmio",
            "io-block-readonly-peer",
        ),
    },
    "sel4-io-driver-authority": {
        "io-driver-worker": ("probe-device", "probe-dma", "probe-irq", "probe-mmio"),
    },
    "sel4-io-driver-reset": {
        "network-service": ("network-service-buffer-factory", "network-service-link-peer", "network-tcp-probe-service"),
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-io-interrupt": {
        "irq-wait-probe": ("irq-wait-device", "irq-wait-dma", "irq-wait-interrupt", "irq-wait-mmio"),
    },
    "sel4-io-link": {
        "io-link-probe": ("io-link-buffer-factory", "io-link-peer"),
        "virtio-net-driver": ("io-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio"),
    },
    "sel4-io-network": {
        "io-network-intruder": ("network-intruder-service",),
        "io-network-probe": ("network-probe-service",),
    },
    "sel4-io-pci": {
        "pci-worker": ("pci-device", "pci-irq", "pci-mmio"),
    },
    "sel4-io-queue": {
        "io-queue-client": ("io-queue-client-shared-buffer-factory", "io-queue-peer"),
        "io-queue-driver": ("io-queue-peer",),
    },
    "sel4-io-tcp-buffers": {
        "network-service": (
            "buffers-baseline-control", "buffers-large-control", "network-service-buffer-factory", "network-service-link-peer",
        ),
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-io-tcp-impairment": {
        "io-tcp-impairment-probe": ("impairment-probe-provision", "impairment-probe-service"),
        "network-service": ("impairment-probe-service", "network-service-buffer-factory", "network-service-link-peer"),
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-io-tcp-listener": {
        "network-service": (
            "intruder-session-control", "listener-session-control", "network-service-buffer-factory",
            "network-service-link-peer",
        ),
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-io-tcp-options": {
        "network-service": (
            "network-service-buffer-factory", "network-service-link-peer", "options-baseline-control", "options-tuned-control",
        ),
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-io-tcp": {
        "io-network-intruder": ("network-intruder-service",),
        "io-tcp-probe": ("network-tcp-probe-provision", "network-tcp-probe-service"),
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-lidar-external": {
        "network-service": ("lidar-publisher-control", "network-service-buffer-factory", "network-service-link-peer"),
        "virtio-blk-driver": (
            "lidar-block-device", "lidar-block-dma", "lidar-block-interrupt", "lidar-block-mmio", "lidar-block-peer",
        ),
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-loan": {
        "console": ("powerbox-client",),
        "init": ("powerbox-client",),
        "sample-receiver": ("sample-receiver-side",),
    },
    "sel4-matrix": {
        "fabric-observer": ("diagnostics-ack", "diagnostics-egress", "fabric-observer-control"),
        "fabric-probe": ("fabric-probe-control",),
        "fabric-proxy": (
            "fabric-proxy-control", "telemetry-proxy-downstream", "telemetry-proxy-downstream-ack", "telemetry-proxy-upstream",
            "telemetry-proxy-upstream-ack",
        ),
        "fabric-publisher": ("fabric-publisher-control", "telemetry-ingress"),
        "fabric-publisher-b": ("diagnostics-ingress", "fabric-publisher-b-control", "telemetry-alt-ingress"),
        "fabric-subscriber": (
            "fabric-subscriber-control", "telemetry-proxy-downstream", "telemetry-proxy-downstream-ack",
            "telemetry-proxy-event",
        ),
        "fabric-subscriber-b": ("fabric-subscriber-b-control", "telemetry-alt-ack", "telemetry-alt-egress"),
    },
    "sel4-mavlink": {
        "console": ("slisp-console-rpc",),
        "echo-agent": ("spawn-service-echo-context",),
        "mavlink-heartbeat": ("heartbeat-serial-rpc",),
        "slisp": ("slisp-console-rpc", "slisp-input", "spawn-service-rpc"),
        "sysinfo": ("spawn-service-sysinfo-context",),
        "uart16550-driver": ("heartbeat-serial-rpc", "uart-port-device", "uart-port-mmio"),
    },
    "sel4-net": {
        "console": ("slisp-console-rpc",),
        "echo-agent": ("spawn-service-echo-context",),
        "slisp": ("slisp-console-rpc", "slisp-input", "spawn-service-rpc"),
        "sysinfo": ("spawn-service-sysinfo-context",),
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4-operation": {
        "fabric-op-client": (
            "fabric-op-client-backup", "fabric-op-client-control", "fabric-op-phase-b", "fabric-op-phase-restart",
            "fabric-op-phase-time",
        ),
        "fabric-op-client-b": ("fabric-op-client-b-control", "fabric-op-phase-b"),
        "fabric-op-client-b-restart": (
            "fabric-op-client-b-restart-control", "fabric-op-phase-restart", "fabric-op-restart-start",
        ),
        "fabric-op-server": ("fabric-op-server-control",),
        "fabric-op-time": ("fabric-op-phase-time", "fabric-op-time-control"),
    },
    "sel4-powerbox": {
        "powerbox-chooser": ("powerbox-a-root", "powerbox-b-input", "powerbox-rpc"),
        "powerbox-probe": ("powerbox-rpc",),
    },
    "sel4-private-memory-adaptive-rv64": {
        "private-adaptive-io-holder": ("adaptive-io-device", "adaptive-io-dma", "adaptive-io-mmio"),
    },
    "sel4-private-memory-adaptive": {
        "private-adaptive-io-holder": ("adaptive-io-device", "adaptive-io-dma", "adaptive-io-mmio"),
    },
    "sel4-private-memory-cycles": {
        "private-cycle-probe": ("private-cycle-token",),
    },
    "sel4-private-memory": {
        "private-memory-denied": ("private-memory-worker-rpc",),
        "private-memory-granted": ("private-memory-worker-rpc",),
    },
    "sel4-pwm": {
        "console": ("slisp-console-rpc",),
        "echo-agent": ("spawn-service-echo-context",),
        "pwm-servo-driver": ("pwm-block-device", "pwm-block-mmio", "slisp-pwm-rpc"),
        "slisp": ("slisp-console-rpc", "slisp-input", "slisp-pwm-rpc", "spawn-service-rpc"),
        "sysinfo": ("spawn-service-sysinfo-context",),
    },
    "sel4-qos": {
        "fabric-intruder": ("fabric-intruder-control",),
        "fabric-publisher": ("fabric-publisher-control",),
        "fabric-publisher-b": ("fabric-publisher-b-control",),
        "fabric-subscriber": ("fabric-subscriber-control",),
        "fabric-subscriber-b": ("fabric-subscriber-b-control",),
    },
    "sel4-recovery": {
        "sel4-recovery-probe": ("sel4-recovery-probe-run-token",),
        "sel4-recovery-probe-idle": ("sel4-recovery-probe-idle-token",),
        "virtio-blk-guard": (
            "recovery-guard-device", "recovery-guard-dma", "recovery-guard-interrupt", "recovery-guard-mmio",
            "recovery-guard-peer",
        ),
        "virtio-blk-primary": (
            "recovery-primary-device", "recovery-primary-dma", "recovery-primary-interrupt", "recovery-primary-mmio",
            "recovery-primary-peer",
        ),
    },
    "sel4-replay": {
        "replay-recorder": ("replay-recorder-shared-buffer-factory", "replay-stream-channel"),
        "replay-replayer": ("replay-stream-channel",),
        "virtio-blk-driver": (
            "replay-block-device", "replay-block-dma", "replay-block-interrupt", "replay-block-mmio", "replay-block-peer",
        ),
    },
    "sel4-robot-runtime": {
        "robot-actuator": ("robot-actuator-control",),
        "robot-clock": ("robot-clock-control", "robot-controller-clock-phase"),
        "robot-controller": ("robot-controller-call-control", "robot-controller-control"),
        "robot-sensor": ("robot-sensor-control",),
    },
    "sel4-rollback": {
        "sel4-rollback-probe": ("sel4-rollback-probe-run-token",),
        "sel4-rollback-probe-idle": ("sel4-rollback-probe-idle-token",),
        "virtio-blk-driver": (
            "rollback-block-device", "rollback-block-dma", "rollback-block-interrupt", "rollback-block-mmio",
            "rollback-block-peer",
        ),
    },
    "sel4-sample": {
        "sample-lender": ("sample-lender-shared-buffer-factory", "sample-plane-channel"),
        "sample-receiver": ("sample-plane-channel",),
        "sample-worker": ("sample-worker-loopback",),
    },
    "sel4-serial-link": {
        "console": ("slisp-console-rpc",),
        "echo-agent": ("spawn-service-echo-context",),
        "pl011-driver": ("link-pl011-rpc", "pl011-port-device", "pl011-port-mmio"),
        "slisp": ("slisp-console-rpc", "slisp-input", "spawn-service-rpc"),
        "sysinfo": ("spawn-service-sysinfo-context",),
    },
    "sel4-serial": {
        "console": ("slisp-console-rpc",),
        "echo-agent": ("spawn-service-echo-context",),
        "pl011-driver": ("pl011-port-device", "pl011-port-mmio", "probe-pl011-rpc"),
        "slisp": ("slisp-console-rpc", "slisp-input", "spawn-service-rpc"),
        "sysinfo": ("spawn-service-sysinfo-context",),
        "uart16550-driver": ("probe-noport-rpc", "uart-port-device", "uart-port-mmio"),
    },
    "sel4-spawn": {
        "console": ("console-control", "console-view"),
        "sysinfo": (
            "sysinfo-context", "sysinfo-view-1", "sysinfo-view-2", "sysinfo-view-3", "sysinfo-view-4", "sysinfo-view-5",
            "sysinfo-view-6",
        ),
    },
    "sel4-storage": {
        "sel4-storage-probe": ("sel4-storage-probe-run-token",),
        "sel4-storage-probe-idle": ("sel4-storage-probe-idle-token",),
        "virtio-blk-driver": (
            "storage-block-device", "storage-block-dma", "storage-block-interrupt", "storage-block-mmio", "storage-block-peer",
        ),
    },
    "sel4-store": {
        "sel4-store-probe": ("sel4-store-probe-run-token",),
        "sel4-store-probe-idle": ("sel4-store-probe-idle-token",),
        "virtio-blk-driver": (
            "store-block-device", "store-block-dma", "store-block-interrupt", "store-block-mmio", "store-block-peer",
        ),
    },
    "sel4-traffic": {
        "fabric-call-client": ("fabric-call-client-control",),
        "fabric-call-client-b": ("fabric-call-client-b-control", "fabric-call-client-b-phase"),
        "fabric-call-server": ("fabric-call-server-control",),
        "fabric-call-time": ("fabric-call-client-time-phase", "fabric-call-time-control"),
        "fabric-observer": ("fabric-observer-control",),
        "fabric-op-client": (
            "fabric-op-client-backup", "fabric-op-client-control", "fabric-op-phase-b", "fabric-op-phase-restart",
            "fabric-op-phase-time",
        ),
        "fabric-op-client-b": ("fabric-op-client-b-control", "fabric-op-phase-b"),
        "fabric-op-client-b-restart": (
            "fabric-op-client-b-restart-control", "fabric-op-phase-restart", "fabric-op-restart-start",
        ),
        "fabric-op-server": ("fabric-op-server-control",),
        "fabric-op-time": ("fabric-op-phase-time", "fabric-op-time-control"),
        "fabric-probe": ("fabric-probe-control",),
        "fabric-proxy": ("fabric-proxy-control",),
        "fabric-publisher": ("fabric-publisher-control",),
        "fabric-publisher-b": ("fabric-publisher-b-control",),
        "fabric-subscriber": ("fabric-subscriber-control",),
        "fabric-subscriber-b": ("fabric-subscriber-b-control",),
    },
    "sel4-transfer": {
        "sel4-transfer-probe": ("sel4-transfer-probe-run-token",),
        "sel4-transfer-probe-idle": ("sel4-transfer-probe-idle-token",),
        "virtio-blk-receiver": (
            "transfer-receiver-device", "transfer-receiver-dma", "transfer-receiver-interrupt", "transfer-receiver-mmio",
            "transfer-receiver-peer",
        ),
        "virtio-blk-source": (
            "transfer-source-device", "transfer-source-dma", "transfer-source-interrupt", "transfer-source-mmio",
            "transfer-source-peer",
        ),
    },
    "sel4-usb-hub": {
        "xhci-driver": ("xhci-device", "xhci-dma", "xhci-interrupt", "xhci-mmio"),
    },
    "sel4-usb-storage": {
        "xhci-driver": ("data-volume-block-peer", "xhci-device", "xhci-dma", "xhci-interrupt", "xhci-mmio"),
    },
    "sel4-usb-xhci": {
        "xhci-driver": ("xhci-device", "xhci-dma", "xhci-interrupt", "xhci-mmio"),
    },
    "sel4-visibility": {
        "fabric-intruder": (
            "fabric-intruder-control", "telemetry-proxy-downstream", "telemetry-proxy-downstream-ack",
            "telemetry-proxy-upstream", "telemetry-proxy-upstream-ack",
        ),
        "fabric-publisher": ("fabric-publisher-control", "telemetry-ingress"),
        "fabric-publisher-b": ("diagnostics-ingress", "fabric-publisher-b-control"),
        "fabric-subscriber": (
            "fabric-subscriber-control", "telemetry-proxy-downstream", "telemetry-proxy-downstream-ack",
            "telemetry-proxy-event",
        ),
        "fabric-subscriber-b": ("diagnostics-ack", "diagnostics-egress", "fabric-subscriber-b-control"),
    },
    "sel4-wait-set": {
        "wait-set-signaller": ("wait-set-message",),
        "wait-set-waiter": ("wait-set-message",),
    },
    "sel4-zenoh-external": {
        "network-service": ("network-service-buffer-factory", "network-service-link-peer", "zenoh-publisher-control"),
        "virtio-net-driver": (
            "network-service-link-peer", "virtio-net-device", "virtio-net-dma", "virtio-net-interrupt", "virtio-net-mmio",
        ),
    },
    "sel4": {
        "console": ("slisp-console-rpc",),
        "echo-agent": ("spawn-service-echo-context",),
        "slisp": ("slisp-console-rpc", "slisp-input", "spawn-service-rpc"),
        "sysinfo": ("spawn-service-sysinfo-context",),
    },
}


def pins(manifest: dict) -> set[tuple[str, str]]:
    """Each (holder, grant) that `manifest` pins with reason `componentAbi`."""
    return {
        (instance["name"], binding["grant"])
        for instance in manifest["instances"]
        for binding in instance["bindings"]
        if binding.get("slotReason") == REASON
    }


def added(name: str, manifest: dict, frozen: dict[str, dict[str, tuple[str, ...]]] = FROZEN) -> list[str]:
    """The `componentAbi` pins of the manifest `name` that `frozen` does not list."""
    listed = {(holder, grant) for holder, grants in frozen.get(name, {}).items() for grant in grants}
    return [f"{name}: {holder}/{grant}" for holder, grant in sorted(pins(manifest) - listed)]
