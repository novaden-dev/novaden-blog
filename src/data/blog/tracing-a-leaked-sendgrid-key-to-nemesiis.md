---
author: Kayra
pubDatetime: 2026-12-18T00:00:00Z
title: "Tracing a Leaked SendGrid Key Back to NemesIIS (CVE-2026-142748)"
slug: tracing-a-leaked-sendgrid-key-to-nemesiis
featured: false
draft: false
tags: ["windows", "web", "credentials"]
category: journal
format: writeup
description: "How a compromised SendGrid API key used in a phishing blast led past Linux containers and GitHub to an unpatched Classic ASP.NET site on Windows Server 2022 exploited through CVE-2026-142748 (NemesIIS)."
---

A SendGrid account got disabled after an unauthorized party used one of its API keys to send tens of thousands of phishing emails from `contact@acme-corp.com` (domain names, hostnames, IPs, and key IDs in this write-up are redacted; `acme-corp.com` is a placeholder for the real domain. Incident dates and times are also shifted, but the intervals between events are unchanged). Revoking the key stopped the immediate sending, and Twilio SendGrid required a Root Cause Analysis (RCA) before reactivating the account.

## What SendGrid's logs showed

I created a temporary read-only SendGrid API key with `messages.read` and `access_settings.activity.read` (and `mail.send` disabled) to pull evidence before SendGrid's retention window expired.

SendGrid's Email Activity API (`GET /v3/messages`) caps every query at 1,000 rows and filters by `last_event_time` rather than submission time. Walking backwards in time with overlapping time windows confirmed tens of thousands of distinct phishing messages (mostly `not_delivered` once throttling and suspension kicked in, with thousands `delivered` before that) and a large cluster of undelivered messages that all share the same two-second `last_event_time`. That cluster is the messages still queued for retry when the account was suspended, which SendGrid dropped all at once.

List responses omit `originating_ip`, so I sampled individual message records (`GET /v3/messages/{msg_id}`). Those confirmed submissions from rotating European residential IPs starting on the evening of December 12:

```json
{
  "from_email": "contact@acme-corp.com",
  "to_email": "<redacted-recipient>",
  "subject": "<FirstName>, votre abonnement se renouvelle dans 2 jours",
  "status": "delivered",
  "api_key_id": "<revoked-key-id>",
  "originating_ip": "<european-residential-ip>",
  "outbound_ip_type": "shared",
  "events": [
    { "event_name": "processed", "processed": "2026-12-12T20:51:30Z" },
    { "event_name": "delivered", "processed": "2026-12-12T20:51:33Z" }
  ]
}
```

One targeted query for activity before the main blast turned up an earlier event:

```text
api_key_id="<revoked-key-id>" AND last_event_time < TIMESTAMP "2026-12-12T20:00:00Z"
```

That returned a single message sent about 3.5 hours before the phishing campaign from `noreply@acme-corp.com` with a random gibberish subject:

```text
from_email: noreply@acme-corp.com | status: delivered | subject: "Jebfkzosozozien dkbgerpfpfz sndbeozosqeir"
originating_ip: <attacker-ip> | processed: 2026-12-12T17:24:18Z | delivered: 2026-12-12T17:24:19Z
```

The attacker probably sent this message to check that the key worked before starting the campaign.

SendGrid's Account Access History (`GET /v3/access_settings/activity`) hard-caps at 20 IP and authentication-method pairs, has no pagination, and omits `api_key_id`. Those 20 records confirmed that recent Web and Basic Auth logins belonged to the account owner. They also showed a short burst of European API-key IPs during the campaign, one of which shared a `/24` network prefix with a confirmed phishing source IP.

## Ruling out the company's Linux servers and GitHub

With no sign that anyone had logged into the SendGrid account itself, I checked where the key could have leaked from the company's own systems.

1. **Linux and Docker hosts**: scanning over a hundred environment files returned zero matches for the revoked key ID. Querying 30 days of centralized Docker and reverse-proxy logs (tens of millions of lines) returned zero hits for the key ID or any known attacker IP.
2. **Public and private GitHub**: searching public GitHub returned zero matches for the revoked key ID. Searching private GitHub repositories also returned zero matches for the leaked key (it did turn up a different, older hardcoded SendGrid key in several private repositories, which was cleaned up separately).

## Tracing the key to a legacy repository and server

The gap in the repository sweep was a separate Azure DevOps organization holding older services. Searching there found the exact revoked key ID hardcoded in plaintext inside `appsettings.json` of a legacy `.NET` API.

```json
"SendGrid": {
  "KeyID": "<revoked-key-id>",
  "ApiKey": "SG.<revoked-key-id>.<redacted>",
  "FromEmail": "admin@acme-corp.com"
}
```

The repository was private, so finding the file only narrowed down which application owned the key. Cross-referencing DNS `A` records for `acme-corp.com` against the legacy database hosts referenced in `appsettings.json` pointed to older Windows Server / IIS hosts.

