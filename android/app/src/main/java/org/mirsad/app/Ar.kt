package org.mirsad.app

/**
 * الأرقام بتتحوّل للعربي-الهندي وقت الرسم، مش في الموديل ولا في البيانات المحفوظة.
 *
 * القاعدة: ٠١٢٣٤٥٦٧٨٩، والفاصلة ٬، والنسبة ٪. التحويل بيتم على النص النهائي
 * اللي المستخدم بيشوفه (عنوان، مصدر، تاريخ، عدّاد، نسبة)، والتحويل آمن لو اتطبّق
 * أكتر من مرة لأن الأرقام العربي-هندي مش داخلة في المدى '0'..'9'.
 */
private val AR_DIGITS = charArrayOf('٠', '١', '٢', '٣', '٤', '٥', '٦', '٧', '٨', '٩')

fun ar(text: String): String {
    if (text.isEmpty()) return text
    var needs = false
    for (ch in text) {
        if (ch in '0'..'9' || ch == ',' || ch == '%') { needs = true; break }
    }
    if (!needs) return text
    val out = StringBuilder(text.length)
    for (ch in text) {
        when {
            ch in '0'..'9' -> out.append(AR_DIGITS[ch - '0'])
            ch == ',' -> out.append('٬')
            ch == '%' -> out.append('٪')
            else -> out.append(ch)
        }
    }
    return out.toString()
}
