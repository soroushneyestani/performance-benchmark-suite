# LinkedIn-Beitrag

Was passiert, wenn der angebotene Laststrom steigt, der erzielte Durchsatz aber kaum zunimmt?

Mit der Performance Benchmark Suite habe ich ein lokales Labor für diese Frage gebaut. Grafana k6 sendet echte HTTP-Anfragen an einen synthetischen Go-Dienst. Drei begrenzte Profile decken konstante Last, stufenweise Belastung mit Erholung und einen kurzen Dauertest ab.

Die Berichte enthalten p50, p95 und p99 der HTTP-Dauer, Durchsatz, Fehler und verworfene Iterationen. CPU und Speicher werden für Lastgenerator und Ziel getrennt erfasst. Ein bewusst unerwarteter HTTP 503 prüft, ob die definierte Fehlerschwelle den Lauf fehlschlagen lässt.

Für die Auswertung vergleiche ich die angebotene Last mit den tatsächlich ausgeführten Anfragen und prüfe die Auslastung beider Komponenten. Wiederholungsläufe zeigen, wie stark Messwerte unter den erfassten Bedingungen schwanken. Die kurze Soak-Messung demonstriert die Trendanalyse im Labor.

#PerformanceEngineering #GrafanaK6 #GoLang #SoftwareEngineering #Observability
