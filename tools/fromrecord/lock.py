"""Lock a file to the singer key the way the site opens it: FFV1 | ephemeral P-256 key | iv | AES-GCM."""
import os, sys, json, base64
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
def b64u(s): return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def lock(data, jwk):
    pub=ec.EllipticCurvePublicNumbers(int.from_bytes(b64u(jwk['x']),'big'),int.from_bytes(b64u(jwk['y']),'big'),ec.SECP256R1()).public_key()
    eph=ec.generate_private_key(ec.SECP256R1())
    epk=eph.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
    shared=eph.exchange(ec.ECDH(),pub)
    key=HKDF(algorithm=hashes.SHA256(),length=32,salt=epk,info=b'fret-finder voice').derive(shared)
    iv=os.urandom(12)
    return b'FFV1'+epk+iv+AESGCM(key).encrypt(iv,data,None)
if __name__=='__main__':
    src,dst,keyfile=sys.argv[1:4]
    open(dst,'wb').write(lock(open(src,'rb').read(),json.load(open(keyfile))))
