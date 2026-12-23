import type { Measurement } from "./api";

const de = {
  title: "Ihr Gesundheitsassistent",
  talk: "Sprechen",
  voice: {
    done: "Fertig",
    example: "Sagen Sie zum Beispiel: „Mein Blutdruck ist 130 zu 80“.",
    heard: "Verstanden:",
    confirm: "Soll ich das speichern? Ja oder Nein?",
    yes: "Ja, speichern",
    no: "Nein",
    discarded: "Nicht gespeichert.",
    nothing: "Ich habe nichts gehört.",
    unclear: "Das habe ich nicht verstanden. Es wurde nichts gespeichert.",
    emergency: "Ist es ein Notfall? Rufen Sie jetzt 112 an. Diese App kann 112 nicht für Sie anrufen.",
    dismiss: "Kein Notfall",
    noMicrophone: "Das Mikrofon ist nicht verfügbar.",
    say: { upper: "oberer Wert", lower: "unterer Wert", pulse: "Puls" },
    takeDoses: "Als eingenommen markieren:",
    noDose: "Es ist keine Einnahme offen.",
    notTaken: "Sie haben das Medikament nicht als eingenommen gemeldet. Es wurde nichts markiert.",
    check: "Bitte prüfen Sie die Zahlen und tippen Sie auf Speichern, wenn sie stimmen.",
    rejected: "Eine Zahl habe ich nicht sicher verstanden. Sie wurde nicht übernommen. Bitte sagen Sie den Wert noch einmal.",
    symptoms: { dizziness: "Schwindel", headache: "Kopfschmerzen", nausea: "Übelkeit", chest_pain: "Brustschmerzen", dyspnea: "Atemnot", fatigue: "Müdigkeit", cough: "Husten", fever: "Fieber" },
    unavailable: "Die Spracherkennung ist zurzeit nicht verfügbar.",
  },
  emergency: "Notruf 112",
  onCall: "Ärztlicher Bereitschafts\u00addienst",
  login: "Anmelden",
  register: "Konto erstellen",
  logout: "Abmelden",
  email: "E-Mail",
  password: "Passwort",
  passwordHint: "Mindestens 10 Zeichen",
  showPassword: "Passwort anzeigen",
  fullName: "Vor- und Nachname",
  consent:
    "Ich willige ein, dass meine Gesundheitsdaten (Messwerte, Medikamente, Beschwerden) verschlüsselt gespeichert und für diesen Assistenten verarbeitet werden. Ich kann diese Einwilligung jederzeit widerrufen.",
  medication: {
    today: "Heute einnehmen", spoken: "Zeit für Ihre Medikamente. Bitte schauen Sie auf den Bildschirm.", spokenAgain: "Erinnerung: Sie haben Ihre Medikamente noch nicht bestätigt.", zone: "Uhrzeiten in der Zeitzone:", nothingToday: "Für heute ist nichts geplant.", heading: "Meine Medikamente",
    name: "Name des Medikaments", dose: "Dosis (z. B. 1 Tablette)", time: "Uhrzeit", addTime: "Weitere Uhrzeit", add: "Medikament hinzufügen",
    take: "Eingenommen", skip: "Heute auslassen", notifyOn: "Erinnerungen einschalten", notifyOff: "Erinnerungen ausschalten",
    notifyFailed: "Erinnerungen sind auf diesem Gerät nicht möglich.",
    state: { upcoming: "Später", due: "Jetzt fällig", missed: "Verpasste Einnahme – nicht bestätigt", taken: "Eingenommen ✓", skipped: "Ausgelassen" },
  },
  contacts: { heading: "Notfallkontakte", email: "E-Mail (optional)", telegram: "Telegram-Chat-ID (optional)", share: "Bei kritischen Werten und nicht bestätigten Medikamenten dürfen meine Kontakte benachrichtigt werden, mit Messwerten und Uhrzeit.", name: "Name", phone: "Telefonnummer", relation: "Beziehung (z. B. Sohn)", add: "Kontakt hinzufügen" },
  alert: {
    notify: "Meine Kontakte benachrichtigen",
    question: "Soll ich Ihren Kontakten eine Nachricht schicken?",
    yes: "Ja, benachrichtigen",
    no: "Nein",
    call: "Anrufen:",
    critical: "Kritischer Wert. Wenn es Ihnen schlecht geht, rufen Sie sofort 112 an.",
    reached: "Die Nachricht wurde verschickt. Ob sie gelesen wurde, ist nicht bekannt.",
    nobody: "Niemand wurde bestätigt benachrichtigt. Bitte rufen Sie selbst an.",
    noContacts: "Sie haben noch keine Notfallkontakte. Rufen Sie 112 an.",
    status: { pending: "Wird gesendet …", sent: "Nachricht verschickt", simulated: "TESTBETRIEB: nichts verschickt", failed: "NICHT verschickt" },
  },
  report: { heading: "Bericht für den Arzt", pdf: "PDF für den Arzt (Deutsch)", fhir: "FHIR-Datei", days: "Tage", language: "Sprache des Berichts", create: "Bericht erstellen", print: "Drucken / als PDF speichern", close: "Schließen" },
  newMeasurement: "Neuer Eintrag",
  pressure: "Blutdruck",
  glucose: "Blutzucker",
  symptom: "Beschwerden",
  systolic: "Oberer Wert (systolisch)",
  diastolic: "Unterer Wert (diastolisch)",
  pulse: "Puls (freiwillig)",
  mgdl: "Blutzucker in mg/dl",
  fasting: "Nüchtern gemessen",
  note: "Was spüren Sie?",
  save: "Speichern",
  saved: "Gespeichert.",
  history: "Meine Einträge",
  empty: "Noch keine Einträge.",
  remove: "Löschen",
  confirmRemove: "Wirklich löschen?",
  loading: "Bitte warten …",
  errors: {
    offline: "Keine Verbindung.",
    credentials: "E-Mail oder Passwort ist falsch.",
    consent: "Ohne Einwilligung kann nichts gespeichert werden.",
    taken: "Mit dieser E-Mail ist keine Registrierung möglich.",
    invalid: "Bitte prüfen Sie Ihre Eingaben.",
    tooMany: "Zu viele Versuche. Bitte warten Sie 15 Minuten.",
    server: "Etwas ist schiefgelaufen. Bitte versuchen Sie es später.",
  },
};

