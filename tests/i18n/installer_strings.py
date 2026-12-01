T = {}
def row(en, nl, de, zh, ja, fr, sv, da, it, ru, ar):
    T[en] = dict(nl=nl, de=de, zh=zh, ja=ja, fr=fr, sv=sv, da=da, it=it, ru=ru, ar=ar)

row("Toolbox Setup", "Toolbox-installatie", "Toolbox-Setup", "Toolbox 安装程序", "Toolbox セットアップ", "Installation de Toolbox", "Toolbox-installation", "Toolbox-installation", "Installazione di Toolbox", "Установка Toolbox", "إعداد Toolbox")
row("Version {}", "Versie {}", "Version {}", "版本 {}", "バージョン {}", "Version {}", "Version {}", "Version {}", "Versione {}", "Версия {}", "الإصدار {}")
row("Updating to version {}", "Bijwerken naar versie {}", "Aktualisierung auf Version {}", "正在更新到版本 {}", "バージョン {} に更新中", "Mise à jour vers la version {}", "Uppdaterar till version {}", "Opdaterer til version {}", "Aggiornamento alla versione {}", "Обновление до версии {}", "جارٍ التحديث إلى الإصدار {}")
row("Updating", "Bijwerken", "Aktualisierung", "正在更新", "更新中", "Mise à jour", "Uppdaterar", "Opdaterer", "Aggiornamento", "Обновление", "جارٍ التحديث")
row("This will install Toolbox on your computer. You don't need Python or anything else - everything is included.",
    "Hiermee installeer je Toolbox op je computer. Je hebt geen Python of iets anders nodig - alles zit erbij.",
    "Dies installiert Toolbox auf Ihrem Computer. Sie brauchen weder Python noch sonst etwas - alles ist enthalten.",
    "这将把 Toolbox 安装到你的电脑上。不需要 Python 或其他任何东西，一切都已包含在内。",
    "Toolbox をこのコンピューターにインストールします。Python などは不要で、必要なものはすべて含まれています。",
    "Toolbox va être installé sur votre ordinateur. Vous n'avez pas besoin de Python ni d'autre chose : tout est inclus.",
    "Toolbox installeras på din dator. Du behöver inte Python eller något annat - allt ingår.",
    "Toolbox installeres på din computer. Du behøver hverken Python eller andet - alt er med.",
    "Toolbox verrà installato sul tuo computer. Non serve Python né altro: è tutto incluso.",
    "Toolbox будет установлен на ваш компьютер. Python и ничего другого не нужно - всё уже включено.",
    "سيتم تثبيت Toolbox على جهاز الكمبيوتر. لا تحتاج إلى Python أو أي شيء آخر - كل شيء متضمَّن.")
row("Install to:", "Installeren in:", "Installieren nach:", "安装到：", "インストール先：", "Installer dans :", "Installera i:", "Installer i:", "Installa in:", "Установить в:", "التثبيت في:")
row("Create a desktop shortcut", "Snelkoppeling op het bureaublad maken", "Verknüpfung auf dem Desktop erstellen", "创建桌面快捷方式", "デスクトップにショートカットを作成する", "Créer un raccourci sur le Bureau", "Skapa en genväg på skrivbordet", "Opret en genvej på skrivebordet", "Crea un collegamento sul desktop", "Создать ярлык на рабочем столе", "إنشاء اختصار على سطح المكتب")
row("Add to the Start menu", "Toevoegen aan het Startmenu", "Zum Startmenü hinzufügen", "添加到“开始”菜单", "スタートメニューに追加する", "Ajouter au menu Démarrer", "Lägg till i Startmenyn", "Tilføj til Start-menuen", "Aggiungi al menu Start", "Добавить в меню «Пуск»", "الإضافة إلى قائمة ابدأ")
row("Install for all users on this PC", "Installeren voor alle gebruikers van deze pc", "Für alle Benutzer dieses PCs installieren", "为此电脑的所有用户安装", "このPCのすべてのユーザー用にインストールする", "Installer pour tous les utilisateurs de ce PC", "Installera för alla användare på den här datorn", "Installer for alle brugere på denne pc", "Installa per tutti gli utenti di questo PC", "Установить для всех пользователей этого компьютера", "التثبيت لجميع مستخدمي هذا الكمبيوتر")
row("Everyone who uses this PC gets Toolbox, in the Program Files folder. Windows asks for administrator permission.",
    "Iedereen die deze pc gebruikt krijgt Toolbox, in de map Program Files. Windows vraagt om beheerdersrechten.",
    "Jeder, der diesen PC nutzt, erhält Toolbox im Ordner Programme. Windows fragt nach Administratorrechten.",
    "使用此电脑的所有人都能使用 Toolbox，程序会装在 Program Files 文件夹中。Windows 会请求管理员权限。",
    "このPCを使うすべての人が Toolbox を使えます（Program Files フォルダーに入ります）。Windows が管理者の許可を求めます。",
    "Toutes les personnes qui utilisent ce PC auront Toolbox, dans le dossier Program Files. Windows demandera l'autorisation d'un administrateur.",
    "Alla som använder datorn får Toolbox, i mappen Program Files. Windows frågar efter administratörsbehörighet.",
    "Alle, der bruger denne pc, får Toolbox, i mappen Program Files. Windows beder om administratortilladelse.",
    "Tutti quelli che usano questo PC avranno Toolbox, nella cartella Program Files. Windows chiederà il permesso di amministratore.",
    "Toolbox получат все, кто работает на этом компьютере (он будет в папке Program Files). Windows запросит разрешение администратора.",
    "سيحصل كل من يستخدم هذا الكمبيوتر على Toolbox في مجلد Program Files. سيطلب Windows إذن المسؤول.")
