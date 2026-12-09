"""Ed25519 helpers (K4). Keys are derived deterministically from a label and the script seed so
that every byte of a run is reproducible (README E8-08). The private key never leaves the
registry object; hosts only get the public key."""
import base64
import hashlib

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization

from . import canon


def derive_key(label, seed):
    raw = hashlib.sha256(("freshgate/P7-E008/%s/%d" % (label, seed)).encode("utf-8")).digest()
    return Ed25519PrivateKey.from_private_bytes(raw)


def pub_bytes(pk):
    return pk.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def sign_obj(sk, body):
    """Return {'body': body, 'sig': b64(Ed25519(canon(body)))}."""
    sig = sk.sign(canon.cbytes(body))
    return {"body": body, "sig": base64.b64encode(sig).decode("ascii")}


def verify_obj(pub, signed):
    """Verify a signed object. Raises ValueError on a bad signature."""
    if isinstance(pub, (bytes, bytearray)):
        pub = Ed25519PublicKey.from_public_bytes(bytes(pub))
    try:
        pub.verify(base64.b64decode(signed["sig"]), canon.cbytes(signed["body"]))
    except InvalidSignature:
        raise ValueError("bad signature")
    return signed["body"]
