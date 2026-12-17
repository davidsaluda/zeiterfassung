// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
package de.zeiterfassung.app;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.view.View;
import android.widget.RemoteViews;

import java.text.SimpleDateFormat;
import java.util.Arrays;
import java.util.Date;
import java.util.Locale;

/**
 * Startbildschirm-Widget: zeigt, ob und seit wann die Stempeluhr läuft (dazu „Soll um“) oder eine Pause von heute, und öffnet die App mit Kommen, Pause, Gehen
 * oder Weiter (die festen Kurzbefehle der Hülle).
 * Es bucht nie selbst und spricht mit niemandem: Den Stand meldet die eigene Seite über die Hülle (uhrSetzen), er liegt nur in den Einstellungen der Hülle
 * (nicht in der Sicherung, siehe backup_rules.xml). Die Dauer rückt im Minutentakt vor, aber nur, solange die Uhr läuft, und ohne das Gerät zu wecken.
 */
public class Widget extends AppWidgetProvider {
    /** Die einzigen Orte, die das Widget annimmt (Kennung der Stempeluhr), und ihre Texte in derselben Folge. */
    static final String[] ORTE = {"ho", "dst"};
    static final int[] ORT_TEXTE = {R.string.widget_ort_ho, R.string.widget_ort_dst};
    private static final String BEGINN = "uhr_beginn", ART = "uhr_art", PAUSE = "uhr_pause", SOLL = "uhr_soll", MELDUNG = "uhr_meldung";
    /** Action des Minutentakts; der Empfänger ist nicht exportiert, nur die App selbst kann sie schicken. */
    private static final String MINUTE = "de.zeiterfassung.app.WIDGET_MINUTE";
    private static final long MINUTE_MS = 60_000L;
    /** Geräte-Uhr und Dienst dürfen so weit auseinanderliegen; ein Beginn weiter in der Zukunft gilt als kaputt. */
    private static final long SPIELRAUM_MS = MINUTE_MS;
    /** „Soll erreicht“ liegt höchstens so weit von jetzt (eine Uhr seit gestern, Soll bis morgen früh); weiter weg gilt als kaputt. */
    private static final long SOLL_SPIELRAUM_MS = 2 * 24 * 60 * MINUTE_MS;
    private static final String UHRZEIT = "HH:mm", TAG_UHRZEIT = "dd.MM., HH:mm", TAG = "yyyyMMdd";

    /** Nimmt den Stand der Uhr von der eigenen Seite an, nur Zahlen (ms seit 1970, 0 = keiner); gerechnet hat die Seite. Eingaben: beginn der laufenden Uhr,
     *  art "ho" oder "dst", pause = Beginn der Pause von heute (nur ohne laufende Uhr), soll = Zeitpunkt „Soll erreicht“ (nur mit laufender Uhr), meldung = Schalter
     *  der Benachrichtigung. Der Beginn wird auf die Minute gerundet (der Dienst bucht ohne Sekunden, die Seite rechnet ihn aus der Dauer zurück). Ein Ort außerhalb
     *  von ORTE oder ein Beginn in der Zukunft gilt als „keine Uhr läuft“, eine Pause in der Zukunft oder ein Soll weiter als SOLL_SPIELRAUM_MS als keiner.
     *  Das Widget wird nur bei Änderung geschrieben und gezeichnet (die Seite meldet bei jeder Anzeige); die Benachrichtigung immer, weil das Recht dafür
     *  sich in den Android-Einstellungen ändern kann, ohne dass die App davon hört. */
    static void uhrSetzen(Context c, long beginn, String art, long pause, long soll, boolean meldung) {
        int ort = Arrays.asList(ORTE).indexOf(art);
        long jetzt = System.currentTimeMillis();
        long minute = Math.round(beginn / (double) MINUTE_MS) * MINUTE_MS;
        boolean gueltig = ort >= 0 && minute > 0 && minute <= jetzt + SPIELRAUM_MS;
        long neu = gueltig ? minute : 0;
        String fest = gueltig ? ORTE[ort] : "";
        long pauseNeu = !gueltig && pause > 0 && pause <= jetzt + SPIELRAUM_MS ? pause : 0;
        long sollNeu = gueltig && soll > 0 && Math.abs(soll - jetzt) <= SOLL_SPIELRAUM_MS ? soll : 0;
        SharedPreferences e = einstellungen(c);
        if (e.getLong(BEGINN, 0) != neu || !fest.equals(e.getString(ART, "")) || e.getLong(PAUSE, 0) != pauseNeu || e.getLong(SOLL, 0) != sollNeu
                || e.getBoolean(MELDUNG, true) != meldung) {
            e.edit().putLong(BEGINN, neu).putString(ART, fest).putLong(PAUSE, pauseNeu).putLong(SOLL, sollNeu).putBoolean(MELDUNG, meldung).apply();
            zeichnen(c);
        }
        Uhrmeldung.zeichnen(c);
    }