export type Text = typeof de;
export type Language = "de" | "tr" | "en";

const tr: Text = {
  title: "Sağlık Asistanınız",
  talk: "Konuş",
  voice: {
    done: "Bitti",
    example: "Örneğin şöyle deyin: „Tansiyonum 13'e 8“.",
    heard: "Duyduğum:",
    confirm: "Kaydedeyim mi? Evet mi, hayır mı?",
    yes: "Evet, kaydet",
    no: "Hayır",
    discarded: "Kaydedilmedi.",
    nothing: "Bir şey duymadım.",
    unclear: "Anlayamadım. Hiçbir şey kaydedilmedi.",
    emergency: "Acil bir durum mu? Hemen 112'yi arayın. Bu uygulama 112'yi sizin yerinize arayamaz.",
    dismiss: "Acil değil",
    noMicrophone: "Mikrofon kullanılamıyor.",
    say: { upper: "büyük", lower: "küçük", pulse: "nabız" },
    takeDoses: "Alındı olarak işaretlenecek:",
    noDose: "Bekleyen bir ilaç dozu yok.",
    notTaken: "İlacı almadığınızı söylediniz. Hiçbir şey işaretlenmedi.",
    check: "Lütfen sayıları kontrol edin, doğruysa Kaydet düğmesine basın.",
    rejected: "Bir sayıyı güvenle anlayamadım, onu almadım. Lütfen değeri tekrar söyleyin.",
    symptoms: { dizziness: "Baş dönmesi", headache: "Baş ağrısı", nausea: "Mide bulantısı", chest_pain: "Göğüs ağrısı", dyspnea: "Nefes darlığı", fatigue: "Halsizlik", cough: "Öksürük", fever: "Ateş" },
    unavailable: "Sesli tanıma şu anda kullanılamıyor.",
  },
  emergency: "Acil 112",
  onCall: "Nöbetçi doktor",
  login: "Giriş yap",
  register: "Hesap oluştur",
  logout: "Çıkış",
  email: "E-posta",
  password: "Parola",
  passwordHint: "En az 10 karakter",
  showPassword: "Parolayı göster",
  fullName: "Ad ve soyad",
  consent:
    "Sağlık verilerimin (ölçümler, ilaçlar, şikâyetler) şifreli saklanmasını ve bu asistan için işlenmesini kabul ediyorum. Bu rızayı istediğim zaman geri çekebilirim.",
  medication: {
    today: "Bugün alınacaklar", spoken: "İlaç zamanı. Lütfen ekrana bakın.", spokenAgain: "Hatırlatma: İlacınızı henüz onaylamadınız.", zone: "Saatler şu saat dilimine göre:", nothingToday: "Bugün için planlanan ilaç yok.", heading: "İlaçlarım",
    name: "İlacın adı", dose: "Doz (örn. 1 tablet)", time: "Saat", addTime: "Saat ekle", add: "İlaç ekle",
    take: "Aldım", skip: "Bugün atla", notifyOn: "Hatırlatmaları aç", notifyOff: "Hatırlatmaları kapat",
    notifyFailed: "Bu cihazda hatırlatma açılamadı.",
    state: { upcoming: "Daha sonra", due: "Şimdi alınmalı", missed: "Cevapsız ilaç: onaylanmadı", taken: "Alındı ✓", skipped: "Atlandı" },
  },
  contacts: { heading: "Acil durum kişileri", email: "E-posta (isteğe bağlı)", telegram: "Telegram sohbet numarası (isteğe bağlı)", share: "Kritik değerlerde ve onaylanmayan ilaçlarda yakınlarıma ölçüm değerleri ve saatiyle haber verilebilir.", name: "Adı", phone: "Telefon numarası", relation: "Yakınlığı (örn. oğlum)", add: "Kişi ekle" },
  alert: {
    notify: "Yakınlarıma haber ver",
    question: "Yakınlarınıza mesaj göndereyim mi?",
    yes: "Evet, haber ver",
    no: "Hayır",
    call: "Ara:",
    critical: "Kritik değer. Kendinizi kötü hissediyorsanız hemen 112'yi arayın.",
    reached: "Mesaj gönderildi. Okunup okunmadığı bilinmiyor.",
    nobody: "Kimseye haber verildiği doğrulanamadı. Lütfen kendiniz arayın.",
    noContacts: "Henüz acil durum kişiniz yok. 112'yi arayın.",
    status: { pending: "Gönderiliyor …", sent: "Mesaj gönderildi", simulated: "DENEME: hiçbir şey gönderilmedi", failed: "GÖNDERİLEMEDİ" },
  },
  report: { heading: "Doktor raporu", pdf: "Almanca PDF indir", fhir: "FHIR dosyası indir", days: "gün", language: "Rapor dili", create: "Rapor oluştur", print: "Yazdır / PDF olarak kaydet", close: "Kapat" },
  newMeasurement: "Yeni kayıt",
  pressure: "Tansiyon",
  glucose: "Kan şekeri",
  symptom: "Şikâyet",
  systolic: "Büyük tansiyon",
  diastolic: "Küçük tansiyon",
  pulse: "Nabız (isteğe bağlı)",
  mgdl: "Kan şekeri (mg/dl)",
  fasting: "Aç karnına ölçüldü",
  note: "Ne hissediyorsunuz?",
  save: "Kaydet",
  saved: "Kaydedildi.",
  history: "Kayıtlarım",
  empty: "Henüz kayıt yok.",
  remove: "Sil",
  confirmRemove: "Silinsin mi?",
  loading: "Lütfen bekleyin …",
  errors: {
    offline: "Bağlantı yok.",
    credentials: "E-posta veya parola yanlış.",
    consent: "Rıza olmadan kayıt yapılamaz.",
    taken: "Bu e-posta ile kayıt yapılamıyor.",
    invalid: "Lütfen girdiklerinizi kontrol edin.",
    tooMany: "Çok fazla deneme. Lütfen 15 dakika bekleyin.",
    server: "Bir sorun oluştu. Lütfen daha sonra deneyin.",
  },
};

