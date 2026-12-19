#!/usr/bin/env python3
"""Вырезание лишних пунктов UI (по списку Ивана):

 - Настройки: секция «Перевод» в «Общих», пункт Crowdin, карточка сообщества
   со ссылками на чаты; в «Ссылках» остаются только Канал и Веб-сайт.
 - Прочее: убираем «Экспорт данных».
 - Плагины: «Документация» и «Проверенные плагины», кнопки обновлений Python SDK
   и анализатора.
 - Удаление аккаунта: подсказка про чаты в окне пароля.
 - Чувствительные действия: применяются сразу (без отсрочки).

Каждая правка — точный блок, встречается ровно 1 раз, иначе FAIL.
"""
import os

GEN = "TMessagesProj/src/main/java/com/exteragram/messenger/preferences/GeneralPreferencesActivity.kt"
MAIN = "TMessagesProj/src/main/java/com/exteragram/messenger/preferences/MainPreferencesActivity.kt"
OTHER = "TMessagesProj/src/main/java/com/exteragram/messenger/preferences/OtherPreferencesActivity.kt"
BUILDG = "TMessagesProj/build.gradle"
PLUG = "TMessagesProj/src/full/java/com/exteragram/messenger/plugins/ui/PluginsInfoActivity.kt"
DEL = "TMessagesProj/src/main/java/org/telegram/ui/DeleteAccountActivity.java"
SWITCH = "TMessagesProj/jni/SensitiveRequestSwitch.h"
SHEET = "TMessagesProj/src/main/java/com/exteragram/messenger/components/SupporterBottomSheet.java"
DEBUGCFG = "TMessagesProj/src/main/java/com/exteragram/messenger/debug/DebugConfig.kt"
CONFIG = "TMessagesProj/src/main/java/com/exteragram/messenger/ExteraConfig.kt"
BADGES = "TMessagesProj/src/main/java/com/exteragram/messenger/badges/BadgesController.kt"

