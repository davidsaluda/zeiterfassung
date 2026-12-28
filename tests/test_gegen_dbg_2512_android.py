# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests 25.12.2026 zur Android-Hülle. Wolke, Widget, Uhrmeldung und Erinnerung laufen hier wirklich: javac übersetzt die echten Dateien gegen
kleine Attrappen der Android-Klassen, je Test ein eigener Java-Prozess (wie ein kalter App-Prozess). MainActivity wird nur als Text geprüft."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sicherheit_android import HAUPT, _block, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA = os.path.join(HAUPT, "java", "de", "zeiterfassung", "app")
ECHT = ("Wolke.java", "Widget.java", "Uhrmeldung.java", "Erinnerung.java")
FRIST = 120                                                # Sekunden für javac bzw. einen Java-Lauf
JDK = shutil.which("javac") and shutil.which("java")
EIGENE_DATEI, FREMDE_DATEI = "abgleich-0123456789abcdef.zsich", "abgleich-fedcba9876543210.zsich"

# Attrappen: nur, was die vier Klassen benutzen. Zustand liegt in statischen Feldern, damit die Abläufe unten ihn setzen und lesen können.
ATTRAPPEN = {
    "android/os/Build.java": "package android.os; public class Build { public static class VERSION { public static int SDK_INT = 36; } }",
    "android/os/SystemClock.java": "package android.os; public class SystemClock { public static long elapsedRealtime() { return System.nanoTime() / 1000000; } }",
    "android/util/Log.java": "package android.util; public class Log { public static int w(String t, String m) { return 0; } public static int i(String t, String m) { return 0; } }",
    "android/view/View.java": "package android.view; public class View { public static final int VISIBLE = 0, GONE = 8; }",
    "android/graphics/drawable/Icon.java": "package android.graphics.drawable; public class Icon { }",
    "android/net/Uri.java": """package android.net; public class Uri { final String t; Uri(String t) { this.t = t; }
        public static Uri parse(String t) { return new Uri(t); } @Override public String toString() { return t; } }""",
    "android/database/Cursor.java": """package android.database; public interface Cursor extends java.io.Closeable { boolean moveToNext(); boolean moveToFirst();
        String getString(int i); long getLong(int i); boolean isNull(int i); void close(); }""",
    "android/content/SharedPreferences.java": """package android.content; public class SharedPreferences {
        final java.util.Map<String, Object> m = new java.util.HashMap<>();
        @SuppressWarnings("unchecked") <T> T hol(String k, T v) { return m.containsKey(k) ? (T) m.get(k) : v; }
        public String getString(String k, String v) { return hol(k, v); }
        public long getLong(String k, long v) { return hol(k, v); }
        public int getInt(String k, int v) { return hol(k, v); }
        public boolean getBoolean(String k, boolean v) { return hol(k, v); }
        public boolean contains(String k) { return m.containsKey(k); }
        public Editor edit() { return new Editor(); }
        public class Editor {
            final java.util.List<Runnable> l = new java.util.ArrayList<>();
            Editor tu(Runnable r) { l.add(r); return this; }
            public Editor putString(String k, String v) { return tu(() -> m.put(k, v)); }
            public Editor putLong(String k, long v) { return tu(() -> m.put(k, v)); }
            public Editor putInt(String k, int v) { return tu(() -> m.put(k, v)); }
            public Editor putBoolean(String k, boolean v) { return tu(() -> m.put(k, v)); }
            public Editor remove(String k) { return tu(() -> m.remove(k)); }
            public Editor clear() { return tu(m::clear); }
            public void apply() { l.forEach(Runnable::run); l.clear(); }
            public boolean commit() { apply(); return true; } } }""",
    "android/content/ComponentName.java": "package android.content; public class ComponentName { public ComponentName(Context c, Class<?> k) { } }",
    "android/content/Intent.java": """package android.content; public class Intent {
        public static final String ACTION_MAIN = "MAIN", CATEGORY_LAUNCHER = "LAUNCHER";
        public static final String ACTION_BOOT_COMPLETED = "android.intent.action.BOOT_COMPLETED", ACTION_MY_PACKAGE_REPLACED = "android.intent.action.MY_PACKAGE_REPLACED";
        public static final int FLAG_ACTIVITY_NEW_TASK = 1, FLAG_ACTIVITY_CLEAR_TOP = 2, FLAG_ACTIVITY_SINGLE_TOP = 4;
        String aktion;
        public Intent() { }
        public Intent(String a) { aktion = a; }
        public Intent(Context c, Class<?> k) { }
        public Intent setClassName(Context c, String n) { return this; }
        public Intent setAction(String a) { aktion = a; return this; }
        public String getAction() { return aktion; }
        public Intent addCategory(String k) { return this; }
        public Intent addFlags(int f) { return this; }
        public Intent putExtra(String k, String v) { return this; } }""",
    "android/content/BroadcastReceiver.java": """package android.content; public abstract class BroadcastReceiver {
        public abstract void onReceive(Context c, Intent i);
        public PendingResult goAsync() { return new PendingResult(); }
        public static class PendingResult { public void finish() { } } }""",
    "android/content/ContentResolver.java": """package android.content;
        import android.database.Cursor; import android.net.Uri; import android.provider.Ordner; import java.io.*;
        public class ContentResolver {
            public Cursor query(Uri u, String[] s, String a, String[] w, String o) { return Ordner.liste(); }
            public InputStream openInputStream(Uri u) throws FileNotFoundException { return new ByteArrayInputStream(Ordner.doc(u).inhalt.getBytes()); }
            public OutputStream openOutputStream(Uri u, String m) throws FileNotFoundException { return Ordner.schreiben(u); } }""",
    "android/content/Context.java": """package android.content; import de.zeiterfassung.app.R; import java.util.*;
        public class Context {
            public static final int MODE_PRIVATE = 0;
            static final Map<String, SharedPreferences> E = new HashMap<>();
            public static java.io.File ordner;
            final Map<Class<?>, Object> dienste = new HashMap<>();
            public SharedPreferences getSharedPreferences(String n, int m) { return E.computeIfAbsent(n, x -> new SharedPreferences()); }
            public Context getApplicationContext() { return this; }
            public String getPackageName() { return "de.zeiterfassung.app"; }
            public java.io.File getFilesDir() { return ordner; }
            public ContentResolver getContentResolver() { return new ContentResolver(); }
            public <T> T getSystemService(Class<T> k) {
                try { if (!dienste.containsKey(k)) { dienste.put(k, k.getConstructor().newInstance()); } } catch (ReflectiveOperationException e) { throw new RuntimeException(e); }
                return k.cast(dienste.get(k)); }
            public android.content.res.Resources getResources() { return new android.content.res.Resources(); }
            public String getString(int id, Object... a) { return R.name(id) + Arrays.toString(a); } }""",
    "android/content/res/Resources.java": "package android.content.res; public class Resources { public Configuration getConfiguration() { return new Configuration(); } }",
    "android/content/res/Configuration.java": "package android.content.res; public class Configuration { public static final int ORIENTATION_LANDSCAPE = 2; public static float skala = 1f; public static int ausrichtung = 1; public float fontScale = skala; public int orientation = ausrichtung; }",
    "android/os/Bundle.java": "package android.os; public class Bundle { final int h; public Bundle(int h) { this.h = h; } public int getInt(String k, int v) { return k.equals(android.appwidget.AppWidgetManager.hoeheSchluessel) ? h : 1; } }",
    "android/provider/Ordner.java": """package android.provider; import android.database.Cursor; import android.net.Uri; import java.io.*; import java.util.*;
        /** Ordner der Person beim Anbieter: Kennung ist hier der Name. zeit null: Der Anbieter nennt keine Änderungszeit. */
        public class Ordner {
            public static class Doc { public String inhalt = ""; public Long zeit, groesse; }
            public static final Map<String, Doc> D = new TreeMap<>();
            public static String stoerung = "";
            static long uhr = 1000;
            public static void lege(String n, String i, Long z) { Doc d = new Doc(); d.inhalt = i; d.zeit = z; D.put(n, d); }
            static String name(Uri u) { return u.toString().substring(u.toString().lastIndexOf('/') + 1); }
            public static Doc doc(Uri u) throws FileNotFoundException { Doc d = D.get(name(u)); if (d == null) { throw new FileNotFoundException(); } return d; }
            public static OutputStream schreiben(Uri u) throws FileNotFoundException {
                Doc d = doc(u); d.inhalt = ""; boolean halb = stoerung.equals("schreiben");
                return new ByteArrayOutputStream() {
                    @Override public void write(byte[] b, int von, int n) { super.write(b, von, halb ? 1 : n); if (halb) { throw new IllegalStateException("Netz weg"); } }
                    @Override public void close() { d.inhalt = toString(); d.zeit = ++uhr; } }; }
            public static Cursor liste() {
                if (stoerung.equals("null")) { return null; }
                if (stoerung.equals("recht")) { throw new SecurityException("Permission Denial"); }
                List<Map.Entry<String, Doc>> l = new ArrayList<>(D.entrySet());
                return new Cursor() {
                    int i = -1;
                    public boolean moveToNext() { return ++i < l.size(); }
                    public boolean moveToFirst() { i = 0; return !l.isEmpty(); }
                    public boolean isNull(int s) { return s == 2 ? l.get(i).getValue().zeit == null : s == 3 && l.get(i).getValue().groesse == null; }
                    public String getString(int s) { return s < 2 ? l.get(i).getKey() : isNull(s) ? null : "" + getLong(s); }
                    public long getLong(int s) { return isNull(s) ? 0 : s == 3 ? l.get(i).getValue().groesse : l.get(i).getValue().zeit; }
                    public void close() { } }; } }""",
    "android/provider/DocumentsContract.java": """package android.provider; import android.content.ContentResolver; import android.net.Uri; import java.io.FileNotFoundException;
        public class DocumentsContract {
            public static class Document { public static final String COLUMN_DOCUMENT_ID = "document_id", COLUMN_DISPLAY_NAME = "_display_name", COLUMN_LAST_MODIFIED = "last_modified", COLUMN_SIZE = "_size"; }
            public static Uri buildDocumentUriUsingTree(Uri b, String k) { return Uri.parse(b + "/document/" + k); }
            public static Uri buildChildDocumentsUriUsingTree(Uri b, String k) { return Uri.parse(b + "/children/" + k); }
            public static String getTreeDocumentId(Uri b) { return "wurzel"; }
            public static Uri createDocument(ContentResolver r, Uri w, String t, String n) throws FileNotFoundException {
                if (Ordner.stoerung.equals("null") || Ordner.stoerung.equals("recht")) { throw new FileNotFoundException(); }
                Ordner.lege(n, "", 0L); return Uri.parse("content://x/tree/document/" + n); }
            public static Uri renameDocument(ContentResolver r, Uri u, String n) throws FileNotFoundException {
                Ordner.Doc d = Ordner.doc(u); Ordner.D.remove(Ordner.name(u)); Ordner.D.put(n, d); return Uri.parse("content://x/tree/document/" + n); }
            public static boolean deleteDocument(ContentResolver r, Uri u) throws FileNotFoundException { Ordner.doc(u); return Ordner.D.remove(Ordner.name(u)) != null; } }""",
    "android/app/PendingIntent.java": """package android.app; import android.content.*; public class PendingIntent {
        public static final int FLAG_IMMUTABLE = 1, FLAG_UPDATE_CURRENT = 2;
        public final int code;
        PendingIntent(int c) { code = c; }
        public static PendingIntent getActivity(Context c, int k, Intent i, int f) { return new PendingIntent(k); }
        public static PendingIntent getBroadcast(Context c, int k, Intent i, int f) { return new PendingIntent(k); } }""",
    "android/app/AlarmManager.java": """package android.app; public class AlarmManager {
        public static final int RTC_WAKEUP = 0, RTC = 1;
        public static final String ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED = "android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED";
        public static final java.util.Map<Integer, String> A = new java.util.TreeMap<>();
        public void cancel(PendingIntent p) { A.remove(p.code); }
        public boolean canScheduleExactAlarms() { return false; }
        public void setExactAndAllowWhileIdle(int t, long z, PendingIntent p) { if (android.os.Build.VERSION.SDK_INT >= 31) { throw new SecurityException(); } A.put(p.code, "genau"); }
        public void setWindow(int t, long z, long f, PendingIntent p) { A.put(p.code, "fenster"); }
        public void setAndAllowWhileIdle(int t, long z, PendingIntent p) { A.put(p.code, "ruhe"); }
        public void set(int t, long z, PendingIntent p) { A.put(p.code, "grenze"); } }""",
    "android/app/NotificationChannel.java": "package android.app; public class NotificationChannel { public NotificationChannel(String k, String n, int w) { } }",
    "android/app/NotificationManager.java": """package android.app; import java.util.*; public class NotificationManager {
        public static final int IMPORTANCE_LOW = 2, IMPORTANCE_DEFAULT = 3;
        public static boolean erlaubt = true;
        public static final List<Integer> GEZEIGT = new ArrayList<>();
        public static final Set<Integer> DA = new TreeSet<>();
        public boolean areNotificationsEnabled() { return erlaubt; }
        public void createNotificationChannel(NotificationChannel k) { }
        public void cancel(int id) { DA.remove(id); }
        public void notify(int id, Notification n) { GEZEIGT.add(id); DA.add(id); } }""",
    "android/app/Notification.java": """package android.app; import android.content.Context; import android.graphics.drawable.Icon; public class Notification {
        public static final int PRIORITY_LOW = -1;
        public static class BigTextStyle { public BigTextStyle bigText(String t) { return this; } }
        public static class Action { public static class Builder { public Builder(Icon i, String t, PendingIntent p) { } public Action build() { return new Action(); } } }
        public static class Builder {
            public Builder(Context c) { }
            public Builder(Context c, String k) { }
            public Builder setPriority(int p) { return this; }
            public Builder setSmallIcon(int i) { return this; }
            public Builder setContentTitle(String t) { return this; }
            public Builder setContentText(String t) { return this; }
            public Builder setStyle(BigTextStyle s) { return this; }
            public Builder setAutoCancel(boolean b) { return this; }
            public Builder setContentIntent(PendingIntent p) { return this; }
            public Builder setWhen(long z) { return this; }
            public Builder setShowWhen(boolean b) { return this; }
            public Builder setUsesChronometer(boolean b) { return this; }
            public Builder setOngoing(boolean b) { return this; }
            public Builder setOnlyAlertOnce(boolean b) { return this; }
            public Builder addAction(Action a) { return this; }
            public Notification build() { return new Notification(); } } }""",
    "android/appwidget/AppWidgetManager.java": """package android.appwidget; import android.content.*; import android.widget.RemoteViews; public class AppWidgetManager {
        public static RemoteViews bild;
        public static AppWidgetManager getInstance(Context c) { return new AppWidgetManager(); }
        public static final String OPTION_APPWIDGET_MIN_HEIGHT = "appWidgetMinHeight", OPTION_APPWIDGET_MAX_HEIGHT = "appWidgetMaxHeight";
        public static int hoehe = 0; public static String hoeheSchluessel = OPTION_APPWIDGET_MAX_HEIGHT;
        public int[] getAppWidgetIds(ComponentName n) { return new int[]{7}; }
        public android.os.Bundle getAppWidgetOptions(int id) { return new android.os.Bundle(hoehe); }
        public void updateAppWidget(int id, RemoteViews v) { bild = v; } }""",
    "android/appwidget/AppWidgetProvider.java": """package android.appwidget; import android.content.*; public class AppWidgetProvider extends BroadcastReceiver {
        public void onReceive(Context c, Intent i) { }
        public void onUpdate(Context c, AppWidgetManager m, int[] ids) { }
        public void onAppWidgetOptionsChanged(Context c, AppWidgetManager m, int id, android.os.Bundle o) { }
        public void onDisabled(Context c) { } }""",
    "android/widget/RemoteViews.java": """package android.widget; import android.app.PendingIntent; import de.zeiterfassung.app.R; import java.util.*; public class RemoteViews {
        public final Set<String> sichtbar = new TreeSet<>();
        public final Map<String, String> texte = new TreeMap<>();
        public RemoteViews(String p, int l) { }
        public void setOnClickPendingIntent(int id, PendingIntent p) { }
        public void setContentDescription(int id, CharSequence t) { }
        public void setViewVisibility(int id, int v) { if (v == 0) { sichtbar.add(R.name(id)); } else { sichtbar.remove(R.name(id)); } }
        public void setTextViewText(int id, CharSequence t) { texte.put(R.name(id), t.toString()); }
        public void setString(int id, String methode, String wert) { texte.put(R.name(id) + "." + methode, wert); }
        public void setChronometer(int id, long basis, String format, boolean laeuft) { texte.put(R.name(id), "chronometer" + (laeuft ? "" : " steht")); } }""",
    "com/chaquo/python/PyObject.java": """package com.chaquo.python; public class PyObject {
        public static Boolean laeuft;
        final Object w;
        public PyObject(Object w) { this.w = w; }
        public PyObject callAttr(String n, Object... a) { return n.equals("geraet") ? new PyObject("") : laeuft == null ? null : new PyObject(laeuft); }
        public boolean toBoolean() { return (Boolean) w; }
        @Override public String toString() { return "" + w; } }""",
    "com/chaquo/python/Python.java": """package com.chaquo.python; public class Python {
        public static boolean an;
        public static boolean isStarted() { return an; }
        public static void start(Object p) { an = true; }
        public static Python getInstance() { return new Python(); }
        public PyObject getModule(String n) { return new PyObject(n); } }""",
    "com/chaquo/python/android/AndroidPlatform.java": "package com.chaquo.python.android; public class AndroidPlatform { public AndroidPlatform(android.content.Context c) { } }",
    "de/zeiterfassung/app/MainActivity.java": """package de.zeiterfassung.app; import java.io.*; public class MainActivity {
        static final Object START_SPERRE = new Object();
        static final String EINSTELLUNGEN = "huelle", ORDNER = "ordner", KURZBEFEHL = "K", KURZBEFEHL_EXTRA = "k", KURZBEFEHL_ZIEL = "Z";
        static void kopieren(InputStream e, OutputStream a) throws IOException { kopieren(e, a, Long.MAX_VALUE); }
        static void kopieren(InputStream e, OutputStream a, long g) throws IOException { byte[] b = e.readAllBytes(); if (b.length > g) { throw new IOException(); } a.write(b, 0, b.length); } }""",
}

