"""Contour Match: corner-weighted contour matching with subsequence routing.

This algorithm is an independent evolution of Shape Match.  Intermediate keys
crossed between two intended letters are accepted instead of being penalised,
sharp turns in the traced path receive extra weight, and a translation/scale
invariant shape score complements the position-based score.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Iterable, Mapping, Sequence

from ..gesture_model import (
    GestureLayout,
    GestureLexicon,
    GestureRequest,
    TraceSample,
)
from .base import GestureAlgorithm

Point = tuple[float, float]
Route = tuple[str, ...]
KeyCenters = Mapping[str, Point]
KeyRects = Mapping[str, tuple[float, float, float, float]]

GESTURE_NEAREST_KEY_COUNT = 3
GESTURE_SAMPLE_POINTS = 32
GESTURE_MIN_PATH_KEYS = 2
GESTURE_MIN_PATH_DISTANCE_FACTOR = 0.75
GESTURE_POINT_SAMPLE_STEP_FACTOR = 0.12
GESTURE_PATH_LENGTH_MIN_RATIO = 0.45
GESTURE_PATH_LENGTH_MAX_RATIO = 2.2
GESTURE_LOCATION_WEIGHT = 0.45
GESTURE_SHAPE_WEIGHT = 0.25
GESTURE_ENDPOINT_WEIGHT = 0.35
GESTURE_SUBSEQUENCE_WEIGHT = 0.30
GESTURE_ENDPOINT_SAMPLE_WEIGHT = 3.0
GESTURE_CORNER_SAMPLE_WEIGHT = 2.5


class ContourMatchAlgorithm(GestureAlgorithm):
    def __init__(self) -> None:
        self._layout_source: GestureLayout | None = None
        self._gesture_key_centers: dict[str, Point] = {}
        self._gesture_key_rects: dict[
            str, tuple[float, float, float, float]
        ] = {}
        self._gesture_key_pitch = 0.0
        self._indexed_lexicon: GestureLexicon | None = None
        self._indexed_words: Sequence[str] | None = None
        self.words_by_start_end: dict[tuple[str, str], list[str]] = {}
        self.word_route_cache: dict[str, Route] = {}
        self._subsequence_observed: Sequence[str] | None = None
        self._subsequence_masks: dict[str, int] = {}

    def reset(self) -> None:
        self._layout_source = None
        self._gesture_key_centers = {}
        self._gesture_key_rects = {}
        self._gesture_key_pitch = 0.0
        self._indexed_lexicon = None
        self._indexed_words = None
        self.words_by_start_end = {}
        self.word_route_cache = {}
        self._subsequence_observed = None
        self._subsequence_masks = {}

    def close(self) -> None:
        self.reset()

    def decode(self, request: GestureRequest) -> list[str]:
        lexicon = request.lexicon
        words = getattr(lexicon, "words", None)
        if not words or len(request.trace) < 2 or request.limit <= 0:
            return []

        centers, rects, key_pitch = self.prepare_layout(request.layout)
        if not centers or key_pitch <= 0:
            return []

        self.ensure_index(lexicon)
        raw_points = [(sample.x, sample.y) for sample in request.trace]
        observed_route = self.trace_to_route(
            request.trace,
            centers,
            rects,
            key_pitch,
            start_char=request.start_char,
        )

        traced_length = self.path_length(raw_points)
        if (
            len(observed_route) < GESTURE_MIN_PATH_KEYS
            or traced_length < key_pitch * GESTURE_MIN_PATH_DISTANCE_FACTOR
        ):
            return []

        min_step = max(2.0, key_pitch * GESTURE_POINT_SAMPLE_STEP_FACTOR)
        compacted_points = self.compact_path_points(raw_points, min_step)
        normalized_points = self.normalize_path_points(
            compacted_points,
            min_step,
        )
        if len(normalized_points) < 2:
            return []

        sampled_points = self.resample_path(
            normalized_points, GESTURE_SAMPLE_POINTS
        )
        if len(sampled_points) < 2:
            return []

        user_path_length = self.path_length(normalized_points)
        turning_weights = self.compute_turning_weights(sampled_points)
        normalized_user_shape = self.normalize_shape(sampled_points)

        start_keys = self.get_nearest_keys(
            sampled_points[0],
            centers,
            GESTURE_NEAREST_KEY_COUNT,
        )
        end_keys = self.get_nearest_keys(
            sampled_points[-1],
            centers,
            GESTURE_NEAREST_KEY_COUNT,
        )

        candidate_words = self.collect_gesture_candidates(start_keys, end_keys)
        if not candidate_words:
            candidate_words = self.collect_relaxed_gesture_candidates(
                start_keys, end_keys
            )
        derived_words = request.lexicon.gesture_candidates(
            observed_route,
            start_keys,
            end_keys,
            centers.keys(),
        )
        if candidate_words:
            if derived_words:
                seen = set(candidate_words)
                candidate_words = list(candidate_words) + [
                    word for word in derived_words if word not in seen
                ]
        elif derived_words:
            candidate_words = list(derived_words)
        else:
            candidate_words = words

        scored_candidates = []
        for word in candidate_words:
            gesture_route = self.word_to_gesture_route(word, centers)
            if gesture_route is None:
                continue

            ideal_length = self.route_length(gesture_route, centers)
            if not self.is_path_length_plausible(
                user_path_length, ideal_length
            ):
                continue

            subsequence_penalty = self.subsequence_miss_ratio(
                gesture_route, observed_route
            )
            template_points = self.build_template_points(
                gesture_route,
                centers,
                len(sampled_points),
            )
            if not template_points:
                continue

            location_score = (
                self.weighted_average_point_distance(
                    sampled_points,
                    template_points,
                    turning_weights,
                )
                / key_pitch
            )
            normalized_template_shape = self.normalize_shape(template_points)
            shape_score = self.average_point_distance(
                normalized_user_shape,
                normalized_template_shape,
            )
            endpoint_score = (
                self.distance(sampled_points[0], centers[gesture_route[0]])
                + self.distance(sampled_points[-1], centers[gesture_route[-1]])
            ) / (2.0 * key_pitch)

            score = (
                GESTURE_LOCATION_WEIGHT * location_score
                + GESTURE_SHAPE_WEIGHT * shape_score
                + GESTURE_ENDPOINT_WEIGHT * endpoint_score
                + GESTURE_SUBSEQUENCE_WEIGHT * subsequence_penalty
            )
            scored_candidates.append((score, len(word), word))

        if not scored_candidates:
            return []

        scored_candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        return [
            word for _score, _length, word in scored_candidates[: request.limit]
        ]

    def prepare_layout(
        self, layout: GestureLayout
    ) -> tuple[dict[str, Point], dict[str, tuple[float, float, float, float]], float]:
        if layout is self._layout_source:
            return (
                self._gesture_key_centers,
                self._gesture_key_rects,
                self._gesture_key_pitch,
            )

        centers = {}
        rects = {}
        key_sizes = []
        for key in layout.keys:
            if key.gesture_char is None:
                continue
            rect_x, rect_y, rect_width, rect_height = key.rect
            if rect_width <= 0 or rect_height <= 0:
                continue
            centers[key.gesture_char] = (
                rect_x + (rect_width / 2.0),
                rect_y + (rect_height / 2.0),
            )
            rects[key.gesture_char] = key.rect
            key_sizes.append(min(rect_width, rect_height))

        self._layout_source = layout
        self._gesture_key_centers = centers
        self._gesture_key_rects = rects
        self._gesture_key_pitch = (
            sum(key_sizes) / len(key_sizes) if key_sizes else 1.0
        )
        return centers, rects, self._gesture_key_pitch

    def ensure_index(self, lexicon: GestureLexicon) -> None:
        words = lexicon.words
        if words is self._indexed_words:
            return

        self._indexed_lexicon = lexicon
        self._indexed_words = words
        self.words_by_start_end = {}
        self.word_route_cache = {}
        for word in words:
            if not word:
                continue
            self.words_by_start_end.setdefault(
                (word[0], word[-1]), []
            ).append(word)

    def trace_to_route(
        self,
        trace: Sequence[TraceSample],
        centers: KeyCenters,
        rects: KeyRects,
        key_pitch: float,
        start_char: str | None = None,
    ) -> Route:
        route: list[str] = []
        for index, sample in enumerate(trace):
            point = (sample.x, sample.y)
            gesture_key = self.find_gesture_key_at_point(
                point, centers, rects, key_pitch
            )
            if gesture_key is None and index == 0 and start_char in centers:
                gesture_key = start_char
            if gesture_key is None:
                continue
            if not route or route[-1] != gesture_key:
                route.append(gesture_key)
        return tuple(route)

    def find_gesture_key_at_point(
        self,
        point: Point,
        centers: KeyCenters,
        rects: KeyRects,
        key_pitch: float,
    ) -> str | None:
        if not centers:
            return None

        best_key = None
        best_distance = None
        tolerance = max(4.0, key_pitch * 0.2)

        for key, rect in rects.items():
            rect_x, rect_y, rect_width, rect_height = rect
            if (
                rect_x - tolerance <= point[0] <= rect_x + rect_width + tolerance
                and rect_y - tolerance
                <= point[1]
                <= rect_y + rect_height + tolerance
            ):
                distance = self.distance(point, centers[key])
                if best_distance is None or distance < best_distance:
                    best_key = key
                    best_distance = distance

        if best_key is not None:
            return best_key

        max_distance = max(8.0, key_pitch * 0.95)
        for key, center in centers.items():
            distance = self.distance(point, center)
            if distance > max_distance:
                continue
            if best_distance is None or distance < best_distance:
                best_key = key
                best_distance = distance
        return best_key

    def collect_gesture_candidates(
        self, start_keys: Iterable[str], end_keys: Iterable[str]
    ) -> list[str]:
        candidates = []
        seen = set()
        for start_key in start_keys:
            for end_key in end_keys:
                for word in self.words_by_start_end.get(
                    (start_key, end_key), []
                ):
                    if word not in seen:
                        seen.add(word)
                        candidates.append(word)
        return candidates

    def collect_relaxed_gesture_candidates(
        self, start_keys: Iterable[str], end_keys: Iterable[str]
    ) -> list[str]:
        candidates = []
        seen = set()
        for start_key in start_keys:
            for (candidate_start, _candidate_end), words in (
                self.words_by_start_end.items()
            ):
                if candidate_start != start_key:
                    continue
                for word in words:
                    if word not in seen:
                        seen.add(word)
                        candidates.append(word)

        for end_key in end_keys:
            for (_candidate_start, candidate_end), words in (
                self.words_by_start_end.items()
            ):
                if candidate_end != end_key:
                    continue
                for word in words:
                    if word not in seen:
                        seen.add(word)
                        candidates.append(word)
        return candidates

    def word_to_gesture_route(
        self, word: str, key_centers: KeyCenters
    ) -> Route | None:
        cached_route = self.word_route_cache.get(word)
        if cached_route is None:
            route: list[str] = []
            previous_char = None
            for char in word:
                if char == previous_char:
                    continue
                route.append(char)
                previous_char = char
            cached_route = tuple(route)
            self.word_route_cache[word] = cached_route

        if any(char not in key_centers for char in cached_route):
            return None
        return cached_route

    def get_nearest_keys(
        self, point: Point, key_centers: KeyCenters, count: int
    ) -> list[str]:
        distances = []
        for key, center in key_centers.items():
            distances.append((self.distance(point, center), key))
        distances.sort(key=lambda item: (item[0], item[1]))
        return [key for _distance, key in distances[:count]]

    def build_template_points(
        self,
        route: Sequence[str],
        key_centers: KeyCenters,
        sample_count: int,
    ) -> list[Point]:
        centers = [key_centers[char] for char in route if char in key_centers]
        if not centers:
            return []
        if len(centers) == 1:
            return [centers[0]] * sample_count
        return self.resample_path(centers, sample_count)

    def route_length(
        self, route: Sequence[str], key_centers: KeyCenters
    ) -> float:
        centers = [key_centers[char] for char in route if char in key_centers]
        return self.path_length(centers)

    def is_path_length_plausible(
        self, user_length: float, ideal_length: float
    ) -> bool:
        if ideal_length <= 0:
            return False
        ratio = user_length / ideal_length
        return (
            GESTURE_PATH_LENGTH_MIN_RATIO
            <= ratio
            <= GESTURE_PATH_LENGTH_MAX_RATIO
        )

    def compute_turning_weights(
        self, points: Sequence[Point]
    ) -> list[float]:
        count = len(points)
        if count == 0:
            return []
        weights = [1.0] * count
        if count == 1:
            return [GESTURE_ENDPOINT_SAMPLE_WEIGHT]

        weights[0] = GESTURE_ENDPOINT_SAMPLE_WEIGHT
        weights[-1] = GESTURE_ENDPOINT_SAMPLE_WEIGHT
        for index in range(1, count - 1):
            previous_point = points[index - 1]
            point = points[index]
            next_point = points[index + 1]
            incoming_x = point[0] - previous_point[0]
            incoming_y = point[1] - previous_point[1]
            outgoing_x = next_point[0] - point[0]
            outgoing_y = next_point[1] - point[1]
            incoming_length = math.hypot(incoming_x, incoming_y)
            outgoing_length = math.hypot(outgoing_x, outgoing_y)
            if incoming_length == 0 or outgoing_length == 0:
                turn = 0.0
            else:
                dot = (
                    incoming_x * outgoing_x + incoming_y * outgoing_y
                ) / (incoming_length * outgoing_length)
                dot = max(-1.0, min(1.0, dot))
                cross = (
                    incoming_x * outgoing_y - incoming_y * outgoing_x
                ) / (incoming_length * outgoing_length)
                turn = abs(math.atan2(cross, dot)) / math.pi
            weights[index] = 1.0 + (
                GESTURE_CORNER_SAMPLE_WEIGHT - 1.0
            ) * turn
        return weights

    def weighted_average_point_distance(
        self,
        points_a: Sequence[Point],
        points_b: Sequence[Point],
        weights: Sequence[float],
    ) -> float:
        if not points_a or not points_b:
            return float("inf")
        count = min(len(points_a), len(points_b), len(weights))
        if count <= 0:
            return float("inf")
        total = 0.0
        total_weight = 0.0
        for index in range(count):
            weight = weights[index]
            total += weight * self.distance(points_a[index], points_b[index])
            total_weight += weight
        if total_weight <= 0:
            return float("inf")
        return total / total_weight

    def normalize_shape(self, points: Sequence[Point]) -> list[Point]:
        if not points:
            return []
        center_x = sum(point[0] for point in points) / len(points)
        center_y = sum(point[1] for point in points) / len(points)
        centered = [
            (point[0] - center_x, point[1] - center_y)
            for point in points
        ]
        mean_radius_sq = sum(
            point[0] * point[0] + point[1] * point[1]
            for point in centered
        ) / len(centered)
        if mean_radius_sq <= 0:
            return centered
        scale = math.sqrt(mean_radius_sq)
        return [
            (point[0] / scale, point[1] / scale)
            for point in centered
        ]

    def subsequence_miss_ratio(
        self, candidate_route: Sequence[str], observed_route: Sequence[str]
    ) -> float:
        if not candidate_route:
            return 0.0
        if not observed_route:
            return 1.0
        if observed_route is not self._subsequence_observed and (
            observed_route != self._subsequence_observed
        ):
            masks: dict[str, int] = {}
            for index, observed_char in enumerate(observed_route):
                masks[observed_char] = masks.get(observed_char, 0) | (
                    1 << index
                )
            self._subsequence_observed = observed_route
            self._subsequence_masks = masks
        else:
            masks = self._subsequence_masks
        # Bit-parallel LCS length: exact same result as the O(N*M) DP but
        # uses Python's arbitrary-precision integer operations in C.
        state = 0
        for candidate_char in candidate_route:
            matches = masks.get(candidate_char)
            if matches is None:
                continue
            x = matches | state
            state = x & ~(x - ((state << 1) | 1))
        matched = state.bit_count()
        return (len(candidate_route) - matched) / len(candidate_route)

    def compact_path_points(
        self, points: Sequence[Point], min_step: float
    ) -> list[Point]:
        if not points or min_step <= 0:
            return list(points)
        compacted = [points[0]]
        min_step_sq = min_step * min_step
        for point in points[1:]:
            if self.distance_squared(compacted[-1], point) >= min_step_sq:
                compacted.append(point)
            else:
                compacted[-1] = point
        return compacted

    def normalize_path_points(
        self, points: Sequence[Point], min_distance: float
    ) -> list[Point]:
        if min_distance <= 0:
            return list(points)

        normalized = [points[0]]
        min_distance_sq = min_distance * min_distance
        for point in points[1:]:
            if self.distance_squared(point, normalized[-1]) >= min_distance_sq:
                normalized.append(point)
        if normalized[-1] != points[-1]:
            normalized.append(points[-1])
        return normalized

    def resample_path(
        self, points: Sequence[Point], sample_count: int
    ) -> list[Point]:
        if not points:
            return []
        if len(points) == 1 or sample_count <= 1:
            return [points[0]]

        segment_lengths = [0.0]
        total_length = 0.0
        for index in range(1, len(points)):
            total_length += self.distance(points[index - 1], points[index])
            segment_lengths.append(total_length)

        if total_length == 0:
            return [points[0]] * sample_count

        resampled = []
        for sample_index in range(sample_count):
            target_length = (total_length * sample_index) / (sample_count - 1)
            segment_index = bisect.bisect_left(segment_lengths, target_length)
            if segment_index <= 0:
                resampled.append(points[0])
                continue
            if segment_index >= len(points):
                resampled.append(points[-1])
                continue

            start_point = points[segment_index - 1]
            end_point = points[segment_index]
            start_length = segment_lengths[segment_index - 1]
            end_length = segment_lengths[segment_index]
            segment_span = end_length - start_length
            if segment_span == 0:
                resampled.append(end_point)
                continue

            offset = (target_length - start_length) / segment_span
            resampled.append(
                (
                    start_point[0] + ((end_point[0] - start_point[0]) * offset),
                    start_point[1] + ((end_point[1] - start_point[1]) * offset),
                )
            )
        return resampled

    def average_point_distance(
        self, points_a: Sequence[Point], points_b: Sequence[Point]
    ) -> float:
        if not points_a or not points_b:
            return float("inf")
        total = 0.0
        for point_a, point_b in zip(points_a, points_b, strict=False):
            total += self.distance(point_a, point_b)
        return total / max(1, min(len(points_a), len(points_b)))

    def path_length(self, points: Sequence[Point]) -> float:
        total = 0.0
        for index in range(1, len(points)):
            total += self.distance(points[index - 1], points[index])
        return total

    def distance(
        self, first_point: Point, second_point: Point
    ) -> float:
        return math.hypot(
            first_point[0] - second_point[0],
            first_point[1] - second_point[1],
        )

    def distance_squared(
        self, first_point: Point, second_point: Point
    ) -> float:
        return (
            (first_point[0] - second_point[0]) ** 2
            + (first_point[1] - second_point[1]) ** 2
        )
