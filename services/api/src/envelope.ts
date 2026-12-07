import { createCipheriv, createPublicKey, publicEncrypt, randomBytes } from 'node:crypto';
import { config } from './protocol.js';

const wrappingKey=createPublicKey(config('LEGASEE_INTAKE_PUBLIC_KEY'));
if(wrappingKey.asymmetricKeyType!=='rsa' || wrappingKey.asymmetricKeyDetails?.modulusLength!==3072)
  throw new Error('Unsupported intake key');

// Version 1 binds authenticated bytes to their destination and purpose.
// The write path holds only the public key for the broker's RSA-OAEP envelope.
export function seal(bytes:Buffer, context:string) {
  const key=randomBytes(32), iv=randomBytes(12);
  try {
    const cipher=createCipheriv('aes-256-gcm',key,iv);
    cipher.setAAD(Buffer.from(context));
    const ciphertext=Buffer.concat([cipher.update(bytes),cipher.final()]);
    const wrapped=publicEncrypt({key:wrappingKey,oaepHash:'sha256'},key);
    return Buffer.concat([Buffer.from([1]),wrapped,iv,cipher.getAuthTag(),ciphertext]);
  } finally { key.fill(0); }
}
