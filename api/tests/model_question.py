"""The masked columns of a made-up list."""

from list_kit import clock, runner
from skadi.lists.layout import LayoutQuestion
from skadi.lists.mask import MaskedColumn, shape


def masked_list(titles: tuple[str, str, str] = ("#", "Quem", "T")) -> LayoutQuestion:
    """Return the masked columns of a list."""
    values = (["1", "2"], [runner(1), runner(2)], [clock(1), clock(2)])
    columns = [
        MaskedColumn(header=title, shapes=[shape(text) for text in column])
        for title, column in zip(titles, values, strict=True)
    ]
    return LayoutQuestion(platform="upload", columns=columns)
