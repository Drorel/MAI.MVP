# MAI.MVP — Methodology And I

[עברית](#עברית)

MAI enforces a methodology for the conversation between a human and an LLM. You keep working in Claude Code, Codex or Gemini (Antigravity CLI). MAI runs behind the app: it gives the assistant a working method, checks your rules in the conversation, makes the assistant record how it checked its work, and holds actions such as push and publish until you approve them. MAI is not an agent, a chat or a model.

**This is a preview:** MAI.MVP ("Most Valuable Player") v0.6.0, for Windows only. In the program itself the name is short: MAI.

## Install

You need Windows 10 or 11 (64-bit), and the Claude app (Code tab), Claude Code, Codex or Antigravity CLI (`agy`, for Gemini), signed in. For Claude, update Claude Code first: MAI does not run in an old version, and `START-HERE.txt` in the package names the oldest one that works. You do not need Python.

1. Download `MAI-Setup-v0.6.0.zip` from [Releases](https://github.com/Drorel/MAI.MVP/releases/) and extract it.
2. Double-click `Install-MAI.cmd`. The package is not digitally signed, so Windows may show a warning.
3. In the MAI window, choose your project folder and your app.
4. Open a new conversation in exactly that folder. In Codex, write `/hooks` once and approve MAI's hooks. In Antigravity, trust the folder when asked; the assistant says in its first reply that MAI is active.

The package brings its own Python and does not touch any other Python on the computer. MAI also adds icons on the desktop and in the Start menu, hook settings in each project you choose, and, for Claude and Antigravity, one hook in your own user settings: it tells you when a conversation is open in a folder inside a project, where MAI does not run. That hook is removed with the last such project.

## Ordinary conversations in Claude

MAI can also work in ordinary conversations in the Claude app, without a project folder. In the MAI window, "Ordinary conversations" makes one plugin file from the working method and your rules for all projects; you upload it to your Claude account yourself. Those rules then leave your computer and run in Claude's cloud. MAI does less there: it gives the assistant the rules and checks each reply, but it does not stop actions, and a summary at the end of a conversation is only for you to copy into the next one. It needs an account with Claude's unified conversation; the old chat ignores the file without a message.

## Guide

The help package `MAI-Help-v0.6.0.zip`, also in Releases, has a user guide and a check that only reads. Its source is in [help](help). The guide is an HTML file: [Guide-EN.html](help/Guide-EN.html).

## Limits

- MAI is a safety net, not a lock. Commands are recognized on a best-effort basis, and rules about replies look for words, not for meaning.
- Codex: tested with its command line. The Codex desktop app was not tested with this version. Codex may say that MAI's checkpoint failed although MAI has recorded it.
- In Antigravity, MAI's notices reach you through the assistant. If MAI cannot run there, Antigravity goes on without it and shows nothing; the missing line "MAI is active" is the only sign.
- It works only in a conversation opened in exactly the project folder, and in ordinary Claude conversations as described above.
- After two reminders the assistant's turn ends even if something is still missing, and you are told.
- MAI's notices are in Hebrew and English only.

The full list is in the [design, section 12](docs/MAI-Design.md#12-how-strong-the-enforcement-is).

## Documents

- [Requirements](docs/MAI-Requirements.md)
- [Design](docs/MAI-Design.md)
- [The methodology](Methodology/README.md); its main document is PM-001
- [How to write rules](product/templates/MAI-Project-Rules-Template.md)

Some files name records of the private development repository, such as decision numbers or paths under `Development/` and `History/`. Those records are not published here. The current design and requirements are in [docs](docs), also where a file calls them `Development/MAI-Design.md` or `Development/MAI-Requirements.md`.

MAI was developed under its own methodology, and some methodology files describe that project: the baseline, the operating profile, MAI-LOC-001 and the repository rules in EX-001. They name a private repository and do not apply to your project.

## Report a fault

Open an [issue](https://github.com/Drorel/MAI.MVP/issues). Issues are public: leave out names, folder paths, project content and conversation text.

## Build from source

You need Windows, Git and Python (3.12 is the version used so far). There are no other dependencies.

```powershell
git clone https://github.com/Drorel/MAI.MVP
cd MAI.MVP
python -I product\run_tests.py
python -I tools\build_setup.py HEAD C:\out
python -I tools\build_help.py HEAD C:\out
```

Building the installation package downloads Python from python.org and checks its SHA-256.

One test, `test_shipped_digest_is_approved_v19_digest`, compares with a file of the private repository and is skipped here.

## Licence

[MIT](LICENSE), for the code and the documents. The installation package also holds Python, which keeps its own licence: [third-party notices](THIRD-PARTY-NOTICES.md).

---

<div dir="rtl">

## עברית

‏MAI אוכף מתודולוגיה על השיחה בין אדם למודל שפה (LLM). ממשיכים לעבוד ב-Claude Code, ב-Codex או ב-Gemini (Antigravity CLI), ו-MAI פועל מאחורי האפליקציה: הוא נותן לעוזר שיטת עבודה, בודק את הכללים שלך בשיחה, דורש מהעוזר לרשום איך בדק את עבודתו, ועוצר פעולות כמו push ופרסום עד שתאשר. MAI אינו סוכן, אינו צ'אט ואינו מודל.

**זוהי גרסה מוקדמת:** MAI.MVP ‏(Most Valuable Player) v0.6.0, ל-Windows בלבד. בתוכנה עצמה השם הוא MAI, בקיצור.

### התקנה

צריך Windows 10 או 11 בגרסת 64 ביט, ואת אפליקציית Claude (לשונית Code), Claude Code, Codex או Antigravity CLI ‏(`agy`, בשביל Gemini), מחוברים לחשבון. לא צריך Python.

1. מורידים את `MAI-Setup-v0.6.0.zip` מ-[Releases](https://github.com/Drorel/MAI.MVP/releases/) ומחלצים אותו.
2. לוחצים לחיצה כפולה על `Install-MAI.cmd`. החבילה אינה חתומה דיגיטלית, ולכן Windows עשוי להציג אזהרה.
3. בחלון MAI בוחרים את תיקיית הפרויקט ואת האפליקציה.
4. פותחים שיחה חדשה בדיוק בתיקייה הזו. ב-Codex כותבים פעם אחת ‎`/hooks` ומאשרים את הפעולות של MAI. ב-Antigravity נותנים אמון בתיקייה כשמתבקשים; העוזר אומר בתשובה הראשונה שלו ש-MAI פעיל.

החבילה מביאה איתה Python משלה ולא נוגעת ב-Python אחר במחשב. MAI מוסיף גם סמלים בשולחן העבודה ובתפריט התחל, הגדרות hook בכל פרויקט שבוחרים, וב-Claude וב-Antigravity גם hook אחד בהגדרות המשתמש שלך: הוא מודיע כששיחה נפתחה בתיקייה שבתוך פרויקט, מקום שבו MAI לא פועל. ה-hook הזה מוסר יחד עם הפרויקט האחרון מסוגו.

### שיחות רגילות ב-Claude

‏MAI יכול לפעול גם בשיחות רגילות באפליקציה של Claude, בלי תיקיית פרויקט. בחלון MAI, המסך "שיחות רגילות" יוצר קובץ תוסף אחד משיטת העבודה ומהכללים שלך לכל הפרויקטים, ואתה מעלה אותו בעצמך לחשבון Claude שלך. הכללים האלה יוצאים אז מהמחשב ופועלים בענן של Claude. ‏MAI עושה שם פחות: הוא נותן לעוזר את הכללים ובודק כל תשובה, אבל לא עוצר פעולות, ואת הסיכום שבסוף השיחה אתה מעתיק בעצמך לשיחה הבאה. צריך חשבון שיש בו השיחה המאוחדת של Claude; הצ'אט הישן מתעלם מהקובץ בלי להודיע.

### מדריך

חבילת העזרה `MAI-Help-v0.6.0.zip`, גם היא ב-Releases, כוללת מדריך למשתמש ובדיקה שרק קוראת. המקור נמצא בתיקייה [help](help). המדריך הוא קובץ HTML: [Guide-HE.html](help/Guide-HE.html).

### מגבלות

- ‏MAI הוא רשת ביטחון ולא מנעול. פקודות מזוהות במידת האפשר, וכללים על תשובות מחפשים מילים ולא משמעות.
- ב-Codex הגרסה נבדקה בשורת הפקודה. אפליקציית Codex לשולחן העבודה לא נבדקה עם הגרסה הזו. לפעמים Codex אומר שנקודת הביקורת נכשלה, אף ש-MAI רשם אותה.
- ב-Antigravity ההודעות של MAI מגיעות אליך דרך העוזר. אם MAI לא יכול לפעול שם, Antigravity ממשיך בלעדיו ולא מציג דבר; השורה החסרה "MAI פעיל" היא הסימן היחיד.
- הוא פועל רק בשיחה שנפתחה בדיוק בתיקיית הפרויקט, ובשיחות רגילות ב-Claude כמתואר למעלה.
- אחרי שתי תזכורות התור של העוזר מסתיים גם אם משהו עדיין חסר, ומודיעים לך על כך.
- ההודעות של MAI הן בעברית ובאנגלית בלבד.

הרשימה המלאה נמצאת ב[מסמך התכנון, סעיף 12](docs/MAI-Design.md#12-how-strong-the-enforcement-is) (באנגלית).

### מסמכים

- [דרישות](docs/MAI-Requirements.md) ו[תכנון](docs/MAI-Design.md), באנגלית
- [המתודולוגיה](Methodology/README.md), באנגלית; המסמך המרכזי הוא PM-001, ויש לו [תרגום לעברית](product/mai/digests/he/PM-001-v19-he.md)
- [איך כותבים כללים](product/templates/MAI-Project-Rules-Template.md), באנגלית

חלק מהקבצים מזכירים רשומות של מאגר הפיתוח הפרטי, למשל מספרי החלטות או נתיבים תחת `Development/`‎ ו-`History/`‎. הרשומות האלה אינן מפורסמות כאן. מסמכי התכנון והדרישות הנוכחיים נמצאים בתיקייה [docs](docs), גם כשקובץ קורא להם `Development/MAI-Design.md` או `Development/MAI-Requirements.md`.

‏MAI פותח לפי המתודולוגיה של עצמו, וחלק מקובצי המתודולוגיה מתארים את הפרויקט הזה: ה-baseline, פרופיל העבודה, MAI-LOC-001 וכללי המאגר ב-EX-001. הם מזכירים מאגר פרטי, ואינם חלים על הפרויקט שלך.

### דיווח על תקלה

פותחים [issue](https://github.com/Drorel/MAI.MVP/issues). הדיווחים גלויים לכול: לא לכלול שמות, נתיבי תיקיות, תוכן של פרויקט או טקסט משיחות.

### בנייה מהמקור

צריך Windows, Git ו-Python (עד כה השתמשנו ב-3.12). הפקודות מופיעות למעלה, תחת "Build from source". בניית חבילת ההתקנה מורידה את Python מ-python.org ובודקת את ה-SHA-256 שלו.

### רישיון

‏[MIT](LICENSE), לקוד ולמסמכים. חבילת ההתקנה כוללת גם את Python, ששומר על הרישיון שלו: [הודעות על רכיבי צד שלישי](THIRD-PARTY-NOTICES.md).

</div>