row("Language:", "Taal:", "Sprache:", "语言：", "言語：", "Langue :", "Språk:", "Sprog:", "Lingua:", "Язык:", "اللغة:")
row("This installer is missing its program files (payload.zip).", "Dit installatieprogramma mist zijn programmabestanden (payload.zip).", "Diesem Installationsprogramm fehlen die Programmdateien (payload.zip).", "此安装程序缺少程序文件 (payload.zip)。", "このインストーラーにはプログラムファイル (payload.zip) が含まれていません。", "Il manque les fichiers du programme (payload.zip) dans cet installateur.", "Installationsprogrammet saknar sina programfiler (payload.zip).", "Installationsprogrammet mangler sine programfiler (payload.zip).", "A questo programma di installazione mancano i file del programma (payload.zip).", "В установщике нет файлов программы (payload.zip).", "ملفات البرنامج (payload.zip) مفقودة من برنامج التثبيت هذا.")
row("Install", "Installeren", "Installieren", "安装", "インストール", "Installer", "Installera", "Installer", "Installa", "Установить", "تثبيت")
row("Choose where to install Toolbox", "Kies waar Toolbox geïnstalleerd moet worden", "Wählen Sie, wohin Toolbox installiert werden soll", "选择 Toolbox 的安装位置", "Toolbox のインストール先を選んでください", "Choisissez où installer Toolbox", "Välj var Toolbox ska installeras", "Vælg hvor Toolbox skal installeres", "Scegli dove installare Toolbox", "Выберите, куда установить Toolbox", "اختر مكان تثبيت Toolbox")
row("Updating Toolbox...", "Toolbox bijwerken...", "Toolbox wird aktualisiert...", "正在更新 Toolbox...", "Toolbox を更新しています...", "Mise à jour de Toolbox...", "Uppdaterar Toolbox...", "Opdaterer Toolbox...", "Aggiornamento di Toolbox...", "Обновление Toolbox...", "جارٍ تحديث Toolbox...")
row("Installing Toolbox...", "Toolbox installeren...", "Toolbox wird installiert...", "正在安装 Toolbox...", "Toolbox をインストールしています...", "Installation de Toolbox...", "Installerar Toolbox...", "Installerer Toolbox...", "Installazione di Toolbox...", "Установка Toolbox...", "جارٍ تثبيت Toolbox...")
row("Starting...", "Starten...", "Wird gestartet...", "正在启动...", "開始しています...", "Démarrage...", "Startar...", "Starter...", "Avvio...", "Запуск...", "جارٍ البدء...")
row("Administrator permission was not given, so nothing was installed. Choose \"Install for all users\" again, or untick it to install just for you.",
    "Er is geen beheerdersrechten gegeven, dus er is niets geïnstalleerd. Kies opnieuw \"Installeren voor alle gebruikers\", of haal het vinkje weg om alleen voor jezelf te installeren.",
    "Die Administratorberechtigung wurde nicht erteilt, daher wurde nichts installiert. Wählen Sie \"Für alle Benutzer installieren\" erneut oder entfernen Sie das Häkchen, um nur für sich zu installieren.",
    "未获得管理员权限，因此没有安装任何内容。请再次选择“为所有用户安装”，或取消勾选以仅为你自己安装。",
    "管理者の許可が得られなかったため、何もインストールされませんでした。もう一度「すべてのユーザー用にインストール」を選ぶか、チェックを外して自分だけにインストールしてください。",
    "L'autorisation d'administrateur n'a pas été accordée : rien n'a été installé. Choisissez de nouveau \"Installer pour tous les utilisateurs\", ou décochez la case pour installer seulement pour vous.",
    "Administratörsbehörighet gavs inte, så inget installerades. Välj \"Installera för alla användare\" igen, eller avmarkera för att installera bara för dig.",
    "Administratortilladelse blev ikke givet, så der blev ikke installeret noget. Vælg \"Installer for alle brugere\" igen, eller fjern fluebenet for kun at installere til dig selv.",
    "Il permesso di amministratore non è stato concesso, quindi non è stato installato nulla. Scegli di nuovo \"Installa per tutti gli utenti\" oppure deseleziona l'opzione per installare solo per te.",
    "Разрешение администратора не получено, поэтому ничего не установлено. Выберите «Установить для всех пользователей» ещё раз или снимите флажок, чтобы установить только для себя.",
    "لم يُمنح إذن المسؤول، لذلك لم يتم تثبيت أي شيء. اختر \"التثبيت لجميع المستخدمين\" مرة أخرى، أو ألغِ تحديده للتثبيت لك وحدك.")
