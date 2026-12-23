# Changelog

Format angelehnt an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionierung nach [SemVer](https://semver.org/lang/de/).

## [Unreleased]

- **Sicherheit:** Die App liefert über die Weboberfläche nur noch Dateien aus dem Frontend-Ordner aus. Vorher ließen sich ohne Anmeldung auch andere Dateien lesen, auf die der Dienst Zugriff hat, darunter Config und Datenbank. Betroffen sind alle Stände seit 0.1.0, bitte zeitnah aktualisieren. War der Server aus dem Internet erreichbar, danach `secret_key`, Terminal- und Import-Tokens sowie die Passwörter für SMTP, LDAP und WLAN erneuern. Die nginx-Vorlage für neue Installationen weist solche Anfragen zusätzlich ab.
- **Sicherheit:** Personal kann kein fremdes Konto mehr übernehmen. Benutzername und E-Mail eines fremden Kontos mit Web-Anmeldung ändert nur noch der Admin, und nur er versendet Zugangsdaten. Vorher konnte Personal die E-Mail eines Admins auf die eigene Adresse setzen und sich den Link zum Passwortsetzen schicken.
- **Sicherheit:** Die Sicherheitsrichtlinie je Rolle gilt jetzt auch für die Schnittstelle. Wer die vorgeschriebene Zwei-Faktor-Anmeldung oder den Passkey noch nicht eingerichtet hat, erreicht nur die Einrichtung. Vorher sperrte nur die Oberfläche.
- **Sicherheit:** Nach fünf falschen Zwei-Faktor-Codes ist die Anmeldung für das Konto 30 Minuten gesperrt. Der Zähler hängt am Konto und ließ sich vorher durch erneutes Anmelden zurücksetzen. Ein bei der Anmeldung benutzter Code gilt kein zweites Mal.
- **Sicherheit:** Das Update schreibt im Datenordner nicht mehr als root. Ein übernommener Dienst konnte sich darüber root-Rechte auf dem Server verschaffen.
- Mitarbeitende sehen unter „Mein Urlaub“ ihren Resturlaub und beantragen Urlaub mit Vorschau der Tage. Personal, Vorgesetzte und Admin genehmigen oder lehnen mit Grund ab, im Urlaubsplaner oder unter „Urlaubsanträge“. Offene Anträge stehen als Zahl im Menü. Genehmigter Urlaub wird eingetragen, ohne Wochenenden und Feiertage. Den eigenen Antrag kann nur ein Admin selbst entscheiden.
- Fehlt der Stichtag „Abrechnung ab“, sehen Admins einen Hinweis mit Link zum Eintragen. Mitarbeitende sehen bis dahin keinen Gesamtsaldo, auch nicht am Terminal, statt Minusstunden seit dem Eintritt. Ausgenommen sind Personen mit eigenem Startsaldo und Datum. Die Berechnung selbst ist unverändert.
- Die Prüfung zeigt ein vergessenes Gehen nur noch am Tag selbst und nennt den Folgetag, dessen Zeiten dadurch falsch sind. Das Gehen lässt sich dort direkt nachtragen.
- Eine Person hat die Reiter Zeiten, Konten und Stammdaten. Auf dem Handy stehen die Zeiten jetzt oben statt unter dem Formular.
- Arbeitszeitmodelle, Abteilungen und Feiertage stehen in den Einstellungen, ebenso Stichtag und Import in einem eigenen Bereich. Die alten Adressen leiten weiter.
- Menü auf dem Handy mit vier Punkten und „Mehr“ statt seitlichem Scrollen. Der Urlaubsplaner verdeckt es nicht mehr.
- Sollstunden eines Arbeitszeitmodells haben ein Feld je Wochentag.
- Einheitliche Farbe für Hauptknöpfe, bessere Kontraste (auch im dunklen Modus) und etwas größere kleine Schrift.
- Zwei Korrekturen für dieselbe Person innerhalb einer Sekunde schlagen nicht mehr fehl.
- Der Update-Bereich zeigt oben nur noch, ob etwas zu tun ist, und den passenden Knopf. Versionen, Zeiten und Quelle stehen unter Details. Nach einem Update bleibt kein altes Prüfergebnis mehr stehen, und die Seite lädt nach dem Neustart des Dienstes zuverlässig neu.
- Fehlt beim Anlegen einer Person die E-Mail-Adresse, obwohl „Zugangsdaten per E-Mail senden“ angehakt ist, fragt das Formular nach, statt das Feld als Pflicht zu markieren. Mit OK wird ohne Mail angelegt: mit Passwort für die Web-Anmeldung, ohne Passwort nur fürs Terminal. Rollen mit Web-Pflicht führen zum Passwortfeld.
- Update-Check und One-Button-Update in den Einstellungen (nur Admin, Quelle ist GitHub): Stand prüfen, per Knopf installieren — der Server sichert die Datenbank, holt den Code, baut neu und startet den Dienst. Manueller SSH-Weg bleibt als Ersatz. Funktioniert auf jedem Server mit Update-Unit, auch auf Dev-Servern ohne Produktions-Config. Liegt auf GitHub ein neuerer Commit, sagt der Vergleich das, statt den installierten Stand als neuer auszugeben.
- Deutlich schnellere Personalübersicht, Prüfung und Monatssalden: Stempel werden pro Zeitraum nur einmal sortiert, Urlaub/Krankheit direkt gezählt statt über Jahressummen, und die Personalübersicht lädt alle Personen mit gebündelten Abfragen (Messung bei 40 Personen: Monatssalden von 26 s auf 0,5 s, Personal von 0,8 s auf 0,3 s bei 59 statt 624 Abfragen, Monatsabschluss von 37 s auf 10 s). Die berechneten Werte sind unverändert.
- Die Überstundenkappung bucht nur noch die Korrektur auf die Grenze. Ein automatischer Vortrag in den Folgemonat entfällt; zurückholen geht über eine manuelle Buchung.
- Zeitausgleich und Schule lassen sich wie Urlaub und Krankheit eintragen. Zeitausgleich zieht die Sollzeit vom Zeitkonto ab, auch an einem zukünftigen Tag, und der Tag bleibt ohne Fehlerfarbe.
- Monatsjournale lassen sich aus den Journalen per E-Mail schicken, wenn die Person eine Adresse und den Haken „Monatsjournal per E-Mail“ hat. Der PDF-Knopf fragt, ob alle Journale oder nur die ohne E-Mail-Adresse geladen werden.
- Das Monatsjournal zeigt jede Stempelung als eigene Zeile mit Beginn und Ende. Der Hinweis Import steht dort nicht. Die drei Lohnarten stehen in der Zeile und als Summe, mit derselben Anrechnung wie die Auswertung. Das Blatt ist hochkant und eng gesetzt, Wochen- und Monatssumme sind hervorgehoben. Beim Urlaub heißt die Spalte geplant.
- Lohnarten zählen die Nachtfenster mit derselben Anrechnung wie die Tagesrechnung: Raster der ersten und letzten Buchung, Schichtkorridor und Pause. Gestempelte und feste Pausen bleiben an ihrer Uhrzeit. Die automatische Pause beginnt in der Mitte der Schicht, bei 22:00 bis 06:00 und 30 Minuten also um 02:00.
- Ein Arbeitszeitmodell kann die Pause ab Schwelle voll abziehen: schon bei genau dieser Arbeitszeit, auch wenn vorher Feierabend ist. Gestempelte Minuten zählen darauf an. Die bisherige Regel bleibt die Voreinstellung und kürzt nur das Fenster bis zum Gehen.
- Pausenschwellen lassen sich auf die Minute setzen, zum Beispiel 45 Minuten ab 9:45. Ein Arbeitszeitmodell kann stattdessen feste Pausenzeiten neben der Arbeitszeit verwenden, bei Schichten je Schicht. Ohne Schichtbeginn wählt die Pause, die in die Anwesenheit fällt, die Schicht, ohne Kommen und Gehen zu beschneiden. Die Voreinstellung bleibt die automatische Schwelle.
- Pro Person lässt sich das Zeitkonto vom Monatsabschluss ausnehmen. Der Abschluss speichert dann 0, der Folgemonat beginnt bei 0, und es entsteht keine Korrekturbuchung. Die Stunden des Monats bleiben in der Tagesrechnung.
- Neuer Urlaubsplaner für Personal und Admin: Gesamtansicht aller Abwesenheiten als Personen×Tage-Matrix mit Monats- und Jahresansicht, Filter wie in den Auswertungen, Urlaubskennzahlen pro Person und CSV-/PDF-Export.
- Im Urlaubsplaner lässt sich Urlaub per Klick eintragen und entfernen (Bearbeitungsmodus mit Knopf). Die Kontoprüfung läuft live; geht ein Konto ins Minus, warnt der Planner deutlich und bietet beim Speichern den Ausgleich im Urlaubskonto an.
- Automatische Pause ist bei neuen Personen eingeschaltet (30 Minuten ab 6:30 Stunden, 45 Minuten ab 9:45 Stunden).
- Suchfeld in Personal, Arbeitszeitmodellen, Abteilungen, Prüfung, Feiertagen und im Personenfilter der Auswertungen.
- README beschreibt das Update einer laufenden Installation: frischer Klon, Kopie nach `/opt/zeiterfassung`, dann `update.sh`. Config, Datenbank, nginx und Zertifikat bleiben.
- Während Listen und Auswertungen geladen werden, steht „Laden …“ statt einer leeren Ansicht.
- Administratoren können eine Person endgültig löschen. Stempel, Abwesenheiten und das Konto sind danach weg; die Oberfläche verlangt eine ausdrückliche Bestätigung.
- ESP32-Gehäuse Version 2 (parametrisierter Wandleser, OpenSCAD): Maße nach Prototyp V1 leicht korrigiert, ungetestet. Platz für Stiftleisten und Kabel, nicht für den produktiven Einsatz empfohlen.
- Abteilungen als Stammdaten: Zuordnung am Mitarbeitenden, Filter in Personal und Prüfung. In den Auswertungen lassen sich ganze Abteilungen im Personenfilter anhaken.
- Optionales Skript `deploy/install-dfcom.sh`: Datafox-DFCom-SDK von datafox.de laden und `libDFCom.so` lokal bauen. Die Bibliothek wird nicht mitgeliefert; HTTP-Stempeln bleibt der Standardweg.
- Optionales DFCom-Polling: der Server holt Buchungen per TCP vom MasterIV (Tabelle `Stempelung`: Kennzeichen 0 = Kommen, 1 = Gehen). Testbetrieb bestätigt Datensätze nicht. Im Normalbetrieb wird die Liste PERSONAL geschrieben (Name, Zeitkonto, genommene Urlaubstage), nur wenn sich der Inhalt geändert hat.
- Eigenes ESP32-Terminal (SH1106, Joy-IT RC522 oder Grove NFC PN532): JSON-API `POST /api/terminals/esp/punch`, Displaytexte in den Einstellungen, Firmware unter `firmware/esp32-terminal/`. Bucht nur online. PN532 per Seeed-HSU (Arduino-Branch, Pins im Konstruktor).

## [0.1.0] - 2026-09-06

Erste öffentliche Version von **Opentakt Zeit**.

- Stempeln in der PWA (Kommen, Pause, Gehen), inkl. Offline-Warteschlange
- Personal, Arbeitsmodelle, Feiertage, Plausibilität, Korrekturen
- Einladungen und Passwort-Reset per E-Mail, SMTP in den Admin-Einstellungen
- Rollen: Personal verwaltet Stammdaten und Zeiten; nur Administratoren ändern Rollen, Konten, Passwörter und Systemeinstellungen
- Datafox MasterIV über HTTP, optional LDAP
- Debian-Deploy (systemd, nginx, SQLite-Backups)
- AGPL-3.0-or-later
