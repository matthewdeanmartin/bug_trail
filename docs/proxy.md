# Behind a Proxy

You only need this to open the viewer from another device, or to give it a name and HTTPS. On your own computer, `bug_trail start` is enough.

## What you need

The viewer speaks plain HTTP and **has no login**. Its pages show the values of your variables, passwords included, and can delete your logs. So the proxy must provide:

- **HTTPS**
- **A login**
- **The original `Host` header.** Caddy and Traefik keep it unless you tell them otherwise.

Then tell the viewer which name it goes by. It refuses names that it doesn't know, to stop other websites from reading your logs through your browser:

```bash
bug_trail start --allowed-host bugs.example
```

Leave `--host` alone. The proxy connects to `127.0.0.1`, so nobody can go around it.

The examples use the name `bugs.example` and the user `ann`. To make a password hash for either proxy, use `caddy hash-password` or `htpasswd -nB ann`.

## Caddy

In your `Caddyfile`:

```caddyfile
bugs.example {
    basic_auth {
        ann $2a$14$...
    }
    reverse_proxy 127.0.0.1:7890
}
```

Caddy gets a certificate by itself if the name is public. For a name that only exists on your network, add `tls internal`, and trust Caddy's root certificate on your devices.

## Traefik

In a dynamic configuration file:

```yaml
http:
  routers:
    bug-trail:
      rule: Host(`bugs.example`)
      service: bug-trail
      middlewares: [bug-trail-login]
      tls: {}
  middlewares:
    bug-trail-login:
      basicAuth:
        users: ["ann:$2y$05$..."]
  services:
    bug-trail:
      loadBalancer:
        servers: [{ url: "http://127.0.0.1:7890" }]
```

`tls: {}` uses Traefik's default certificate. In Docker Compose labels, write each `$` in the hash as `$$`.

**TLS passthrough doesn't work.** A `tcp` router with `passthrough: true` hands over encrypted traffic, which the viewer can't read, and can't ask for a login. Use an `http` router.

If Traefik or Caddy runs in a container, `127.0.0.1` is the container itself. Use `host.docker.internal` as the address, and start the viewer with a `--host` that the container can reach. Make sure your firewall keeps others out, since they could then go around the login.

## If it doesn't work

| You see | Cause |
|---|---|
| `Unknown host name` | Add the name from the address bar with `--allowed-host`. |
| `Refused: this request came from another site` when deleting logs | The proxy changes the `Host` header. Make it keep the original. |
| The log list doesn't refresh by itself | The proxy buffers responses. Turn that off for `/events`. |
