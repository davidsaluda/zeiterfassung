// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
package de.zeiterfassung.app;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/**
 * „In Kalender übernehmen“: gibt genau eine Datei (kalender.ics im Cache der App) zum Lesen an die Kalender-App weiter.
 * Nicht exportiert: Andere Apps sehen die Datei nur mit der einmaligen Leseerlaubnis aus dem Intent. Ohne androidx (keine Zusatzbibliothek).
 */
public class Kalender extends ContentProvider {
    static final String DATEI = "kalender.ics";

    /** Adresse der Kalenderdatei für den Intent. */
    static Uri adresse(android.content.Context c) {
        return Uri.parse("content://" + c.getPackageName() + ".kalender/" + DATEI);
    }

    /** Die Kalenderdatei im Cache der App. */
    private File datei() {
        return new File(getContext().getCacheDir(), DATEI);
    }

    /** Nichts vorzubereiten. */
    @Override
    public boolean onCreate() {
        return true;
    }

    /** Gibt nur kalender.ics und nur zum Lesen frei, alles andere wird abgelehnt. */
    @Override
    public ParcelFileDescriptor openFile(Uri uri, String modus) throws FileNotFoundException {
        if (!DATEI.equals(uri.getLastPathSegment()) || !"r".equals(modus)) {
            throw new FileNotFoundException();
        }
        return ParcelFileDescriptor.open(datei(), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    /** Liefert Anzeigename und Größe der Kalenderdatei. */
    @Override
    public Cursor query(Uri uri, String[] spalten, String auswahl, String[] werte, String sortierung) {
        MatrixCursor c = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        if (DATEI.equals(uri.getLastPathSegment())) {
            c.addRow(new Object[]{"zeiterfassung.ics", datei().length()});
        }
        return c;
    }

    /** Inhaltsart: Kalenderdatei. */
    @Override
    public String getType(Uri uri) {
        return "text/calendar";
    }

    /** Nicht erlaubt: Von außen wird nichts angelegt. */
    @Override
    public Uri insert(Uri uri, ContentValues werte) {
        throw new UnsupportedOperationException();
    }

    /** Ohne Wirkung: Von außen wird nichts gelöscht. */
    @Override
    public int delete(Uri uri, String auswahl, String[] werte) {
        return 0;
    }

    /** Ohne Wirkung: Von außen wird nichts geändert. */
    @Override
    public int update(Uri uri, ContentValues werte, String auswahl, String[] auswahlWerte) {
        return 0;
    }
}
