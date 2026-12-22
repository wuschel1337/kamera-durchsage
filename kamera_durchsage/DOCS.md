# Kamera-Durchsage

Spielt einen Gong über den Lautsprecher einer EZVIZ-Kamera ab. Alles läuft im Heimnetz, die EZVIZ-Cloud wird nicht gebraucht.

## Einrichtung

1. IP-Adresse der Kamera eintragen.
2. Seriennummer (SN) und Prüfcode vom Aufkleber der Kamera eintragen. Wurde das Kamera-Passwort geändert, gilt das neue.
3. Speichern und das Add-on neu starten.

In Home Assistant erscheint unter MQTT das Gerät *Kamera-Durchsage* mit den Knöpfen *Gong* und *Diagnose* und dem Sensor *Status*.

## Status

| Anzeige | Bedeutung |
|---|---|
| Einrichtung fehlt | in der Konfiguration fehlt etwas, das Attribut nennt was |
| Bereit | eingerichtet, noch nichts abgespielt |
| Spielt ab | Gong läuft gerade |
| Abgespielt | die Kamera hat den Ton angenommen |
| Fehler | hat nicht geklappt, der Grund steht im Attribut und im Protokoll |
| Pause nach Fehler | nach einem Fehler wartet das Add-on 60 Sekunden |

## Wenn etwas nicht klappt

- **„start refused“:** Die Anmeldung hat geklappt, aber die Kamera öffnet den Sprechkanal nicht. Den Knopf *Diagnose* drücken und ins Protokoll schauen. Die Diagnose ändert nichts an der Kamera, dabei kann der Gong zu hören sein.
- **„Abgespielt“, aber nichts zu hören:** Lautstärke des Kamera-Lautsprechers in der EZVIZ-App hochstellen.
- **Anmeldung abgelehnt:** Seriennummer und Prüfcode prüfen. Nicht mehrmals hintereinander probieren, sonst sperrt sich die Kamera kurz.
- **Keine Verbindung:** Die Kamera muss auf Port 8000 erreichbar sein.
- **Format nicht unterstützt:** Dieses Kameramodell kann mit dem Add-on nicht sprechen.
