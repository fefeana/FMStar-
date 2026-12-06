"""FMStar Post-Quantum Cryptography (PQC) abstraction layer.

Supports:
- ML-KEM (key encapsulation mechanism)
- ML-DSA (lattice-based digital signature)
- SLH-DSA (stateless hash-based digital signature)
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


DEFAULT_ALGORITHMS: Dict[str, List[str]] = {
    "ml_kem": ["ML-KEM-768", "ML-KEM-512", "ML-KEM-1024"],
    "ml_dsa": ["ML-DSA-65", "ML-DSA-44", "ML-DSA-87"],
    "slh_dsa": ["SLH-DSA-SHA2-128s", "SLH-DSA-SHAKE-128s", "SLH-DSA-SHA2-192s"],
}


def _load_oqs() -> Optional[Any]:
    try:
        import oqs  # type: ignore
        return oqs
    except ImportError:
        return None


@dataclass
class PQCStatus:
    oqs_available: bool
    supported_kem: List[str]
    supported_ml_dsa: List[str]
    supported_slh_dsa: List[str]
    notes: str


def inspect_pqc_capabilities() -> PQCStatus:
    """Inspect available post-quantum algorithms in the current environment."""
    oqs = _load_oqs()
    if oqs is None:
        return PQCStatus(
            oqs_available=False,
            supported_kem=[],
            supported_ml_dsa=[],
            supported_slh_dsa=[],
            notes="Optional 'oqs' library is not installed; PQC operations require runtime oqs support.",
        )

    kem_all = list(getattr(oqs, "get_enabled_kem_mechanisms", lambda: [])())
    sig_all = list(getattr(oqs, "get_enabled_sig_mechanisms", lambda: [])())

    kem_found = [m for m in kem_all if "ML-KEM" in m or "Kyber" in m]
    ml_dsa_found = [m for m in sig_all if "ML-DSA" in m or "Dilithium" in m]
    slh_dsa_found = [m for m in sig_all if "SLH-DSA" in m or "SPHINCS" in m]

    return PQCStatus(
        oqs_available=True,
        supported_kem=kem_found,
        supported_ml_dsa=ml_dsa_found,
        supported_slh_dsa=slh_dsa_found,
        notes="liboqs/oqs detected; ready for ML-KEM, ML-DSA, and SLH-DSA calls.",
    )


class PQCCryptoEngine:
    """Wrapper for ML-KEM encapsulation and ML-DSA / SLH-DSA signing."""

    def __init__(self, kem_alg: str = "ML-KEM-768", sig_alg: str = "ML-DSA-65") -> None:
        self.kem_alg = kem_alg
        self.sig_alg = sig_alg
        self.oqs = _load_oqs()

    def _require_oqs(self) -> Any:
        if self.oqs is None:
            raise RuntimeError(
                "Post-quantum backend ('oqs') is not installed in this environment."
            )
        return self.oqs

    def kem_keypair_and_encapsulate(self, kem_alg: Optional[str] = None) -> Dict[str, bytes]:
        """Generate an ML-KEM keypair and encapsulate a shared secret."""
        oqs = self._require_oqs()
        alg = kem_alg or self.kem_alg
        with oqs.KeyEncapsulation(alg) as client:
            public_key = client.generate_keypair()
            ciphertext, shared_secret = client.encap_secret(public_key)
        return {
            "algorithm": alg.encode("utf-8"),
            "public_key": public_key,
            "ciphertext": ciphertext,
            "shared_secret": shared_secret,
        }

    def sign_message(self, message: bytes, alg: Optional[str] = None) -> Dict[str, bytes]:
        """Sign a payload using ML-DSA or SLH-DSA."""
        oqs = self._require_oqs()
        chosen = alg or self.sig_alg
        with oqs.Signature(chosen) as signer:
            public_key = signer.generate_keypair()
            signature = signer.sign(message)
        return {
            "algorithm": chosen.encode("utf-8"),
            "public_key": public_key,
            "signature": signature,
        }

    def verify_message(
        self, message: bytes, signature: bytes, public_key: bytes, alg: Optional[str] = None
    ) -> bool:
        """Verify an ML-DSA or SLH-DSA signature."""
        oqs = self._require_oqs()
        chosen = alg or self.sig_alg
        with oqs.Signature(chosen) as verifier:
            return bool(verifier.verify(message, signature, public_key))


if __name__ == "__main__":
    status = inspect_pqc_capabilities()
    print("oqs_available   :", status.oqs_available)
    print("supported_kem   :", status.supported_kem)
    print("supported_ml_dsa:", status.supported_ml_dsa)
    print("supported_slh_dsa:", status.supported_slh_dsa)
    print("notes           :", status.notes)
