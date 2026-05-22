# SmartGarden Version v1.0.3

Kurz gesagt: Der Verlauf erklaert Bewaesserungen jetzt verstaendlicher und die Gartenkarte soll deutlich schneller reagieren.

## Was ist neu?

- Im Verlauf werden interne Techniktexte nicht mehr roh angezeigt, sondern in klare deutsche Saetze uebersetzt.
- Bei passenden Laeufen zeigt eine Wasserbilanz, welcher Anteil durch Wetter/Regen abgedeckt wurde und welcher Anteil durch Bewaesserung kam.
- Die Wetteranalyse nennt zusaetzlich den geschaetzten Bedarf, den wirksamen Regen und den verbleibenden Restbedarf.

## Was wurde verbessert?

- Texte wie "planned by scheduler" oder "zone profile adjusted duration" erscheinen nicht mehr in der Oberflaeche.
- Wenn die Laufzeit rechnerisch gleich bleibt, steht dort nun "bleibt bei 7 Minuten" statt "von 7 auf 7 Minuten".
- Zahlen in Millimetern werden im deutschen Format angezeigt, zum Beispiel "3,0 mm".
- Die Gartenkarte laedt den Bewaesserungsverlauf nicht mehr komplett, sondern nur noch die fuer den aktuellen Zustand wichtigen Laeufe.
- Datenbankabfragen fuer Kartenflaechen, Zeitplaene, letzte Laeufe und Wetterentscheidungen wurden beschleunigt.
- Das Gartenbild wird in der Oberflaeche nicht mehr unnoetig neu geladen, wenn sich nur Statusdaten aendern.
- Mehrere Kartenflaechen duerfen weiterhin zu demselben Bewaesserungsbereich gehoeren, zeigen aber nun konsistent denselben Bereichsstatus.
- Fachliche Bereichsdaten wie das Risikoprofil koennen auch ueber die Internet-Adresse gespeichert werden.
- Hardware-Ausgaenge bleiben dabei geschuetzt: GPIO-Chip und GPIO-Line werden beim Speichern aus der Ferne nicht veraendert.
- Nach dem Login ueber die Internet-Adresse darf die komplette App gesteuert werden, inklusive Bereichsverwaltung, Zeitplaenen und Gesamtbewaesserung.
- Das Remote-Gate blockiert weiterhin technische interne Seiten ausserhalb der App-API, zum Beispiel Hilfe-/Dokumentationspfade.

## Muss ich etwas tun?

- Nein. Nach dem naechsten Deployment gelten die erweiterten Remote-Rechte automatisch fuer eingeloggte Nutzer.
- Die bestehende Bewaesserungslogik bleibt unveraendert.
- Beim naechsten Deployment werden die neuen Datenbank-Indizes automatisch angelegt.