row("Installed", "Geïnstalleerd", "Installiert", "已安装", "インストール完了", "Installé", "Installerat", "Installeret", "Installato", "Установлено", "تم التثبيت")
row("Toolbox is installed.", "Toolbox is geïnstalleerd.", "Toolbox ist installiert.", "Toolbox 已安装。", "Toolbox をインストールしました。", "Toolbox est installé.", "Toolbox är installerat.", "Toolbox er installeret.", "Toolbox è stato installato.", "Toolbox установлен.", "تم تثبيت Toolbox.")
row("Location: {}", "Locatie: {}", "Ort: {}", "位置：{}", "場所：{}", "Emplacement : {}", "Plats: {}", "Placering: {}", "Posizione: {}", "Расположение: {}", "الموقع: {}")
row("Start Toolbox now", "Toolbox nu starten", "Toolbox jetzt starten", "立即启动 Toolbox", "今すぐ Toolbox を起動する", "Démarrer Toolbox maintenant", "Starta Toolbox nu", "Start Toolbox nu", "Avvia Toolbox ora", "Запустить Toolbox сейчас", "تشغيل Toolbox الآن")
row("Finish", "Voltooien", "Fertig", "完成", "完了", "Terminer", "Slutför", "Afslut", "Fine", "Готово", "إنهاء")
row("Stop the installation?", "De installatie stoppen?", "Installation abbrechen?", "要停止安装吗？", "インストールを中止しますか？", "Arrêter l'installation ?", "Avbryta installationen?", "Stoppe installationen?", "Interrompere l'installazione?", "Остановить установку?", "إيقاف التثبيت؟")
row("Preparing...", "Voorbereiden...", "Vorbereitung...", "正在准备...", "準備しています...", "Préparation...", "Förbereder...", "Forbereder...", "Preparazione...", "Подготовка...", "جارٍ التحضير...")
row("Waiting for Toolbox to close...", "Wachten tot Toolbox is afgesloten...", "Warten, bis Toolbox geschlossen ist...", "正在等待 Toolbox 关闭...", "Toolbox が終了するのを待っています...", "En attente de la fermeture de Toolbox...", "Väntar på att Toolbox ska stängas...", "Venter på at Toolbox lukker...", "In attesa della chiusura di Toolbox...", "Ожидание закрытия Toolbox...", "في انتظار إغلاق Toolbox...")
row("Copying files... {}%", "Bestanden kopiëren... {}%", "Dateien werden kopiert... {}%", "正在复制文件... {}%", "ファイルをコピーしています... {}%", "Copie des fichiers... {}%", "Kopierar filer... {}%", "Kopierer filer... {}%", "Copia dei file... {}%", "Копирование файлов... {}%", "جارٍ نسخ الملفات... {}%")
row("Creating shortcuts...", "Snelkoppelingen maken...", "Verknüpfungen werden erstellt...", "正在创建快捷方式...", "ショートカットを作成しています...", "Création des raccourcis...", "Skapar genvägar...", "Opretter genveje...", "Creazione dei collegamenti...", "Создание ярлыков...", "جارٍ إنشاء الاختصارات...")
row("Finishing up...", "Afronden...", "Abschluss...", "正在完成...", "仕上げています...", "Finalisation...", "Slutför...", "Gør klar...", "Completamento...", "Завершение...", "جارٍ الإنهاء...")
row("Done.", "Klaar.", "Fertig.", "完成。", "完了しました。", "Terminé.", "Klart.", "Færdig.", "Fatto.", "Готово.", "تم.")
row("Toolbox seems to be running. Close it and try again.", "Toolbox lijkt nog te draaien. Sluit het af en probeer het opnieuw.", "Toolbox scheint noch zu laufen. Schließen Sie es und versuchen Sie es erneut.", "Toolbox 似乎仍在运行。请先关闭它，然后重试。", "Toolbox がまだ実行中のようです。終了してからもう一度お試しください。", "Toolbox semble être en cours d'exécution. Fermez-le et réessayez.", "Toolbox verkar köra. Stäng det och försök igen.", "Toolbox ser ud til at køre. Luk det, og prøv igen.", "Toolbox sembra essere in esecuzione. Chiudilo e riprova.", "Похоже, Toolbox ещё работает. Закройте его и повторите попытку.", "يبدو أن Toolbox قيد التشغيل. أغلقه وحاول مرة أخرى.")
row("Can't create that folder: {}", "Die map kan niet worden gemaakt: {}", "Dieser Ordner kann nicht erstellt werden: {}", "无法创建该文件夹：{}", "そのフォルダーを作成できません：{}", "Impossible de créer ce dossier : {}", "Det går inte att skapa mappen: {}", "Mappen kan ikke oprettes: {}", "Impossibile creare questa cartella: {}", "Не удаётся создать эту папку: {}", "تعذّر إنشاء هذا المجلد: {}")
row("Not enough free disk space: Toolbox needs about {} MB but only {} MB is free on that drive.",
    "Te weinig vrije schijfruimte: Toolbox heeft ongeveer {} MB nodig, maar er is maar {} MB vrij op die schijf.",
    "Nicht genug freier Speicherplatz: Toolbox benötigt etwa {} MB, auf diesem Laufwerk sind aber nur {} MB frei.",
    "磁盘可用空间不足：Toolbox 大约需要 {} MB，但该驱动器只剩 {} MB。",
    "ディスクの空き容量が足りません。Toolbox には約 {} MB 必要ですが、そのドライブの空きは {} MB です。",
    "Espace disque insuffisant : Toolbox a besoin d'environ {} Mo, mais il ne reste que {} Mo sur ce lecteur.",
    "Inte tillräckligt med ledigt diskutrymme: Toolbox behöver cirka {} MB men bara {} MB är ledigt på den enheten.",
    "Ikke nok ledig diskplads: Toolbox skal bruge ca. {} MB, men der er kun {} MB ledigt på det drev.",
    "Spazio libero su disco insufficiente: Toolbox richiede circa {} MB, ma su quell'unità ne sono liberi solo {} MB.",
    "Недостаточно свободного места: Toolbox нужно около {} МБ, а на этом диске свободно только {} МБ.",
    "لا توجد مساحة كافية على القرص: يحتاج Toolbox إلى نحو {} ميغابايت لكن المتاح على ذلك القرص {} ميغابايت فقط.")
