# Your Data and Backups

This guide explains what the application keeps on your computer, how a backup protects it, and what to do when something goes wrong. It describes ideas, not screens. Each section addresses one topic.

## What the application keeps

The application keeps your saved data on your own computer. It does not send your data to a server. Your saved data holds your watchlists, your saved runs and the figures the application collected for them.

Your saved data lives in one place, in your [own workspace](GLOSSARY.md#own-workspace). A [sample workspace](GLOSSARY.md#sample-workspace) is separate. Nothing you do in a sample workspace changes your own workspace.

The application also keeps its settings in a settings folder. That folder also holds your [SEC identity](GLOSSARY.md#sec-identity), the name and email address you give so the SEC knows who is asking for its filings. Settings and your SEC identity are not part of your saved data, and a backup does not hold them.

## What a backup holds

A [backup](GLOSSARY.md#backup) is a complete, checked copy of your saved data. It holds your watchlists, your saved runs and the figures collected for them. The application checks each backup when it makes it. Each backup is named by the time it was made.

A backup does not hold a sample workspace. A sample workspace holds nothing of yours. When the application creates a sample workspace for you, it uses a fresh copy of its built-in sample figures.

A backup shows which companies you follow, and one made by an early version of the application can hold your SEC identity. Treat it as private. Do not share a backup with anyone.

## When backups are made

You can ask for a backup at any time. A backup that you ask for stays until you delete it.

The application also makes a backup by itself before two risky actions: an [upgrade](GLOSSARY.md#database-upgrade) of your saved data, and a restore. The application keeps only the newest five of these automatic backups and deletes older ones. A backup that you asked for is never deleted this way.

If the application cannot make the backup before an upgrade, it does not start the upgrade, and your saved data stays as it was.

While the application's background service runs, it also checks your backups by itself, about once a week for each backup. A check never changes a backup, and it never stops you from working. If a backup fails its check, the application reports it, so that you can make a new backup before you need one.

## Restoring a backup

Restoring a backup replaces your saved data with the data in that backup. Everything you saved after that backup was made is removed.

The application asks you to confirm first. Before it replaces your data, it makes a backup of the data it is about to replace. A mistaken restore can then be undone by restoring that backup.

The application refuses a backup that a newer version made, because this version cannot read it. Install the newer version first.

## Upgrades after an update

A newer version of the application can store data in a different form. When that happens, your saved data needs a one-time [upgrade](GLOSSARY.md#database-upgrade). The upgrade keeps everything you saved. The application makes a backup first, so a problem can be undone.

Restoring a backup that was made before an upgrade brings back the older form. Your saved data then needs the upgrade again, and the application does it again.

## When your saved data cannot be used

The [state of your saved data](GLOSSARY.md#database-state) tells you whether it is ready to use. It is one of these:

- **Ready.** Nothing needs doing.
- **Missing or new.** There is no saved data yet, or the data is empty. The application creates it the first time it needs to save something.
- **Needs an upgrade.** You installed a newer version of the application. Start the upgrade, which makes a backup first.
- **Incompatible.** A newer version made the data. Use that version again, or restore a backup that this version can read.

If the application cannot read your saved data for another reason, it reports a [database failure](GLOSSARY.md#failure-database) and says what it found. It never repairs, deletes or replaces your data by itself. Keep the file as it is, and restore a backup when you cannot find the cause.

## Erasing your data

Erasing deletes all your saved data and every sample workspace. It cannot be undone, so the application asks you to confirm.

Erasing keeps your backups by default. You can restore one afterwards. A backup holds everything your saved data held. When you want nothing kept, delete the backups too. The application asks a second time and tells you how many backups you will lose.

Erasing does not touch your settings folder, so your SEC identity stays.

## Guarding against a lost disk

Backups are on the same drive as your saved data. They protect you from a bad upgrade or a mistake. They do not protect you from losing the drive or from drive hardware failures.

To keep a copy somewhere else, close the application and copy your data folder, with its backups folder, to another disk or location. Keep that copy private, for the reason given above.

## Where to go next

- [Watchlists, runs and refreshes](WATCHLISTS_RUNS_AND_REFRESHES.md) explains what your saved data holds and how it grows.
