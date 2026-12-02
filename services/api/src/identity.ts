import { createRemoteJWKSet, jwtVerify } from 'jose';
import { config, Problem, uuid } from './protocol.js';

const issuer = config('LEGASEE_ISSUER');
if (!/^http:\/\/127\.0\.0\.1:\d+\/realms\/legasee-local$/.test(issuer)) throw new Error('Expected local test issuer');
const protocol = issuer + '/protocol/openid-connect/';
const jwks = createRemoteJWKSet(new URL(protocol + 'certs'), {timeoutDuration: 4000});

export async function identity(header?: string) {
  const token = /^Bearer ([^\s,]+)$/i.exec(header ?? '')?.[1];
  if (!token || token.length > 16384) throw new Problem('UNAUTHENTICATED');
  let sub: string;
  try {
    const {payload} = await jwtVerify(token, jwks, {
      algorithms:['RS256'], issuer, audience:'legasee-api', requiredClaims:['exp','iat','sub','sid']
    });
    if (!uuid(payload.sub) || payload.azp !== 'legasee-local-client' ||
        payload.typ !== 'Bearer' || payload.email_verified !== true) throw new Error();
    sub = payload.sub;
  } catch { throw new Problem('UNAUTHENTICATED'); }
  // A valid signature alone would accept a token from a closed issuer session.
  let active;
  try {
    const response = await fetch(protocol + 'token/introspect', {
      method:'POST', redirect:'error', signal:AbortSignal.timeout(4000),
      body:new URLSearchParams({token, client_id:'legasee-api', client_secret:config('LEGASEE_IDP_SECRET')})
    });
    if (!response.ok) throw new Error();
    active = await response.json();
  } catch { throw new Problem('PROVIDER_UNAVAILABLE'); }
  if (active?.active !== true || active.sub !== sub) throw new Problem('UNAUTHENTICATED');
  return {issuer, sub};
}
