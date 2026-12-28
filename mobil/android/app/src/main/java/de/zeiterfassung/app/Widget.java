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
import android.content.res.Configuration;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.widget.RemoteViews;

import java.text.SimpleDateFormat;
import java.util.Arrays;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Startbildschirm-Widget: zeigt wie die Kachel „Heute“ der App Kopfzeile, Stand der Stempeluhr (läuft seit wann, oder eine Pause von heute), Knöpfe und Fußzeile (Soll, Ist), und öffnet die App mit Kommen, Pause, Gehen
 * oder Weiter (die festen Kurzbefehle der Hülle).
 * Es bucht nie selbst und spricht mit niemandem: Den Stand meldet die eigene Seite über die Hülle (uhrSetzen), er liegt nur in den Einstellungen der Hülle
 * (nicht in der Sicherung, siehe backup_rules.xml). Die Dauer zählt der Startbildschirm selbst weiter (TextClock mit einer festen Zeitzone, die „jetzt minus Beginn“ zeigt; ab 24 Stunden ein Chronometer): kein
 * Alarm je Minute, darum steht sie auch im Akku-Sparmodus nicht still.
 */
public class Widget extends AppWidgetProvider {
    /** Die einzigen Orte, die das Widget annimmt (Kennung der Stempeluhr), und ihre Texte in derselben Folge. */
    static final String[] ORTE = {"ho", "dst"};
    static final int[] ORT_TEXTE = {R.string.widget_ort_ho, R.string.widget_ort_dst};
    private static final String BEGINN = "uhr_beginn", ART = "uhr_art", PAUSE = "uhr_pause", SOLL = "uhr_soll", MELDUNG = "uhr_meldung";
    /** Tagessoll und Ist von heute für die Fußzeile (Minuten, -1 = unbekannt) und der Zeitpunkt der Meldung; gesetzt nur über tagSetzen. */
    private static final String TAG_SOLL = "tag_soll", TAG_IST = "tag_ist", TAG_STAND = "tag_stand";
    private static final int UNBEKANNT = -1;
    /** Höhen in dp bei Systemschrift 100 % (Polster und Knöpfe fest, Zeilen wachsen mit der Schrift); darunter fallen zuerst Kopf-, dann Fußzeile weg. */
    private static final int FEST_DP = 80, STAND_DP = 30, KOPF_DP = 18, FUSS_DP = 20;
    /** Über dieser Systemschrift passen Kopf- und Fußzeile nicht mehr in die Breite: beide fallen weg, nichts wird abgeschnitten. */
    private static final float SCHRIFT_MAX = 1.3f;
    private static final String TRENNER = " · ";
    /** Action des Alarms bei 24 Stunden; der Empfänger ist nicht exportiert, nur die App selbst kann sie schicken. */
    private static final String GRENZE = "de.zeiterfassung.app.WIDGET_GRENZE";
    private static final long MINUTE_MS = 60_000L;
    private static final long TAG_MINUTEN = 24 * 60, TAG_MS = TAG_MINUTEN * MINUTE_MS;
    /** Geräte-Uhr und Dienst dürfen so weit auseinanderliegen; ein Beginn weiter in der Zukunft gilt als kaputt. */
    private static final long SPIELRAUM_MS = MINUTE_MS;
    /** „Soll erreicht“ liegt höchstens so weit von jetzt (eine Uhr seit gestern, Soll bis morgen früh); weiter weg gilt als kaputt. */
    private static final long SOLL_SPIELRAUM_MS = 2 * 24 * 60 * MINUTE_MS;
    private static final String UHRZEIT = "HH:mm", TAG_UHRZEIT = "dd.MM., HH:mm", TAG = "yyyyMMdd";
    /** Zone der Wanduhr, die die Seite zeigt (Minuten zur Weltzeit), wenn sie von der des Geräts abweicht (Reise, Entscheidung des Entwicklers 27.12.2026). */
    private static final String ZONE = "uhr_zone_min";
    private static final int KEINE_ZONE = Integer.MIN_VALUE;
    private static final int MINUTEN_JE_STUNDE = 60;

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
            // das Ist von heute stammt aus der Zeit vor der Änderung (Gehen, Kommen, Pause): erst die Seite meldet es neu (tagSetzen)
            e.edit().putLong(BEGINN, neu).putString(ART, fest).putLong(PAUSE, pauseNeu).putLong(SOLL, sollNeu).putBoolean(MELDUNG, meldung).putLong(TAG_IST, UNBEKANNT).apply();
            zeichnen(c);
        }
        Uhrmeldung.zeichnen(c);
    }

    /** Nimmt Tagessoll und Ist von heute für die Fußzeile von der eigenen Seite an (Minuten, fertig gerechnet; nur formatiert wird hier). soll: Tagessoll, 0 an
     *  einem freien Tag, -1 unbekannt (etwa Abwesenheit); ist: Ist ohne laufende Uhr, -1 mit laufender Uhr oder unbekannt. Werte außerhalb eines Tages gelten als
     *  unbekannt. Gezeichnet wird nur bei Änderung. */
    static void tagSetzen(Context c, long soll, long ist) {
        long sollNeu = soll >= 0 && soll <= TAG_MINUTEN ? soll : UNBEKANNT, istNeu = ist >= 0 && ist <= TAG_MINUTEN ? ist : UNBEKANNT;
        SharedPreferences e = einstellungen(c);
        if (e.getLong(TAG_SOLL, UNBEKANNT) != sollNeu || e.getLong(TAG_IST, UNBEKANNT) != istNeu || !istHeute(c, e.getLong(TAG_STAND, 0))) {
            e.edit().putLong(TAG_SOLL, sollNeu).putLong(TAG_IST, istNeu).putLong(TAG_STAND, System.currentTimeMillis()).apply();
            zeichnen(c);
        }
    }

    /** Das System legt ein Widget an oder fragt nach (auch nach dem Neustart des Geräts): neu zeichnen, Alarm neu stellen. */
    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        zeichnen(c);
    }

    /** Das Widget wurde größer oder kleiner gezogen: neu zeichnen (Kopf- und Fußzeile je nach Höhe). */
    @Override
    public void onAppWidgetOptionsChanged(Context c, AppWidgetManager m, int id, Bundle optionen) {
        zeichnen(c);
    }

    /** Das letzte Widget ist weg: Alarm aus. */
    @Override
    public void onDisabled(Context c) {
        grenze(c, 0, false);
    }

    /** Die Uhr läuft 24 Stunden: neu zeichnen (die Anzeige wechselt zum Chronometer); alles andere wie gewohnt. */
    @Override
    public void onReceive(Context c, Intent i) {
        super.onReceive(c, i);
        if (GRENZE.equals(i.getAction())) {
            zeichnen(c);
        }
    }

    /** Zeichnet alle Widgets aus dem gemerkten Stand (je Widget nach seiner Höhe, siehe ansicht) und stellt den Alarm für die 24 Stunden. */
    static void zeichnen(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        int[] ids = m.getAppWidgetIds(new ComponentName(c, Widget.class));
        long beginn = beginn(c);
        boolean laeuft = beginn > 0 && ort(c) >= 0;
        grenze(c, beginn, laeuft && ids.length > 0);
        for (int id : ids) {
            m.updateAppWidget(id, ansicht(c, hoehe(c, m.getAppWidgetOptions(id))));
        }
    }

    /** Höhe des Widgets in dp (0 = unbekannt): Android nennt die Höhe im Hochformat als „max“, im Querformat als „min“ (die Werte gelten je Ausrichtung des Geräts). */
    private static int hoehe(Context c, Bundle optionen) {
        boolean quer = c.getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE;
        return optionen.getInt(quer ? AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT : AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT, 0);
    }

    /** Ansicht für ein Widget der Höhe hoehe dp (0 = unbekannt, alles zeigen): Kopfzeile „Zeiterfassung“ mit Zustand, mit laufender Uhr Ort, Beginn und Dauer, in einer Pause
     *  „Pause seit“ und Weiter, sonst „Keine Zeit läuft“ und die zwei Kommen-Knöpfe, darunter die Fußzeile (fuss). */
    private static RemoteViews ansicht(Context c, int hoehe) {
        long beginn = beginn(c);
        int ort = ort(c);
        boolean laeuft = beginn > 0 && ort >= 0;
        long pause = laeuft ? 0 : pauseBeginn(c), soll = laeuft ? soll(c) : 0;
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
        boolean kurz = laeuft && System.currentTimeMillis() - beginn < TAG_MS;
        v.setViewVisibility(R.id.widget_dauer, kurz ? View.VISIBLE : View.GONE);
        v.setViewVisibility(R.id.widget_dauer_lang, laeuft && !kurz ? View.VISIBLE : View.GONE);
        if (laeuft) {
            v.setTextViewText(R.id.widget_stand, c.getString(R.string.widget_seit, c.getString(ORT_TEXTE[ort]), seit(c, beginn)));
            if (kurz) {
                v.setString(R.id.widget_dauer, "setTimeZone", dauerZone(Math.min(beginn, System.currentTimeMillis())));
            } else {
                v.setChronometer(R.id.widget_dauer_lang, SystemClock.elapsedRealtime() - (System.currentTimeMillis() - beginn), null, true);
            }
        } else if (pause > 0) {
            v.setTextViewText(R.id.widget_stand, c.getString(R.string.widget_pause_seit, seit(c, pause)));
        } else {
            v.setTextViewText(R.id.widget_stand, c.getString(R.string.widget_keine_uhr));
        }
        float schrift = Math.max(1f, c.getResources().getConfiguration().fontScale);
        String fuss = schrift <= SCHRIFT_MAX && (hoehe == 0 || hoehe >= FEST_DP + (STAND_DP + FUSS_DP) * schrift) ? fuss(c, laeuft, soll) : "";
        boolean kopf = schrift <= SCHRIFT_MAX && (hoehe == 0 || hoehe >= FEST_DP + (STAND_DP + FUSS_DP + KOPF_DP) * schrift);
        v.setViewVisibility(R.id.widget_kopf, kopf ? View.VISIBLE : View.GONE);
        v.setTextViewText(R.id.widget_zustand, c.getString(laeuft ? R.string.widget_zustand_laeuft : pause > 0 ? R.string.widget_zustand_pause : R.string.widget_zustand_aus));
        v.setViewVisibility(R.id.widget_fuss, fuss.isEmpty() ? View.GONE : View.VISIBLE);
        v.setTextViewText(R.id.widget_fuss, fuss);
        return v;
    }

    /** Fußzeile: freier Tag „Kein Arbeitstag“; sonst ohne laufende Uhr „Heute 04:12 von 08:00“ (Ist und Soll, wie die Kachel „Heute“), mit laufender Uhr „Soll 08:00 · erreicht um
     *  16:30“ (soll: Zeitpunkt „Soll erreicht“, 0 = keiner). Tagessoll und Ist zählen nur, wenn die Seite sie heute gemeldet hat (nie von gestern); ohne Meldung bleibt nur
     *  „erreicht um“ oder die Zeile leer. Alles Zahlen der Seite, hier wird nur geschrieben. */
    static String fuss(Context c, boolean laeuft, long soll) {
        SharedPreferences e = einstellungen(c);
        boolean heute = istHeute(c, e.getLong(TAG_STAND, 0));
        long tagSoll = heute ? e.getLong(TAG_SOLL, UNBEKANNT) : UNBEKANNT, ist = heute ? e.getLong(TAG_IST, UNBEKANNT) : UNBEKANNT;
        if (tagSoll == 0) {
            return c.getString(R.string.widget_fuss_frei);
        }
        if (tagSoll > 0 && !laeuft && ist >= 0) {
            return c.getString(R.string.widget_fuss_ist, stunden(ist), stunden(tagSoll));
        }
        String text = tagSoll > 0 ? c.getString(R.string.widget_fuss_soll, stunden(tagSoll)) : "";
        if (soll > 0) {
            String erreicht = c.getString(R.string.widget_fuss_erreicht, seit(c, soll));
            text = text.isEmpty() ? erreicht : text + TRENNER + erreicht;
        }
        return text;
    }

    /** Minuten als „hh:mm“. */
    private static String stunden(long minuten) {
        return String.format(Locale.ROOT, "%02d:%02d", minuten / 60, minuten % 60);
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

    /** Zeitzone, in der die Uhr (TextClock) „jetzt minus beginn“ als Stunden und Minuten zeigt: ein fester Versatz von minus (Minute des Tages von beginn);
     *  ohne Sommerzeit, darum springt nichts bei der Zeitumstellung. Über 12 Stunden steht der gleichwertige Versatz in die andere Richtung (GMT+24 h minus Versatz,
     *  zeigt modulo 24 Stunden dasselbe): Android 17 wertet die Zone über java.time aus, das nur Versätze bis 18 Stunden kennt, und nähme sonst die Zone des
     *  Geräts (die Uhr zeigte die Uhrzeit statt der Dauer). Gilt für Dauern unter 24 Stunden. beginn: ms seit 1970, auf die Minute gerundet (uhrSetzen). */
    static String dauerZone(long beginn) {
        long minute = beginn / MINUTE_MS % TAG_MINUTEN;
        boolean plus = minute > TAG_MINUTEN / 2;
        long versatz = plus ? TAG_MINUTEN - minute : minute;
        return String.format(Locale.ROOT, "GMT%s%02d:%02d", plus ? "+" : "-", versatz / 60, versatz % 60);
    }

    /** Einmaliger Alarm bei 24 Stunden Dauer (dann zeichnet das Widget neu und zeigt das Chronometer); an nur mit laufender Uhr unter 24 Stunden. Ungenau und ohne
     *  Wecken (RTC): kein Kontingent der Erinnerung; im Sparmodus später, dann zählt die Uhr bis dahin um 24 Stunden zu wenig. */
    private static void grenze(Context c, long beginn, boolean an) {
        AlarmManager a = c.getSystemService(AlarmManager.class);
        PendingIntent p = PendingIntent.getBroadcast(c, 0, new Intent(c, Widget.class).setAction(GRENZE),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        long ende = beginn + TAG_MS;
        if (an && ende > System.currentTimeMillis()) {
            a.set(AlarmManager.RTC, ende, p);
        } else {
            a.cancel(p);
        }
    }

    /** Gemerkter Beginn der laufenden Uhr in ms seit 1970 (0, wenn keine läuft); gesetzt nur über uhrSetzen. */
    static long beginn(Context c) {
        return einstellungen(c).getLong(BEGINN, 0);
    }

    /** Gemerkter Ort der laufenden Uhr als Index in ORTE (-1, wenn keine läuft). */
    static int ort(Context c) {
        return Arrays.asList(ORTE).indexOf(einstellungen(c).getString(ART, ""));
    }

    /** Gemerkter Beginn der Pause von heute in ms seit 1970 (0, wenn keine; nur ohne laufende Uhr gesetzt). Eine Pause von gestern gilt nicht mehr (nur heute),
     *  auch wenn die App seitdem nicht geöffnet wurde. */
    static long pauseBeginn(Context c) {
        long pause = einstellungen(c).getLong(PAUSE, 0);
        return pause > 0 && istHeute(c, pause) ? pause : 0;
    }

    /** Liegt der Zeitpunkt auf dem heutigen Kalendertag (Zone von zone(c))? */
    private static boolean istHeute(Context c, long zeitpunkt) {
        SimpleDateFormat tag = format(c, TAG);
        return tag.format(new Date(zeitpunkt)).equals(tag.format(new Date()));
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
    static String seit(Context c, long zeitpunkt) {
        return format(c, istHeute(c, zeitpunkt) ? UHRZEIT : TAG_UHRZEIT).format(new Date(zeitpunkt));
    }

    /** Nimmt von der eigenen Seite die Wanduhr an, mit der sie die Uhr zeigt: fest = true und minuten (Versatz zur Weltzeit), wenn sie von der Zone des Geräts
     *  abweicht (Reise, oder der Rechenkern folgt der Zone des Geräts nicht), sonst gilt die Zone des Geräts. Meldung und Widget zeigen dann dieselbe Uhrzeit wie die
     *  App. Ein Versatz außerhalb eines Tages gilt als „keine Angabe“. Bei Änderung wird das Widget gezeichnet: uhrSetzen danach zeichnet es bei gleicher Uhr nicht. */
    static void zoneSetzen(Context c, boolean fest, int minuten) {
        int neu = fest && Math.abs(minuten) < TAG_MINUTEN ? minuten : KEINE_ZONE;
        if (einstellungen(c).getInt(ZONE, KEINE_ZONE) != neu) {
            einstellungen(c).edit().putInt(ZONE, neu).apply();
            zeichnen(c);
        }
    }

    /** Zone, in der die Uhrzeiten von Widget, Meldung und Erinnerung stehen: die der Seite (zoneSetzen) oder die des Geräts. */
    static TimeZone zone(Context c) {
        int minuten = einstellungen(c).getInt(ZONE, KEINE_ZONE);
        if (minuten == KEINE_ZONE) {
            return TimeZone.getDefault();
        }
        return TimeZone.getTimeZone(String.format(Locale.ROOT, "GMT%s%02d:%02d", minuten < 0 ? "-" : "+", Math.abs(minuten) / MINUTEN_JE_STUNDE, Math.abs(minuten) % MINUTEN_JE_STUNDE));
    }

    /** Formatierer mit Muster in der Zone von zone(c). */
    static SimpleDateFormat format(Context c, String muster) {
        SimpleDateFormat f = new SimpleDateFormat(muster, Locale.GERMANY);
        f.setTimeZone(zone(c));
        return f;
    }

    /** Einstellungen der Hülle (dieselbe Datei wie die Ordnerwahl). */
    private static SharedPreferences einstellungen(Context c) {
        return c.getSharedPreferences(MainActivity.EINSTELLUNGEN, Context.MODE_PRIVATE);
    }
}
