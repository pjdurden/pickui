"""Four shopper profiles used by the demo's preset buttons.

These exist to make a recording reproducible. The free-text box is the control
that proves the decision is real, so presets are a convenience, not the point.
"""

PRESETS = {
    "bargain": {
        "summary": (
            "Compares prices across three sites before buying anything. Waits for sales. "
            "Has a strict budget and reads the returns policy carefully."
        )
    },
    "spec": {
        "summary": (
            "Reads benchmarks and spec sheets. Already knows the product category well. "
            "Distrusts star ratings and wants tested numbers."
        )
    },
    "luxury": {
        "summary": (
            "Buys on design and brand. Does not look at price. Decides quickly and "
            "dislikes clutter on the page."
        )
    },
    "returning": {
        "summary": (
            "Has bought from this store four times. Knows what they want, is buying a "
            "replacement, and wants the fastest possible checkout."
        )
    },
}
