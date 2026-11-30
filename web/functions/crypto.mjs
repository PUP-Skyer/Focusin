const encoder = new TextEncoder()
const decoder = new TextDecoder()

export function randomToken(bytes = 32) {
  const value = crypto.getRandomValues(new Uint8Array(bytes))
  return base64Url(value)
}

export function base64Url(bytes) {
  let binary = ''
  for (const byte of bytes) binary += String.fromCharCode(byte)
  return btoa(binary).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/g, '')
}

function fromBase64Url(value) {
  const normalized = value.replaceAll('-', '+').replaceAll('_', '/')
  const padded = normalized + '='.repeat((4 - normalized.length % 4) % 4)
  const binary = atob(padded)
  return Uint8Array.from(binary, char => char.charCodeAt(0))
}

export async function sha256(value) {
  return base64Url(new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(value))))
}

async function importKey(secret) {
  let bytes
  try {
    bytes = fromBase64Url(secret)
  } catch {
    throw new Error('invalid_token_key')
  }
  if (bytes.length !== 32) throw new Error('invalid_token_key')
  return crypto.subtle.importKey('raw', bytes, { name: 'AES-GCM' }, false, ['encrypt', 'decrypt'])
}

export async function encryptJson(secret, value) {
  const key = await importKey(secret)
  const nonce = crypto.getRandomValues(new Uint8Array(12))
  const ciphertext = new Uint8Array(await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv: nonce },
    key,
    encoder.encode(JSON.stringify(value)),
  ))
  return { cipher: base64Url(ciphertext), nonce: base64Url(nonce) }
}

export async function decryptJson(secret, cipher, nonce) {
  try {
    const key = await importKey(secret)
    const plaintext = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: fromBase64Url(nonce) },
      key,
      fromBase64Url(cipher),
    )
    return JSON.parse(decoder.decode(plaintext))
  } catch {
    throw new Error('token_decrypt_failed')
  }
}