const en: Text = {
  title: "Your Health Assistant",
  talk: "Speak",
  voice: {
    done: "Done",
    example: "For example, say: “My blood pressure is 130 over 80”.",
    heard: "I heard:",
    confirm: "Shall I save this? Yes or no?",
    yes: "Yes, save",
    no: "No",
    discarded: "Not saved.",
    nothing: "I did not hear anything.",
    unclear: "I did not understand. Nothing was saved.",
    emergency: "Is this an emergency? Call 112 now. This app cannot call 112 for you.",
    dismiss: "No emergency",
    noMicrophone: "The microphone is not available.",
    say: { upper: "upper value", lower: "lower value", pulse: "pulse" },
    takeDoses: "Will be marked as taken:",
    noDose: "No dose is waiting.",
    notTaken: "You said you did not take the medication. Nothing was marked.",
    check: "Please check the numbers and tap Save if they are right.",
    rejected: "I could not reliably understand one number, so I left it out. Please say the value again.",
    symptoms: { dizziness: "Dizziness", headache: "Headache", nausea: "Nausea", chest_pain: "Chest pain", dyspnea: "Shortness of breath", fatigue: "Tiredness", cough: "Cough", fever: "Fever" },
    unavailable: "Speech recognition is currently unavailable.",
  },
  emergency: "Emergency 112",
  onCall: "On-call doctor",
  login: "Sign in",
  register: "Create account",
  logout: "Sign out",
  email: "E-mail",
  password: "Password",
  passwordHint: "At least 10 characters",
  showPassword: "Show password",
  fullName: "First and last name",
  consent:
    "I agree that my health data (measurements, medication, symptoms) is stored encrypted and processed for this assistant. I can withdraw this consent at any time.",
  medication: {
    today: "To take today", spoken: "Time for your medication. Please look at the screen.", spokenAgain: "Reminder: you have not confirmed your medication yet.", zone: "Times are in this time zone:", nothingToday: "Nothing is planned for today.", heading: "My medication",
    name: "Medication name", dose: "Dose (e.g. 1 tablet)", time: "Time", addTime: "Add time", add: "Add medication",
    take: "Taken", skip: "Skip today", notifyOn: "Turn reminders on", notifyOff: "Turn reminders off",
    notifyFailed: "Reminders cannot be enabled on this device.",
    state: { upcoming: "Later", due: "Due now", missed: "Missed dose: not confirmed", taken: "Taken ✓", skipped: "Skipped" },
  },
  contacts: { heading: "Emergency contacts", email: "E-mail (optional)", telegram: "Telegram chat ID (optional)", share: "For critical values and unconfirmed medication my contacts may be notified, with the values and time.", name: "Name", phone: "Phone number", relation: "Relationship (e.g. son)", add: "Add contact" },
  alert: {
    notify: "Notify my contacts",
    question: "Shall I send a message to your contacts?",
    yes: "Yes, notify",
    no: "No",
    call: "Call:",
    critical: "Critical value. If you feel unwell, call 112 now.",
    reached: "The message was sent. It is not known whether it was read.",
    nobody: "Nobody was confirmed as notified. Please call yourself.",
    noContacts: "You have no emergency contacts yet. Call 112.",
    status: { pending: "Sending …", sent: "Message sent", simulated: "TEST MODE: nothing was sent", failed: "NOT sent" },
  },
  report: { heading: "Report for your doctor", pdf: "Download German PDF", fhir: "Download FHIR file", days: "days", language: "Report language", create: "Create report", print: "Print / save as PDF", close: "Close" },
  newMeasurement: "New entry",
  pressure: "Blood pressure",
  glucose: "Blood sugar",
  symptom: "Symptoms",
  systolic: "Upper value (systolic)",
  diastolic: "Lower value (diastolic)",
  pulse: "Pulse (optional)",
  mgdl: "Blood sugar in mg/dl",
  fasting: "Measured fasting",
  note: "What do you feel?",
  save: "Save",
  saved: "Saved.",
  history: "My entries",
  empty: "No entries yet.",
  remove: "Delete",
  confirmRemove: "Really delete?",
  loading: "Please wait …",
  errors: {
    offline: "No connection.",
    credentials: "Wrong e-mail or password.",
    consent: "Nothing can be saved without consent.",
    taken: "Registration is not possible with this e-mail.",
    invalid: "Please check your input.",
    tooMany: "Too many attempts. Please wait 15 minutes.",
    server: "Something went wrong. Please try again later.",
  },
};

