# Changelog

## 2026.12.8

- Neuer Vorspann `ostern`: kurzes Geraschel vor dem Text

## 2026.12.7

- Die Vorschau meldet die Länge der Durchsage. Daran sieht man, ob eine Stimme den Tonfall (`style`) versehentlich mit vorliest.

## 2026.12.6

- Tonfall vorgeben (`style`), für Stimmen, die das können, zum Beispiel Google
- Vorspann `weihnachten` mit Glöckchen als Alternative zum Gong
- Ersatzstimme, falls die erste nicht antwortet (`fallback`)
- Vorschau: schreibt die fertige Durchsage als MP3 in den Medienordner, ohne dass die Kamera etwas abspielt

## 2026.12.5

- Neuer lautloser Selbsttest: prüft Sprachausgabe und Sprechkanal der Kamera, ohne dass etwas zu hören ist. Knopf „Selbsttest starten“, Ergebnis im Sensor „Selbsttest“.

## 2026.12.4

- Neuer Regler „Lautstärke“ für Gong und Texte. Die Einstellung der Kamera bleibt unverändert.

## 2026.12.3

- Spricht beliebige Texte über die Sprachausgabe von Home Assistant, auf Wunsch mit Gong davor
- Neue Entität „Durchsage“ für Automationen
- Einmal gesprochene Texte werden zwischengespeichert und starten beim nächsten Mal sofort

## 2026.12.2

- Neuer Knopf „Diagnose“: liest die Ton-Einstellungen der Kamera und probiert mehrere Arten, den Sprechkanal zu öffnen. Das Ergebnis steht im Protokoll.

## 2026.12.1

Erste Version zum Testen.

- Knopf „Gong“ spielt einen Dreiklang über den Lautsprecher der Kamera
- Sensor „Status“ zeigt, ob es geklappt hat oder woran es lag
- Nach einem Fehler 60 Sekunden Pause, damit sich die Kamera nicht sperrt