row("Installing failed: {}", "Installeren is mislukt: {}", "Die Installation ist fehlgeschlagen: {}", "安装失败：{}", "インストールに失敗しました：{}", "L'installation a échoué : {}", "Installationen misslyckades: {}", "Installationen mislykkedes: {}", "Installazione non riuscita: {}", "Не удалось установить: {}", "فشل التثبيت: {}")
row("Something went wrong: {}", "Er ging iets mis: {}", "Etwas ist schiefgelaufen: {}", "出了点问题：{}", "問題が発生しました：{}", "Une erreur s'est produite : {}", "Något gick fel: {}", "Noget gik galt: {}", "Qualcosa è andato storto: {}", "Что-то пошло не так: {}", "حدث خطأ ما: {}")
row("Uninstall Toolbox", "Toolbox verwijderen", "Toolbox deinstallieren", "卸载 Toolbox", "Toolbox をアンインストール", "Désinstaller Toolbox", "Avinstallera Toolbox", "Afinstaller Toolbox", "Disinstalla Toolbox", "Удаление Toolbox", "إزالة Toolbox")
row("Removing Toolbox...", "Toolbox wordt verwijderd...", "Toolbox wird entfernt...", "正在移除 Toolbox...", "Toolbox を削除しています...", "Suppression de Toolbox...", "Tar bort Toolbox...", "Fjerner Toolbox...", "Rimozione di Toolbox...", "Удаление Toolbox...", "جارٍ إزالة Toolbox...")
row("Closing Toolbox if it is running...", "Toolbox afsluiten als het draait...", "Toolbox wird geschlossen, falls es läuft...", "如果 Toolbox 正在运行，正在将其关闭...", "Toolbox が実行中なら終了しています...", "Fermeture de Toolbox s'il est en cours d'exécution...", "Stänger Toolbox om det körs...", "Lukker Toolbox, hvis det kører...", "Chiusura di Toolbox, se in esecuzione...", "Закрытие Toolbox, если он запущен...", "جارٍ إغلاق Toolbox إن كان قيد التشغيل...")
row("Removing shortcuts...", "Snelkoppelingen verwijderen...", "Verknüpfungen werden entfernt...", "正在移除快捷方式...", "ショートカットを削除しています...", "Suppression des raccourcis...", "Tar bort genvägar...", "Fjerner genveje...", "Rimozione dei collegamenti...", "Удаление ярлыков...", "جارٍ إزالة الاختصارات...")
row("Removing registry entry...", "Registervermelding verwijderen...", "Registrierungseintrag wird entfernt...", "正在移除注册表项...", "レジストリ項目を削除しています...", "Suppression de l'entrée du registre...", "Tar bort registerpost...", "Fjerner registreringsdatabasepost...", "Rimozione della voce di registro...", "Удаление записи в реестре...", "جارٍ إزالة إدخال السجل...")
row("Removing your settings...", "Je instellingen verwijderen...", "Ihre Einstellungen werden entfernt...", "正在移除你的设置...", "設定を削除しています...", "Suppression de vos paramètres...", "Tar bort dina inställningar...", "Fjerner dine indstillinger...", "Rimozione delle impostazioni...", "Удаление ваших настроек...", "جارٍ إزالة إعداداتك...")
row("Removing program files...", "Programmabestanden verwijderen...", "Programmdateien werden entfernt...", "正在移除程序文件...", "プログラムファイルを削除しています...", "Suppression des fichiers du programme...", "Tar bort programfiler...", "Fjerner programfiler...", "Rimozione dei file del programma...", "Удаление файлов программы...", "جارٍ إزالة ملفات البرنامج...")
row("Toolbox has been removed.", "Toolbox is verwijderd.", "Toolbox wurde entfernt.", "Toolbox 已被移除。", "Toolbox を削除しました。", "Toolbox a été supprimé.", "Toolbox har tagits bort.", "Toolbox er fjernet.", "Toolbox è stato rimosso.", "Toolbox удалён.", "تمت إزالة Toolbox.")
row("Some files couldn't be removed (is Toolbox still running?). Close it and delete the folder:\n{}",
    "Sommige bestanden konden niet worden verwijderd (draait Toolbox nog?). Sluit het af en verwijder de map:\n{}",
    "Einige Dateien konnten nicht entfernt werden (läuft Toolbox noch?). Schließen Sie es und löschen Sie den Ordner:\n{}",
    "有些文件无法移除（Toolbox 是否仍在运行？）。请关闭它并删除该文件夹：\n{}",
    "一部のファイルを削除できませんでした（Toolbox がまだ実行中ではありませんか？）。終了してから次のフォルダーを削除してください：\n{}",
    "Certains fichiers n'ont pas pu être supprimés (Toolbox est-il encore en cours d'exécution ?). Fermez-le et supprimez le dossier :\n{}",
    "Vissa filer kunde inte tas bort (körs Toolbox fortfarande?). Stäng det och ta bort mappen:\n{}",
    "Nogle filer kunne ikke fjernes (kører Toolbox stadig?). Luk det, og slet mappen:\n{}",
    "Alcuni file non sono stati rimossi (Toolbox è ancora in esecuzione?). Chiudilo ed elimina la cartella:\n{}",
    "Некоторые файлы удалить не удалось (Toolbox ещё работает?). Закройте его и удалите папку:\n{}",
    "تعذّرت إزالة بعض الملفات (هل ما زال Toolbox قيد التشغيل؟). أغلقه واحذف المجلد:\n{}")