PATCHES = [
    # --- «Перевод»: секция целиком из «Общих» ---
    (GEN, '''        items.add(UItem.asHeader(getString(R.string.TranslateMessages)))
        items.add(uCheck(GeneralItem.SHOW_TRANSLATE_BUTTON, getString(R.string.ShowTranslateButton), contextTranslateValue, linkAlias = "showTranslateButton"))
        items.add(uCheck(GeneralItem.SHOW_TRANSLATE_CHAT_BUTTON, getString(R.string.ShowTranslateChatButton), chatTranslateValue, checkBoxIcon = if (isChatTranslateLocked) R.drawable.permission_locked else 0, linkAlias = "showTranslateChatButton"))
        items.add(uButton(GeneralItem.TRANSLATION_PROVIDERS, getString(R.string.TranslationProvider), value = translationProviders[translationProvider], linkAlias = "translationProvider"))
        items.add(uButton(GeneralItem.TRANSLATION_TARGET_LANGUAGE, getString(R.string.TranslationTarget), value = getCurrentLangName(), linkAlias = "translationTargetLanguage"))
        items.add(uButton(GeneralItem.DO_NOT_TRANSLATE_LANGUAGES, getString(R.string.DoNotTranslate), value = doNotTranslateValue, linkAlias = "doNotTranslateLanguages"))
        items.add(UItem.asShadow(getString(R.string.TranslateMessagesInfo1)))

''', ''),

    # --- «Ссылки»: только Канал и Веб-сайт ---
    (MAIN, '''        items.add(UItem.asHeader(getString(R.string.Links)))
        val community = findCommunity()
        val linkedPeers = community?.let { messagesController.getChatFull(it.id)?.linked_peers }
        val chat = community ?: findChannel()
        val title = chat?.title ?: getString(R.string.exteraAppName)
        val subtitle = if (linkedPeers.isNullOrEmpty()) "@$CHANNEL_USERNAME · @$FORUM_USERNAME" else formatPluralString("CommunityWithChats", linkedPeers.size)
        items.add(
            CommunityCardCell.Factory.of(PreferenceItem.COMMUNITY.id, chat, title, subtitle)
                .setLinkAlias("community", this)
                .setLinkAlias("channel", this)
                .setLinkAlias("chat", this)
        )
        items.add(uButton(PreferenceItem.CROWDIN, getString(R.string.Crowdin), R.drawable.msg_translate, "Crowdin", linkAlias = "crowdin"))
        items.add(uButton(PreferenceItem.SOURCE_CODE, getString(R.string.SourceCode), R.drawable.msg_delete, "GitHub", showDivider = false, linkAlias = "sourceCode"))''',
     '''        items.add(UItem.asHeader(getString(R.string.Links)))
        items.add(uButton(PreferenceItem.CHANNEL, getString(R.string.ProfileChannel), R.drawable.msg_channel, "@" + CHANNEL_USERNAME, linkAlias = "channel"))
        items.add(uButton(PreferenceItem.SOURCE_CODE, getString(R.string.Website), R.drawable.msg_link, WEBSITE_URL, showDivider = false, linkAlias = "website"))'''),

    (MAIN, '''            PreferenceItem.CROWDIN -> Browser.openUrl(parentActivity, "https://crowdin.com/project/exteralocales")
            PreferenceItem.SOURCE_CODE -> Browser.openUrl(parentActivity, "https://github.com/exteraSquad/exteraGram")''',
     '''            PreferenceItem.SOURCE_CODE -> Browser.openUrl(parentActivity, WEBSITE_URL)'''),

    # --- наш канал и сайт вместо экстры ---
    (MAIN, '''    private companion object {
        const val CHANNEL_USERNAME = "exteraGram"
        const val FORUM_USERNAME = "exteraForum"
        const val COMMUNITY_SOURCE_USERNAME = "exteraDevLog"
    }''', '''    private companion object {
        const val CHANNEL_USERNAME = "astrayoumod"
        const val FORUM_USERNAME = "astrayoumod"
        const val COMMUNITY_SOURCE_USERNAME = "astrayoumod"
        const val WEBSITE_URL = "https://astralyougram.netlify.app"
    }'''),

    # --- выпадающее окноCommunity: пункт «Чаты» (форум) убираем ---
    (MAIN, '''            add(R.drawable.msg_groups, getString(R.string.SearchAllChatsShort)) {
                messagesController.openByUserName(FORUM_USERNAME, this@MainPreferencesActivity, 1)
            }
''', ''),

    # --- Прочее: экспорт данных не нужен ---
    (OTHER, '''        items.add(uButton(OtherItem.EXPORT_DATA, getString(R.string.ExportData), R.drawable.msg_archive, linkAlias = "exportData"))
''', ''),
    (OTHER, '''            OtherItem.EXPORT_DATA -> ExportActivity.open(this)
''', ''),

    # --- Плагины: кнопки «Документация» и «Проверенные плагины» ---
    (PLUG, '''        items.add(UItem.asHeader(getString(R.string.Links)))
        items.add(
            UItem.asButton(
                PreferenceItem.DOCUMENTATION.getId(),
                getString(R.string.PluginsDocumentation)
            )
                .setSearchable(this)
                .setIcon(R.drawable.menu_intro)
                .setLinkAlias("pluginsDocumentation", this),
        )
        items.add(
            UItem.asButton(
                PreferenceItem.TRUSTED_PLUGINS.getId(),
                getString(R.string.PluginsTrusted)
            )
                .accent()
                .setIcon(R.drawable.msg2_policy)
                .setSearchable(this)
                .setLinkAlias("trustedPlugins", this),
        )
''', ''),
    (PLUG, '''        } else if (clickedItem == PreferenceItem.DOCUMENTATION || clickedItem == PreferenceItem.TRUSTED_PLUGINS) {
            Browser.openUrl(
                parentActivity,
                if (clickedItem == PreferenceItem.DOCUMENTATION) "https://plugins.exteragram.app/" else "https://t.me/addlist/${PluginCatalogController.TRUSTED_FOLDER_SLUG}",
            )''', '''        }'''),

    # --- Плагины: обновление Python SDK и анализатора ---
    (PLUG, '''        val sdkStatus = PythonPluginsEngine.Updater.status
        val checkingAnalyzer = AnalyzerUpdater.status == AnalyzerUpdater.Status.CHECKING
        items.add(
            uButton(
                PreferenceItem.CHECK_SDK_UPDATES.getId(),
                "Python SDK",
                icon = R.drawable.msg_plugins,
                subtext = PythonPluginsEngine.Updater.getStateString(),
                linkAlias = "pluginsPySdkCheckUpdates",
            ).setEnabled(!checkingAnalyzer && (sdkStatus == 0 || sdkStatus == 2 || sdkStatus == 5)),
        )
        if (AnalyzerUpdate.enabled) {
            items.add(
                uButton(
                    PreferenceItem.CHECK_ANALYZER_UPDATES.getId(),
                    getString(R.string.PluginAnalyzerComponent),
                    icon = R.drawable.msg_policy,
                    subtext = analyzerSubtitle(),
                    linkAlias = "pluginAnalyzerCheckUpdates",
                ).setEnabled(sdkStatus != 1 && AnalyzerUpdater.canCheck),
            )
        }
''', ''),
    (PLUG, '''        } else if (clickedItem == PreferenceItem.CHECK_SDK_UPDATES) {
            if (AnalyzerUpdater.status != AnalyzerUpdater.Status.CHECKING) {
                PythonPluginsEngine.Updater.checkUpdates(true, this)
            }
        } else if (clickedItem == PreferenceItem.CHECK_ANALYZER_UPDATES) {
            if (PythonPluginsEngine.Updater.status != 1) {
                AnalyzerUpdater.check(force = true, source = this)
            }''', '''        }'''),

    # --- запросы к чужому API выключены по умолчанию (баейджи/донаты их сервера) ---
    (DEBUGCFG, 'var disableApiRequests by BooleanPref(false)', 'var disableApiRequests by BooleanPref(true)'),
    # --- кнопка «поддержать_owner» ведёт на наш канал ---
    (SHEET, 'openByUserName("exteraOwner", baseFragment, 1);', 'openByUserName("astrayoumod", baseFragment, 1);'),
    # --- «Подтверждать важные действия»: применяется сразу ---
    # --- главная вкладка «Все чаты» скрыта: остаются папки (каналы и т.п.) ---
    (CONFIG, 'var hideAllChats by BooleanPref(false)', 'var hideAllChats by BooleanPref(true)'),
    (SWITCH, 'constexpr int64_t disableDelayMs = 6ll * 60 * 60 * 1000;',
     'constexpr int64_t disableDelayMs = 0;'),

    # --- чужие бейджи/номер supporter'а не показываем (своя система потом) ---
    (BADGES, '''    fun getBadge(obj: TLObject? = UserConfig.getInstance(UserConfig.selectedAccount).currentUser): BadgeDTO? {
        try {''', '''    fun getBadge(obj: TLObject? = UserConfig.getInstance(UserConfig.selectedAccount).currentUser): BadgeDTO? {
        if (true) return null
        try {'''),
    (BADGES, '''    fun getNumber(id: Long): Int? {
        return apiBadgeSource.getNumber(id)?.takeIf { it >= 0 && isSupporter(id) }
    }''', '''    fun getNumber(id: Long): Int? {
        return null
    }'''),
    (BUILDG, "    id 'androidx.baselineprofile'\n", ''),
    (BUILDG, "apply plugin: 'androidx.baselineprofile'\n", ''),
    (BUILDG, '    baselineProfile(project(":baselineprofile"))\n', ''),
    (BUILDG, '    baselineProfile {\n        dexLayoutOptimization = true\n        warnings {\n            disabledVariants = false\n        }\n    }\n\n', ''),
]


def apply(root, check=False):
    ok = True
    for rel, old, new in PATCHES:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            print(f"  FAIL нет файла {rel}")
            ok = False
            continue
        text = open(path, encoding="utf-8").read()
        n = text.count(old)
        short = rel.split("/")[-1]
        if n == 0:
            if new and new in text:
                print(f"  {short:28} уже применено")
            elif not new:
                print(f"  {short:28} уже убрано")
            else:
                print(f"  FAIL {rel}: блок не найден")
                ok = False
            continue
        if n > 1:
            print(f"  FAIL {rel}: блок встречается {n} раз")
            ok = False
            continue
        if not check:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace(old, new, 1))
        print(f"  {short:28} {'ок' if new else 'убрано'} ({len(old.splitlines())} строк)")
    return ok
