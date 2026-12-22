# Kamera-Durchsage für Home Assistant

[![Home Assistant Add-on](https://img.shields.io/badge/Home%20Assistant-Add--on-41BDF5.svg)](https://www.home-assistant.io/addons/)
[![Version](https://img.shields.io/github/v/release/wuschel1337/kamera-durchsage?label=Version)](https://github.com/wuschel1337/kamera-durchsage/releases)
[![CI](https://github.com/wuschel1337/kamera-durchsage/actions/workflows/ci.yml/badge.svg)](https://github.com/wuschel1337/kamera-durchsage/actions/workflows/ci.yml)
[![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-green.svg)](LICENSE)

Add-on für Home Assistant: Spielt einen Gong oder einen gesprochenen Text über den eingebauten Lautsprecher einer EZVIZ-Kamera ab. Lokal im Heimnetz, ohne EZVIZ-Cloud.

> Frühe Testversion. Ob ein Kameramodell mitmacht, zeigt erst der Versuch.

## Funktionen

- Knopf *Gong* in Home Assistant, auch für Automationen
- Spricht beliebige Texte mit der Sprachausgabe von Home Assistant
- Regler für die Lautstärke
- Sensor *Status* mit Ergebnis oder Fehlergrund
- Ändert nichts an der Kamera und hört nicht mit

## Voraussetzungen

- Home Assistant OS oder Home Assistant Supervised
- Mosquitto-Add-on und die MQTT-Integration
- Eine EZVIZ-Kamera mit Lautsprecher, die im Heimnetz auf Port 8000 erreichbar ist
- Seriennummer und Prüfcode vom Aufkleber der Kamera
- Für gesprochene Texte eine Sprachausgabe in Home Assistant, zum Beispiel Home Assistant Cloud oder Piper

## Installation

[![Add-on-Repository hinzufügen](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fwuschel1337%2Fkamera-durchsage)

1. Auf den Button klicken oder in Home Assistant *Einstellungen → Add-ons → Add-on Store → ⋮ → Repositories* öffnen und `https://github.com/wuschel1337/kamera-durchsage` hinzufügen.
2. *Kamera-Durchsage* installieren. Das dauert ein paar Minuten, weil Home Assistant das Add-on selbst baut.
3. Konfiguration ausfüllen und das Add-on starten.

## Einrichtung

| Option | Bedeutung |
|---|---|
| IP-Adresse der Kamera | am besten im Router fest vergeben |
| Seriennummer | SN auf dem Aufkleber, 9 Zeichen |
| Prüfcode | Code auf dem Aufkleber oder das geänderte Kamera-Passwort |
| Port | leer lassen, Standard ist 8000 |
| Sprachausgabe, Sprache, Stimme | leer lassen für den Standard |

## Probleme

Der Sensor *Status* und das Protokoll des Add-ons nennen den Grund. Was dann hilft, steht in der [Dokumentation](kamera_durchsage/DOCS.md).

## Hinweise

Privates Projekt ohne Verbindung zu EZVIZ. Der Ton geht unverschlüsselt durchs Heimnetz.

Verwendet [pyEzvizApi](https://github.com/RenierM26/pyEzvizApi) (Apache-2.0). Der Code dieses Repositories steht unter MIT.