row("Remove Toolbox from this computer?", "Toolbox van deze computer verwijderen?", "Toolbox von diesem Computer entfernen?", "要从这台电脑上移除 Toolbox 吗？", "このコンピューターから Toolbox を削除しますか？", "Supprimer Toolbox de cet ordinateur ?", "Ta bort Toolbox från den här datorn?", "Fjerne Toolbox fra denne computer?", "Rimuovere Toolbox da questo computer?", "Удалить Toolbox с этого компьютера?", "هل تريد إزالة Toolbox من هذا الكمبيوتر؟")
row("Remove Toolbox for all users on this PC?", "Toolbox verwijderen voor alle gebruikers van deze pc?", "Toolbox für alle Benutzer dieses PCs entfernen?", "要为此电脑的所有用户移除 Toolbox 吗？", "このPCのすべてのユーザーから Toolbox を削除しますか？", "Supprimer Toolbox pour tous les utilisateurs de ce PC ?", "Ta bort Toolbox för alla användare på den här datorn?", "Fjerne Toolbox for alle brugere på denne pc?", "Rimuovere Toolbox per tutti gli utenti di questo PC?", "Удалить Toolbox для всех пользователей этого компьютера?", "هل تريد إزالة Toolbox لجميع مستخدمي هذا الكمبيوتر؟")
row("Toolbox is also installed for all users on this PC. Remove that copy too?\n\n(Windows asks for administrator permission.)",
    "Toolbox is ook geïnstalleerd voor alle gebruikers van deze pc. Die kopie ook verwijderen?\n\n(Windows vraagt om beheerdersrechten.)",
    "Toolbox ist auch für alle Benutzer dieses PCs installiert. Diese Kopie ebenfalls entfernen?\n\n(Windows fragt nach Administratorrechten.)",
    "此电脑上还为所有用户安装了 Toolbox。要一并移除那一份吗？\n\n（Windows 会请求管理员权限。）",
    "このPCにはすべてのユーザー用の Toolbox もインストールされています。そちらも削除しますか？\n\n（Windows が管理者の許可を求めます。）",
    "Toolbox est aussi installé pour tous les utilisateurs de ce PC. Supprimer aussi cette copie ?\n\n(Windows demandera l'autorisation d'un administrateur.)",
    "Toolbox är också installerat för alla användare på den här datorn. Ta bort den kopian också?\n\n(Windows frågar efter administratörsbehörighet.)",
    "Toolbox er også installeret for alle brugere på denne pc. Fjern den kopi også?\n\n(Windows beder om administratortilladelse.)",
    "Toolbox è installato anche per tutti gli utenti di questo PC. Rimuovere anche quella copia?\n\n(Windows chiederà il permesso di amministratore.)",
    "Toolbox также установлен для всех пользователей этого компьютера. Удалить и эту копию?\n\n(Windows запросит разрешение администратора.)",
    "Toolbox مثبَّت أيضًا لجميع مستخدمي هذا الكمبيوتر. هل تريد إزالة تلك النسخة أيضًا؟\n\n(سيطلب Windows إذن المسؤول.)")
