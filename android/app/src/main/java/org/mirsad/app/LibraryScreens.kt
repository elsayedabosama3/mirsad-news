package org.mirsad.app

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.compose.SubcomposeAsyncImage
import coil.compose.SubcomposeAsyncImageContent

@Composable
fun TileCard(label: String, count: String, onClick: () -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(14.dp),
        border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth().clickable { onClick() }
    ) {
        Column(Modifier.padding(12.dp)) {
            Text(ar(label), fontSize = 14.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.onSurface)
            Text(ar(count), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
fun SectionsScreen(vm: AppVm, push: (Dest) -> Unit, pop: () -> Unit) {
    val items = vm.state.news?.items ?: emptyList()
    val cats = Stats.byCat(items)
    Column(Modifier.fillMaxSize()) {
        BackBar("الأقسام", pop)
        LazyVerticalGrid(
            columns = GridCells.Fixed(2),
            contentPadding = PaddingValues(12.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            items(cats) { (c, n) -> TileCard(c, "$n خبر") { push(Dest.WatchResults(c)) } }
        }
    }
}

@Composable
fun SourcesScreen(vm: AppVm, push: (Dest) -> Unit, pop: () -> Unit) {
    val items = vm.state.news?.items ?: emptyList()
    val srcs = Stats.bySource(items)
    Column(Modifier.fillMaxSize()) {
        BackBar("المصادر", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
            item {
                Text(
                    ar("المصادر اللي وصل منها الأخبار المحفوظة عندك (${srcs.size} مصدر)."),
                    fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 6.dp)
                )
            }
            items(srcs) { (s, n) ->
                Row(
                    Modifier.fillMaxWidth().clickable { push(Dest.WatchResults(s)) }
                        .padding(horizontal = 14.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(s, fontSize = 14.sp, color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.weight(1f))
                    Text(ar("$n"), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            }
        }
    }
}

@Composable
fun SavedScreen(vm: AppVm, push: (Dest) -> Unit, pop: () -> Unit) {
    val saved = vm.prefs.saved
    Column(Modifier.fillMaxSize()) {
        BackBar("المحفوظات", pop)
        if (saved.isEmpty()) {
            EmptyBlock("مفيش أخبار محفوظة", "من أي خبر اضغط «حفظ» وهتلاقيه هنا.")
        } else {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
                items(saved) { n -> NewsCard(n, saved = true) { push(Dest.Article(n)) } }
            }
        }
    }
}

@Composable
fun ArticleScreen(vm: AppVm, n: NewsItem, pop: () -> Unit, push: (Dest) -> Unit) {
    val ctx = LocalContext.current
    val saved = vm.isSaved(n.id)
    val related = (vm.state.news?.items ?: emptyList())
        .filter { it.id != n.id && it.cat == n.cat }
        .take(4)
    Column(Modifier.fillMaxSize()) {
        BackBar("الخبر", pop, actions = {
            IconButton(onClick = { vm.toggleSave(n) }) {
                Icon(
                    Icons.Filled.Star, contentDescription = if (saved) "شيل من المحفوظات" else "حفظ",
                    tint = if (saved) MaterialTheme.colorScheme.secondary else androidx.compose.ui.graphics.Color.White
                )
            }
            IconButton(onClick = { shareText(ctx, "${n.title}\n${n.srcUrl}") }) {
                Icon(Icons.Filled.Share, contentDescription = "مشاركة")
            }
        })
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
            item {
                if (n.img.isNotEmpty()) {
                    SubcomposeAsyncImage(
                        model = n.img, contentDescription = null, contentScale = ContentScale.Crop,
                        modifier = Modifier.fillMaxWidth(),
                        loading = {
                            Box(Modifier.fillMaxWidth().height(215.dp).background(MaterialTheme.colorScheme.surfaceVariant))
                        },
                        success = {
                            SubcomposeAsyncImageContent(modifier = Modifier.fillMaxWidth().height(215.dp))
                        },
                        error = { }
                    )
                }
            }
            item {
                Column(Modifier.padding(14.dp)) {
                    if (n.cat.isNotEmpty()) {
                        Tag(n.cat)
                        Spacer(Modifier.height(8.dp))
                    }
                    Text(
                        ar(n.title), fontSize = 21.sp, lineHeight = 33.sp,
                        fontWeight = FontWeight.ExtraBold, color = MaterialTheme.colorScheme.onBackground
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(
                        if (n.at > 0L) Fmt.dayTime(n.at) else "تاريخ النشر غير متاح",
                        fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Spacer(Modifier.height(10.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { vm.toggleSave(n) }) {
                            Text(if (saved) "شيل من المحفوظات" else "حفظ", fontSize = 13.sp)
                        }
                        if (n.srcUrl.isNotEmpty()) {
                            OutlinedButton(onClick = { openUrl(ctx, n.srcUrl) }) {
                                Text("افتح المصدر", fontSize = 13.sp)
                            }
                        }
                        if (n.cat.contains("ذهب") || n.cat.contains("الدهب")) {
                            OutlinedButton(onClick = { push(Dest.Gold) }) {
                                Text("أسعار الذهب", fontSize = 13.sp)
                            }
                        }
                    }
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant, modifier = Modifier.padding(vertical = 12.dp))
                    if (n.body.isNotBlank()) {
                        Text(ar(n.body), fontSize = 16.sp, lineHeight = 30.sp, color = MaterialTheme.colorScheme.onBackground)
                    } else {
                        Text("الملخص التفصيلي غير متاح في موجز المصدر. يمكنك قراءة الخبر كاملًا لدى الناشر.", fontSize = 14.sp, lineHeight = 26.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    if (n.src.isNotEmpty()) {
                        Spacer(Modifier.height(14.dp))
                        Text(ar("المصدر: ${n.src}"), fontSize = 13.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                    }
                }
            }
            item { YoutubeCta() }
            if (related.isNotEmpty()) {
                item { SectionTitle("أخبار ذات صلة", "من قسم ${n.cat}") }
                items(related) { r -> NewsCard(r, saved = vm.isSaved(r.id)) { push(Dest.Article(r)) } }
            }
        }
    }
}

/** دعوة يوتيوب: زرار مشاهدة + اشتراك في القناة (نفس اللي في الموقع). */
@Composable
fun YoutubeCta() {
    val ctx = LocalContext.current
    Surface(
        color = MaterialTheme.colorScheme.surfaceVariant,
        shape = RoundedCornerShape(16.dp),
        border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth().padding(14.dp)
    ) {
        Column(Modifier.padding(14.dp)) {
            Text("شوف على يوتيوب", fontSize = 16.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.onSurface)
            Spacer(Modifier.height(4.dp))
            Text(
                "فيديوهات وتحليلات مرصد الاقتصادية كلها على القناة — اشترك عشان يوصلك كل جديد.",
                fontSize = 13.sp, lineHeight = 21.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                Button(
                    onClick = { openUrl(ctx, YT_VIDEOS) },
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.weight(1f).heightIn(min = 48.dp)
                ) { Text("▶ شوف على يوتيوب", fontSize = 13.sp) }
                OutlinedButton(
                    onClick = { openUrl(ctx, YT_SUBSCRIBE) },
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.weight(1f).heightIn(min = 48.dp)
                ) { Text("اشترك في القناة", fontSize = 13.sp) }
            }
        }
    }
}