export const TEXT: Record<Language, Text> = { de, tr, en };
export const POLICY_VERSION = "2026-12";

export function errorText(text: Text, status: number): string {
  const byStatus: Record<number, string> = {
    0: text.errors.offline,
    401: text.errors.credentials,
    403: text.errors.consent,
    409: text.errors.taken,
    422: text.errors.invalid,
    429: text.errors.tooMany,
  };
  return byStatus[status] ?? text.errors.server;
}

export function spoken(text: Text, item: Measurement): string {
  if (item.kind === "blood_pressure") {
    const pulse = item.pulse ? `, ${text.voice.say.pulse} ${item.pulse}` : "";
    return `${text.pressure}: ${text.voice.say.upper} ${item.systolic}, ${text.voice.say.lower} ${item.diastolic}${pulse}`;
  }
  if (item.kind === "blood_glucose") {
    return `${text.glucose}: ${item.mg_dl}${item.fasting ? `, ${text.fasting}` : ""}`;
  }
  return `${text.symptom}: ${item.text}`;
}

export function describe(text: Text, item: Measurement): string {
  if (item.kind === "blood_pressure") {
    const pulse = item.pulse ? ` · ♥ ${item.pulse}` : "";
    return `${text.pressure}: ${item.systolic}/${item.diastolic}${pulse}`;
  }
  if (item.kind === "blood_glucose") {
    return `${text.glucose}: ${item.mg_dl} mg/dl${item.fasting ? ` (${text.fasting})` : ""}`;
  }
  return `${text.symptom}: ${item.text}`;
}