row("Also delete your Toolbox settings and saved menu pictures?\n\n(Choose No to keep them in case you reinstall.)",
    "Ook je Toolbox-instellingen en opgeslagen menuafbeeldingen verwijderen?\n\n(Kies Nee om ze te bewaren voor het geval je opnieuw installeert.)",
    "Auch Ihre Toolbox-Einstellungen und gespeicherten Menübilder löschen?\n\n(Wählen Sie Nein, um sie für eine Neuinstallation zu behalten.)",
    "是否同时删除你的 Toolbox 设置和已保存的菜单图片？\n\n（选择“否”可保留它们，以便以后重新安装时使用。）",
    "Toolbox の設定と保存したメニュー画像も削除しますか？\n\n（再インストールに備えて残す場合は「いいえ」を選んでください。）",
    "Supprimer aussi vos paramètres Toolbox et les images de menu enregistrées ?\n\n(Choisissez Non pour les conserver au cas où vous réinstalleriez.)",
    "Ta även bort dina Toolbox-inställningar och sparade menybilder?\n\n(Välj Nej för att behålla dem om du installerar om.)",
    "Slet også dine Toolbox-indstillinger og gemte menubilleder?\n\n(Vælg Nej for at beholde dem, hvis du installerer igen.)",
    "Eliminare anche le impostazioni di Toolbox e le immagini del menu salvate?\n\n(Scegli No per conservarle nel caso reinstalli.)",
    "Удалить также ваши настройки Toolbox и сохранённые картинки меню?\n\n(Выберите «Нет», чтобы сохранить их на случай переустановки.)",
    "هل تريد أيضًا حذف إعدادات Toolbox وصور القائمة المحفوظة؟\n\n(اختر لا للاحتفاظ بها في حال أعدت التثبيت.)")
