# Security Policy / Sicherheitsrichtlinie

> **Response times:** This is a small open-source project. All response times named in this repository are goals, not commitments.
>
> **Antwortzeiten:** Dies ist ein kleines Open-Source-Projekt. Alle in diesem Repository genannten Antwortzeiten sind Ziele, keine Zusagen.

[English](#english) | [Deutsch](#deutsch)

---

<a id="english"></a>
## English

### Supported Versions

The following versions of `201miles-chat` currently receive security and integrity updates:

| Version | Supported | Status |
| :--- | :---: | :--- |
| `0.3.x` | :white_check_mark: Yes | Active Staging / Sovereign Core Candidate |
| `< 0.3` | :x: No | Unsupported Legacy Prototype |

### Reporting a Vulnerability

We treat all security vulnerabilities, sandbox escapes, SSRF attempts, and tool runaway risks with the highest priority. If you discover a vulnerability or security flaw, please report it through one of the following channels:

1. **Preferred Method (GitHub Security Advisory):**
   Submit a private security advisory report directly via GitHub:
   [Report a Vulnerability](https://github.com/open201miles/201miles-chat/security/advisories/new)

2. **Direct Contact via Email:**
   If GitHub Advisories is unavailable, please email our security team with full reproduction details, affected version, and impact assessment:
   - Primary Maintainer: `kontakt@lukas-geiger-ai.de`

<a id="response-sla--disclosure-timeline"></a>
### Response Targets & Disclosure Timeline

These are targets, not guarantees.

- **Initial Acknowledgment:** Target: within **48 hours** of receiving your report.
- **Triage & Status Assessment:** Target: within **5 business days**, with an initial risk assessment and remediation plan.
- **Coordinated Disclosure:** Security patches are validated locally across operating systems and pushed via coordinated releases. We strictly adhere to responsible, coordinated disclosure practices.

### Core Security & Governance Invariants

- **100% Local-First & Sovereign Runtime:** The library runs entirely in-process without unsolicited telemetry, third-party analytics, or hidden egress channels.
- **Non-Elevation User-Mode:** The runtime functions exclusively under unprivileged user accounts. Elevation to root or administrative permissions is strictly prohibited.
- **Dual-Mode Policy Isolation:** Safe mode exposes shell-free file readers, bounded public HTTP fetching, and a strictly allowlisted set of read-only executables. Full mode is an explicit opt-in policy for trusted environments.
- **Fail-Closed Mode Resolution:** All mode arguments are strictly validated through `as_mode()`. Any unknown or unparseable mode value raises a fatal error immediately rather than defaulting to permissive privileges.
- **SSRF & Address Restrictions:** `web_fetch` validates destinations on both initial requests and every redirect, strictly blocking loopback, private RFC-1918, link-local, and credential-embedded URLs.
- **Concurrency-Safe SQLite Storage:** `SQLiteChatStore` employs WAL (Write-Ahead Logging) mode with per-operation connection lifecycles, preventing database lock contention across concurrent chat threads.
- **Bounded Tool Loop:** Anti-runaway safeguards enforce a maximum of 16 tools per single model turn and a bounded number of autonomous tool rounds per execution.

---

<a id="deutsch"></a>
## Deutsch

### Unterstützte Versionen

Die folgenden Versionen von `201miles-chat` erhalten aktiv Sicherheits- und Integritäts-Patches:

| Version | Unterstützt | Status |
| :--- | :---: | :--- |
| `0.3.x` | :white_check_mark: Ja | Aktive Staging-Linie / Sovereign Core Kandidat |
| `< 0.3` | :x: Nein | Nicht mehr unterstützt (Legacy-Prototyp) |

### Meldung von Sicherheitslücken

Wir nehmen Sicherheits- und Governance-Meldungen sehr ernst. Sollten Sie eine Sicherheitslücke, eine Umgehung des Safe-Modes, ein SSRF-Risiko oder Endlosschleifen bei Tool-Aufrufen entdecken, bitten wir um folgende Vorgehensweise:

1. **Bevorzugter Weg (GitHub Security Advisory):**
   Erstellen Sie einen vertraulichen Bericht über GitHub Security Advisories:
   [Sicherheitslücke privat melden](https://github.com/open201miles/201miles-chat/security/advisories/new)

2. **Direkter E-Mail-Kontakt:**
   Falls GitHub Advisories nicht genutzt werden kann, wenden Sie sich bitte per E-Mail an unser Team mit Reproduktionsschritten und Versionsangabe:
   - Primärer Kontakt: `kontakt@lukas-geiger-ai.de`

<a id="reaktionsfristen-sla--disclosure-prozess"></a>
### Reaktionsziele & Disclosure-Prozess

Dies sind Ziele, keine Zusagen.

- **Erste Eingangsbestätigung:** Ziel: innerhalb von **48 Stunden**.
- **Triage & Bewertungs-Update:** Ziel: innerhalb von **5 Werktagen**, mit konkreter Risikoanalyse.
- **Koordinierte Behebung:** Sicherheits-Fixes werden lokal auf mehreren Plattformen verifiziert und über koordinierte Releases publiziert.

### Zentrale Sicherheits- & Governance-Invarianten

- **100% Local-First & Souveräne Laufzeit:** Die Bibliothek arbeitet vollständig in-process ohne Telemetrie, Drittanbieter-Tracker oder verborgene Datenabflüsse.
- **Unprivilegierter User-Mode (Non-Elevation):** Der Betrieb erfolgt ausnahmslos mit normalen Benutzerrechten ohne Admin- oder Root-Berechtigungen.
- **Duale Richtlinien-Isolation:** Der Safe-Mode stellt shell-freie Dateileser, begrenzte HTTP-Abrufe und eine Positivliste unveränderlicher Systembefehle bereit. Der Full-Mode bleibt eine explizite Vertrauensentscheidung.
- **Fail-Closed Modus-Validierung:** Sämtliche Modus-Parameter werden durch `as_mode()` strikt geprüft. Unbekannte Werte lösen sofort Ausnahmen aus anstatt stillschweigend permissive Rechte einzuräumen.
- **SSRF- & Netzwerkschutz:** `web_fetch` blockiert private IP-Adressbereiche, Loopback-Schnittstellen, Link-Local-Adressen und eingebettete Zugangsdaten sowohl beim Erstaufruf als auch bei jeder HTTP-Weiterleitung.
- **Nebenläufigkeitssicherer SQLite-Speicher:** `SQLiteChatStore` nutzt WAL-Modus und kurzlebige Verbindungen je Operation, wodurch Sperrkonflikte bei parallelen Chat-Sitzungen ausgeschlossen werden.
- **Begrenzte Tool-Schleife:** Anti-Runaway-Wächter begrenzen Tool-Aufrufe auf maximal 16 Werkzeuge pro Modell-Turn und erzwingen ein konfigurierbares Rundenmaximum.
