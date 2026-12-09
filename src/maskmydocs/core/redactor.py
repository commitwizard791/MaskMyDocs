"""Redaction planning: policy resolution and replacement generation."""

from __future__ import annotations

from dataclasses import dataclass, field

from maskmydocs.models.entities import Detection, EntityType, RedactionStyle
from maskmydocs.models.policy import Policy, PolicyAction
from maskmydocs.processors.base import RedactionItem
from maskmydocs.pseudonymization.engine import Pseudonymizer, format_preserving_mask

_DISPLAY = {
    EntityType.IN_MOBILE: "PHONE",
    EntityType.IN_BANK_ACCOUNT: "BANK ACCOUNT",
    EntityType.IN_PASSPORT: "PASSPORT",
    EntityType.IN_PINCODE: "PIN CODE",
    EntityType.DATE_OF_BIRTH: "DATE OF BIRTH",
    EntityType.CREDIT_CARD: "CARD",
    EntityType.UPI_ID: "UPI ID",
    EntityType.IP_ADDRESS: "IP ADDRESS",
}


@dataclass
class Selection:
    items: list[RedactionItem] = field(default_factory=list)
    preserved: list[EntityType] = field(default_factory=list)
    review: list[EntityType] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dominant_style: RedactionStyle = RedactionStyle.BLACK_BOX

    @property
    def detections(self) -> list[Detection]:
        return [item.detection for item in self.items]


class Redactor:
    """Turns detections plus a policy into concrete redaction items."""

    def __init__(self, pseudonymizer: Pseudonymizer | None = None) -> None:
        self.pseudonymizer = pseudonymizer or Pseudonymizer()

    def select(
        self,
        detections: list[Detection],
        *,
        style: RedactionStyle = RedactionStyle.BLACK_BOX,
        policy: Policy | None = None,
    ) -> Selection:
        selection = Selection(dominant_style=style)
        preserved: set[EntityType] = set()
        review: set[EntityType] = set()
        styles: list[RedactionStyle] = []

        for detection in detections:
            action = policy.action_for(detection.entity_type) if policy else PolicyAction.REDACT
            if action == PolicyAction.PRESERVE:
                preserved.add(detection.entity_type)
                continue
            if action == PolicyAction.REVIEW:
                review.add(detection.entity_type)
                continue

            item_style = style
            if policy:
                item_style = policy.style_for(detection.entity_type) or style
            if action == PolicyAction.PSEUDONYMIZE:
                item_style = RedactionStyle.PSEUDONYM
            elif action == PolicyAction.MASK:
                item_style = RedactionStyle.PARTIAL_MASK

            replacement = self.replacement_for(detection, item_style)
            selection.items.append(RedactionItem(detection=detection, replacement=replacement))
            styles.append(item_style)

        selection.preserved = sorted(preserved, key=lambda item: item.value)
        selection.review = sorted(review, key=lambda item: item.value)
        if review:
            selection.warnings.append(
                "Policy flagged "
                + ", ".join(entity.value for entity in selection.review)
                + " for manual review; these matches were left untouched."
            )
        if styles:
            selection.dominant_style = max(
                set(styles), key=lambda item: styles.count(item)
            )
        return selection

    def replacement_for(self, detection: Detection, style: RedactionStyle) -> str:
        if style in {RedactionStyle.BLACK_BOX, RedactionStyle.REMOVE, RedactionStyle.BLUR, RedactionStyle.PIXELATE}:
            # Processors that cannot draw a box fall back to a visible marker.
            return ""
        if style == RedactionStyle.PARTIAL_MASK:
            return format_preserving_mask(detection.value)
        if style == RedactionStyle.PSEUDONYM:
            return self.pseudonymizer.assign(detection.entity_type, detection.value)
        if style == RedactionStyle.LABEL:
            label = detection.label or _DISPLAY.get(
                detection.entity_type, detection.entity_type.value.replace("_", " ")
            )
            return f"[{label.upper()} REDACTED]"
        return "[REDACTED]"


__all__ = ["Redactor", "Selection"]