    /** Das System legt ein Widget an oder fragt nach (auch nach dem Neustart des Geräts): neu zeichnen, Takt neu stellen. */
    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        zeichnen(c);
    }

    /** Das letzte Widget ist weg: Takt aus. */
    @Override
    public void onDisabled(Context c) {
        takt(c, false);
    }

    /** Minutentakt der laufenden Uhr; alles andere wie gewohnt. */
    @Override
    public void onReceive(Context c, Intent i) {
        super.onReceive(c, i);
        if (MINUTE.equals(i.getAction())) {
            zeichnen(c);
        }
    }

    /** Zeichnet alle Widgets aus dem gemerkten Stand: mit laufender Uhr Ort, Beginn, Dauer, „Soll um“, Pause und Gehen; in einer Pause „Pause seit“ und Weiter;
     *  sonst „Keine Zeit läuft“ und die zwei Kommen-Knöpfe. */
    static void zeichnen(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        int[] ids = m.getAppWidgetIds(new ComponentName(c, Widget.class));
        long beginn = beginn(c);
        int ort = ort(c);
        boolean laeuft = beginn > 0 && ort >= 0;
        long pause = laeuft ? 0 : pauseBeginn(c), soll = laeuft ? soll(c) : 0;
        takt(c, laeuft && ids.length > 0);
        if (ids.length == 0) {
            return;
        }
        RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget);
        // wie das App-Symbol (MAIN/LAUNCHER): eine offene App kommt nach vorn, statt eine zweite Activity zu stapeln
        Intent app = new Intent(c, MainActivity.class).setAction(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        v.setOnClickPendingIntent(R.id.widget, PendingIntent.getActivity(c, 0, app, PendingIntent.FLAG_IMMUTABLE));
        knopf(c, v, R.id.widget_kommen_ho, "kommen_ho");
        knopf(c, v, R.id.widget_kommen_dst, "kommen_dst");
        knopf(c, v, R.id.widget_gehen, "gehen");
        knopf(c, v, R.id.widget_pause, "pause");
        knopf(c, v, R.id.widget_weiter, "weiter");
        boolean kommen = !laeuft && pause == 0;
        v.setViewVisibility(R.id.widget_kommen_ho, kommen ? View.VISIBLE : View.GONE);
        v.setViewVisibility(R.id.widget_kommen_dst, kommen ? View.VISIBLE : View.GONE);
        v.setViewVisibility(R.id.widget_gehen, laeuft ? View.VISIBLE : View.GONE);
        v.setViewVisibility(R.id.widget_pause, laeuft ? View.VISIBLE : View.GONE);
        v.setViewVisibility(R.id.widget_weiter, pause > 0 ? View.VISIBLE : View.GONE);
        v.setViewVisibility(R.id.widget_dauer, laeuft ? View.VISIBLE : View.GONE);
        v.setViewVisibility(R.id.widget_soll, soll > 0 ? View.VISIBLE : View.GONE);
        if (soll > 0) {
            v.setTextViewText(R.id.widget_soll, c.getString(R.string.widget_soll, seit(soll)));
        }
        if (laeuft) {
            String dauer = dauer(beginn);
            v.setTextViewText(R.id.widget_stand, c.getString(R.string.widget_seit, c.getString(ORT_TEXTE[ort]), seit(beginn)));
            v.setTextViewText(R.id.widget_dauer, dauer);
            v.setContentDescription(R.id.widget_dauer, c.getString(R.string.widget_dauer_name, dauer));
        } else if (pause > 0) {
            v.setTextViewText(R.id.widget_stand, c.getString(R.string.widget_pause_seit, seit(pause)));
        } else {
            v.setTextViewText(R.id.widget_stand, c.getString(R.string.widget_keine_uhr));
        }
        m.updateAppWidget(ids, v);
    }

    /** Legt auf den Knopf id den Start der App mit einem festen Kurzbefehl (kurzbefehl); die Kennung des Knopfs ist der Request-Code. */
    private static void knopf(Context c, RemoteViews v, int id, String kurzbefehl) {
        v.setOnClickPendingIntent(id, kurzbefehl(c, id, kurzbefehl));
    }

    /** Start der App mit einem festen Kurzbefehl (kennung: dieselben Werte wie res/xml/shortcuts.xml), über den nicht exportierten Alias
     *  MainActivity.KURZBEFEHL_ZIEL (nur er bucht, Fund 1); auch für die Knöpfe der Benachrichtigung (Uhrmeldung). CLEAR_TOP und SINGLE_TOP:
     *  Läuft die App schon, kommt der Kurzbefehl über onNewIntent an, statt eine zweite Activity zu stapeln. code: je Knopf ein eigener Request-Code,
     *  sonst überschriebe FLAG_UPDATE_CURRENT das Extra eines anderen Knopfs (Intents, die sich nur im Extra unterscheiden, gelten als gleich). */
    static PendingIntent kurzbefehl(Context c, int code, String kennung) {
        Intent i = new Intent().setClassName(c, MainActivity.KURZBEFEHL_ZIEL).setAction(MainActivity.KURZBEFEHL).putExtra(MainActivity.KURZBEFEHL_EXTRA, kennung)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(c, code, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    /** Minutentakt an oder aus. Nur mit laufender Uhr und ohne Wecken (RTC): Schläft das Gerät, wartet der Takt, bis der Bildschirm wieder an ist. */
    private static void takt(Context c, boolean an) {
        AlarmManager a = c.getSystemService(AlarmManager.class);
        PendingIntent p = PendingIntent.getBroadcast(c, 0, new Intent(c, Widget.class).setAction(MINUTE),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        if (!an) {
            a.cancel(p);
            return;
        }
        long jetzt = System.currentTimeMillis();
        a.setRepeating(AlarmManager.RTC, jetzt - jetzt % MINUTE_MS + MINUTE_MS, MINUTE_MS, p);
    }

    /** Gemerkter Beginn der laufenden Uhr in ms seit 1970 (0, wenn keine läuft); gesetzt nur über uhrSetzen. */
    static long beginn(Context c) {
        return einstellungen(c).getLong(BEGINN, 0);
    }

    /** Gemerkter Ort der laufenden Uhr als Index in ORTE (-1, wenn keine läuft). */
    static int ort(Context c) {
        return Arrays.asList(ORTE).indexOf(einstellungen(c).getString(ART, ""));
    }

    /** Gemerkter Beginn der Pause von heute in ms seit 1970 (0, wenn keine; nur ohne laufende Uhr gesetzt). */
    static long pauseBeginn(Context c) {
        return einstellungen(c).getLong(PAUSE, 0);
    }

    /** Gemerkter Zeitpunkt „Soll erreicht“ der laufenden Uhr in ms seit 1970 (0, wenn keiner). */
    static long soll(Context c) {
        return einstellungen(c).getLong(SOLL, 0);
    }

    /** Schalter „Benachrichtigung, solange die Uhr läuft“ (ab Werk an; die Seite meldet ihn bei jeder Anzeige). */
    static boolean meldungAn(Context c) {
        return einstellungen(c).getBoolean(MELDUNG, true);
    }

    /** Uhrzeit des Zeitpunkts, von einem anderen Tag mit Datum („28.11., 07:30“): Beginn, Pause, „Soll um“ (das auch morgen sein kann). */
    static String seit(long zeitpunkt) {
        SimpleDateFormat tag = new SimpleDateFormat(TAG, Locale.GERMANY);
        boolean heute = tag.format(new Date(zeitpunkt)).equals(tag.format(new Date()));
        return new SimpleDateFormat(heute ? UHRZEIT : TAG_UHRZEIT, Locale.GERMANY).format(new Date(zeitpunkt));
    }

    /** Dauer seit dem Beginn als hh:mm, Minuten abgeschnitten (wie „Läuft seit“ in der App, ohne Pause abgezogen). */
    private static String dauer(long beginn) {
        long minuten = Math.max(0, (System.currentTimeMillis() - beginn) / MINUTE_MS);
        return String.format(Locale.ROOT, "%02d:%02d", minuten / 60, minuten % 60);
    }

    /** Einstellungen der Hülle (dieselbe Datei wie die Ordnerwahl). */
    private static SharedPreferences einstellungen(Context c) {
        return c.getSharedPreferences(MainActivity.EINSTELLUNGEN, Context.MODE_PRIVATE);
    }
}