row("Delete the settings of every user on this PC, not only yours?", "De instellingen van alle gebruikers van deze pc verwijderen, niet alleen die van jou?", "Die Einstellungen aller Benutzer dieses PCs löschen, nicht nur Ihre?", "要删除此电脑上所有用户的设置，而不只是你的吗？", "あなただけでなく、このPCのすべてのユーザーの設定を削除しますか？", "Supprimer les paramètres de tous les utilisateurs de ce PC, pas seulement les vôtres ?", "Ta bort inställningarna för alla användare på den här datorn, inte bara dina?", "Slette indstillingerne for alle brugere på denne pc, ikke kun dine?", "Eliminare le impostazioni di tutti gli utenti di questo PC, non solo le tue?", "Удалить настройки всех пользователей этого компьютера, а не только ваши?", "هل تريد حذف إعدادات جميع مستخدمي هذا الكمبيوتر وليس إعداداتك فقط؟")
row("Do you want to save a copy of your settings first, so you can use them on a different PC?", "Wil je eerst een kopie van je instellingen opslaan, zodat je ze op een andere pc kunt gebruiken?", "Möchten Sie zuerst eine Kopie Ihrer Einstellungen speichern, um sie auf einem anderen PC zu verwenden?", "是否先保存一份设置副本，以便在其他电脑上使用？", "別のPCで使えるように、先に設定のコピーを保存しますか？", "Voulez-vous d'abord enregistrer une copie de vos paramètres pour les utiliser sur un autre PC ?", "Vill du först spara en kopia av dina inställningar så att du kan använda dem på en annan dator?", "Vil du først gemme en kopi af dine indstillinger, så du kan bruge dem på en anden pc?", "Vuoi prima salvare una copia delle impostazioni, per usarle su un altro PC?", "Сохранить сначала копию настроек, чтобы использовать их на другом компьютере?", "هل تريد حفظ نسخة من إعداداتك أولًا لاستخدامها على كمبيوتر آخر؟")
row("No copy was saved. Delete your settings anyway?", "Er is geen kopie opgeslagen. Je instellingen toch verwijderen?", "Es wurde keine Kopie gespeichert. Einstellungen trotzdem löschen?", "没有保存副本。仍要删除你的设置吗？", "コピーは保存されませんでした。それでも設定を削除しますか？", "Aucune copie n'a été enregistrée. Supprimer quand même vos paramètres ?", "Ingen kopia sparades. Ta bort inställningarna ändå?", "Der blev ikke gemt nogen kopi. Slet alligevel dine indstillinger?", "Nessuna copia salvata. Eliminare comunque le impostazioni?", "Копия не сохранена. Всё равно удалить настройки?", "لم يتم حفظ أي نسخة. هل تريد حذف إعداداتك على أي حال؟")
row("A settings backup can't be made from here. Open Toolbox and use Settings > Your data > Backup first, then uninstall again.",
    "Vanaf hier kan geen back-up van de instellingen worden gemaakt. Open Toolbox en gebruik eerst Instellingen > Jouw gegevens > Back-up, en verwijder Toolbox daarna opnieuw.",
    "Von hier aus lässt sich keine Sicherung der Einstellungen erstellen. Öffnen Sie Toolbox und nutzen Sie zuerst Einstellungen > Ihre Daten > Sicherung, und deinstallieren Sie danach erneut.",
    "无法从这里备份设置。请先打开 Toolbox，使用“设置 > 你的数据 > 备份”，然后再次卸载。",
    "ここからは設定のバックアップを作成できません。先に Toolbox を開いて「設定 > データ > バックアップ」を使い、そのあとでもう一度アンインストールしてください。",
    "Impossible de sauvegarder les paramètres depuis ici. Ouvrez Toolbox et utilisez d'abord Paramètres > Vos données > Sauvegarde, puis relancez la désinstallation.",
    "Det går inte att säkerhetskopiera inställningarna härifrån. Öppna Toolbox och använd först Inställningar > Dina data > Säkerhetskopia, och avinstallera sedan igen.",
    "Der kan ikke laves en sikkerhedskopi af indstillingerne herfra. Åbn Toolbox og brug først Indstillinger > Dine data > Sikkerhedskopi, og afinstaller derefter igen.",
    "Da qui non è possibile creare un backup delle impostazioni. Apri Toolbox e usa prima Impostazioni > I tuoi dati > Backup, poi disinstalla di nuovo.",
    "Отсюда нельзя сделать резервную копию настроек. Откройте Toolbox и сначала воспользуйтесь Настройки > Ваши данные > Резервная копия, а затем запустите удаление снова.",
    "لا يمكن إنشاء نسخة احتياطية للإعدادات من هنا. افتح Toolbox واستخدم أولًا الإعدادات > بياناتك > النسخ الاحتياطي، ثم أعد الإزالة.")
