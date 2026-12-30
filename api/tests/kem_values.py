"""The form of the files with ML-KEM values, which another library made."""

from pydantic import BaseModel


class Capsule(BaseModel):
    """The random bytes of one encapsulation, and its ciphertext."""

    random: str
    ciphertext: str


class Lattice(BaseModel):
    """An ML-KEM key with what was sealed to it."""

    seed: str
    public_key: str
    messages: dict[str, Capsule]
