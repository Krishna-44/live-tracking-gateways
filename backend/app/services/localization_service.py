from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Any

import numpy as np

from app.camera.fusion import fuse_world
from app.camera.state import latest_fix
from app.config import settings
from app.localization.confidence_engine import confidence
from app.localization.gateway_handoff import (
    best_gateway,
    normalise_weights,
    overlap_pairs,
    weighted_gateway,
)
from app.localization.kalman_filter import PositionKalman
from app.localization.movement_validator import MovementValidator
from app.localization.probabilistic_engine import zone_probabilities
from app.localization.signal_smoothing import SignalSmoother
from app.paths.layout import zone_for
from app.paths.validator import validate_transition
from app.simulator.gateway_simulator import gateway_scores
from app.utils.constants import ZONE_NAMES, ZONE_TRANSITIONS


class Localizer:
    """End-to-end industrial BLE localization engine.

    Pipeline (per cart, per tick):
        raw RSSI per gateway
            → SignalSmoother  (median+MAD outliers, EMA, variance, stability)
            → weighted_gateway (overlap-aware, with hysteresis)
            → zone_probabilities (softmax over per-zone strongest RSSI)
            → Bayesian posterior with transition prior + hysteresis hold
            → Kalman position smoothing
            → MovementValidator (speed / teleport / zone graph)
            → PathConstraint validator (machine / wall / lane graph)
            → confidence engine

    The result is a fully-typed dict that downstream code (DB persistence,
    websocket broadcaster, alert engine) consumes directly.
    """

    def __init__(self) -> None:
        self.filters: dict[str, PositionKalman] = defaultdict(PositionKalman)
        self.smoother = SignalSmoother()
        self.validator = MovementValidator(settings.max_speed_mps)

        self._zone_posterior: dict[str, dict[str, float]] = {}
        self._zone_hold: dict[str, tuple[str, int]] = {}
        self._gateway_assignment: dict[str, str] = {}
        self._outlier_history: dict[str, deque[bool]] = defaultdict(lambda: deque(maxlen=20))
        self._camera_owner: dict[str, str | None] = {}
        self._fusion_counts: dict[str, dict[str, int]] = defaultdict(
            lambda: {"ble": 0, "fused": 0, "camera": 0, "rejected_stale": 0}
        )

    def feed_external_rssi(self, cart_id: str, gateway_id: str, rssi: float) -> None:
        """Public hook for non-simulated sources (MQTT ingestion, replay).

        The smoother accepts raw RSSI; the next call to :meth:`localize` will
        use the latest smoothed window even when the simulator is disabled.
        """
        self.smoother.push(cart_id, gateway_id, rssi)

    def _prior_from_history(self, cart_id: str) -> dict[str, float]:
        prev = self._zone_posterior.get(cart_id)
        if not prev:
            u = 1.0 / max(1, len(ZONE_NAMES))
            return {z: u for z in ZONE_NAMES}

        prior: dict[str, float] = {}
        for z in ZONE_NAMES:
            stay = 0.75 * prev.get(z, 0.0)
            trans = 0.0
            for pz, pv in prev.items():
                if not pv or z == pz:
                    continue
                if z in ZONE_TRANSITIONS.get(pz, set()):
                    trans += pv
            prior[z] = stay + 0.25 * (trans / max(1, len(ZONE_NAMES)))

        s = sum(prior.values()) or 1.0
        return {k: v / s for k, v in prior.items()}

    def localize(self, cart, gateways: list[dict]) -> dict[str, Any]:
        cart_id = cart.cart_id

        raw_scores = gateway_scores((cart.x, cart.y), gateways, cart_id=cart_id)
        self._last_raw_scores = raw_scores
        gw_stats: dict[str, tuple[float, float, float, int, bool]] = {}
        for gw_id, rssi in raw_scores.items():
            self.smoother.push(cart_id, gw_id, rssi)
            gw_stats[gw_id] = self.smoother.stats(cart_id, gw_id)

        smoothed = {gid: st[0] for gid, st in gw_stats.items()}
        variance = {gid: st[1] for gid, st in gw_stats.items()}
        stability = {gid: st[2] for gid, st in gw_stats.items()}
        sample_n = {gid: st[3] for gid, st in gw_stats.items()}
        outliers = [st[4] for st in gw_stats.values()]

        for o in outliers:
            self._outlier_history[cart_id].append(o)
        outlier_rate = (
            sum(self._outlier_history[cart_id]) / len(self._outlier_history[cart_id])
            if self._outlier_history[cart_id]
            else 0.0
        )

        gw_id, weights = weighted_gateway(
            smoothed=smoothed,
            stability=stability,
            sample_count=sample_n,
            previous=self._gateway_assignment.get(cart_id),
        )
        self._gateway_assignment[cart_id] = gw_id
        weight_norm = normalise_weights(weights)
        weight_concentration = sum(v * v for v in weight_norm.values()) if weight_norm else 1.0
        overlaps = overlap_pairs(smoothed, db_window=4.0)

        zone_scores: dict[str, float] = {}
        for g in gateways:
            gid = g["gateway_id"]
            z = g["zone"]
            srssi = smoothed.get(gid, -120.0)
            zone_scores[z] = max(zone_scores.get(z, -999.0), srssi)
        likelihood = zone_probabilities(zone_scores, temperature=7.0)

        prior = self._prior_from_history(cart_id)
        posterior = {z: likelihood.get(z, 0.0) * prior.get(z, 0.0) for z in ZONE_NAMES}
        ps = sum(posterior.values()) or 1.0
        posterior = {k: v / ps for k, v in posterior.items()}
        self._zone_posterior[cart_id] = posterior

        candidate_zone = max(posterior.items(), key=lambda kv: kv[1])[0] if posterior else cart.current_zone
        held_zone, hold = self._zone_hold.get(cart_id, (cart.current_zone, 0))
        if candidate_zone != held_zone:
            if posterior.get(candidate_zone, 0.0) >= posterior.get(held_zone, 0.0) + 0.12:
                held_zone, hold = candidate_zone, 0
            else:
                hold = min(10, hold + 1)
        else:
            hold = max(0, hold - 1)
        self._zone_hold[cart_id] = (held_zone, hold)

        kx, ky = self.filters[cart_id].update(cart.x, cart.y)
        accepted, accepted_zone, computed_speed = self.validator.validate(
            cart_id,
            x=kx,
            y=ky,
            candidate_zone=held_zone,
            prev_zone=cart.current_zone,
        )

        path_check = validate_transition(
            prev_x=getattr(cart, "_last_accepted_x", cart.x),
            prev_y=getattr(cart, "_last_accepted_y", cart.y),
            new_x=kx,
            new_y=ky,
            prev_zone=cart.current_zone,
            new_zone=accepted_zone,
        )
        if not path_check.allowed:
            accepted = False
            kx, ky = path_check.snapped_x, path_check.snapped_y
        else:
            kx, ky = path_check.snapped_x, path_check.snapped_y
            try:
                cart._last_accepted_x = kx
                cart._last_accepted_y = ky
            except Exception:
                pass

        stab_vals = [s for s, n in zip(stability.values(), sample_n.values()) if n >= 3]
        var_vals = [v for v, n in zip(variance.values(), sample_n.values()) if n >= 3]
        stab = float(np.mean(stab_vals)) if stab_vals else 0.35
        var = float(np.mean(var_vals)) if var_vals else 50.0
        quality = round(float(np.clip(stab, 0.05, 1.0)), 3)

        conf = confidence(
            quality,
            accepted,
            var / 50.0,
            contributing_gateways=len(smoothed),
            weight_concentration=weight_concentration,
            outlier_rate=outlier_rate,
        )
        if not accepted:
            conf = min(conf, 0.25)

        # ------------------------------------------------------------------
        # Camera ↔ BLE sensor fusion
        # ------------------------------------------------------------------
        cam = latest_fix(cart_id)
        fusion_source = "ble"
        cam_x = cam_y = cam_conf = None
        cam_channel = None
        cam_tag_id = None
        if cam is not None:
            cam_x, cam_y, cam_conf = cam.cam_x, cam.cam_y, cam.confidence
            cam_channel = cam.camera_channel
            cam_tag_id = cam.tag_id

        fused = fuse_world(
            ble_x=float(kx),
            ble_y=float(ky),
            ble_confidence=conf,
            cam_x=cam_x,
            cam_y=cam_y,
            cam_confidence=cam_conf,
            camera_channel=cam_channel,
            tag_id=cam_tag_id,
        )
        fusion_source = fused.source

        # Camera-assisted zone correction. When the camera is highly confident
        # we override the BLE-derived zone with the geometric zone of the
        # fused (x, y).
        if fusion_source in ("fused", "camera") and cam_conf is not None and cam_conf >= 0.85:
            cam_zone = zone_for(fused.x, fused.y)
            if cam_zone:
                accepted_zone = cam_zone

        # Smooth ownership transition: when ownership flips we record it and
        # gently bias confidence so the dashboard doesn't jitter.
        prev_owner = self._camera_owner.get(cart_id)
        if fusion_source != prev_owner:
            self._camera_owner[cart_id] = fusion_source
            fused_conf = round((fused.confidence + conf) / 2.0, 3)
        else:
            fused_conf = fused.confidence

        bucket = self._fusion_counts[cart_id]
        if fusion_source == "ble":
            bucket["ble"] += 1
        elif fusion_source == "camera":
            bucket["camera"] += 1
        else:
            bucket["fused"] += 1
        if cam is None and time.time() - getattr(self, "_last_cam_warn", 0) > 30:
            self._last_cam_warn = time.time()

        return {
            "cart_id": cart_id,
            "beacon_id": cart.beacon_id,
            "x": fused.x,
            "y": fused.y,
            "ble_x": round(float(kx), 2),
            "ble_y": round(float(ky), 2),
            "current_zone": accepted_zone,
            "movement_direction": cart.direction,
            "speed": round(float(computed_speed), 2),
            "confidence_score": fused_conf if fusion_source != "ble" else conf,
            "ble_confidence": conf,
            "camera_confidence": round(cam_conf, 3) if cam_conf is not None else None,
            "signal_quality": quality,
            "gateway_assignment": gw_id or best_gateway(smoothed),
            "gateway_weights": {k: round(v, 3) for k, v in weight_norm.items()},
            "gateway_overlaps": [list(p) for p in overlaps],
            "zone_probabilities": {k: round(v, 3) for k, v in posterior.items()},
            "transition_valid": accepted,
            "path_check": path_check.reason,
            "outlier_rate": round(outlier_rate, 3),
            "fusion_source": fusion_source,
            "camera_channel": cam_channel,
            "tag_id": cam_tag_id,
        }

    def fusion_counts(self, cart_id: str) -> dict[str, int]:
        return dict(self._fusion_counts.get(cart_id, {"ble": 0, "fused": 0, "camera": 0}))
