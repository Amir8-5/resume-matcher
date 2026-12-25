// Who is visiting, for the API's per-visitor rate limits. The API only sees this
// server's address, so the visitor's is passed on in X-Client-IP.
//
// In production every request arrives through the Cloudflare Tunnel, which sets
// CF-Connecting-IP. Never read X-Forwarded-For here: visitors can put anything in it.
// Without the tunnel (local development) nothing is sent, and the API falls back to the
// address that connected to it.
export function visitorHeaders(incoming: Pick<Headers, "get">): Record<string, string> {
  const address = incoming.get("cf-connecting-ip")?.trim();
  return address ? { "X-Client-IP": address } : {};
}
