package org.mirsad.app

/**
 * وجهات التنقل في التطبيق الأصلي.
 *
 * كل شاشة في التطبيق مكتوبة بـCompose وبتتنقل من غير أي صفحة ويب.
 */
sealed class Dest {
    object Home : Dest()
    object News : Dest()
    object Watch : Dest()
    object Analysis : Dest()
    object Settings : Dest()
    data class Article(val item: NewsItem) : Dest()
    object Saved : Dest()
    object Alerts : Dest()
    object Sections : Dest()
    object Sources : Dest()
    object Search : Dest()
    object About : Dest()
    object Privacy : Dest()
    object Gold : Dest()
    data class WatchResults(val term: String) : Dest()
    object Reports : Dest()
    object Forecast : Dest()
}
