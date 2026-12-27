# Kamera-Durchsage

Spielt einen Gong oder einen gesprochenen Text über den Lautsprecher einer EZVIZ-Kamera ab. Die Kamera wird im Heimnetz angesprochen, die EZVIZ-Cloud wird nicht gebraucht.

## Einrichtung

1. IP-Adresse der Kamera eintragen.
2. Seriennummer (SN) und Prüfcode vom Aufkleber der Kamera eintragen. Wurde das Kamera-Passwort geändert, gilt das neue.
3. Speichern und das Add-on neu starten.

In Home Assistant erscheint unter MQTT das Gerät *Kamera-Durchsage* mit den Knöpfen *Gong*, *Diagnose* und *Selbsttest starten*, der Entität *Durchsage*, dem Regler *Lautstärke* und den Sensoren *Status* und *Selbsttest*. Der Selbsttest geht den ganzen Weg einer Durchsage, aber lautlos.

## Text sprechen

Dafür muss in Home Assistant eine Sprachausgabe eingerichtet sein, zum Beispiel Home Assistant Cloud oder Piper. In Automationen:

```yaml
action: notify.send_message
target:
  entity_id: notify.kamera_durchsage_durchsage
data:
  message: Bitte einen Moment Geduld.
```

Mit anderer Stimme oder Gong davor geht es direkt über MQTT:

```yaml
action: mqtt.publish
data:
  topic: kamera_durchsage/command
  payload: '{"text": "Bitte einen Moment Geduld.", "voice": "KatjaNeural", "language": "de-DE", "gong": true}'
```

Weitere Angaben für MQTT, alle freiwillig:

| Feld | Wirkung |
|---|---|
| `engine` | andere Sprachausgabe, zum Beispiel `tts.google_ai_tts` |
| `style` | Tonfall in Worten, zum Beispiel „Sprich fröhlich:“. Klappt nur mit Stimmen, die Anweisungen verstehen. Andere lesen sie mit vor. |
| `intro` | `gong`, `weihnachten` (Glöckchen) oder `ostern` (Geraschel) vor dem Text |
| `fallback` | Ersatzstimme mit `engine`, `voice` und `language`, falls die erste nicht antwortet |
| `preview` | Name einer Vorschau. Statt zu sprechen, liegt die Durchsage danach als MP3 unter `/media/kamera_durchsage/`. |

Ein Text darf 300 Zeichen lang sein. Beim ersten Mal dauert es ein paar Sekunden, danach liegt der Ton im Zwischenspeicher.

## Lautstärke

Der Regler *Lautstärke* gilt für Gong und Texte und bleibt nach einem Neustart erhalten. Er macht den Ton leiser, bevor er zur Kamera geht. 100 % ist die Lautstärke, die in der EZVIZ-App für den Kamera-Lautsprecher eingestellt ist.

## Status

| Anzeige | Bedeutung |
|---|---|
| Einrichtung fehlt | in der Konfiguration fehlt etwas, das Attribut nennt was |
| Bereit | eingerichtet, noch nichts abgespielt |
| Bereitet vor | der Text wird in Sprache umgewandelt |
| Spielt ab | Gong oder Text läuft gerade |
| Abgespielt | die Kamera hat den Ton angenommen |
| Fehler | hat nicht geklappt, der Grund steht im Attribut und im Protokoll |
| Pause nach Fehler | nach einem Fehler wartet das Add-on 60 Sekunden |

## Wenn etwas nicht klappt

- **„start refused (status 33)“:** Der Sprechkanal ist belegt oder gesperrt. Häufig hält ihn ein anderes Programm, das den RTSP-Stream der Kamera öffnet. Bei go2rtc oder Frigate hilft `#backchannel=0` am Ende der Stream-Adresse. Auch die EZVIZ-App schließen.
- **Weiter „start refused“:** Den Knopf *Diagnose* drücken und ins Protokoll schauen. Die Diagnose ändert nichts an der Kamera, dabei kann der Gong zu hören sein.
- **„Abgespielt“, aber nichts zu hören:** Lautstärke des Kamera-Lautsprechers in der EZVIZ-App hochstellen.
- **Anmeldung abgelehnt:** Seriennummer und Prüfcode prüfen. Nicht mehrmals hintereinander probieren, sonst sperrt sich die Kamera kurz.
- **Keine Verbindung:** Die Kamera muss auf Port 8000 erreichbar sein.
- **Format nicht unterstützt:** Dieses Kameramodell kann mit dem Add-on nicht sprechen.
