import os
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

KEYS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "keys")


def main(force: bool = False) -> None:
    os.makedirs(KEYS_DIR, exist_ok=True)
    private_path = os.path.join(KEYS_DIR, "private_key.pem")
    public_path = os.path.join(KEYS_DIR, "public_key.pem")
    if os.path.exists(private_path) and os.path.exists(public_path) and not force:
        print("Đã có cặp khoá RSA trong thư mục keys/, bỏ qua (dùng --force để tạo lại).")
        return
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with open(private_path, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    with open(public_path, "wb") as f:
        f.write(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    print("Đã tạo keys/private_key.pem (chỉ User Service dùng) và keys/public_key.pem (các service còn lại dùng).")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
