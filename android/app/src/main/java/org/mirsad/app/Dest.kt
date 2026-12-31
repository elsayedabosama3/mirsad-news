package org.mirsad.app

/**
 * وجهات الشاشات الأصلية القديمة.
 *
 * الغلاف الحالي بيحمّل نسخة الويب الكحلي، فمفيش تنقل داخلي في التطبيق. الملف ده
 * فاضل عشان شاشات Compose القديمة (NewsScreens/WatchScreens/…) تفضل بتتجمّع لحد
 * ما نشيلها في كوميت منفصل، ومش مستخدم في أي مسار بيشتغل.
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
    object Account : Dest()
    object AccountAlerts : Dest()
}