row("Save a copy of your Toolbox settings", "Een kopie van je Toolbox-instellingen opslaan", "Eine Kopie Ihrer Toolbox-Einstellungen speichern", "保存 Toolbox 设置的副本", "Toolbox の設定のコピーを保存", "Enregistrer une copie de vos paramètres Toolbox", "Spara en kopia av dina Toolbox-inställningar", "Gem en kopi af dine Toolbox-indstillinger", "Salva una copia delle impostazioni di Toolbox", "Сохранить копию настроек Toolbox", "حفظ نسخة من إعدادات Toolbox")
row("Toolbox backup", "Toolbox-back-up", "Toolbox-Sicherung", "Toolbox 备份", "Toolbox バックアップ", "Sauvegarde Toolbox", "Toolbox-säkerhetskopia", "Toolbox-sikkerhedskopi", "Backup di Toolbox", "Резервная копия Toolbox", "نسخة Toolbox الاحتياطية")
row("The copy could not be saved:\n{}", "De kopie kon niet worden opgeslagen:\n{}", "Die Kopie konnte nicht gespeichert werden:\n{}", "无法保存副本：\n{}", "コピーを保存できませんでした：\n{}", "La copie n'a pas pu être enregistrée :\n{}", "Kopian kunde inte sparas:\n{}", "Kopien kunne ikke gemmes:\n{}", "Impossibile salvare la copia:\n{}", "Не удалось сохранить копию:\n{}", "تعذّر حفظ النسخة:\n{}")
row("Your settings were saved to:\n{}\n\nOn the other PC open Toolbox and use Settings > Your data > Backup > Import. The file also holds your keys and tokens, so keep it private.",
    "Je instellingen zijn opgeslagen in:\n{}\n\nOpen op de andere pc Toolbox en gebruik Instellingen > Jouw gegevens > Back-up > Importeren. Het bestand bevat ook je sleutels en tokens, dus houd het privé.",
    "Ihre Einstellungen wurden gespeichert unter:\n{}\n\nÖffnen Sie auf dem anderen PC Toolbox und nutzen Sie Einstellungen > Ihre Daten > Sicherung > Importieren. Die Datei enthält auch Ihre Schlüssel und Tokens, bewahren Sie sie daher privat auf.",
    "你的设置已保存到：\n{}\n\n在另一台电脑上打开 Toolbox，使用“设置 > 你的数据 > 备份 > 导入”。该文件还包含你的密钥和令牌，请妥善保密。",
    "設定を次の場所に保存しました：\n{}\n\n別のPCで Toolbox を開き、「設定 > データ > バックアップ > インポート」を使ってください。このファイルにはキーやトークンも含まれるため、他人に渡さないでください。",
    "Vos paramètres ont été enregistrés dans :\n{}\n\nSur l'autre PC, ouvrez Toolbox et utilisez Paramètres > Vos données > Sauvegarde > Importer. Le fichier contient aussi vos clés et jetons : gardez-le privé.",
    "Dina inställningar sparades i:\n{}\n\nÖppna Toolbox på den andra datorn och använd Inställningar > Dina data > Säkerhetskopia > Importera. Filen innehåller också dina nycklar och tokens, så håll den privat.",
    "Dine indstillinger blev gemt i:\n{}\n\nÅbn Toolbox på den anden pc og brug Indstillinger > Dine data > Sikkerhedskopi > Importer. Filen indeholder også dine nøgler og tokens, så hold den privat.",
    "Le impostazioni sono state salvate in:\n{}\n\nSull'altro PC apri Toolbox e usa Impostazioni > I tuoi dati > Backup > Importa. Il file contiene anche chiavi e token, quindi tienilo privato.",
    "Ваши настройки сохранены в:\n{}\n\nНа другом компьютере откройте Toolbox и выберите Настройки > Ваши данные > Резервная копия > Импорт. В файле также хранятся ваши ключи и токены, поэтому держите его в тайне.",
    "تم حفظ إعداداتك في:\n{}\n\nعلى الكمبيوتر الآخر افتح Toolbox واستخدم الإعدادات > بياناتك > النسخ الاحتياطي > استيراد. يحتوي الملف أيضًا على مفاتيحك ورموزك، لذا أبقِه خاصًا.")
row("Administrator permission was not given, so Toolbox was not removed.", "Er is geen beheerdersrechten gegeven, dus Toolbox is niet verwijderd.", "Die Administratorberechtigung wurde nicht erteilt, daher wurde Toolbox nicht entfernt.", "未获得管理员权限，因此没有移除 Toolbox。", "管理者の許可が得られなかったため、Toolbox は削除されませんでした。", "L'autorisation d'administrateur n'a pas été accordée : Toolbox n'a pas été supprimé.", "Administratörsbehörighet gavs inte, så Toolbox togs inte bort.", "Administratortilladelse blev ikke givet, så Toolbox blev ikke fjernet.", "Il permesso di amministratore non è stato concesso, quindi Toolbox non è stato rimosso.", "Разрешение администратора не получено, поэтому Toolbox не удалён.", "لم يُمنح إذن المسؤول، لذلك لم تتم إزالة Toolbox.")
