"""Explainable asking-price screen, not an estimate of transaction value."""


def score_listing(signal: dict) -> dict:
    reasons = []
    if signal["status"] != "active":
        return {**signal, "opportunity_score": None, "score_confidence": "unavailable",
                "score_reasons": "Listing is not active"}
    if signal.get("is_stale"):
        return {**signal, "opportunity_score": None, "score_confidence": "stale",
                "score_reasons": "Listing has not been observed in the last seven days"}
    peer_count = signal["comparable_count"]
    gap = signal["below_comparable_median_pct"]
    if peer_count < 5 or gap is None:
        return {**signal, "opportunity_score": None, "score_confidence": "insufficient_peers",
                "score_reasons": "Fewer than five comparable active listings"}
    # A 20% advertised discount contributes at most 60 points; a price cut
    # contributes at most 20, and observed persistence contributes at most 20.
    discount_points = min(60, max(0, gap) * 3)
    change_points = min(20, signal["price_change_count"] * 10)
    age_points = min(20, signal["days_observed"] / 3)
    if gap > 0:
        reasons.append(f"Asking price {gap:.1f}% below peer asking median")
    if signal["price_change_count"]:
        reasons.append(f"{signal['price_change_count']} observed price change(s)")
    if signal["days_observed"] >= 30:
        reasons.append(f"Observed for {signal['days_observed']} days")
    if not reasons:
        reasons.append("No strong asking-price opportunity signal")
    confidence = "moderate" if peer_count >= 10 else "limited"
    return {**signal, "opportunity_score": round(discount_points + change_points + age_points),
            "score_confidence": confidence, "score_reasons": "; ".join(reasons)}