On one of those Windows Server 2022 machines (`LEGACY-WIN-01`), searching `appsettings*.json` across disk confirmed the exact file sat in an IIS site folder (`C:\inetpub\wwwroot\InternalApi\appsettings.json`) and as a stray copy on a user's Desktop. Requesting `/appsettings.json` from the API site returned `404`, so the file was not being served directly over HTTP.

## Finding NemesIIS (CVE-2026-142748) in the IIS logs

Searching `C:\inetpub\logs\LogFiles` on `LEGACY-WIN-01` for `.aspx` and attacker indicators initially filled up with Censys `404` probes, followed by a burst of requests with VB.NET code in the URL path against the `.NET Core` API site on December 12:

```text
2026-12-12 03:20:11 198.51.100.42 GET /:”,1) #If+P=0 End+Sub Shared+Sub+New 'fwdrwq Dim+r=HttpContext.Current.Response:r.Write(“NEMESIIS-R”):r.Write(“CE:”):r.Write(System.Environment.MachineName):r.Flush:r.End End+Sub Sub+R(__ctrl) #Const+P=1 #EndIf '/.../.../.../.../.../.../.../.../Windows/WinSxS/x86_netfx4-aspnet_webadmin_.../default.aspx/?\..\..\..\..\... 8081 - <scanner-ip> - - 500 0 0 215
```

Every one of those requests returned HTTP `500`. That made sense once I checked the runtime: that site runs on .NET Core, and this exploit targets Classic ASP.NET on .NET Framework.

The same Windows server, however, hosted another IIS site running Classic ASP.NET on .NET Framework. Filtering that site's logs for `WinSxS`, `Shared+Sub`, and `Process.Start` surfaced two findings:

1. Proof-of-concept scans returning `200 0 64 2544` (HTTP `200` with a `time-taken` of 2,544 ms, consistent with on-the-fly compilation), showing that the Classic ASP.NET site was actively compiling and executing injected VB.NET code:

```text
2026-12-14 08:37:48 198.51.100.42 GET /TyVsVCTX:”,1) #If+P=0 End+Sub Shared+Sub+New Dim+r=HttpContext.Current.Response r.Headers(“X-Nemesiis”)=“24d0e482” r.Flush r.End End+Sub Sub+R(__ctrl) #Const+P=1 #EndIf '/.../.../.../.../.../.../.../.../Windows/WinSxS/x86_netfx4-aspnet_webadmin_b03f5f7f11d50a3a_4.0.15744.161_none_e43af07bbe6f8f08/default.aspx/?\..\..\..\..\..\..\..\..\..\..\..\..\..\.. x 5000 - <scanner-ip> Mozilla/5.0+(compatible;+NemesIIS-PoC) - 200 0 64 2544
```

2. A live command-execution request on **December 10 at 22:35:45 UTC**, roughly 42 hours before the SendGrid key-validation email:

```text
2026-12-10 22:35:45 198.51.100.42 GET /:”,1) #If+P=0 End+Sub Shared+Sub+New Diagnostics.Process.Start(New+Diagnostics.ProcessStartInfo(“cmd”,HttpContext... 5000 - <attacker-ip> ...
```

This is **CVE-2026-142748 (NemesIIS)**, an unauthenticated remote code execution vulnerability in Classic ASP.NET (`System.Web.dll` on .NET Framework 3.5 and 4.6.2 through 4.8.1 running under IIS). Attackers combine deep path traversal into built-in `WinSxS` `aspnet_webadmin` `.aspx` files with injected VB.NET compilation syntax in the URL path so IIS compiles and runs arbitrary code inside the worker process (`w3wp.exe`).

Because the Classic ASP.NET site and the `.NET Core` API shared the same Windows host, remote code execution on the Classic ASP.NET site let the attacker read `C:\inetpub\wwwroot\InternalApi\appsettings.json` directly off disk and extract the SendGrid key (along with any other plaintext credentials stored in that file).

## How NemesIIS (CVE-2026-142748) works and how Microsoft fixed it

![How CVE-2026-142748 turns a URL path into server-side code execution and where KB5139776 blocks it](/images/tracing-a-leaked-sendgrid-key-to-nemesiis/nemesiis-rce-chain.svg)

### Why the vulnerability existed

Unlike modern `.NET Core` apps that are compiled before deployment, Classic ASP.NET compiles `.aspx` pages on the fly when they are requested. To show accurate file names in error messages, ASP.NET writes the requested file's path into the top of the generated Visual Basic source file:

```vb
#ExternalSource("C:\inetpub\wwwroot\site\page.aspx", 1)
```

NemesIIS abuses two gaps in that process:

1. **Path traversal to a built-in Windows page**: a path-handling bug in Classic ASP.NET let `/.../` traversal sequences escape the website folder and point to a built-in `.aspx` file that ships on Windows Server (under `C:\Windows\WinSxS`), while still keeping attacker-controlled text in the URL path. Because that built-in file does not specify a language, ASP.NET compiles it as Visual Basic by default.
2. **Breaking out of the quotes with Unicode**: ASP.NET pasted the file path straight inside `#ExternalSource("...", 1)` without sanitizing it. Windows normally blocks regular quotes (`"`) and newlines in paths, which would stop a basic injection. The Visual Basic compiler, however, also accepts Unicode curly quotes (`”`) as string endings and special Unicode characters as line breaks. Putting those characters in the URL lets an attacker close the quote early, start a new line, and inject Visual Basic code that IIS immediately compiles and runs inside `w3wp.exe`.

Modern `.NET Core` apps are not affected because they do not compile `.aspx` pages on the fly from incoming URLs. That is why the `.NET Core` site on port `8081` returned HTTP `500` while the Classic ASP.NET site on port `5000` compiled and ran the payload.

### How Microsoft fixed it

Microsoft patched CVE-2026-142748 in the December 8, 2026 .NET Framework security updates (`KB5139776` on Windows Server 2022) in two places:

- **Sanitizing paths before code generation**: `.NET` now rejects regular quotes, Unicode curly quotes, and Unicode line breaks before writing a file path into generated source code, so a path can no longer break out of quotes.
- **Stricter path validation**: Classic ASP.NET rejects `/.../` traversal paths before a request can escape the website folder.

Because IIS keeps the old `.NET` libraries loaded in memory, a full server reboot is required after installing the update.

## Reconstructed timeline

| UTC window | Event |
|---|---|
| `2026-12-10 22:35 UTC` | Attacker exploits `CVE-2026-142748` on the Classic ASP.NET IIS site to run `cmd.exe` on `LEGACY-WIN-01`. |
| `2026-12-12 17:24 UTC` | Key-validation test email sent via SendGrid from `noreply@acme-corp.com` with a gibberish subject. |
| `2026-12-12 20:49 UTC` | Bulk phishing campaign starts from `contact@acme-corp.com` using the stolen key. |
| `2026-12-13 20:36 UTC` | Remaining queued undelivered messages clear following account suspension. |
| `2026-12-14 08:37 UTC` | Automated NemesIIS PoC scan returns HTTP `200` (`2,544 ms`) against the Classic ASP.NET site on port `5000`. |
| `2026-12-15` | Notification reviewed, key revoked, root cause traced to `LEGACY-WIN-01`, `KB5139776` installed, RCA submitted. |

## Containment and patching

The fix for `CVE-2026-142748` requires no application code changes. It is a Windows / .NET Framework security update (`KB5139776`, December 2026 Cumulative Update for .NET Framework 3.5, 4.8, and 4.8.1 on Windows Server 2022) followed by a full server reboot so IIS reloads the patched `System.Web.dll`.

On the affected Windows host, stopping the vulnerable Classic ASP.NET site, auditing IIS directories, `C:\Windows\TEMP`, `Temporary ASP.NET Files`, and Scheduled Tasks for persistence, installing `KB5139776` and pending OS updates, and rebooting closed the RCE path. Every other legacy Windows/IIS host running Classic ASP.NET was patched.

Because code execution in `w3wp.exe` gave the attacker read access to the filesystem, the other credentials stored in `appsettings.json` (database passwords and third-party API tokens) and the ASP.NET `machineKey` values were rotated alongside the SendGrid key.

### Lessons learned

- **One unpatched legacy site compromises co-hosted modern apps**: the `.NET Core` API itself was not vulnerable to `CVE-2026-142748` and did not expose `appsettings.json` over HTTP, yet sharing a Windows host with an unpatched Classic ASP.NET site gave an attacker read access to its plaintext configuration on disk.
- **No hard spending cap on a SendGrid main account**: SendGrid Usage Limit Alerts only send a warning email and do not stop sending or overage charges. Hard monthly credit caps exist only on SendGrid Subusers (available on Pro plans and higher).
- **SendGrid IP Access Management blocks the web UI too**: turning on an IP allowlist restricts both API requests and dashboard logins. If admins log in from dynamic ISP connections, enabling it without a static VPN or bastion IP in the allowlist will lock them out of the dashboard.
- **Per-service least-privilege keys and runtime secrets**: moving API keys out of `appsettings.json` into runtime secret injection and scoping each service's SendGrid key strictly to `Mail Send` reduces both how keys leak and what an attacker can do with one.

## A free patch, days too late

This was a small-to-medium company without a dedicated security team or anyone whose job was keeping servers patched. The fix for `CVE-2026-142748` was a free .NET Framework update released days before their server was exploited, and nobody applied it to an old Windows host in time.

It feels like a critical bug at this level shows up every week now, and public proof-of-concept code and AI-assisted exploitation keep shrinking the time between a patch release and mass scanning. Companies like this one usually find out the way this one did: from a suspension email, after the attacker has already used what they took.
