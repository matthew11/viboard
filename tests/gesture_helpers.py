"""Shared geometry and trace builders for gesture algorithm tests."""

from viboard.gesture_model import (
    GestureLayout,
    LayoutKey,
    TraceSample,
)


def make_key(char, x, y, width=40, height=40):
    return LayoutKey(
        key_event=char.upper(),
        gesture_char=char,
        rect=(float(x), float(y), float(width), float(height)),
    )


def make_layout(*keys):
    return GestureLayout(
        revision=1,
        keys=tuple(keys),
        width=400.0,
        height=300.0,
    )


def interpolate(first, second, steps):
    points = []
    for index in range(steps + 1):
        fraction = index / steps
        points.append(
            (
                first[0] + (second[0] - first[0]) * fraction,
                first[1] + (second[1] - first[1]) * fraction,
            )
        )
    return points


def trace_for_centers(centers, samples_per_segment=8, with_time=True):
    points = []
    for index in range(len(centers) - 1):
        segment = interpolate(
            centers[index],
            centers[index + 1],
            samples_per_segment,
        )
        if index:
            segment = segment[1:]
        points.extend(segment)
    return tuple(
        TraceSample(
            x,
            y,
            float(index * 10) if with_time else None,
        )
        for index, (x, y) in enumerate(points)
    )