# Die Abläufe: je Name ein case, jeder druckt Zeilen „schlüssel=wert“.
ABLAEUFE = """package de.zeiterfassung.app;
import android.app.*; import android.appwidget.*; import android.content.*; import android.provider.Ordner; import android.os.Build;
import com.chaquo.python.*; import java.io.File; import java.nio.file.*;
public class Ablauf {
    static final String EIGEN = "0123456789abcdef", SELBST = "abgleich-0123456789abcdef.zsich", FREMD = "abgleich-fedcba9876543210.zsich";
    static final String SICHERUNG = "zeiterfassung-2024-02-29_235959-012345.zsich", SICHERUNG_FREMD = "zeiterfassung-2024-02-29_235959-aaaaaa.zsich";
    static final long MIN = 60_000L, GESTERN = 26 * 60 * MIN;     // 26 h: auch am Tag der Zeitumstellung sicher ein früherer Tag
    static final Context C = new Context();
    static void aus(String k, Object w) { System.out.println(k + "=" + w); }
    static boolean uebertragen() { return Wolke.uebertragen(C, EIGEN); }
    static Path hier(String n) { return new File(Wolke.uebergabe(C), n).toPath(); }
    static String lokal(String n) throws Exception { return Files.exists(hier(n)) ? Files.readString(hier(n)) : "fehlt"; }
    static String fern(String n) { return Ordner.D.containsKey(n) ? Ordner.D.get(n).inhalt : "fehlt"; }
    static void ablegen(String n, String i) throws Exception { Files.createDirectories(hier("x").getParent()); Files.writeString(hier(n), i); }
    static boolean umbenennen(File von, File nach) { try { Files.move(von.toPath(), nach.toPath(), StandardCopyOption.REPLACE_EXISTING); return true; } catch (java.io.IOException e) { return false; } }
    static void uhr(long beginn, String art, long pause) { Widget.uhrSetzen(C, beginn, art, pause, 0, true); }
    static void widget() {
        Widget.zeichnen(C);
        aus("sichtbar", AppWidgetManager.bild.sichtbar); aus("stand", AppWidgetManager.bild.texte.get("widget_stand")); aus("dauer_zone", AppWidgetManager.bild.texte.get("widget_dauer.setTimeZone"));
        aus("dauer_lang", AppWidgetManager.bild.texte.get("widget_dauer_lang")); aus("alarme", AlarmManager.A.values());
        aus("fuss", AppWidgetManager.bild.texte.getOrDefault("widget_fuss", "-")); aus("zustand", AppWidgetManager.bild.texte.get("widget_zustand"));
    }
    /** Was ein TextClock mit dieser Zeitzone um jetzt zeigt (wie in Android: Wanduhr der Zone, 24-Stunden-Muster). */
    static String angezeigt(String zone, long jetzt) {
        java.text.SimpleDateFormat f = new java.text.SimpleDateFormat("HH:mm", java.util.Locale.ROOT); f.setTimeZone(java.util.TimeZone.getTimeZone(zone)); return f.format(new java.util.Date(jetzt));
    }
    static String dauerText(long min) { return String.format(java.util.Locale.ROOT, "%02d:%02d", min / 60, min % 60); }
    static void dienst(boolean laeuft) { Python.an = true; PyObject.laeuft = laeuft; }
    static void alarm() { new Erinnerung().onReceive(C, new Intent(C, Erinnerung.class)); }
    static void neustart() { AlarmManager.A.clear(); new Erinnerung().onReceive(C, new Intent(Intent.ACTION_BOOT_COMPLETED)); aus("alarme", AlarmManager.A.values()); }
    static void laufend() { uhr(System.currentTimeMillis() - 5 * MIN, "ho", 0); AlarmManager.A.clear(); }
    static long meldungen() { return NotificationManager.GEZEIGT.stream().filter(i -> i == Erinnerung.MELDUNG_ID).count(); }

    public static void main(String[] a) throws Exception {
        Context.ordner = new File(a[1]);
        long jetzt = System.currentTimeMillis();
        C.getSharedPreferences("huelle", 0).edit().putString("ordner", "content://x/tree/ordner").apply();
        switch (a[0]) {
            case "keine_liste":
                ablegen(FREMD, "f1"); Ordner.stoerung = "null"; aus("ok", uebertragen()); break;
            case "recht_weg":
                ablegen(SELBST, "s1"); Ordner.lege(FREMD, "f1", 5L); aus("erst", uebertragen());
                ablegen(SICHERUNG, "b1"); Ordner.stoerung = "recht"; aus("ohne", uebertragen());
                aus("lokal", lokal(SELBST) + lokal(FREMD) + lokal(SICHERUNG)); aus("vorher", fern(SICHERUNG));
                Ordner.stoerung = ""; aus("wieder", uebertragen()); aus("fern", fern(SELBST) + fern(FREMD) + fern(SICHERUNG)); break;
            case "neuer_stand":
                Long alt = a[2].equals("ohne") ? null : a[2].equals("null0") ? 0L : 5L, neu = a[2].equals("ohne") ? null : a[2].equals("null0") ? 0L : 6L;
                Ordner.lege(FREMD, "alt", alt); aus("erst", uebertragen()); aus("vorher", lokal(FREMD));
                Ordner.lege(FREMD, "neu", neu); aus("ok", uebertragen()); aus("lokal", lokal(FREMD)); break;
            case "fremd_entfernt":
                ablegen(SELBST, "s1"); Ordner.lege(FREMD, "f1", 5L); uebertragen(); aus("vorher", lokal(FREMD));
                Ordner.D.remove(FREMD); aus("ok", uebertragen()); aus("lokal", lokal(FREMD)); aus("selbst", lokal(SELBST) + fern(SELBST)); break;
            case "abbruch":
                ablegen(SELBST, "stand1"); uebertragen();
                ablegen(SELBST, "stand2"); hier(SELBST).toFile().setLastModified(1_000_000_000_000L);
                Ordner.stoerung = "schreiben"; aus("ok", uebertragen()); aus("halb", fern(SELBST));
                Ordner.stoerung = ""; aus("wieder", uebertragen()); aus("fern", fern(SELBST)); break;
            case "leere_datei":
                ablegen(SELBST, ""); Ordner.lege(FREMD, "", 5L); aus("ok", uebertragen()); aus("fern", Ordner.D.keySet()); aus("lokal", Files.exists(hier(FREMD))); break;
            case "grosse_datei":
                ablegen(SELBST, "s1"); Ordner.lege(FREMD, "riesig", 5L); Ordner.D.get(FREMD).groesse = Wolke.MAX_DATEI + 1;
                Ordner.lege(SICHERUNG_FREMD, "b1", 6L); Ordner.D.get(SICHERUNG_FREMD).groesse = 2L;
                aus("ok", uebertragen()); aus("gross", lokal(FREMD)); aus("klein", lokal(SICHERUNG_FREMD)); aus("eigene", fern(SELBST)); break;
            case "pause_gestern": uhr(0, "", jetzt - GESTERN); widget(); break;
            case "pause_heute": uhr(0, "", jetzt); widget(); break;
            case "dauer_anzeige": {
                long m = Long.parseLong(a[2]), minute = jetzt - jetzt % MIN, beginn = minute - m * MIN;
                uhr(beginn, "ho", 0); widget();
                String z = AppWidgetManager.bild.texte.get("widget_dauer.setTimeZone");
                aus("angezeigt", z == null ? "-" : angezeigt(z, minute + 59_000L)); aus("erwartet", dauerText(m)); break; }
            case "dauer_fest": {
                long beginn = Long.parseLong(a[2]), bis = Long.parseLong(a[3]);
                aus("angezeigt", angezeigt(Widget.dauerZone(beginn), bis)); aus("erwartet", dauerText((bis - beginn) / MIN)); aus("zone", Widget.dauerZone(beginn)); break; }
            case "fuss": {   // zustand, Tagessoll, Ist, Stand der Tagesmeldung (heute, gestern, keiner), Höhe dp, Systemschrift
                AppWidgetManager.hoehe = Integer.parseInt(a[6]); android.content.res.Configuration.skala = Float.parseFloat(a[7]);
                android.content.res.Configuration.ausrichtung = a.length > 8 ? 2 : 1; AppWidgetManager.hoeheSchluessel = a.length > 8 ? AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT : AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT;
                if (a[2].equals("laeuft")) { Widget.uhrSetzen(C, jetzt - 5 * MIN, "ho", 0, jetzt + 3 * 3600_000L, true); }
                if (a[2].equals("pause")) { uhr(0, "", jetzt); }
                if (!a[5].equals("keiner")) { Widget.tagSetzen(C, Long.parseLong(a[3]), Long.parseLong(a[4])); }
                if (a[5].equals("gestern")) { C.getSharedPreferences("huelle", 0).edit().putLong("tag_stand", jetzt - GESTERN).apply(); }
                widget(); break; }
            case "ist_nach_gehen": {
                Widget.tagSetzen(C, 480, 252); Widget.uhrSetzen(C, jetzt - 5 * MIN, "ho", 0, 0, true); widget(); aus("laeuft", AppWidgetManager.bild.texte.get("widget_fuss"));
                Widget.uhrSetzen(C, 0, "", 0, 0, true); widget(); break; }
            case "uhr_gestern": uhr(jetzt - GESTERN, "dst", 0); widget(); break;
            case "null_minuten": uhr(jetzt, "ho", jetzt); widget(); break;
            case "neustart_vorher": Build.VERSION.SDK_INT = Integer.parseInt(a[2]); laufend(); Erinnerung.planen(C, jetzt + MIN); neustart(); break;
            case "neustart_gestern": laufend(); Erinnerung.planen(C, jetzt - GESTERN); neustart(); break;
            case "neustart_gezeigt": laufend(); dienst(true); Erinnerung.planen(C, jetzt); alarm(); alarm(); aus("meldungen", meldungen()); neustart(); break;
            case "woanders_gegangen": laufend(); dienst(false); Erinnerung.planen(C, jetzt); alarm(); aus("meldungen", meldungen()); break;
            case "recht_spaeter":
                laufend(); dienst(true); NotificationManager.erlaubt = false; Erinnerung.planen(C, jetzt); alarm(); aus("ohne", meldungen());
                NotificationManager.erlaubt = true; Erinnerung.nachholen(C); Erinnerung.nachholen(C); aus("meldungen", meldungen()); break;
            case "neue_uhr":
                laufend(); dienst(true); Erinnerung.planen(C, jetzt); alarm(); Erinnerung.planen(C, 0);
                aus("da", NotificationManager.DA.contains(Erinnerung.MELDUNG_ID)); aus("alarme", AlarmManager.A.values());
                Erinnerung.planen(C, jetzt); alarm(); aus("meldungen", meldungen()); break;
            case "meldung_widerrufen":
                laufend(); aus("erst", NotificationManager.DA); NotificationManager.erlaubt = false; Uhrmeldung.zeichnen(C); aus("dann", NotificationManager.DA); break;
            default: throw new IllegalArgumentException(a[0]);
        }
    }
}
"""

