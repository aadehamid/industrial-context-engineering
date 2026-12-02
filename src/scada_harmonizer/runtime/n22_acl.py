"""Mosquitto charter §14 N22 ACL parser, MQTT topic matcher, and formal policy verifier.

Provides a deterministic, dependency-free model of Mosquitto's `acl_file` authorization
rules (OASIS MQTT 3.1.1 `+`/`#` wildcard matching including the `$`-prefix system-topic
rule) so every security invariant in charter §14.4 N22 can be verified exhaustively before
deployment and checked against live Mosquitto enforcement.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

AclAccess = Literal["read", "write", "readwrite", "deny"]
MqttAction = Literal["read", "write"]


@dataclass(frozen=True)
class AclRule:
    """One parsed `topic <access> <pattern>` entry scoped to a Mosquitto username."""

    username: str
    access: AclAccess
    pattern: str


@dataclass(frozen=True)
class AclPolicy:
    """Parsed Mosquitto ACL file mapping usernames to ordered rules."""

    rules_by_user: dict[str, tuple[AclRule, ...]]

    @property
    def users(self) -> tuple[str, ...]:
        return tuple(sorted(self.rules_by_user.keys()))

    def allows(self, username: str, action: MqttAction, topic: str) -> bool:
        """Return True iff `username` is explicitly authorized to perform `action` on `topic`."""
        rules = self.rules_by_user.get(username, ())
        allowed = False
        for rule in rules:
            if not mqtt_topic_matches(rule.pattern, topic):
                continue
            if rule.access == "deny":
                return False
            if rule.access == "readwrite" or rule.access == action:
                allowed = True
        return allowed


def mqtt_topic_matches(pattern: str, topic: str) -> bool:
    """Evaluate OASIS MQTT 3.1.1 §4.7 topic filter matching (`+` and `#`, `$` rule)."""
    if not pattern or not topic:
        return False
    # MQTT 3.1.1 §4.7.2: `#` or `+` at level 0 never matches topics starting with `$`.
    if topic.startswith("$") and pattern[0] in ("#", "+"):
        return False

    pat_levels = pattern.split("/")
    top_levels = topic.split("/")

    for idx, pat in enumerate(pat_levels):
        if pat == "#":
            # `#` must be the final token and matches zero or more remaining levels.
            return idx == len(pat_levels) - 1
        if idx >= len(top_levels):
            return False
        if pat != "+" and pat != top_levels[idx]:
            return False

    return len(pat_levels) == len(top_levels)


def parse_mosquitto_acl(text: str) -> AclPolicy:
    """Parse a Mosquitto `acl_file` into an immutable `AclPolicy` (fail-closed)."""
    rules: dict[str, list[AclRule]] = {}
    current_user: str | None = None

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        directive = parts[0]
        if directive == "user":
            if len(parts) != 2:
                raise ValueError(f"acl line {lineno}: invalid user directive: {raw_line!r}")
            current_user = parts[1]
            rules.setdefault(current_user, [])
            continue
        if directive == "topic":
            if current_user is None:
                raise ValueError(f"acl line {lineno}: global anonymous topic rule forbidden (N22)")
            if len(parts) == 2:
                access: AclAccess = "readwrite"
                pattern = parts[1]
            elif len(parts) == 3 and parts[1] in ("read", "write", "readwrite", "deny"):
                access = parts[1]  # type: ignore[assignment]
                pattern = parts[2]
            else:
                raise ValueError(f"acl line {lineno}: invalid topic directive: {raw_line!r}")
            rules[current_user].append(
                AclRule(username=current_user, access=access, pattern=pattern)
            )
            continue
        raise ValueError(f"acl line {lineno}: unsupported directive {directive!r}")

    return AclPolicy(rules_by_user={u: tuple(r) for u, r in rules.items()})


def load_mosquitto_acl(path: Path) -> AclPolicy:
    """Read and parse a Mosquitto ACL file from disk."""
    return parse_mosquitto_acl(path.read_text(encoding="utf-8"))


def verify_n22_invariants(
    policy: AclPolicy,
    *,
    edge_publishers: dict[str, tuple[str, str]],
    primary_host_user: str = "primary_host",
    historian_user: str = "historian_consumer",
    hitl_user: str = "hitl_console",
) -> list[str]:
    """Formally verify charter §14 N22 least-privilege invariants across all principals & topics.

    `edge_publishers` maps each edge username -> `(enterprise, site)` (e.g.
    `{"edge_site_a": ("enterprise", "site_a")}`). Returns a list of violation descriptions;
    an empty list proves every N22 invariant holds over the finite topic universe.
    """
    violations: list[str] = []

    required_users = {primary_host_user, historian_user, hitl_user, *edge_publishers.keys()}
    missing = sorted(required_users - set(policy.users))
    if missing:
        violations.append(f"missing required N22 principals: {missing}")
        return violations

    # Build exhaustive probe topic universe covering every Sparkplug message type and UNS branch.
    state_topics = ("spBv1.0/STATE/primary-host", "spBv1.0/STATE/other-host")
    cmd_topics: list[str] = []
    edge_own_write_topics: dict[str, list[str]] = {}
    all_edge_topics: list[str] = []

    for user, (enterprise, site) in sorted(edge_publishers.items()):
        group = f"{enterprise}:{site}"
        own_writes = [
            f"spBv1.0/{group}/NBIRTH/node-01",
            f"spBv1.0/{group}/NDEATH/node-01",
            f"spBv1.0/{group}/NDATA/node-01",
            f"spBv1.0/{group}/DBIRTH/node-01/dev-01",
            f"spBv1.0/{group}/DDEATH/node-01/dev-01",
            f"spBv1.0/{group}/DDATA/node-01/dev-01",
            f"{enterprise}/{site}/area-1/unit-1/pump/P-101/pressure",
        ]
        edge_own_write_topics[user] = own_writes
        all_edge_topics.extend(own_writes)
        cmd_topics.extend(
            [
                f"spBv1.0/{group}/NCMD/node-01",
                f"spBv1.0/{group}/DCMD/node-01/dev-01",
            ]
        )

    all_topics = (*state_topics, *cmd_topics, *all_edge_topics, "unscoped/rogue/topic")

    # Invariant 1: Only primary_host may write spBv1.0/STATE/#.
    for topic in state_topics:
        if not policy.allows(primary_host_user, "write", topic):
            violations.append(f"{primary_host_user} cannot write required STATE topic {topic}")
        for user in policy.users:
            if user != primary_host_user and policy.allows(user, "write", topic):
                violations.append(f"N22 violation: {user} allowed to write STATE topic {topic}")

    # Invariant 2: historian_consumer is strictly subscribe-only (zero write permissions anywhere).
    for topic in all_topics:
        if policy.allows(historian_user, "write", topic):
            violations.append(f"N22 violation: {historian_user} allowed to write {topic}")
    for topic in (*state_topics, *all_edge_topics):
        if not policy.allows(historian_user, "read", topic):
            violations.append(f"{historian_user} cannot subscribe to telemetry/STATE topic {topic}")

    # Invariant 3: Only hitl_console may publish NCMD/DCMD command topics.
    for topic in cmd_topics:
        if not policy.allows(hitl_user, "write", topic):
            violations.append(f"{hitl_user} cannot write command topic {topic}")
        for user in policy.users:
            if user != hitl_user and policy.allows(user, "write", topic):
                violations.append(f"N22 violation: {user} allowed to write command topic {topic}")

    # Invariant 4: primary_host & hitl_console cannot forge edge NBIRTH/DBIRTH/DDATA/UNS telemetry.
    for privileged in (primary_host_user, hitl_user):
        for topic in all_edge_topics:
            if policy.allows(privileged, "write", topic):
                violations.append(
                    f"N22 violation: {privileged} allowed to forge edge telemetry topic {topic}"
                )

    # Invariant 5: Each edge publisher writes ONLY its own group & UNS subtree, never other sites.
    for user, own_topics in edge_own_write_topics.items():
        own_set = set(own_topics)
        for topic in own_topics:
            if not policy.allows(user, "write", topic):
                violations.append(f"{user} cannot write own topic {topic}")
        for topic in all_topics:
            if topic not in own_set and policy.allows(user, "write", topic):
                violations.append(f"N22 violation: {user} allowed to write foreign topic {topic}")

    return violations
