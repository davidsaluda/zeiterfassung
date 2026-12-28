// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
package de.zeiterfassung.app;

import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

/**
 * Prüfung der OpenSSL-Bibliotheken im Prozess der App; nur im Emulator-Bau (-Pemulator). Aufruf am Rechner: pruef_emulator.py openssl-voll
 * (am instrument -w -e dienst http://127.0.0.1:Port de.zeiterfassung.app/.EmulatorMessung). Der Python-Teil holt Auftrag und schickt Ergebnis über den Dienst am Rechner.
 */
public class EmulatorMessung extends Instrumentation {
    private String dienst = "";

    /** Merkt die Adresse des Prüf-Dienstes am Rechner und startet den Lauf auf dem Faden der Instrumentation (nicht auf dem Hauptfaden). */
    @Override
    public void onCreate(Bundle argumente) {
        super.onCreate(argumente);
        dienst = argumente == null ? "" : argumente.getString("dienst", "");
        start();
    }

    /** Startet Python wie MainActivity, ruft emulator_pruefung.laufen und gibt die Kurzfassung als Ergebnis von „am instrument“ zurück. */
    @Override
    public void onStart() {
        super.onStart();
        String text;
        try {
            if (!Python.isStarted()) {
                Python.start(new AndroidPlatform(getTargetContext()));
            }
            text = Python.getInstance().getModule("emulator_pruefung").callAttr("laufen", dienst).toString();
        } catch (Throwable t) {
            text = "FEHLER " + t.getClass().getSimpleName() + ": " + t.getMessage();
        }
        Bundle ergebnis = new Bundle();
        ergebnis.putString(Instrumentation.REPORT_KEY_STREAMRESULT, text + "\n");
        finish(Activity.RESULT_OK, ergebnis);
    }
}