_bau = {}


def _r_klasse(quellen: str) -> str:
    """Erzeugt die Klasse R aus allen in den Quellen benutzten Kennungen; R.name(id) nennt den Namen der Ressource."""
    paare = sorted(set(re.findall(r"\bR\.(\w+)\.(\w+)", quellen)))
    klassen = "".join(f"static class {art} {{ " + "".join(f"static final int {n} = {i}; " for i, (a, n) in enumerate(paare) if a == art) + "} "
                      for art in sorted({a for a, _ in paare}))
    namen = ", ".join(f'"{n}"' for _, n in paare)
    return f"package de.zeiterfassung.app; public class R {{ {klassen}static final String[] N = {{{namen}}}; public static String name(int i) {{ return N[i]; }} }}"


def setUpModule():
    """Übersetzt die echten Klassen der Hülle einmal gegen die Attrappen."""
    if not JDK:
        return
    ordner = tempfile.mkdtemp()
    unittest.addModuleCleanup(shutil.rmtree, ordner, ignore_errors=True)
    # File.renameTo ersetzt auf Android eine vorhandene Datei, unter Windows schlägt es fehl: hier überall wie auf Android
    echt = {f"de/zeiterfassung/app/{n}": re.sub(r"\b(\w+)\.renameTo\((\w+)\)", r"Ablauf.umbenennen(\1, \2)", _lesen(JAVA, n)) for n in ECHT}
    dateien = {**ATTRAPPEN, **echt, "de/zeiterfassung/app/Ablauf.java": ABLAEUFE, "de/zeiterfassung/app/R.java": _r_klasse("".join(echt.values()))}
    for name, text in dateien.items():
        pfad = os.path.join(ordner, name)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(text)
    _bau["klassen"] = os.path.join(ordner, "klassen")
    lauf = subprocess.run(["javac", "-nowarn", "-encoding", "UTF-8", "-d", _bau["klassen"], *dateien], cwd=ordner, capture_output=True, text=True, timeout=FRIST)
    if lauf.returncode:
        raise AssertionError("Hülle passt nicht zu den Attrappen (neue Android-Klasse benutzt? dann ATTRAPPEN ergänzen):\n" + lauf.stderr[:3000])


