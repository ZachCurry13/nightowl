# Reaching NightOwl without going through the internet at home ("split DNS")

**Try the built-in way first.** Since 0.41.0 NightOwl can take the short way at home by itself: Settings, Access, "At home, straight to the server" (Chrome 142 or newer). This page is for browsers that cannot do that, or when changes and settings should stay at home as well.

Goal: the same web address works everywhere. At home it goes straight to the NAS on the local network. Away from home it goes through Cloudflare, as it does now. No second address, no bar, and you stay signed in.

Placeholders used below: `nightowl.example.com` (the name you use through Cloudflare), `<NAS_IP>` (the NAS's local address), `<PORT>` (the port NightOwl listens on).

Status: **written from general knowledge of how these pieces work, not tried on a real network.** Menu names differ between versions of UniFi, TrueNAS and the proxy apps; treat them as pointers.

## How it works

1. Your router answers "where is `nightowl.example.com`?" with the NAS's local address, but only for devices on your network.
2. The browser then connects to the NAS on port 443 over https.
3. Something on the NAS must answer on 443 with a valid certificate for that name. NightOwl itself speaks plain http, so a small reverse proxy sits in front of it.

Away from home, nothing changes: the name resolves to Cloudflare and the tunnel carries the traffic.

## Step 1: local DNS record on the router

In the gateway's settings, find where local DNS records (sometimes "DNS policies" or "DNS records") are kept, and add an A record: `nightowl.example.com` -> `<NAS_IP>`.

Check from a computer at home:

```bash
getent hosts nightowl.example.com
```

It should print `<NAS_IP>`. From outside the house it should still print a Cloudflare address.

Things that can bypass the router's DNS, so the phone never sees the record:
- Android "Private DNS" set to a provider name (set it to Automatic or Off).
- "Secure DNS" or "DNS over HTTPS" in the phone's or computer's browser (set it to the system default).
- A network that hands out a different DNS server than the gateway.

## Step 2: https on the NAS with a certificate for that name

Run a reverse proxy on the NAS that listens on 443 and forwards to `http://<NAS_IP>:<PORT>`. Popular choices are Nginx Proxy Manager or Caddy (both exist as TrueNAS apps).

Get a certificate for `nightowl.example.com` from Let's Encrypt using the **DNS challenge** with your Cloudflare account. That way no port needs to be opened to the internet. The proxy asks for a Cloudflare API token limited to editing DNS for that one zone. Create it yourself in Cloudflare and paste it only into the proxy's own settings. Never put it in chat or in a repo.

Without a valid certificate the browser shows a warning at home, and the "stay signed in" and phone notifications features need a valid https address.

## Step 3: leave the Cloudflare tunnel alone

No change is needed there. Keep NightOwl's own port reachable only on your local network. Only the proxy (443) needs to be reachable.

## Step 4: test

- At home on Wi-Fi: open `https://nightowl.example.com`. It should load with no warning. A quick check that it is really local: turn the phone's Wi-Fi off and on and compare how fast the camera picture loads.
- Away from home (mobile data): it should still load through Cloudflare.
- Check you are still signed in after switching between the two.

## Things that can go wrong

- **The NAS or the proxy is down while you are home:** the name points at it and nothing loads, even though the tunnel might work. Turn off Wi-Fi to use mobile data as a fallback, or remove the local record.
- **The certificate expires:** the proxy renews it by itself; check it is set to.
- **The browser says `ERR_ECH_FALLBACK_CERTIFICATE_INVALID` at home:** Cloudflare also publishes a second kind of DNS record for the name (type HTTPS), which the router's A record does not replace, so the browser can expect Cloudflare's own certificate from the NAS. People report two ways out: switch off "Encrypted Client Hello" (ECH) for the domain in Cloudflare, or have the home DNS server answer nothing for HTTPS-type records of that name. Neither was tried here.
- **VLANs:** the phone's network must be allowed to reach the NAS on 443.
- **Video and sound:** at home this keeps the camera picture and Listen off Cloudflare. Away from home they still go through it; the terms of Cloudflare's normal plans do not allow video, and whether they allow Listen is not clear. "Live video at home" does not work this way: NightOwl sends video only to a phone that reaches it without anything in between, and a reverse proxy is something in between.

## Alternative: a VPN

A VPN back into your network (for example the router's own) makes the local address work from anywhere, so "At home, straight to the server" should find the server through it too (not tried). It is simpler to set up and does not need a certificate, but it needs the VPN turned on and the local address is plain http.

## If you go this way

Leave "At home, straight to the server" switched off: the usual address is then already the short way.
