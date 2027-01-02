"""Whose voice a Short has. Kept apart from ownvoice.py, which loads audio libraries and takes the sample out of the environment."""


def owner(short):
    """Whether the owner's voice is in this Short. The model does not speak Bengali, so a Bengali Short is always Diya's."""
    return (short.get("narrator") or "Diya") != "Diya" and short.get("lang", "en") != "bn"