@unittest.skipUnless(JDK, "kein JDK")
class JavaLauf(unittest.TestCase):
    """Grundlage: ein Ablauf in einem frischen Java-Prozess."""

    def ablauf(self, name: str, *mehr: str) -> dict:
        """Führt den Ablauf name aus. Rückgabe: seine gedruckten Zeilen als {schlüssel: wert}."""
        with tempfile.TemporaryDirectory() as daten:
            lauf = subprocess.run(["java", "-Duser.timezone=Europe/Berlin", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dsun.stdout.encoding=UTF-8", "-cp", _bau["klassen"], "de.zeiterfassung.app.Ablauf", name, daten, *mehr],
                                  capture_output=True, text=True, encoding="utf-8", timeout=FRIST)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return dict(z.split("=", 1) for z in lauf.stdout.splitlines())


class CloudOrdner(JavaLauf):
    """Wolke.uebertragen: gestörte Anbieter, entzogene Rechte, entfernte Geräte."""

    def test_anbieter_ohne_antwort_ist_kein_erfolg(self):
        """ContentResolver.query liefert null, wenn der Anbieter weg ist (App deaktiviert, abgestürzt). Das ist nicht „Ordner leer“: sonst gilt der Sync als gelungen."""
        self.assertEqual(self.ablauf("keine_liste")["ok"], "false")

    def test_ohne_aenderungszeit_kommt_der_neue_stand(self):
        """last_modified darf fehlen (null). Dann ist „unverändert“ nicht belegt: Der neue Stand des anderen Geräts muss ankommen."""
        self.assertEqual(self.ablauf("neuer_stand", "ohne"), {"erst": "true", "vorher": "alt", "ok": "true", "lokal": "neu"})

    def test_aenderungszeit_null_heisst_unbekannt(self):
        """Die Doku von COLUMN_LAST_MODIFIED erlaubt 0 wie null für „unbekannt“. Zweimal 0 ist kein Beleg für „unverändert“: der neue Stand muss ankommen."""
        self.assertEqual(self.ablauf("neuer_stand", "null0"), {"erst": "true", "vorher": "alt", "ok": "true", "lokal": "neu"})

    def test_mit_aenderungszeit_kommt_der_neue_stand(self):
        self.assertEqual(self.ablauf("neuer_stand", "mit"), {"erst": "true", "vorher": "alt", "ok": "true", "lokal": "neu"})

    def test_woanders_entferntes_geraet_verschwindet_auch_hier(self):
        """Ein anderes Gerät entfernt das dritte (Datei im Ordner weg). Die Kopie im Übergabe-Ordner hielte es auf dem Handy weiter in der Liste."""
        self.assertEqual(self.ablauf("fremd_entfernt"), {"vorher": "f1", "ok": "true", "lokal": "fehlt", "selbst": "s1s1"})

    def test_recht_entzogen_und_wieder_erteilt(self):
        """Ordner-Zugriff in den Einstellungen entzogen: Fehler melden, nichts verlieren; danach holt der nächste Lauf alles nach."""
        self.assertEqual(self.ablauf("recht_weg"), {"erst": "true", "ohne": "false", "lokal": "s1f1b1", "vorher": "fehlt", "wieder": "true", "fern": "s1f1b1"})

    def test_abbruch_beim_ueberschreiben_heilt_beim_naechsten_lauf(self):
        self.assertEqual(self.ablauf("abbruch"), {"ok": "false", "halb": "s", "wieder": "true", "fern": "stand2"})

    def test_zu_grosse_fremde_datei_wird_uebersprungen(self):
        """Eine Datei über MAX_DATEI im Ordner (fremdes Gerät, defekte Synchronisation) hielt jeden Lauf an („nicht erreichbar“): Sie wird übersprungen,
        die eigene Datei geht hinauf und die kleine fremde kommt herunter."""
        self.assertEqual(self.ablauf("grosse_datei"), {"ok": "true", "gross": "fehlt", "klein": "b1", "eigene": "s1"})

    def test_leere_dateien(self):
        self.assertEqual(self.ablauf("leere_datei"), {"ok": "true", "fern": f"[{EIGENE_DATEI}, {FREMDE_DATEI}]", "lokal": "true"})


class WidgetStand(JavaLauf):
    """Widget.zeichnen aus dem gemerkten Stand, auch am Tag nach der letzten Meldung der Seite."""

    def test_pause_von_gestern_gilt_nicht_mehr(self):
        """Pause gemacht, App nicht mehr geöffnet, am nächsten Tag zeichnet das System neu (Neustart). Eine Pause gilt nur für heute (mobil/README, pauseHeute
        in stempeluhr.js): „Weiter“ bucht dann nichts, und die Kommen-Knöpfe fehlen."""
        aus = self.ablauf("pause_gestern")
        self.assertEqual(aus["sichtbar"], "[widget_kommen_dst, widget_kommen_ho, widget_kopf]")
        self.assertIn("widget_keine_uhr", aus["stand"])

    def test_pause_von_heute(self):
        aus = self.ablauf("pause_heute")
        self.assertEqual(aus["sichtbar"], "[widget_kopf, widget_weiter]")
        self.assertIn("widget_pause_seit", aus["stand"])

    def test_uhr_ueber_mitternacht_mit_datum(self):
        """Eine laufende Uhr von gestern bleibt stehen, mit Datum und einer Dauer über 24 Stunden."""
        aus = self.ablauf("uhr_gestern")
        self.assertEqual(aus["sichtbar"], "[widget_dauer_lang, widget_gehen, widget_kopf, widget_pause]")     # ab 24 Stunden zählt das Chronometer (die Uhrzeit-Anzeige liefe über)
        self.assertRegex(aus["stand"], r"\d\d\.\d\d\., \d\d:\d\d")
        self.assertEqual(aus["dauer_lang"], "chronometer")
        self.assertEqual(aus["dauer_zone"], "null")

    def test_null_minuten_und_uhr_vor_pause(self):
        aus = self.ablauf("null_minuten")
        self.assertEqual(self.ablauf("dauer_anzeige", "0")["angezeigt"], "00:00")
        self.assertNotIn("widget_weiter", aus["sichtbar"])


class WidgetDauerAnzeige(JavaLauf):
    """Durchgang 11: Die Dauer zählt der Startbildschirm selbst weiter (TextClock mit fester Zeitzone „jetzt minus Beginn“), kein Alarm je Minute:
    im Akku-Sparmodus schiebt Android Alarme auf, die Anzeige stand still."""

    def test_anzeige_gleich_der_dauer_in_jeder_minute_bis_zum_tagesrand(self):
        """0, 1, 59, 60, 61 Minuten, 12 Stunden und 23:58: Die Uhr der Zone zeigt genau Stunden und Minuten seit dem Beginn (wie bisher „03:20“)."""
        for m in (0, 1, 59, 60, 61, 200, 719, 1438):   # 1438 statt 1439: Python- und Java-Uhr laufen getrennt, bei 1439 kippt ein Minutenwechsel dazwischen auf 1440 (flackerte)
            aus = self.ablauf("dauer_anzeige", str(m))
            self.assertEqual(aus["angezeigt"], aus["erwartet"], f"{m} Minuten")
            self.assertEqual(aus["dauer_lang"], "null")

    def test_beginn_in_der_zukunft_zeigt_null_statt_23_59(self):
        """Gerundeter Beginn eine Minute voraus (Uhr des Geräts zurückgestellt, Rundung): die Uhr zeigt 00:00, nicht 23:59 (das war „nie negativ“ der Textanzeige)."""
        self.assertEqual(self.ablauf("dauer_anzeige", "-1")["angezeigt"], "00:00")

    def test_ab_24_stunden_zaehlt_das_chronometer(self):
        """Ab genau 24 Stunden wäre die Uhrzeit-Anzeige wieder bei 00:00: dort zeigt das Chronometer des Systems (Stunden über 24), die Uhr ist aus."""
        aus = self.ablauf("dauer_anzeige", "1440")
        self.assertEqual((aus["angezeigt"], aus["dauer_lang"]), ("-", "chronometer"))

    def test_grenze_nach_24_stunden_ist_ein_einzelner_ungenauer_alarm(self):
        """Unter 24 Stunden steht genau ein einmaliger Alarm (Wechsel zum Chronometer), kein Takt; ab 24 Stunden keiner."""
        self.assertEqual(self.ablauf("dauer_anzeige", "5")["alarme"], "[grenze]")
        self.assertEqual(self.ablauf("dauer_anzeige", "1500")["alarme"], "[]")

    def test_zeitzone_ueber_die_zeitumstellung_und_den_tageswechsel(self):
        """Feste Zeitpunkte (UTC): Beginn in der Herbstnacht der Umstellung (2026-10-24 22:30 UTC) und Beginn kurz vor Mitternacht, Blick Stunden später
        über die Umstellung bzw. den Tageswechsel: Die Zone ist ein fester Versatz, nichts springt."""
        for beginn, bis in (("2026-10-24T22:30:00Z", "2026-10-25T03:45:00Z"), ("2026-12-31T23:59:00Z", "2027-01-01T00:00:00Z"),
                            ("2028-02-28T23:30:00Z", "2028-02-29T10:00:00Z"), ("2026-03-28T23:00:00Z", "2026-03-29T05:30:00Z"), ("1970-01-01T00:01:00Z", "1970-01-01T05:00:00Z")):
            b, e = (int(datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp() * 1000) for t in (beginn, bis))
            aus = self.ablauf("dauer_fest", str(b), str(e))
            self.assertEqual(aus["angezeigt"], aus["erwartet"], f"{beginn} bis {bis}")

    def test_zone_im_zulaessigen_bereich(self):
        """Der Versatz ist höchstens 12 Stunden (GMT+hh:mm oder GMT-hh:mm, zweistellig), auch bei Beginn genau um 00:00 UTC: Android 17 kennt über java.time nur
        Versätze bis 18 Stunden und fiele sonst auf die Zone des Geräts zurück (Emulator API 37 zeigte die Uhrzeit statt der Dauer, 27.12.2026)."""
        for beginn in (0, 60_000, 86_340_000, 86_400_000, 1_798_761_600_000):
            zone = self.ablauf("dauer_fest", str(beginn), str(beginn + 3_600_000))["zone"]
            self.assertRegex(zone, r"^GMT[+-](0\d|1[0-2]):[0-5]\d$")

    def test_dauer_stimmt_zu_jeder_stunde_des_tages(self):
        """Beginn zu jeder vollen Stunde und 37 Minuten UTC (auch nach 18:00 UTC, wo der Versatz über 18 Stunden läge), Blick 5:23 Stunden später: Die Uhr der
        Zone zeigt Stunden und Minuten seit dem Beginn, die Zone liegt im Bereich von java.time (höchstens 18 Stunden)."""
        tag = 1_798_761_600_000                                      # 2027-01-01 00:00 UTC
        for stunde in range(24):
            b = tag + (stunde * 60 + 37) * 60_000
            aus = self.ablauf("dauer_fest", str(b), str(b + (5 * 60 + 23) * 60_000))
            self.assertEqual(aus["angezeigt"], aus["erwartet"], f"Beginn {stunde}:37 UTC")
            m = re.match(r"^GMT([+-])(\d\d):(\d\d)$", aus["zone"])
            self.assertTrue(m and int(m.group(2)) * 60 + int(m.group(3)) <= 18 * 60, aus["zone"])

    def test_layout_und_text_ohne_veraltete_dauer(self):
        """Das Layout rechnet im 24-Stunden-Muster „HH:mm“ (auch bei 12-Stunden-Anzeige des Geräts); der Vorlesetext nennt keine feste Dauer mehr."""
        layout = _lesen(HAUPT, "res", "layout", "widget.xml")
        self.assertRegex(layout, r'<TextClock[^>]*android:id="@\+id/widget_dauer"')
        self.assertIn('android:format24Hour="HH:mm"', layout)
        self.assertIn('android:format12Hour="HH:mm"', layout)
        self.assertRegex(layout, r'<Chronometer[^>]*android:id="@\+id/widget_dauer_lang"')
        self.assertNotIn("widget_dauer_name", _lesen(HAUPT, "res", "values", "strings.xml"))
        self.assertNotIn("setContentDescription", _ohne_kommentare(_lesen(JAVA, "Widget.java")))

    def test_dauer_hat_feste_beschriftung_fuer_talkback(self):
        """Beide Dauer-Ansichten tragen die feste Beschriftung „Dauer“ (kein Zahlenwert), sonst liest TalkBack nur „08:15“."""
        layout = _lesen(HAUPT, "res", "layout", "widget.xml")
        for ident in ("widget_dauer", "widget_dauer_lang"):
            with self.subTest(ident=ident):
                self.assertRegex(layout, r'android:id="@\+id/' + ident + r'"[^>]*android:contentDescription="@string/widget_dauer_beschriftung"')
        self.assertIn('name="widget_dauer_beschriftung">Dauer<', _lesen(HAUPT, "res", "values", "strings.xml"))


class WidgetKachel(JavaLauf):
    """Widget wie die Kachel „Heute“ (Wunsch des Entwicklers 27.12.2026): Kopfzeile „Zeiterfassung“ mit Zustand, Fußzeile mit Soll und Ist; die Zahlen kommen fertig
    von der Seite (tagSetzen), die Hülle formatiert nur."""

    def fuss(self, zustand, soll, ist, stand="heute", hoehe=0, schrift=1, quer=False):
        """Ablauf „fuss“: Zustand der Uhr (aus, laeuft, pause), gemeldetes Tagessoll und Ist in Minuten, Stand der Meldung, Höhe in dp, Systemschrift."""
        aus = self.ablauf("fuss", zustand, str(soll), str(ist), stand, str(hoehe), str(schrift), *(["quer"] if quer else []))
        return {**aus, "fuss": aus["fuss"] or "-"}                      # leer = Fußzeile ausgeblendet

    def test_ohne_uhr_ist_und_soll_von_heute(self):
        """Ohne laufende Uhr: „Heute 04:12 von 08:00“ (252 und 480 Minuten); auch in einer Pause."""
        for zustand in ("aus", "pause"):
            self.assertEqual(self.fuss(zustand, 480, 252)["fuss"], "widget_fuss_ist[04:12, 08:00]", zustand)

    def test_mit_uhr_soll_und_erreicht_um(self):
        """Mit laufender Uhr an einem Soll-Tag: „Soll 08:00 · erreicht um …“, das Ist der Meldung zählt nicht mit (es veraltete jede Minute)."""
        aus = self.fuss("laeuft", 480, -1)
        self.assertRegex(aus["fuss"], r"^widget_fuss_soll\[08:00\] · widget_fuss_erreicht\[\d\d:\d\d\]$")
        self.assertEqual(aus["zustand"], "widget_zustand_laeuft[]")
        self.assertRegex(self.fuss("laeuft", 480, 252)["fuss"], r"^widget_fuss_soll\[08:00\] · ")

    def test_freier_tag(self):
        """Tagessoll 0: „Kein Arbeitstag“, mit und ohne Uhr."""
        for zustand in ("aus", "laeuft"):
            self.assertEqual(self.fuss(zustand, 0, 0)["fuss"], "widget_fuss_frei[]", zustand)

    def test_werte_von_gestern_und_fehlende_meldung(self):
        """Eine Meldung von gestern wird nicht gezeigt (die App wurde seitdem nicht geöffnet); ohne Meldung fehlt die Fußzeile ganz, mit Uhr bleibt „erreicht um“."""
        self.assertEqual(self.fuss("aus", 480, 252, "gestern")["fuss"], "-")
        self.assertEqual(self.fuss("aus", 480, 252, "keiner")["fuss"], "-")
        self.assertRegex(self.fuss("laeuft", 480, -1, "gestern")["fuss"], r"^widget_fuss_erreicht\[")
        self.assertEqual(self.fuss("aus", 0, 0, "gestern")["fuss"], "-")

    def test_unbekanntes_und_ungueltiges_wird_nicht_gezeigt(self):
        """Abwesenheit (-1) und Werte außerhalb eines Tages gelten als unbekannt; nur das Soll bleibt, wenn das Ist fehlt."""
        self.assertEqual(self.fuss("aus", -1, 100)["fuss"], "-")
        self.assertEqual(self.fuss("aus", 480, -1)["fuss"], "widget_fuss_soll[08:00]")
        self.assertEqual(self.fuss("aus", 480, 99999)["fuss"], "widget_fuss_soll[08:00]")
        self.assertEqual(self.fuss("aus", 0, 0)["fuss"], "widget_fuss_frei[]")
        self.assertEqual(self.fuss("aus", 480, 0)["fuss"], "widget_fuss_ist[00:00, 08:00]")

    def test_ist_veraltet_nicht_nach_gehen(self):
        """Die Seite meldete das Ist, dann lief die Uhr und wurde beendet: Das alte Ist darf nicht wieder erscheinen (nur das Soll), bis die Seite neu meldet."""
        aus = self.ablauf("ist_nach_gehen")
        self.assertRegex(aus["laeuft"], r"^widget_fuss_soll\[08:00\]$")
        self.assertEqual(aus["fuss"], "widget_fuss_soll[08:00]")

    def test_kopfzeile_und_zustand(self):
        """Der Kopf nennt „läuft“, „Pause“ oder nichts."""
        self.assertEqual(self.fuss("aus", 480, 0)["zustand"], "widget_zustand_aus[]")
        self.assertEqual(self.fuss("pause", 480, 0)["zustand"], "widget_zustand_pause[]")

    def test_bei_kleiner_hoehe_faellt_zuerst_der_kopf_dann_der_fuss_weg(self):
        """Höhen in dp bei Schrift 100 %: ab 148 beides, 130 bis 147 nur die Fußzeile, darunter weder noch; bei 200 % Systemschrift keines von beiden."""
        def sicht(hoehe, schrift=1):
            """Sichtbar: (Kopfzeile, Fußzeile) bei der Höhe in dp und der Systemschrift."""
            aus = self.fuss("aus", 480, 252, hoehe=hoehe, schrift=schrift)
            return "widget_kopf" in aus["sichtbar"], aus["fuss"] != "-"
        self.assertEqual(sicht(0), (True, True))
        self.assertEqual(sicht(160), (True, True))
        self.assertEqual(sicht(148), (True, True))
        self.assertEqual(sicht(147), (False, True))
        self.assertEqual(sicht(130), (False, True))
        self.assertEqual(sicht(129), (False, False))
        self.assertEqual(sicht(300, 2), (False, False))
        self.assertEqual(sicht(300, 1.3), (True, True))

    def test_hochformat_nimmt_max_querformat_min(self):
        """Der Launcher nennt die Höhe im Hochformat als „max“ und im Querformat als „min“ (Emulator API 37: min 107 dp bei 202 dp wirklicher Höhe): Die
        Attrappe liefert nur für den passenden Schlüssel die Höhe, sonst 1 dp, das beides ausblendete."""
        self.assertIn("widget_kopf", self.fuss("aus", 480, 252, hoehe=160)["sichtbar"])
        self.assertIn("widget_kopf", self.fuss("aus", 480, 252, hoehe=160, quer=True)["sichtbar"])

    def test_layout_und_quelltext(self):
        """Kopf, Zustand und Fuß im Layout, Farbe gedämpft in Hell und Dunkel; die Seite meldet über tagMelden; kein Alarm, keine Nachrechnung in der Hülle."""
        layout = _lesen(HAUPT, "res", "layout", "widget.xml")
        for kennung in ("widget_kopf", "widget_zustand", "widget_fuss"):
            self.assertIn(f'android:id="@+id/{kennung}"', layout)
        self.assertNotIn("widget_soll", layout)
        for ordner in ("values", "values-night"):
            self.assertIn('name="widget_text_leise"', _lesen(HAUPT, "res", ordner, "widget.xml"))
        self.assertIn("public void tagMelden(long soll, long ist)", _lesen(JAVA, "MainActivity.java"))
        self.assertIn("onAppWidgetOptionsChanged", _lesen(JAVA, "Widget.java"))


class ErinnerungAblauf(JavaLauf):
    """Erinnerung und laufende Meldung: Neustart, Doze, Rechte, Gehen auf einem anderen Gerät."""

    def test_neustart_vor_dem_zeitpunkt_plant_beide_alarme(self):
        for api, genau in (("24", "genau"), ("30", "genau"), ("31", "fenster"), ("36", "fenster")):
            with self.subTest(api=api):
                self.assertEqual(self.ablauf("neustart_vorher", api)["alarme"], f"[{genau}, ruhe]")

    def test_neustart_am_naechsten_tag_plant_nichts(self):
        self.assertEqual(self.ablauf("neustart_gestern")["alarme"], "[]")

    def test_zwei_alarme_eine_meldung_auch_nach_neustart(self):
        self.assertEqual(self.ablauf("neustart_gezeigt"), {"meldungen": "1", "alarme": "[]"})

    def test_gehen_auf_anderem_geraet(self):
        self.assertEqual(self.ablauf("woanders_gegangen")["meldungen"], "0")

    def test_recht_nachtraeglich_erteilt(self):
        self.assertEqual(self.ablauf("recht_spaeter"), {"ohne": "0", "meldungen": "1"})

    def test_neue_uhr_am_selben_tag_erinnert_wieder(self):
        self.assertEqual(self.ablauf("neue_uhr"), {"da": "false", "alarme": "[]", "meldungen": "2"})

    def test_widerruf_nimmt_die_laufende_meldung_weg(self):
        self.assertEqual(self.ablauf("meldung_widerrufen"), {"erst": "[2]", "dann": "[]"})


def _abgesichert(java: str, stelle: int, fehler: str) -> bool:
    """Steht stelle in einem try-Block (gleich wie tief), dessen catch einen der Fehlertypen fehler (Regex) fängt?"""
    tiefe = 0
    for i in range(stelle, -1, -1):
        tiefe += {"}": 1, "{": -1}.get(java[i], 0)
        if tiefe < 0:                                       # Anfang eines umschließenden Blocks
            tiefe = 0
            ende = i + 1 + len(_block(java[i:], "{"))
            if re.search(r"\btry\s*$", java[:i]) and re.match(r"\}(\s*catch \([^)]*\) \{[^}]*\})*?\s*catch \([^)]*\b(" + fehler + r")\b", java[ende:]):
                return True
    return False


class MainActivityRand(unittest.TestCase):
    """Fehlende Systemteile und Neuaufbau."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare."""
        self.java = _ohne_kommentare(_lesen(JAVA, "MainActivity.java"))

    def test_pruefer_erkennt_vorhandene_absicherung(self):
        """Gegenprobe zu _abgesichert: Das Öffnen im Browser ist seit Fund 8 abgesichert."""
        self.assertTrue(_abgesichert(self.java, self.java.index("startActivity(new Intent(Intent.ACTION_VIEW, u))"), "ActivityNotFoundException"))

    def test_auswahl_ohne_dateien_app_stuerzt_nicht_ab(self):
        """Ohne „Dateien“-App (deaktiviert, Arbeitsprofil, Kiosk) wirft startActivityForResult ActivityNotFoundException: Hinweis statt Absturz, wie beim Browser."""
        stellen = [m.start() for m in re.finditer(r"\bstartActivityForResult\(", self.java)]
        self.assertTrue(stellen)
        offen = [self.java[s:].split("\n")[0] for s in stellen if not _abgesichert(self.java, s, "ActivityNotFoundException|RuntimeException")]
        self.assertEqual(offen, [])

    def test_fehlende_webview_stuerzt_nicht_ab(self):
        """Ist die WebView deaktiviert oder wird sie gerade aktualisiert, wirft new WebView(…) eine RuntimeException. webViewZuAlt fängt den Fall nur für die
        Versionsfrage ab und lässt den Start dann weiterlaufen."""
        self.assertTrue(_abgesichert(self.java, self.java.index("new WebView(this)"), "RuntimeException|Exception"), "new WebView(this) ohne catch")

    def test_wartender_kurzbefehl_uebersteht_den_neuaufbau(self):
        """Widget „Gehen“, der Start scheitert, „Erneut versuchen“ (recreate): onCreate nimmt den Intent mit zustand nicht noch einmal, die Buchung ist still verloren.
        Erlaubt ist ein statisches Feld oder der gesicherte Zustand."""
        statisch = re.search(r"\bstatic (volatile )?String kurzbefehlOffen\b", self.java)
        gesichert = "kurzbefehlOffen" in _rumpf(self.java, "protected void onSaveInstanceState(")
        self.assertTrue(statisch or gesichert, "kurzbefehlOffen geht bei recreate() verloren")


if __name__ == "__main__":
    unittest.main()
